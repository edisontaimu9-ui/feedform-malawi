/** Phase 10B2e: the sign-in page, the forced password change and the end of a session. */
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "../src/App";
import { AuthProvider } from "../src/auth/AuthContext";
import { AuthGate } from "../src/auth/AuthGate";
import { apiError, mockApi, person } from "./helpers";

afterEach(() => vi.unstubAllGlobals());

const VERSION = { app: "FeedForm Malawi", version: "0.1.0", api_version: "v1", environment: "test" };
const READY = { status: "ready", database: "ok", schema_revision: "0007" };
const NOT_SIGNED_IN = () => apiError(401, "NOT_AUTHENTICATED", "Sign in to continue");

function renderWhole(path = "/") {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <AuthProvider>
        <AuthGate>
          <App />
        </AuthGate>
      </AuthProvider>
    </MemoryRouter>,
  );
}

/** A server where `state.me` is who is signed in (null: nobody). */
function server(state: { me: ReturnType<typeof person> | null }, extra: Record<string, () => unknown> = {}) {
  return mockApi({
    "GET /auth/me": () => (state.me ? state.me : NOT_SIGNED_IN()),
    "GET /meta/version": () => VERSION,
    "GET /health/ready": () => READY,
    ...extra,
  });
}

describe("signing in", () => {
  it("shows only the sign-in page, and none of the application, to a stranger", async () => {
    server({ me: null });
    renderWhole();
    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeInTheDocument();
    expect(screen.queryByRole("navigation", { name: "Main" })).not.toBeInTheDocument();
    expect(screen.queryByText(/not automatically safe/)).not.toBeInTheDocument();
  });

  it("shows a loading state until the server has said who is signed in", async () => {
    server({ me: null });
    renderWhole();
    expect(screen.getByRole("status")).toHaveTextContent("Loading");
    await screen.findByRole("heading", { name: "Sign in" });
  });

  it("signs in, sends the username and password, and shows the application", async () => {
    const state: { me: ReturnType<typeof person> | null } = { me: null };
    const calls = server(state, {
      "POST /auth/login": () => {
        state.me = person("nutritionist", { display_name: "Amina Banda" });
        return state.me;
      },
    });
    const user = userEvent.setup();
    renderWhole();
    await user.type(await screen.findByLabelText(/Username/), "amina");
    await user.type(screen.getByLabelText(/^Password/), "correct horse battery");
    await user.click(screen.getByRole("button", { name: "Sign in" }));

    expect(await screen.findByRole("heading", { name: "Dashboard" })).toBeInTheDocument();
    expect(calls.find((c) => c.method === "POST" && c.path === "/auth/login")?.body).toEqual({
      username: "amina",
      password: "correct horse battery",
    });
    const nav = screen.getByRole("navigation", { name: "Main" });
    expect(nav).toBeInTheDocument();
    expect(screen.getByText("Amina Banda")).toBeInTheDocument();
    expect(screen.getByText("Nutritionist")).toBeInTheDocument();
  });

  it("keeps the button off until both boxes are filled", async () => {
    server({ me: null });
    const user = userEvent.setup();
    renderWhole();
    const button = await screen.findByRole("button", { name: "Sign in" });
    expect(button).toBeDisabled();
    await user.type(screen.getByLabelText(/Username/), "amina");
    expect(button).toBeDisabled();
    await user.type(screen.getByLabelText(/^Password/), "x");
    expect(button).toBeEnabled();
  });

  it("shows the server's message for a wrong password and clears the password box", async () => {
    server({ me: null }, { "POST /auth/login": () => apiError(401, "NOT_AUTHENTICATED", "Username or password is incorrect") });
    const user = userEvent.setup();
    renderWhole();
    await user.type(await screen.findByLabelText(/Username/), "amina");
    await user.type(screen.getByLabelText(/^Password/), "wrong password here");
    await user.click(screen.getByRole("button", { name: "Sign in" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Username or password is incorrect");
    expect(screen.getByRole("heading", { name: "Sign in" })).toBeInTheDocument();
    expect(screen.getByLabelText(/^Password/)).toHaveValue("");
    expect(screen.getByLabelText(/Username/)).toHaveValue("amina");
  });

  it.each([
    [423, "ACCOUNT_LOCKED", "This account is locked after too many wrong passwords"],
    [429, "TOO_MANY_ATTEMPTS", "Too many failed sign-in attempts from this address"],
  ])("shows a %s answer as the server wrote it", async (status, code, message) => {
    server({ me: null }, { "POST /auth/login": () => apiError(status, code, message) });
    const user = userEvent.setup();
    renderWhole();
    await user.type(await screen.findByLabelText(/Username/), "amina");
    await user.type(screen.getByLabelText(/^Password/), "whatever it is");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(message);
  });

  it("does not sign in again by itself after a failed sign-in", async () => {
    const calls = server({ me: null }, { "POST /auth/login": () => apiError(401, "NOT_AUTHENTICATED", "Username or password is incorrect") });
    const user = userEvent.setup();
    renderWhole();
    await user.type(await screen.findByLabelText(/Username/), "amina");
    await user.type(screen.getByLabelText(/^Password/), "wrong password here");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    await screen.findByRole("alert");
    expect(calls.filter((c) => c.path === "/auth/login")).toHaveLength(1);
  });
});

describe("when the server cannot be asked", () => {
  it("says so, and tries again on request", async () => {
    let up = false;
    mockApi({
      "GET /auth/me": () => (up ? person("viewer") : apiError(503, "SERVICE_UNAVAILABLE", "Database is not reachable")),
      "GET /meta/version": () => VERSION,
      "GET /health/ready": () => READY,
    });
    const user = userEvent.setup();
    renderWhole();
    expect(await screen.findByRole("heading", { name: "Cannot reach the server" })).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("Database is not reachable");
    expect(screen.queryByRole("heading", { name: "Sign in" })).not.toBeInTheDocument();
    up = true;
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("heading", { name: "Dashboard" })).toBeInTheDocument();
  });
});

describe("a temporary password", () => {
  const temporary = () => person("viewer", { display_name: "Chikondi", must_change_password: true });

  it("shows only the page that makes the person choose their own password", async () => {
    server({ me: temporary() });
    renderWhole("/suppliers");
    expect(await screen.findByRole("heading", { name: "Choose your own password" })).toBeInTheDocument();
    expect(screen.getByText(/Chikondi, you signed in with a temporary password/)).toBeInTheDocument();
    expect(screen.queryByRole("navigation", { name: "Main" })).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Suppliers" })).not.toBeInTheDocument();
  });

  it("refuses two different new passwords without asking the server", async () => {
    const calls = server({ me: temporary() });
    const user = userEvent.setup();
    renderWhole();
    await user.type(await screen.findByLabelText(/^Current password/), "the temporary one");
    await user.type(screen.getByLabelText(/^New password(?! again)/), "a brand new password");
    await user.type(screen.getByLabelText(/^New password again/), "a different password");
    await user.click(screen.getByRole("button", { name: "Change password" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("The two new passwords are not the same");
    expect(calls.some((c) => c.path === "/auth/change-password")).toBe(false);
  });

  it("shows the server's reason when the new password breaks a rule", async () => {
    server(
      { me: temporary() },
      {
        "POST /auth/change-password": () =>
          apiError(422, "DOMAIN_RULE_VIOLATION", "Password must be at least 12 characters", [
            { field: "new_password", issue: "Password must be at least 12 characters" },
          ]),
      },
    );
    const user = userEvent.setup();
    renderWhole();
    await user.type(await screen.findByLabelText(/^Current password/), "the temporary one");
    await user.type(screen.getByLabelText(/^New password(?! again)/), "short");
    await user.type(screen.getByLabelText(/^New password again/), "short");
    await user.click(screen.getByRole("button", { name: "Change password" }));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Password must be at least 12 characters");
    expect(alert).toHaveTextContent("new_password");
    expect(screen.getByRole("heading", { name: "Choose your own password" })).toBeInTheDocument();
  });

  it("opens the application once the password has been changed", async () => {
    const state = { me: temporary() as ReturnType<typeof person> | null };
    const calls = server(state, {
      "POST /auth/change-password": () => {
        state.me = person("viewer", { display_name: "Chikondi" });
        return undefined;
      },
    });
    const user = userEvent.setup();
    renderWhole();
    await user.type(await screen.findByLabelText(/^Current password/), "the temporary one");
    await user.type(screen.getByLabelText(/^New password(?! again)/), "a brand new password");
    await user.type(screen.getByLabelText(/^New password again/), "a brand new password");
    await user.click(screen.getByRole("button", { name: "Change password" }));

    expect(await screen.findByRole("heading", { name: "Dashboard" })).toBeInTheDocument();
    expect(calls.find((c) => c.path === "/auth/change-password")?.body).toEqual({
      current_password: "the temporary one",
      new_password: "a brand new password",
    });
  });

  it("lets the person sign out instead", async () => {
    const state = { me: temporary() as ReturnType<typeof person> | null };
    const calls = server(state, {
      "POST /auth/logout": () => {
        state.me = null;
        return undefined;
      },
    });
    const user = userEvent.setup();
    renderWhole();
    await user.click(await screen.findByRole("button", { name: "Sign out" }));
    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeInTheDocument();
    expect(calls.some((c) => c.method === "POST" && c.path === "/auth/logout")).toBe(true);
  });

  it("is noticed in the middle of a session, when an administrator resets the password", async () => {
    const state = { me: person("nutritionist") as ReturnType<typeof person> | null };
    server(state, {
      "GET /suppliers": () => {
        state.me = temporary();
        return apiError(403, "PASSWORD_CHANGE_REQUIRED", "You must change your password before you can use the application");
      },
    });
    renderWhole("/suppliers");
    expect(await screen.findByRole("heading", { name: "Choose your own password" })).toBeInTheDocument();
  });
});

describe("leaving and being put out", () => {
  it("signs out from the top bar and returns to the sign-in page", async () => {
    const state = { me: person("viewer") as ReturnType<typeof person> | null };
    const calls = server(state, {
      "POST /auth/logout": () => {
        state.me = null;
        return undefined;
      },
    });
    const user = userEvent.setup();
    renderWhole();
    await screen.findByRole("heading", { name: "Dashboard" });
    await user.click(screen.getByRole("button", { name: "Sign out" }));
    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeInTheDocument();
    expect(calls.some((c) => c.method === "POST" && c.path === "/auth/logout")).toBe(true);
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });

  it("signs out on screen even when the server cannot be reached", async () => {
    server({ me: person("viewer") }, { "POST /auth/logout": () => apiError(503, "SERVICE_UNAVAILABLE", "down") });
    const user = userEvent.setup();
    renderWhole();
    await screen.findByRole("heading", { name: "Dashboard" });
    await user.click(screen.getByRole("button", { name: "Sign out" }));
    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeInTheDocument();
  });

  it("returns to the sign-in page with an explanation when the session has ended", async () => {
    const state = { me: person("nutritionist") as ReturnType<typeof person> | null };
    server(state, { "GET /suppliers": () => apiError(401, "NOT_AUTHENTICATED", "Sign in to continue") });
    renderWhole("/suppliers");
    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("Your session has ended");
    expect(screen.queryByRole("navigation", { name: "Main" })).not.toBeInTheDocument();
  });

  it("drops the explanation once the person has signed in again", async () => {
    const state = { me: person("nutritionist") as ReturnType<typeof person> | null };
    let ended = false;
    server(state, {
      // The session ends once; after the person signs in again the same page loads normally.
      "GET /suppliers": () => {
        if (!ended) {
          ended = true;
          state.me = null;
          return apiError(401, "NOT_AUTHENTICATED", "Sign in to continue");
        }
        return { items: [], page: 1, page_size: 50, total: 0 };
      },
      "POST /auth/login": () => {
        state.me = person("nutritionist");
        return state.me;
      },
    });
    const user = userEvent.setup();
    renderWhole("/suppliers");
    await screen.findByText(/Your session has ended/);
    await user.type(screen.getByLabelText(/Username/), "amina");
    await user.type(screen.getByLabelText(/^Password/), "correct horse battery");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    // Back in the application, on the page the person was on, and the notice is gone for good.
    expect(await screen.findByRole("heading", { name: "Suppliers" })).toBeInTheDocument();
    expect(screen.queryByText(/Your session has ended/)).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Sign in" })).not.toBeInTheDocument();
  });
});

describe("the person's own account page", () => {
  it("shows who they are and changes the password, saying the other sign-ins ended", async () => {
    const calls = server(
      { me: person("viewer", { display_name: "Chikondi", username: "chikondi" }) },
      { "POST /auth/change-password": () => undefined },
    );
    const user = userEvent.setup();
    renderWhole("/account");
    const facts = await screen.findByText("chikondi");
    expect(within(facts.closest("dl") as HTMLElement).getByText("viewer")).toBeInTheDocument();

    await user.type(screen.getByLabelText(/^Current password/), "correct horse battery");
    await user.type(screen.getByLabelText(/^New password(?! again)/), "a brand new password");
    await user.type(screen.getByLabelText(/^New password again/), "a brand new password");
    await user.click(screen.getByRole("button", { name: "Change password" }));
    expect(await screen.findByText(/Password changed. Your other sign-ins were ended/)).toBeInTheDocument();
    expect(calls.find((c) => c.path === "/auth/change-password")?.body).toEqual({
      current_password: "correct horse battery",
      new_password: "a brand new password",
    });
    expect(screen.getByLabelText(/^Current password/)).toHaveValue("");
  });

  it("says the current password is wrong, as the server does", async () => {
    server(
      { me: person("viewer") },
      {
        "POST /auth/change-password": () =>
          apiError(422, "DOMAIN_RULE_VIOLATION", "Current password is incorrect", [
            { field: "current_password", issue: "Current password is incorrect" },
          ]),
      },
    );
    const user = userEvent.setup();
    renderWhole("/account");
    await user.type(await screen.findByLabelText(/^Current password/), "not it");
    await user.type(screen.getByLabelText(/^New password(?! again)/), "a brand new password");
    await user.type(screen.getByLabelText(/^New password again/), "a brand new password");
    await user.click(screen.getByRole("button", { name: "Change password" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Current password is incorrect");
  });
});
