import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "../src/App";
import { apiError, mockApi, nutrient, source, type Handler, SignedInAs } from "./helpers";

afterEach(() => vi.unstubAllGlobals());

// Invented test data: none of these numbers is a real requirement.
const stages = [
  { id: 1, code: "starter", name: "Starter", sort_order: 1 },
  { id: 2, code: "grower", name: "Grower", sort_order: 2 },
];
const summary = (over: Record<string, unknown> = {}) => ({
  id: 7,
  name: "Test starter",
  version: "1",
  feeding_stage: { id: 1, code: "starter", name: "Starter" },
  breed_or_strain: "Test strain",
  source: { id: 1, title: "My estimate", source_type: "user_estimate", publisher: null, publication_year: 2020, edition: null },
  publication_year: 2020,
  status: "draft",
  is_user_edited: false,
  requirement_count: 1,
  digestible_basis: null,
  created_at: "2026-01-01T00:00:00Z",
  updated_at: "2026-01-01T00:00:00Z",
  ...over,
});
const requirement = { nutrient_code: "cp", nutrient_name: "Crude protein", unit: "pct", basis: "not_applicable", minimum: 20, target: null, maximum: null, notes: null };
const detail = (over: Record<string, unknown> = {}) => ({ ...summary(), notes: null, requirements: [requirement], ...over });
const page = (items: unknown[]) => ({ items, total: items.length, page: 1, page_size: 25 });
const digestible = { ...nutrient("lys_dig_sid", "Lysine (digestible, standardised ileal)"), basis: "digestible_standardised_ileal" };

function open(routes: Record<string, Handler> = {}) {
  const calls = mockApi({
    "GET /feeding-stages": () => stages,
    "GET /data-sources": () => page([source({ publication_year: 2020 })]),
    "GET /nutrients": () => [nutrient("cp", "Crude protein"), digestible],
    "GET /specifications": () => page([summary()]),
    "GET /specifications/7": () => detail(),
    ...routes,
  });
  render(
    <MemoryRouter initialEntries={["/specifications"]}>
      <SignedInAs><App /></SignedInAs>
    </MemoryRouter>,
  );
  return calls;
}

describe("Specifications page", () => {
  it("lists specifications with their source and status, and says when there are none", async () => {
    open();
    expect(await screen.findByText("Test starter")).toBeInTheDocument();
    expect(screen.getByText("draft")).toBeInTheDocument();
    expect(screen.getByText(/Source: My estimate \(2020\) · user estimate/)).toBeInTheDocument();
    expect(screen.getByText(/Starter · Test strain · 1 requirements/)).toBeInTheDocument();
  });

  it("shows an empty state", async () => {
    open({ "GET /specifications": () => page([]) });
    expect(await screen.findByText("No specifications yet.")).toBeInTheDocument();
  });

  it("filters by stage and status", async () => {
    const calls = open();
    await screen.findByText("Test starter");
    await userEvent.selectOptions(screen.getByLabelText("Feeding stage"), "grower");
    await userEvent.selectOptions(screen.getByLabelText("Status"), "approved");
    await waitFor(() =>
      expect(calls.some((c) => c.path.includes("feeding_stage=grower") && c.path.includes("status=approved"))).toBe(true),
    );
  });

  it("will not create a specification without a stage and a source", async () => {
    const calls = open({ "POST /specifications": () => detail({ id: 8, name: "New one" }), "GET /specifications/8": () => detail({ id: 8, name: "New one" }) });
    await screen.findByText("Test starter");
    await userEvent.click(screen.getByRole("button", { name: "New specification" }));
    const form = await screen.findByRole("form", { name: "New specification" });
    const create = within(form).getByRole("button", { name: "Create specification" });
    expect(create).toBeDisabled();
    await userEvent.type(within(form).getByLabelText(/^Name/), "New one");
    await userEvent.selectOptions(within(form).getByLabelText(/^Feeding stage/), "starter");
    expect(create).toBeDisabled();
    await userEvent.selectOptions(within(form).getByLabelText(/^Source/), "1");
    expect(create).toBeEnabled();
    await userEvent.click(create);
    await waitFor(() => expect(calls.find((c) => c.method === "POST" && c.path === "/specifications")?.body).toMatchObject({
      name: "New one",
      feeding_stage_code: "starter",
      data_source_id: 1,
    }));
    expect(await screen.findByRole("region", { name: "Edit New one" })).toBeInTheDocument();
  });

  it("points to data sources when there are none", async () => {
    open({ "GET /data-sources": () => page([]) });
    await screen.findByText("Test starter");
    await userEvent.click(screen.getByRole("button", { name: "New specification" }));
    expect(await screen.findByRole("link", { name: "add a data source" })).toHaveAttribute("href", "/data-sources");
  });

  it("copies and deletes", async () => {
    const calls = open({
      "POST /specifications/7/copy": () => detail({ id: 9, name: "Test starter (copy)", is_user_edited: true }),
      "GET /specifications/9": () => detail({ id: 9, name: "Test starter (copy)", is_user_edited: true }),
      "DELETE /specifications/7": () => undefined,
    });
    await screen.findByText("Test starter");
    await userEvent.click(screen.getByRole("button", { name: "Copy Test starter" }));
    expect(await screen.findByRole("region", { name: "Edit Test starter (copy)" })).toBeInTheDocument();
    expect(screen.getByText("Edited by you", { selector: ".pill" })).toBeInTheDocument();
    expect(calls.find((c) => c.path === "/specifications/7/copy")?.body).toEqual({ name: "Test starter (copy)", version: "1" });

    await userEvent.click(screen.getByRole("button", { name: "Delete" }));
    await userEvent.click(screen.getByRole("button", { name: "Delete" }));
    await waitFor(() => expect(calls.some((c) => c.method === "DELETE")).toBe(true));
  });

  it("shows why a delete was refused", async () => {
    open({ "DELETE /specifications/7": () => apiError(409, "CONFLICT", "A specification used by saved formulations cannot be deleted") });
    await screen.findByText("Test starter");
    await userEvent.click(screen.getByRole("button", { name: "Delete" }));
    await userEvent.click(screen.getByRole("button", { name: "Delete" }));
    expect(await screen.findByText(/cannot be deleted/)).toBeInTheDocument();
  });
});

describe("Specification editor", () => {
  async function openEditor(routes: Record<string, Handler> = {}) {
    const calls = open(routes);
    await userEvent.click(await screen.findByRole("button", { name: "Open Test starter" }));
    await screen.findByRole("region", { name: "Edit Test starter" });
    return calls;
  }

  it("shows requirements with their units and the source warning", async () => {
    await openEditor();
    const editor = screen.getByRole("region", { name: "Edit Test starter" });
    expect(within(editor).getByText("Crude protein (%)")).toBeInTheDocument();
    expect(within(editor).getByText("The source is a user estimate, not a published reference.")).toBeInTheDocument();
    expect(within(editor).getByLabelText(/^Name/)).toHaveValue("Test starter");
  });

  it("saves the details, sending a cleared breed as null", async () => {
    const calls = await openEditor({ "PATCH /specifications/7": () => detail() });
    await userEvent.clear(screen.getByLabelText(/^Breed or strain/));
    await userEvent.click(screen.getByRole("button", { name: "Save details" }));
    expect(await screen.findByText("Details saved.")).toBeInTheDocument();
    expect(calls.find((c) => c.method === "PATCH")?.body).toMatchObject({
      name: "Test starter",
      feeding_stage_code: "starter",
      breed_or_strain: null,
      data_source_id: 1,
      publication_year: 2020,
    });
  });

  it("adds a requirement, offers each nutrient with its basis, and leaves blanks out", async () => {
    const calls = await openEditor({ "PUT /specifications/7/requirements/lys_dig_sid": () => ({ ...requirement, nutrient_code: "lys_dig_sid" }) });
    await userEvent.click(screen.getByRole("button", { name: "Add requirement" }));
    const nutrientSelect = screen.getByLabelText(/^Nutrient/);
    // Crude protein is already used, and the digestible basis is spelled out.
    expect(within(nutrientSelect).queryByRole("option", { name: /Crude protein/ })).not.toBeInTheDocument();
    expect(within(nutrientSelect).getByRole("option", { name: /digestible, standardised ileal/ })).toBeInTheDocument();
    await userEvent.selectOptions(nutrientSelect, "lys_dig_sid");
    await userEvent.type(screen.getByLabelText("Minimum"), "1.1");
    await userEvent.click(screen.getByRole("button", { name: "Save requirement" }));
    await waitFor(() => expect(calls.some((c) => c.method === "PUT")).toBe(true));
    expect(calls.find((c) => c.method === "PUT")?.body).toEqual({ minimum: "1.1" });
  });

  it("shows the server's message when bases would be mixed", async () => {
    await openEditor({
      "PUT /specifications/7/requirements/lys_dig_sid": () =>
        apiError(422, "DOMAIN_RULE_VIOLATION", "A specification can use only one digestible basis", [
          { field: "requirements", issue: "Digestible requirements on different bases cannot be mixed: lys_dig_sid, met_dig_aid" },
        ]),
    });
    await userEvent.click(screen.getByRole("button", { name: "Add requirement" }));
    await userEvent.selectOptions(screen.getByLabelText(/^Nutrient/), "lys_dig_sid");
    await userEvent.type(screen.getByLabelText("Minimum"), "1");
    await userEvent.click(screen.getByRole("button", { name: "Save requirement" }));
    expect(await screen.findByText(/different bases cannot be mixed/)).toBeInTheDocument();
  });

  it("edits and removes a requirement", async () => {
    const calls = await openEditor({
      "PUT /specifications/7/requirements/cp": () => requirement,
      "DELETE /specifications/7/requirements/cp": () => undefined,
    });
    await userEvent.click(screen.getByRole("button", { name: "Edit Crude protein" }));
    expect(screen.getByLabelText("Minimum")).toHaveValue("20");
    await userEvent.clear(screen.getByLabelText("Minimum"));
    await userEvent.type(screen.getByLabelText("Minimum"), "21");
    await userEvent.click(screen.getByRole("button", { name: "Save requirement" }));
    await waitFor(() => expect(calls.some((c) => c.method === "PUT")).toBe(true));
    expect(calls.find((c) => c.method === "PUT")?.body).toEqual({ minimum: "21" });

    await userEvent.click(await screen.findByRole("button", { name: "Remove Crude protein" }));
    await waitFor(() => expect(calls.some((c) => c.method === "DELETE")).toBe(true));
  });

  it("approves, archives and restores through the status buttons", async () => {
    const calls = await openEditor({ "PATCH /specifications/7": () => detail() });
    await userEvent.click(screen.getByRole("button", { name: "Approve" }));
    await waitFor(() => expect(calls.find((c) => c.method === "PATCH")?.body).toEqual({ status: "approved" }));
    await userEvent.click(screen.getByRole("button", { name: "Archive" }));
    await waitFor(() => expect(calls.filter((c) => c.method === "PATCH").at(-1)?.body).toEqual({ status: "archived" }));
  });

  it("shows an approved specification's controls and the reason an approval was refused", async () => {
    await openEditor({
      "GET /specifications/7": () => detail({ status: "approved", is_user_edited: true, digestible_basis: "digestible_standardised_ileal" }),
      "PATCH /specifications/7": () => apiError(422, "DOMAIN_RULE_VIOLATION", "Add at least one requirement before approving"),
    });
    expect(screen.getByRole("button", { name: "Back to draft" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Approve" })).not.toBeInTheDocument();
    expect(screen.getByText(/This one uses digestible, standardised ileal\./)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Back to draft" }));
    expect(await screen.findByText("Add at least one requirement before approving")).toBeInTheDocument();
  });

  it("makes an archived specification read-only", async () => {
    await openEditor({ "GET /specifications/7": () => detail({ status: "archived" }) });
    expect(screen.getByText(/archived specification is read-only/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Add requirement" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Edit Crude protein" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save details" })).toBeDisabled();
    expect(screen.queryByRole("button", { name: "Archive" })).not.toBeInTheDocument();
  });

  it("reports a specification that cannot be loaded", async () => {
    open({ "GET /specifications/7": () => apiError(404, "NOT_FOUND", "Specification not found") });
    await userEvent.click(await screen.findByRole("button", { name: "Open Test starter" }));
    expect(await screen.findByText("Specification not found")).toBeInTheDocument();
  });
});
