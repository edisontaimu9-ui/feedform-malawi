import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "../src/App";
import { mockApi, SignedInAs } from "./helpers";

afterEach(() => vi.unstubAllGlobals());

const result = (over: Record<string, unknown> = {}) => ({
  validate_only: true,
  committed: false,
  rows_total: 2,
  ingredients_created: 2,
  ingredients_matched: 0,
  data_sources_created: 1,
  values_added: 3,
  values_selected: 3,
  values_not_selected: 0,
  warnings: [],
  errors: [],
  ...over,
});

async function pickFile(text: string) {
  render(
    <MemoryRouter initialEntries={["/ingredients/import"]}>
      <SignedInAs><App /></SignedInAs>
    </MemoryRouter>,
  );
  const input = await screen.findByLabelText(/CSV file/);
  await userEvent.upload(input, new File([text], "data.csv", { type: "text/csv" }));
}

describe("import page", () => {
  it("lists row-level errors and keeps Import disabled", async () => {
    mockApi({
      "POST /ingredients/import": () =>
        result({ errors: [{ row: 3, column: "cp", issue: "'1,5' is not a number" }] }),
    });
    await pickFile("name,category_code\n");
    await userEvent.click(screen.getByRole("button", { name: "Check file" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Row 3, cp: '1,5' is not a number");
    expect(screen.getByText(/nothing was imported/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Import" })).toBeDisabled();
  });

  it("only allows import after a clean check, then reports the outcome", async () => {
    const calls = mockApi({
      "POST /ingredients/import": (url) =>
        url.searchParams.get("validate_only") === "true" ? result() : result({ validate_only: false, committed: true }),
    });
    await pickFile("name,category_code\nA,energy_source\n");
    expect(screen.getByRole("button", { name: "Import" })).toBeDisabled();
    await userEvent.click(screen.getByRole("button", { name: "Check file" }));
    expect(await screen.findByText("Ready to import")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Import" }));
    expect(await screen.findByText("Saved")).toBeInTheDocument();
    const posts = calls.filter((c) => c.method === "POST");
    expect(posts.map((p) => p.path)).toEqual([
      "/ingredients/import?validate_only=true",
      "/ingredients/import?validate_only=false",
    ]);
    expect(posts[0]!.body).toBe("name,category_code\nA,energy_source\n");
  });
});
