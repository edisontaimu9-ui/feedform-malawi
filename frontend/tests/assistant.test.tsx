import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "../src/App";
import { historyFrom } from "../src/features/assistant/AssistantPage";
import { apiError, mockApi, SignedInAs } from "./helpers";

afterEach(() => vi.unstubAllGlobals());

const answered = {
  status: "answered" as const,
  answer: "Open Ingredients and add a new one.",
  sources: [{ document: "USER_GUIDE.md", heading: "How do I add an ingredient?" }],
  unverified_numbers: [] as string[],
};

function open() {
  render(
    <SignedInAs role="viewer">
      <MemoryRouter initialEntries={["/assistant"]}>
        <App />
      </MemoryRouter>
    </SignedInAs>,
  );
}

const healthy = { "GET /assistant/health": () => ({ status: "ok", model: "m1" }) };

describe("Ask FeedForm", () => {
  it("answers a suggested question and shows its source", async () => {
    mockApi({ ...healthy, "POST /assistant/chat": () => answered });
    open();
    await userEvent.click(screen.getByRole("button", { name: "How do I add an ingredient?" }));
    expect(await screen.findByText(answered.answer)).toBeInTheDocument();
    expect(screen.getByText("User guide: How do I add an ingredient?")).toBeInTheDocument();
  });

  it("sends the earlier exchange with the next question, and can clear it", async () => {
    const calls = mockApi({ ...healthy, "POST /assistant/chat": () => answered });
    open();
    for (const q of ["First?", "Second?"]) {
      await userEvent.type(screen.getByLabelText("Your question"), `${q}{Enter}`);
      await screen.findByRole("heading", { name: q });
      await screen.findAllByText(answered.answer);
      await vi.waitFor(() => expect(screen.queryByText("Thinking…")).toBeNull());
    }
    expect(calls.filter((c) => c.method === "POST")[1].body).toEqual({
      question: "Second?",
      history: [
        { role: "user", content: "First?" },
        { role: "assistant", content: answered.answer },
      ],
    });
    await userEvent.click(screen.getByRole("button", { name: "Clear conversation" }));
    expect(screen.queryByText(answered.answer)).toBeNull();
  });

  it("points out figures that are not in the sources", async () => {
    mockApi({ ...healthy, "POST /assistant/chat": () => ({ ...answered, unverified_numbers: ["90"] }) });
    open();
    await userEvent.type(screen.getByLabelText("Your question"), "How often?{Enter}");
    expect(await screen.findByText(/not in the sources: 90/)).toBeInTheDocument();
  });

  it("keeps the question and shows the server's message on failure", async () => {
    mockApi({
      ...healthy,
      "POST /assistant/chat": () => apiError(429, "ASSISTANT_BUSY", "Too many questions. Try again in 30 seconds."),
    });
    open();
    await userEvent.type(screen.getByLabelText("Your question"), "Why?{Enter}");
    expect(await screen.findByRole("alert")).toHaveTextContent("Try again in 30 seconds");
    expect(screen.getByLabelText("Your question")).toHaveValue("Why?");
  });

  it("says when it is switched off and sends nothing", async () => {
    mockApi({ "GET /assistant/health": () => ({ status: "disabled", model: null }) });
    open();
    expect(await screen.findByText(/switched off/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "How do I add an ingredient?" })).toBeDisabled();
  });

  it("keeps history within the API limits", () => {
    const long = { question: "q", reply: { ...answered, answer: "a".repeat(2000) } };
    const refused = { question: "no", reply: { ...answered, status: "no_answer" as const } };
    const turns = historyFrom([long, long, long, long, refused]);
    expect(turns).toHaveLength(6);
    expect(turns.every((t) => t.content.length <= 1500)).toBe(true);
    expect(turns.some((t) => t.content === "no")).toBe(false);
  });
});
