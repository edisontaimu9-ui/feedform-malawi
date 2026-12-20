import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "../src/App";
import { apiError, mockApi, nutrient, type Handler, SignedInAs } from "./helpers";

afterEach(() => vi.unstubAllGlobals());

// Invented test data.
const answer = {
  currency: "MWK",
  total_kg: 70,
  ingredients: [{ ingredient_id: 1, name: "Maize", quantity_kg: 70, inclusion_pct: 100, cost: null, price: { supplier: null, note: null } }],
  nutrients: [
    { code: "cp", name: "Crude protein", unit: "pct", value: 9, display_value: 9, missing_ingredients: [], weakest_verification: "estimated" },
    { code: "ca", name: "Calcium", unit: "pct", value: null, display_value: null, missing_ingredients: ["Maize"], weakest_verification: null },
  ],
  cost: { total: null, per_kg: null, per_50kg: null, per_100kg: null, missing_price_ingredients: ["Maize"] },
  data_quality: { fully_verified: false, nutrients_incomplete: 1 },
  warnings: [],
  notice: "Covers only the targets you supplied.",
  evaluation: {
    status: "batch_mismatch",
    batch: { batch_kg: 100, total_kg: 70, difference_kg: -30, balanced: false },
    checks: [{ nutrient_code: "cp", nutrient_name: "Crude protein", unit: "pct", status: "below_min", value: 9, minimum: 20, maximum: null, gap: 11 }],
  },
};

function open(evaluate: Handler, extra: Record<string, Handler> = {}) {
  const calls = mockApi({
    ...extra,
    "GET /formulations": extra["GET /formulations"] ?? (() => ({ items: [], total: 0, page: 1, page_size: 200 })),
    "GET /ingredients": () => ({ items: [{ id: 1, name: "Maize" }, { id: 2, name: "Soya" }], total: 2, page: 1, page_size: 200 }),
    "GET /nutrients": () => [nutrient("cp", "Crude protein")],
    "GET /specifications": extra["GET /specifications"] ?? (() => ({ items: [], total: 0, page: 1, page_size: 200 })),
    "POST /calculations/evaluate": evaluate,
  });
  render(
    <MemoryRouter initialEntries={["/formulation"]}>
      <SignedInAs><App /></SignedInAs>
    </MemoryRouter>,
  );
  return calls;
}

async function addMaize() {
  await screen.findAllByRole("option", { name: "Maize" });
  await userEvent.selectOptions(screen.getByLabelText("Ingredient 1"), "1");
  await userEvent.type(screen.getByLabelText("Quantity 1 (kg)"), "70");
}

const posts = (calls: { method: string; body: unknown }[]) => calls.filter((c) => c.method === "POST");

describe("Formulation page", () => {
  it("analyses as you type and reports shortfalls, missing data and missing prices", async () => {
    const calls = open(() => answer);
    await addMaize();
    await userEvent.click(screen.getByRole("button", { name: "Add target" }));
    await userEvent.selectOptions(screen.getByLabelText("Nutrient 1"), "cp");
    await userEvent.type(screen.getByLabelText("Minimum 1"), "20");

    expect(await screen.findByText("Quantities do not match the batch")).toBeInTheDocument();
    await waitFor(() =>
      expect(posts(calls).at(-1)?.body).toEqual({
        ingredients: [{ ingredient_id: 1, quantity_kg: "70" }],
        batch_kg: "100",
        targets: { cp: { minimum: "20" } },
      }),
    );
    expect(await screen.findByText("Below requirement")).toBeInTheDocument();
    expect(screen.getByText(/30 kg still to add/)).toBeInTheDocument();
    expect(screen.getByText("No value for Maize")).toBeInTheDocument();
    expect(screen.getByText(/No price for: Maize/)).toBeInTheDocument();
  });

  it("does not offer the same ingredient twice, and rows can be added and removed", async () => {
    open(() => answer);
    await addMaize();
    const second = screen.getByLabelText("Ingredient 2");
    expect(second).not.toHaveTextContent("Maize");
    expect(second).toHaveTextContent("Soya");
    await userEvent.click(screen.getByRole("button", { name: "Add ingredient" }));
    expect(screen.getByLabelText("Ingredient 4")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Remove ingredient 4" }));
    expect(screen.queryByLabelText("Ingredient 4")).not.toBeInTheDocument();
  });

  it("removes an old result as soon as an input changes", async () => {
    open(() => answer);
    await addMaize();
    expect(await screen.findByText("Quantities do not match the batch")).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Quantity 1 (kg)"), "1");
    expect(screen.queryByText("Quantities do not match the batch")).not.toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("Calculating");
    await userEvent.clear(screen.getByLabelText("Quantity 1 (kg)"));
    expect(screen.getByText(/Choose an ingredient and enter/)).toBeInTheDocument();
  });

  it("shows server errors and can retry", async () => {
    let fail = true;
    open(() => (fail ? apiError(422, "DOMAIN_RULE_VIOLATION", "Invalid formulation") : answer));
    await addMaize();
    expect(await screen.findByRole("alert")).toHaveTextContent("Invalid formulation");
    fail = false;
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("Quantities do not match the batch")).toBeInTheDocument();
  });

  it("saves only a balanced mix, then offers to update it", async () => {
    const balanced = { ...answer, evaluation: { ...answer.evaluation, status: "meets", batch: { batch_kg: 70, total_kg: 70, difference_kg: 0, balanced: true } } };
    let full = false;
    const calls = open(() => (full ? balanced : answer), {
      "POST /formulations": () => ({ id: 5, name: "Mix A" }),
      "PUT /formulations/5": () => ({ id: 5, name: "Mix A" }),
    });
    await addMaize();
    await userEvent.type(screen.getByLabelText("Formulation name"), "Mix A");
    expect(await screen.findByText("Quantities do not match the batch")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();

    full = true;
    await userEvent.clear(screen.getByLabelText("Batch size (kg)"));
    await userEvent.type(screen.getByLabelText("Batch size (kg)"), "70");
    await waitFor(() => expect(screen.getByRole("button", { name: "Save" })).toBeEnabled());
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("Saved “Mix A”.")).toBeInTheDocument();
    expect(calls.find((c) => c.method === "POST" && c.path === "/formulations")?.body).toMatchObject({ name: "Mix A", batch_kg: "70" });

    await userEvent.click(screen.getByRole("button", { name: "Save changes" }));
    await waitFor(() => expect(calls.some((c) => c.method === "PUT")).toBe(true));
    expect(screen.getByRole("button", { name: "Save as new" })).toBeEnabled();
  });

  it("opens a saved formulation, including an ingredient no longer in the list, and deletes it", async () => {
    const summary = { id: 5, name: "Old mix", batch_size_kg: 100, adequacy_status: "fails", currency: "MWK", total_cost: null, cost_per_kg: "710.00", updated_at: "2026-01-02T10:00:00Z" };
    const calls = open(() => answer, {
      "GET /formulations": () => ({ items: [summary], total: 1, page: 1, page_size: 200 }),
      "GET /formulations/5": () => ({
        ...summary,
        ingredients: [{ ingredient_id: 9, name: "Retired meal", quantity_kg: 100 }],
        nutrients: [{ nutrient_code: "cp", minimum: 20, maximum: null }, { nutrient_code: "ca", minimum: null, maximum: null }],
      }),
      "DELETE /formulations/5": () => undefined,
    });
    await userEvent.click(await screen.findByText("Saved formulations (1)"));
    await userEvent.click(screen.getByRole("button", { name: "Open Old mix" }));
    await waitFor(() => expect(screen.getByLabelText("Ingredient 1")).toHaveValue("9"));
    expect(screen.getByLabelText("Ingredient 1")).toHaveTextContent("Retired meal");
    expect(screen.getByLabelText("Minimum 1")).toHaveValue("20");
    expect(screen.queryByLabelText("Minimum 2")).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Delete" }));
    await userEvent.click(screen.getByRole("button", { name: "Delete" }));
    await waitFor(() => expect(calls.some((c) => c.method === "DELETE")).toBe(true));
    await waitFor(() => expect(screen.queryByRole("button", { name: "Save changes" })).not.toBeInTheDocument());
  });
});

describe("Formulation page with a specification", () => {
  const spec = (over: Record<string, unknown> = {}) => ({
    id: 7,
    name: "Test starter",
    version: "2",
    feeding_stage: { id: 1, code: "starter", name: "Starter" },
    status: "approved",
    ...over,
  });
  const specs = (items: unknown[]) => () => ({ items, total: items.length, page: 1, page_size: 200 });
  const ref = {
    id: 7,
    name: "Test starter",
    version: "2",
    status: "approved",
    feeding_stage: { id: 1, code: "starter", name: "Starter" },
    breed_or_strain: "Test strain",
    source_title: "My reference",
    source_type: "published_reference",
    publication_year: 2022,
    digestible_basis: "digestible_standardised_ileal",
  };

  it("offers usable specifications only and checks against the chosen one", async () => {
    const calls = open(() => ({ ...answer, specification: ref }), {
      "GET /specifications": specs([spec(), spec({ id: 8, name: "Old one", status: "archived" }), spec({ id: 9, name: "Draft one", status: "draft" })]),
    });
    await addMaize();
    const select = screen.getByLabelText(/^Nutritional specification/);
    expect(within(select).queryByRole("option", { name: /Old one/ })).not.toBeInTheDocument();
    expect(within(select).getByRole("option", { name: /Draft one.*· draft/ })).toBeInTheDocument();
    await userEvent.selectOptions(select, "7");

    await waitFor(() =>
      expect(calls.filter((c) => c.path === "/calculations/evaluate").some((c) => (c.body as { specification_id?: number }).specification_id === 7)).toBe(true),
    );
    expect(await screen.findByText(/Starter · Test strain · approved · source: My reference \(2022\) · digestible, standardised ileal amino acids/)).toBeInTheDocument();
  });

  it("sends no specification when none is chosen", async () => {
    const calls = open(() => answer, { "GET /specifications": specs([spec()]) });
    await addMaize();
    await waitFor(() => expect(calls.some((c) => c.path === "/calculations/evaluate")).toBe(true));
    expect(calls.filter((c) => c.path === "/calculations/evaluate").every((c) => !("specification_id" in (c.body as object)))).toBe(true);
  });

  it("opens a saved formulation with its specification and does not copy the specification's limits into targets", async () => {
    const summary = { id: 5, name: "Old mix", specification_id: 7, specification_name: "Test starter (version 2)", feeding_stage: "Starter", batch_size_kg: 100, adequacy_status: "meets", currency: "MWK", total_cost: null, cost_per_kg: "710.00", updated_at: "2026-01-02T10:00:00Z" };
    open(() => answer, {
      "GET /specifications": specs([spec()]),
      "GET /specifications/7": () => ({ requirements: [{ nutrient_code: "cp", minimum: 20, maximum: null }, { nutrient_code: "ca", minimum: 0.9, maximum: 1.1 }] }),
      "GET /formulations": () => ({ items: [summary], total: 1, page: 1, page_size: 200 }),
      "GET /formulations/5": () => ({
        ...summary,
        ingredients: [{ ingredient_id: 1, name: "Maize", quantity_kg: 100 }],
        // cp repeats the specification, ca was changed by the user, na is the user's own.
        nutrients: [
          { nutrient_code: "cp", minimum: 20, maximum: null },
          { nutrient_code: "ca", minimum: 0.95, maximum: 1.1 },
          { nutrient_code: "na", minimum: 0.15, maximum: null },
        ],
      }),
    });
    expect(await screen.findByText("Specification: Test starter (version 2) · Starter")).toBeInTheDocument();
    await userEvent.click(screen.getByText("Saved formulations (1)"));
    await userEvent.click(screen.getByRole("button", { name: "Open Old mix" }));
    await waitFor(() => expect(screen.getByLabelText(/^Nutritional specification/)).toHaveValue("7"));
    await waitFor(() => expect(screen.getByLabelText("Minimum 1")).toHaveValue("0.95"));
    expect(screen.getByLabelText("Minimum 2")).toHaveValue("0.15");
    expect(screen.queryByLabelText("Minimum 3")).not.toBeInTheDocument();
  });

  it("keeps every saved limit visible when the specification cannot be read, and still offers an archived one", async () => {
    const summary = { id: 5, name: "Old mix", specification_id: 8, specification_name: "Gone spec (version 1)", feeding_stage: "Starter", batch_size_kg: 100, adequacy_status: "meets", currency: "MWK", total_cost: null, cost_per_kg: null, updated_at: "2026-01-02T10:00:00Z" };
    open(() => answer, {
      "GET /specifications": specs([spec()]),
      "GET /formulations": () => ({ items: [summary], total: 1, page: 1, page_size: 200 }),
      "GET /formulations/5": () => ({ ...summary, ingredients: [{ ingredient_id: 1, name: "Maize", quantity_kg: 100 }], nutrients: [{ nutrient_code: "cp", minimum: 20, maximum: null }] }),
    });
    await userEvent.click(await screen.findByText("Saved formulations (1)"));
    await userEvent.click(screen.getByRole("button", { name: "Open Old mix" }));
    await waitFor(() => expect(screen.getByLabelText(/^Nutritional specification/)).toHaveValue("8"));
    expect(within(screen.getByLabelText(/^Nutritional specification/)).getByRole("option", { name: "Gone spec (version 1)" })).toBeInTheDocument();
    expect(screen.getByLabelText("Minimum 1")).toHaveValue("20");
  });
});
