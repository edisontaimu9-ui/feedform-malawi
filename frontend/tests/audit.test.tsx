/** Phase 10B2e: the administrator's audit trail screen. */
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "../src/App";
import type { AuditEvent } from "../src/types/api";
import { apiError, mockApi, SignedInAs, type Handler } from "./helpers";

afterEach(() => vi.unstubAllGlobals());

const event = (over: Partial<AuditEvent> = {}): AuditEvent => ({
  id: 1,
  created_at: "2026-12-19T10:00:00Z",
  user_id: 5,
  username: "amina",
  event: "login",
  method: null,
  path: null,
  status_code: null,
  request_id: null,
  ip_address: "10.0.0.7",
  detail: null,
  ...over,
});
const page = (items: unknown[], total = items.length) => ({ items, page: 1, page_size: 50, total });
const people = [
  { id: 5, username: "amina", display_name: "Amina Banda" },
  { id: 6, username: "binti", display_name: "Binti Phiri" },
];

function open(routes: Record<string, Handler> = {}) {
  const calls = mockApi({
    "GET /users": () => page(people),
    "GET /audit-events": () => page([event()]),
    ...routes,
  });
  render(
    <MemoryRouter initialEntries={["/audit"]}>
      <SignedInAs role="admin">
        <App />
      </SignedInAs>
    </MemoryRouter>,
  );
  return calls;
}
const lastAudit = (calls: ReturnType<typeof mockApi>) =>
  calls.filter((c) => c.path.startsWith("/audit-events")).at(-1)!.path;

describe("audit trail", () => {
  it("says that nothing on it can be changed, and offers no way to", async () => {
    open();
    await screen.findByText("amina");
    expect(screen.getByText(/Nothing here can be changed or deleted/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /delete|remove|edit|clear/i })).not.toBeInTheDocument();
  });

  it("lists events with a plain name, the person, what happened and where from", async () => {
    open({
      "GET /audit-events": () =>
        page([
          event({ id: 4, event: "data_changed", username: "amina", method: "PATCH", path: "/suppliers/7", status_code: 200, detail: { route: "/suppliers/{supplier_id}" } }),
          event({ id: 3, event: "login_failed", username: null, user_id: null, detail: { reason: "unknown_user" }, ip_address: "10.9.9.9" }),
          event({ id: 2, event: "user_updated", username: "binti", detail: { by: 5, changes: { role: { from: "viewer", to: "nutritionist" } } } }),
        ]),
    });
    const table = await screen.findByRole("table");
    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows).toHaveLength(3);

    expect(within(rows[0]).getByText("Data changed")).toBeInTheDocument();
    expect(within(rows[0]).getByText("PATCH /suppliers/{supplier_id} → 200")).toBeInTheDocument();
    expect(within(rows[0]).getByText("amina")).toBeInTheDocument();

    expect(within(rows[1]).getByText("Failed sign-in")).toBeInTheDocument();
    expect(within(rows[1]).getByText("unknown user")).toBeInTheDocument();
    expect(within(rows[1]).getByText("10.9.9.9")).toBeInTheDocument();
    // An unknown name was not recorded, so there is no person to show.
    expect(within(rows[1]).getAllByText("—").length).toBeGreaterThanOrEqual(1);

    expect(within(rows[2]).getByText("User changed")).toBeInTheDocument();
    expect(within(rows[2]).getByText("role: viewer → nutritionist")).toBeInTheDocument();
  });

  it("offers every kind of event and every person as a filter", async () => {
    open();
    await screen.findByText("amina");
    const events = within(screen.getByLabelText("Event")).getAllByRole("option").map((o) => o.textContent);
    expect(events).toContain("All events");
    for (const label of ["Signed in", "Failed sign-in", "Account locked", "Password reset", "Account unlocked", "Sign-ins ended", "Data changed"]) {
      expect(events).toContain(label);
    }
    await waitFor(() => {
      const names = within(screen.getByLabelText("Person")).getAllByRole("option").map((o) => o.textContent);
      expect(names).toEqual(["Everyone", "Amina Banda (amina)", "Binti Phiri (binti)"]);
    });
  });

  it("starts with no filter at all", async () => {
    const calls = open();
    await screen.findByText("amina");
    const first = calls.find((c) => c.path.startsWith("/audit-events"))!.path;
    expect(first).toBe("/audit-events?page=1&page_size=50");
  });

  it("sends each filter to the server and goes back to the first page", async () => {
    const calls = open();
    const user = userEvent.setup();
    await screen.findByText("amina");
    await waitFor(() => expect(within(screen.getByLabelText("Person")).getAllByRole("option")).toHaveLength(3));

    await user.selectOptions(screen.getByLabelText("Person"), "6");
    await waitFor(() => expect(lastAudit(calls)).toContain("user_id=6"));
    await user.selectOptions(screen.getByLabelText("Event"), "password_reset");
    await waitFor(() => expect(lastAudit(calls)).toContain("event=password_reset"));
    fireEvent.change(screen.getByLabelText(/^From/), { target: { value: "2026-03-10" } });
    await waitFor(() => expect(lastAudit(calls)).toContain("date_from=2026-03-10"));
    fireEvent.change(screen.getByLabelText(/^To/), { target: { value: "2026-03-11" } });
    await waitFor(() => expect(lastAudit(calls)).toContain("date_to=2026-03-11"));

    const last = lastAudit(calls);
    expect(last).toContain("user_id=6");
    expect(last).toContain("event=password_reset");
    expect(last).toContain("page=1");
  });

  it("returns to page one when a filter changes while on a later page", async () => {
    const calls = open({ "GET /audit-events": () => page([event()], 120) });
    const user = userEvent.setup();
    await screen.findByText("amina");
    await user.click(screen.getByRole("button", { name: "Next" }));
    await waitFor(() => expect(lastAudit(calls)).toContain("page=2"));
    await user.selectOptions(screen.getByLabelText("Event"), "login");
    await waitFor(() => expect(lastAudit(calls)).toContain("page=1"));
    expect(lastAudit(calls)).toContain("event=login");
  });

  it("says so when nothing matches", async () => {
    open({ "GET /audit-events": () => page([]) });
    expect(await screen.findByText("No events match.")).toBeInTheDocument();
  });

  it("shows the server's refusal of a backwards date range", async () => {
    open({ "GET /audit-events": () => apiError(422, "DOMAIN_RULE_VIOLATION", "date_from must not be after date_to", [{ field: "date_from", issue: "Later than date_to" }]) });
    expect(await screen.findByRole("alert")).toHaveTextContent("date_from must not be after date_to");
  });

  it("still shows the trail when the list of people cannot be read", async () => {
    open({ "GET /users": () => apiError(500, "INTERNAL_ERROR", "An unexpected error occurred") });
    expect(await screen.findByText("amina")).toBeInTheDocument();
    expect(within(screen.getByLabelText("Person")).getAllByRole("option")).toHaveLength(1);
  });
});
