/** Phase 10B2e: the administrator's Users screens. The rules themselves are the server's (10B2d). */
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "../src/App";
import type { UserRecord, UserSession } from "../src/types/api";
import { apiError, mockApi, SignedInAs, type Handler } from "./helpers";

afterEach(() => vi.unstubAllGlobals());

const record = (over: Partial<UserRecord> = {}): UserRecord => ({
  id: 5,
  username: "amina",
  display_name: "Amina Banda",
  role: "nutritionist",
  is_active: true,
  must_change_password: false,
  is_locked: false,
  locked_until: null,
  last_login_at: "2026-12-18T08:00:00Z",
  password_changed_at: "2026-12-01T08:00:00Z",
  created_at: "2026-12-01T08:00:00Z",
  updated_at: "2026-12-18T08:00:00Z",
  ...over,
});
const page = (items: unknown[], total = items.length) => ({ items, page: 1, page_size: 50, total });
const session = (over: Partial<UserSession> = {}): UserSession => ({
  id: 1,
  created_at: "2026-12-18T08:00:00Z",
  last_seen_at: "2026-12-18T09:00:00Z",
  expires_at: "2026-12-25T08:00:00Z",
  revoked_at: null,
  user_agent: "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/126.0 Mobile Safari/537.36",
  ip_address: "10.0.0.7",
  is_active: true,
  ...over,
});

function renderAt(path: string) {
  // The signed-in administrator is user 1, so /users/5 is somebody else and /users/1 is oneself.
  return render(
    <MemoryRouter initialEntries={[path]}>
      <SignedInAs role="admin">
        <App />
      </SignedInAs>
    </MemoryRouter>,
  );
}

/** Calls to a path, ignoring any query string. */
/** Every Users screen also asks who is waiting for approval; these tests have nobody waiting. */
const mockUsersApi = (routes: Record<string, Handler>) =>
  mockApi({ "GET /account-requests": () => page([]), ...routes });

const sent = (calls: ReturnType<typeof mockApi>, method: string, path: string) =>
  calls.filter((c) => c.method === method && c.path.split("?")[0] === path);

// ---------------------------------------------------------------------------------- the list

describe("users list", () => {
  const people = [
    record(),
    record({ id: 6, username: "binti", display_name: "Binti Phiri", role: "viewer", is_active: false, last_login_at: null }),
    record({ id: 7, username: "chikondi", display_name: "Chikondi Mwale", role: "admin", is_locked: true, must_change_password: true }),
  ];

  it("shows each person with what is special about the account", async () => {
    mockUsersApi({ "GET /users": () => page(people) });
    renderAt("/users");
    const amina = (await screen.findByText("Amina Banda")).closest("li") as HTMLElement;
    expect(within(amina).getByText("Nutritionist")).toBeInTheDocument();
    expect(within(amina).getByText("@amina")).toBeInTheDocument();

    const binti = screen.getByText("Binti Phiri").closest("li") as HTMLElement;
    expect(within(binti).getByText("Inactive")).toBeInTheDocument();
    expect(within(binti).getByText(/Last signed in: never/)).toBeInTheDocument();

    const chikondi = screen.getByText("Chikondi Mwale").closest("li") as HTMLElement;
    expect(within(chikondi).getByText("Administrator")).toBeInTheDocument();
    expect(within(chikondi).getByText("Locked")).toBeInTheDocument();
    expect(within(chikondi).getByText("Temporary password")).toBeInTheDocument();
    expect(within(amina).queryByText("Locked")).not.toBeInTheDocument();
  });

  it("links each person to their own page", async () => {
    mockUsersApi({ "GET /users": () => page(people) });
    renderAt("/users");
    expect(await screen.findByRole("link", { name: "Binti Phiri" })).toHaveAttribute("href", "/users/6");
  });

  it("sends the search, role and status to the server", async () => {
    const calls = mockUsersApi({ "GET /users": () => page([]) });
    const user = userEvent.setup();
    renderAt("/users");
    await screen.findByText("No users found.");
    await user.type(screen.getByLabelText(/^Search/), "amin");
    await user.selectOptions(screen.getByLabelText("Role"), "viewer");
    await user.selectOptions(screen.getByLabelText("Show"), "inactive");
    await waitFor(() => {
      const last = calls.filter((c) => c.method === "GET" && c.path.startsWith("/users")).at(-1)!.path;
      expect(last).toContain("q=amin");
      expect(last).toContain("role=viewer");
      expect(last).toContain("status=inactive");
    });
  });

  it("shows the server's error", async () => {
    mockUsersApi({ "GET /users": () => apiError(500, "INTERNAL_ERROR", "An unexpected error occurred") });
    renderAt("/users");
    expect(await screen.findByRole("alert")).toHaveTextContent("An unexpected error occurred");
  });

  it("pages when there are more people than fit", async () => {
    const calls = mockUsersApi({ "GET /users": () => page(people, 120) });
    const user = userEvent.setup();
    renderAt("/users");
    await screen.findByText("Amina Banda");
    await user.click(screen.getByRole("button", { name: "Next" }));
    await waitFor(() => expect(calls.some((c) => c.path.includes("page=2"))).toBe(true));
  });
});

// ------------------------------------------------------------------------------ new user

describe("new user", () => {
  const open = async (routes: Record<string, Handler> = {}) => {
    const calls = mockUsersApi({ "GET /users": () => page([record()]), ...routes });
    const user = userEvent.setup();
    renderAt("/users");
    await screen.findByText("Amina Banda");
    await user.click(screen.getByRole("button", { name: "New user" }));
    return { calls, user };
  };
  const fill = async (user: ReturnType<typeof userEvent.setup>, name = "dalitso", password = "a temporary password") => {
    await user.type(screen.getByLabelText(/^Username/), name);
    await user.type(screen.getByLabelText(/^Display name/), "Dalitso Chirwa");
    await user.type(screen.getByLabelText(/^Temporary password/), password);
  };

  it("starts with the least powerful role, and says what each role is for", async () => {
    const { user } = await open();
    const role = within(screen.getByRole("form", { name: "New user" })).getByLabelText(/^Role/);
    expect(role).toHaveValue("viewer");
    expect(screen.getByText(/Reads everything and uses the calculators; changes nothing/)).toBeInTheDocument();
    await user.selectOptions(role, "admin");
    expect(screen.getByText(/Also manages people, settings and the audit trail/)).toBeInTheDocument();
    expect(within(role).getAllByRole("option").map((o) => o.textContent)).toEqual(["Viewer", "Nutritionist", "Administrator"]);
  });

  it("creates the account, sends exactly what was typed and says to hand over the password", async () => {
    const { calls, user } = await open({
      "POST /users": () => record({ id: 8, username: "dalitso", display_name: "Dalitso Chirwa", role: "viewer", must_change_password: true }),
    });
    await fill(user);
    await user.click(screen.getByRole("button", { name: "Create user" }));

    expect(await screen.findByText(/Dalitso Chirwa \(dalitso\) was created/)).toBeInTheDocument();
    expect(sent(calls, "POST", "/users")[0].body).toEqual({
      username: "dalitso",
      display_name: "Dalitso Chirwa",
      role: "viewer",
      password: "a temporary password",
    });
    // The form closes and the list is read again.
    expect(screen.queryByRole("form", { name: "New user" })).not.toBeInTheDocument();
    expect(sent(calls, "GET", "/users").length).toBeGreaterThanOrEqual(2);
  });

  it("keeps the form and shows the reason when the server refuses", async () => {
    const { user } = await open({
      "POST /users": () => apiError(409, "CONFLICT", "A user with this username already exists"),
    });
    await fill(user, "amina");
    await user.click(screen.getByRole("button", { name: "Create user" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("A user with this username already exists");
    expect(screen.getByLabelText(/^Username/)).toHaveValue("amina");
    expect(screen.getByRole("button", { name: "Create user" })).toBeEnabled();
    expect(screen.queryByText(/was created/)).not.toBeInTheDocument();
  });

  it("shows which field the server objected to", async () => {
    const { user } = await open({
      "POST /users": () =>
        apiError(422, "DOMAIN_RULE_VIOLATION", "Password must be at least 12 characters", [
          { field: "password", issue: "Password must be at least 12 characters" },
        ]),
    });
    await fill(user, "dalitso", "short");
    await user.click(screen.getByRole("button", { name: "Create user" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("password: Password must be at least 12 characters");
  });

  it("keeps the button off until everything is filled, and hides the password unless asked", async () => {
    const { user } = await open();
    const create = screen.getByRole("button", { name: "Create user" });
    expect(create).toBeDisabled();
    await fill(user);
    expect(create).toBeEnabled();
    const password = screen.getByLabelText(/^Temporary password/);
    expect(password).toHaveAttribute("type", "password");
    await user.click(screen.getByRole("checkbox", { name: "Show the password" }));
    expect(password).toHaveAttribute("type", "text");
  });

  it("can be cancelled without asking the server for anything", async () => {
    const { calls, user } = await open();
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("form", { name: "New user" })).not.toBeInTheDocument();
    expect(sent(calls, "POST", "/users")).toEqual([]);
  });
});

// ------------------------------------------------------------------------------ one person

describe("one person", () => {
  const routes = (over: Record<string, Handler> = {}, who: UserRecord = record()): Record<string, Handler> => ({
    "GET /users/\\d+": () => who,
    "GET /users/\\d+/sessions": () => [session()],
    "PATCH /users/\\d+": () => who,
    "POST /users/\\d+/reset-password": () => who,
    "POST /users/\\d+/unlock": () => who,
    "DELETE /users/\\d+/sessions": () => undefined,
    ...over,
  });

  it("shows the person, and keeps Save off until something has changed", async () => {
    mockUsersApi(routes());
    const user = userEvent.setup();
    renderAt("/users/5");
    expect(await screen.findByRole("heading", { name: "Amina Banda" })).toBeInTheDocument();
    const save = screen.getByRole("button", { name: "Save changes" });
    expect(save).toBeDisabled();
    expect(screen.getByText("amina", { selector: "strong" })).toBeInTheDocument();
    await user.type(screen.getByLabelText(/^Display name/), "!");
    expect(save).toBeEnabled();
  });

  it("sends only what was changed", async () => {
    // Like the real server, this one remembers a saved change and says so in its next answer.
    let current = record();
    const calls = mockUsersApi(
      routes({
        "GET /users/\\d+": () => current,
        "PATCH /users/\\d+": (_url, init) => {
          current = { ...current, ...JSON.parse(String(init?.body)), updated_at: `2026-12-20T10:00:0${calls.length % 10}Z` };
          return current;
        },
      }),
    );
    const user = userEvent.setup();
    renderAt("/users/5");
    const name = await screen.findByLabelText(/^Display name/);
    await user.clear(name);
    await user.type(name, "Amina B.");
    await user.click(screen.getByRole("button", { name: "Save changes" }));
    await screen.findByText("Changes saved.");
    expect(sent(calls, "PATCH", "/users/5")[0].body).toEqual({ display_name: "Amina B." });

    await user.selectOptions(screen.getByLabelText(/^Role/), "viewer");
    await user.click(screen.getByRole("button", { name: "Save changes" }));
    await waitFor(() => expect(sent(calls, "PATCH", "/users/5")).toHaveLength(2));
    expect(sent(calls, "PATCH", "/users/5")[1].body).toEqual({ role: "viewer" });
  });

  it("shows the server's refusal and leaves the page as it was", async () => {
    mockUsersApi(
      routes({ "PATCH /users/\\d+": () => apiError(409, "CONFLICT", "This is the last active administrator; make another person an administrator first") }, record({ role: "admin" })),
    );
    const user = userEvent.setup();
    renderAt("/users/5");
    await user.selectOptions(await screen.findByLabelText(/^Role/), "viewer");
    await user.click(screen.getByRole("button", { name: "Save changes" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("This is the last active administrator");
    expect(screen.queryByText("Changes saved.")).not.toBeInTheDocument();
  });

  it("asks before deactivating, and then deactivates", async () => {
    const calls = mockUsersApi(routes());
    const user = userEvent.setup();
    renderAt("/users/5");
    await user.click(await screen.findByRole("button", { name: "Deactivate" }));
    expect(screen.getByText(/They are signed out everywhere and cannot sign in until you reactivate/)).toBeInTheDocument();
    expect(sent(calls, "PATCH", "/users/5")).toEqual([]);
    await user.click(screen.getByRole("button", { name: "Deactivate" }));
    await screen.findByText("Account deactivated.");
    expect(sent(calls, "PATCH", "/users/5")[0].body).toEqual({ is_active: false });
  });

  it("can be cancelled before deactivating", async () => {
    const calls = mockUsersApi(routes());
    const user = userEvent.setup();
    renderAt("/users/5");
    await user.click(await screen.findByRole("button", { name: "Deactivate" }));
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(sent(calls, "PATCH", "/users/5")).toEqual([]);
    expect(screen.getByRole("button", { name: "Deactivate" })).toBeInTheDocument();
  });

  it("reactivates an inactive account without a question", async () => {
    const calls = mockUsersApi(routes({}, record({ is_active: false })));
    const user = userEvent.setup();
    renderAt("/users/5");
    expect(await screen.findByText("Inactive")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Deactivate" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Reactivate" }));
    await screen.findByText("Account reactivated.");
    expect(sent(calls, "PATCH", "/users/5")[0].body).toEqual({ is_active: true });
  });

  it("offers to unlock only a locked account", async () => {
    mockUsersApi(routes());
    renderAt("/users/5");
    await screen.findByRole("heading", { name: "Amina Banda" });
    expect(screen.queryByRole("button", { name: "Unlock" })).not.toBeInTheDocument();
  });

  it("unlocks a locked account", async () => {
    const calls = mockUsersApi(routes({}, record({ is_locked: true, locked_until: "2026-12-20T10:00:00Z" })));
    const user = userEvent.setup();
    renderAt("/users/5");
    expect(await screen.findByText(/Locked after too many wrong passwords until/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Unlock" }));
    await screen.findByText("Account unlocked.");
    expect(sent(calls, "POST", "/users/5/unlock")).toHaveLength(1);
  });

  describe("resetting the password", () => {
    it("sends the new temporary password, says so, and empties the box", async () => {
      const calls = mockUsersApi(routes());
      const user = userEvent.setup();
      renderAt("/users/5");
      const box = await screen.findByLabelText(/^New temporary password/);
      await user.type(box, "another temporary one");
      await user.click(screen.getByRole("button", { name: "Reset password" }));
      expect(await screen.findByText(/Password reset. Give the person the temporary password yourself/)).toBeInTheDocument();
      expect(sent(calls, "POST", "/users/5/reset-password")[0].body).toEqual({ password: "another temporary one" });
      expect(box).toHaveValue("");
    });

    it("keeps what was typed when the server refuses the password", async () => {
      mockUsersApi(
        routes({
          "POST /users/\\d+/reset-password": () =>
            apiError(422, "DOMAIN_RULE_VIOLATION", "Password must be at least 12 characters", [
              { field: "password", issue: "Password must be at least 12 characters" },
            ]),
        }),
      );
      const user = userEvent.setup();
      renderAt("/users/5");
      const box = await screen.findByLabelText(/^New temporary password/);
      await user.type(box, "short");
      await user.click(screen.getByRole("button", { name: "Reset password" }));
      expect(await screen.findByRole("alert")).toHaveTextContent("Password must be at least 12 characters");
      expect(box).toHaveValue("short");
    });

    it("keeps the button off while the box is empty", async () => {
      mockUsersApi(routes());
      renderAt("/users/5");
      expect(await screen.findByRole("button", { name: "Reset password" })).toBeDisabled();
    });
  });

  describe("one's own account", () => {
    it("is marked as one's own, with no administrator reset (the server refuses it too)", async () => {
      mockUsersApi(routes({}, record({ id: 1, username: "test.admin", display_name: "Test admin", role: "admin" })));
      renderAt("/users/1");
      await screen.findByRole("heading", { name: "Test admin" });
      expect(screen.getAllByText(/This is your own account/).length).toBeGreaterThan(0);
      expect(screen.queryByLabelText(/^New temporary password/)).not.toBeInTheDocument();
      expect(screen.queryByRole("button", { name: "Reset password" })).not.toBeInTheDocument();
      expect(screen.getByRole("link", { name: "account page" })).toHaveAttribute("href", "/account");
    });

    it("warns before one's own role is changed", async () => {
      mockUsersApi(routes({}, record({ id: 1, username: "test.admin", display_name: "Test admin", role: "admin" })));
      const user = userEvent.setup();
      renderAt("/users/1");
      await user.selectOptions(await screen.findByLabelText(/^Role/), "nutritionist");
      expect(screen.getByText(/Changing your role takes effect at once and can lock you out of this page/)).toBeInTheDocument();
    });

    it("does not warn about somebody else's role", async () => {
      mockUsersApi(routes());
      const user = userEvent.setup();
      renderAt("/users/5");
      await user.selectOptions(await screen.findByLabelText(/^Role/), "viewer");
      expect(screen.queryByText(/lock you out/)).not.toBeInTheDocument();
    });
  });

  describe("sign-ins", () => {
    it("lists them with a plain device name and whether each is still live", async () => {
      mockUsersApi(
        routes({
          "GET /users/\\d+/sessions": () => [
            session({ id: 3 }),
            session({ id: 2, is_active: false, user_agent: "Mozilla/5.0 (Windows NT 10.0) Chrome/126.0 Safari/537.36 Edg/126.0", ip_address: null }),
            session({ id: 1, is_active: false, revoked_at: "2026-12-17T08:00:00Z" }),
          ],
        }),
      );
      renderAt("/users/5");
      const table = await screen.findByRole("table");
      const rows = within(table).getAllByRole("row").slice(1);
      expect(rows).toHaveLength(3);
      expect(within(rows[0]).getByText("Chrome on Android")).toBeInTheDocument();
      expect(within(rows[0]).getByText("10.0.0.7")).toBeInTheDocument();
      expect(within(rows[0]).getByText("Active")).toBeInTheDocument();
      expect(within(rows[1]).getByText("Edge on Windows")).toBeInTheDocument();
      expect(within(rows[1]).getByText("Expired")).toBeInTheDocument();
      expect(within(rows[1]).getByText("—")).toBeInTheDocument();
      expect(within(rows[2]).getByText("Ended")).toBeInTheDocument();
    });

    it("ends them all, after asking", async () => {
      const calls = mockUsersApi(routes());
      const user = userEvent.setup();
      renderAt("/users/5");
      await user.click(await screen.findByRole("button", { name: "Sign out everywhere" }));
      expect(screen.getByText(/End all of Amina Banda's sign-ins\?/)).toBeInTheDocument();
      expect(sent(calls, "DELETE", "/users/5/sessions")).toEqual([]);
      await user.click(screen.getByRole("button", { name: "Sign out everywhere" }));
      await screen.findByText("All sign-ins ended.");
      expect(sent(calls, "DELETE", "/users/5/sessions")).toHaveLength(1);
    });

    it("has nothing to end when no sign-in is live", async () => {
      mockUsersApi(routes({ "GET /users/\\d+/sessions": () => [session({ is_active: false, revoked_at: "2026-12-17T08:00:00Z" })] }));
      renderAt("/users/5");
      expect(await screen.findByRole("button", { name: "Sign out everywhere" })).toBeDisabled();
    });

    it("says when there are none", async () => {
      mockUsersApi(routes({ "GET /users/\\d+/sessions": () => [] }));
      renderAt("/users/5");
      expect(await screen.findByText("No sign-ins recorded.")).toBeInTheDocument();
    });
  });

  describe("a person who is not there", () => {
    it("says so for an unknown id, with a way back", async () => {
      mockUsersApi(routes({ "GET /users/\\d+": () => apiError(404, "NOT_FOUND", "User not found") }));
      renderAt("/users/99");
      expect(await screen.findByRole("alert")).toHaveTextContent("User not found");
      expect(screen.getByRole("link", { name: "← Users" })).toHaveAttribute("href", "/users");
    });

    it("does not ask the server about an id that is not a number", async () => {
      const calls = mockUsersApi(routes());
      renderAt("/users/abc");
      expect(await screen.findByRole("alert")).toHaveTextContent("User not found");
      expect(calls.filter((c) => c.path.startsWith("/users/"))).toEqual([]);
    });
  });
});
