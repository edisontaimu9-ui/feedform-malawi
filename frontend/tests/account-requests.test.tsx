/** Asking for an account on the sign-in page, and an administrator deciding on the Users page. */
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "../src/App";
import { AuthProvider } from "../src/auth/AuthContext";
import { AuthGate } from "../src/auth/AuthGate";
import { apiError, mockApi, SignedInAs } from "./helpers";

afterEach(() => vi.unstubAllGlobals());

// Invented test data.
const NOT_SIGNED_IN = () => apiError(401, "NOT_AUTHENTICATED", "Sign in to continue");
const RECEIVED = "Your request was received. An administrator must approve it before you can sign in.";
const request = (id: number, username: string, name: string, over: Record<string, unknown> = {}) => ({
  id, username, display_name: name, status: "pending", requested_at: "2026-12-21T08:00:00Z",
  decided_at: null, decided_by_id: null, decided_role: null, ...over,
});
const page = (items: unknown[]) => ({ items, page: 1, page_size: 100, total: items.length });

describe("asking for an account", () => {
  function signedOut(extra: Record<string, () => unknown> = {}) {
    const calls = mockApi({ "GET /auth/me": NOT_SIGNED_IN, ...extra });
    render(
      <MemoryRouter>
        <AuthProvider>
          <AuthGate>
            <App />
          </AuthGate>
        </AuthProvider>
      </MemoryRouter>,
    );
    return calls;
  }
  const open = async () => userEvent.click(await screen.findByRole("button", { name: "Request an account" }));
  const fill = async (password = "my own long password", again = password) => {
    await userEvent.type(screen.getByLabelText(/^Username/), "zuza");
    await userEvent.type(screen.getByLabelText(/^Your name/), "Zuza Phiri");
    await userEvent.type(screen.getByLabelText(/^Password/), password);
    await userEvent.type(screen.getByLabelText(/^Repeat the password/), again);
  };

  it("sends the request, offers no role, and says an administrator must approve", async () => {
    const calls = signedOut({ "POST /auth/register": () => ({ status: "pending", message: RECEIVED }) });
    await open();
    expect(screen.queryByLabelText(/role/i)).not.toBeInTheDocument();
    await fill();
    await userEvent.click(screen.getByRole("button", { name: "Send request" }));
    expect(await screen.findByRole("status")).toHaveTextContent("An administrator must approve");
    expect(calls.find((c) => c.path === "/auth/register")?.body).toEqual({
      username: "zuza", display_name: "Zuza Phiri", password: "my own long password",
    });
    await userEvent.click(screen.getByRole("button", { name: "Back to sign in" }));
    expect(screen.getByRole("heading", { name: "Sign in" })).toBeInTheDocument();
  });

  it("will not send until the password is repeated the same", async () => {
    const calls = signedOut();
    await open();
    await fill("my own long password", "something else");
    expect(screen.getByRole("note")).toHaveTextContent("not the same");
    expect(screen.getByRole("button", { name: "Send request" })).toBeDisabled();
    expect(calls.some((c) => c.path === "/auth/register")).toBe(false);
  });

  it("shows the server's refusal and keeps what was typed", async () => {
    signedOut({ "POST /auth/register": () => apiError(409, "CONFLICT", "That username is not available; choose another") });
    await open();
    await fill();
    await userEvent.click(screen.getByRole("button", { name: "Send request" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("That username is not available");
    expect(screen.getByLabelText(/^Username/)).toHaveValue("zuza");
  });

  it("goes back to sign-in without sending anything", async () => {
    const calls = signedOut();
    await open();
    await userEvent.click(screen.getByRole("button", { name: "Back to sign in" }));
    expect(screen.getByRole("heading", { name: "Sign in" })).toBeInTheDocument();
    expect(calls.some((c) => c.method === "POST")).toBe(false);
  });
});

describe("deciding on requests", () => {
  function usersPage(routes: Record<string, () => unknown>) {
    const calls = mockApi({ "GET /users": () => page([]), ...routes });
    render(
      <MemoryRouter initialEntries={["/users"]}>
        <SignedInAs role="admin">
          <App />
        </SignedInAs>
      </MemoryRouter>,
    );
    return calls;
  }

  it("lists who is waiting, and shows nothing when nobody is", async () => {
    usersPage({ "GET /account-requests": () => page([]) });
    await screen.findByRole("heading", { name: "Users" });
    await screen.findByText("No users found.");
    expect(screen.queryByRole("heading", { name: /Account requests/ })).not.toBeInTheDocument();
  });

  it("approves with the role the administrator chooses, starting at viewer", async () => {
    let waiting = [request(3, "zuza", "Zuza Phiri"), request(4, "binti", "Binti Phiri")];
    const calls = usersPage({
      "GET /account-requests": () => page(waiting),
      "POST /account-requests/3/approve": () => {
        waiting = waiting.filter((r) => r.id !== 3);
        return request(3, "zuza", "Zuza Phiri", { status: "approved", decided_role: "nutritionist" });
      },
    });
    expect(await screen.findByRole("heading", { name: "Account requests (2)" })).toBeInTheDocument();
    const zuza = screen.getByText("Zuza Phiri").closest("li") as HTMLElement;
    const role = within(zuza).getByLabelText(/Role for Zuza Phiri/);
    expect(role).toHaveValue("viewer");
    await userEvent.selectOptions(role, "nutritionist");
    await userEvent.click(within(zuza).getByRole("button", { name: "Approve Zuza Phiri" }));
    expect(await screen.findByText(/Zuza Phiri \(zuza\) was approved as Nutritionist/)).toBeInTheDocument();
    expect(calls.find((c) => c.path === "/account-requests/3/approve")?.body).toEqual({ role: "nutritionist" });
    expect(await screen.findByRole("heading", { name: "Account requests (1)" })).toBeInTheDocument();
    expect(screen.queryByText("@zuza")).not.toBeInTheDocument();
    // The user list is read again so the new account appears there.
    expect(calls.filter((c) => c.method === "GET" && c.path.startsWith("/users")).length).toBeGreaterThan(1);
  });

  it("asks before rejecting, then rejects", async () => {
    let waiting = [request(3, "zuza", "Zuza Phiri")];
    const calls = usersPage({
      "GET /account-requests": () => page(waiting),
      "POST /account-requests/3/reject": () => {
        waiting = [];
        return request(3, "zuza", "Zuza Phiri", { status: "rejected" });
      },
    });
    await userEvent.click(await screen.findByRole("button", { name: "Reject Zuza Phiri" }));
    expect(calls.some((c) => c.path.endsWith("/reject"))).toBe(false);
    await userEvent.click(screen.getByRole("button", { name: "Reject" }));
    expect(await screen.findByText(/request from Zuza Phiri was rejected/)).toBeInTheDocument();
    expect(calls.filter((c) => c.path === "/account-requests/3/reject")).toHaveLength(1);
  });

  it("shows the server's message when somebody else decided first", async () => {
    usersPage({
      "GET /account-requests": () => page([request(3, "zuza", "Zuza Phiri")]),
      "POST /account-requests/3/approve": () => apiError(409, "CONFLICT", "This request was already rejected"),
    });
    await userEvent.click(await screen.findByRole("button", { name: "Approve Zuza Phiri" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("This request was already rejected");
  });

  it("shows an error if the requests cannot be loaded", async () => {
    usersPage({ "GET /account-requests": () => apiError(500, "INTERNAL_ERROR", "An unexpected error occurred") });
    expect(await screen.findByRole("alert")).toHaveTextContent("An unexpected error occurred");
  });
});
