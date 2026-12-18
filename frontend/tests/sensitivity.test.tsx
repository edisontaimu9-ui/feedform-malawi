import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "../src/App";
import { apiError, mockApi, nutrient, type Handler } from "./helpers";

afterEach(() => vi.unstubAllGlobals());

// Invented test data.
const emptyResult = {
  batch_kg: "100",
  ingredients: [],
  total_cost: null,
  cost_per_kg: null,
  cost_per_50kg: null,
  cost_per_100kg: null,
  tightened_for_rounding: false,
  nutrients: {},
  nutrient_margins: [],
  ingredient_limits: [],
  missing: [],
  diagnosis: null,
};
const optimalResult = {
  ...emptyResult,
  status: "optimal",
  message: "Least-cost mix found.",
  ingredients: [
    { key: "1", name: "Maize", quantity_kg: "70", inclusion_pct: "70", cost: "7000" },
    { key: "2", name: "Soya", quantity_kg: "30", inclusion_pct: "30", cost: "9000" },
  ],
  total_cost: "16000",
  cost_per_kg: "160",
  cost_per_50kg: "8000",
  cost_per_100kg: "16000",
};
const run7 = {
  id: 7,
  status: "optimal",
  solver: "scipy test",
  price_date: "2026-12-01",
  currency: "MWK",
  batch_size_kg: 100,
  formulation_id: null,
  created_at: "2026-12-17T08:00:00Z",
  specification: null,
  nutrients: [{ code: "cp", name: "Crude protein", unit: "pct" }],
  warnings: [],
  notice: "notice",
  result: optimalResult,
};
const runItem = (id: number, status = "optimal") => ({
  id,
  status,
  batch_size_kg: 100,
  currency: "MWK",
  formulation_id: null,
  created_at: "2026-12-17T08:00:00Z",
});
const ingredientItem = (id: number, name: string) => ({
  id,
  name,
  availability_status: "available",
  default_min_inclusion_pct: null,
  default_max_inclusion_pct: null,
});

const dearer = {
  name: "Soya up 20%",
  changes: ["Soya price up 20%."],
  warnings: [],
  result: { ...optimalResult, cost_per_kg: "166", cost_per_50kg: "8300", cost_per_100kg: "16600", total_cost: "16600" },
  comparison: {
    cost_per_kg_change: "6",
    cost_per_kg_change_pct: "3.75",
    total_cost_change: "600",
    cost_per_50kg_change: "300",
    cost_per_100kg_change: "600",
    mix_changed: true,
    ingredients: [
      { key: "1", name: "Maize", base_kg: "70", scenario_kg: "75", change_kg: "5", base_pct: "70", scenario_pct: "75", change_pct_points: "5", status: "changed" },
      { key: "2", name: "Soya", base_kg: "30", scenario_kg: "25", change_kg: "-5", base_pct: "30", scenario_pct: "25", change_pct_points: "-5", status: "changed" },
    ],
  },
  not_compared_reason: null,
};
const impossible = {
  name: "No soya",
  changes: ["Soya is not available."],
  warnings: ["Only one ingredient is left."],
  result: { ...emptyResult, status: "infeasible", message: "No mix meets every limit.", diagnosis: { total_minimum_kg: "0", total_maximum_kg: "70", batch_problem: "cannot_fill_batch", nutrient_reach: [], conflict: [], explanation: ["The ingredients cannot fill the batch."] } },
  comparison: null,
  not_compared_reason: "This scenario has no valid formulation.",
};
const response = (scenarios: unknown[]) => ({
  run_id: 7,
  price_date: "2026-12-01",
  currency: "MWK",
  include_transport: false,
  specification: null,
  nutrients: [{ code: "cp", name: "Crude protein", unit: "pct" }],
  base: { name: "Base", changes: [], warnings: [], result: optimalResult, comparison: null, not_compared_reason: null },
  scenarios,
  warnings: ["Prices changed since run 7."],
  notes: ["Each scenario is solved again on its own."],
  notice: "These figures are what the model gives, not advice.",
});

function open(analyse: Handler, path = "/sensitivity", extra: Record<string, Handler> = {}) {
  const calls = mockApi({
    ...extra,
    "GET /optimisations": () => ({ items: [runItem(7), runItem(8, "infeasible")], total: 2, page: 1, page_size: 50 }),
    "GET /optimisations/7": () => run7,
    "GET /ingredients": () => ({ items: [ingredientItem(1, "Maize"), ingredientItem(2, "Soya"), ingredientItem(3, "Beans")], total: 3, page: 1, page_size: 200 }),
    "GET /nutrients": () => [nutrient("cp", "Crude protein")],
    "POST /sensitivity-analyses": analyse,
  });
  render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
  return calls;
}

const runButton = () => screen.getByRole("button", { name: "Run analysis" });
async function chooseRun() {
  await screen.findByRole("option", { name: /Run 7/ });
  await userEvent.selectOptions(screen.getByLabelText(/^Base run/), "7");
  await screen.findByRole("checkbox", { name: /Soya unavailable/ });
}

describe("Sensitivity page", () => {
  it("is a real page in the menu, not a placeholder", async () => {
    open(() => response([]));
    expect(await screen.findByRole("heading", { name: "Sensitivity" })).toBeInTheDocument();
    expect(screen.queryByText(/Planned/)).not.toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: /What if|Sensitivity/ }).length).toBeGreaterThan(0);
  });

  it("will not run without a base run and a change, and says why", async () => {
    open(() => response([]));
    await screen.findByRole("option", { name: /Run 7/ });
    expect(runButton()).toBeDisabled();
    expect(screen.getByText("Choose a base run.")).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText(/^Base run/), "7");
    expect(screen.getByText("Scenario 1: give it a name.")).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Scenario name 1"), "Test");
    expect(screen.getByText("Scenario 1: change at least one thing.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("checkbox", { name: /Soya unavailable/ }));
    expect(runButton()).toBeEnabled();
  });

  it("blocks a bad percentage and duplicate scenario names", async () => {
    open(() => response([]));
    await chooseRun();
    await userEvent.type(screen.getByLabelText("Scenario name 1"), "A");
    await userEvent.click(screen.getByRole("button", { name: "Add price change" }));
    await userEvent.selectOptions(screen.getByLabelText("Price ingredient 1.1"), "2");
    await userEvent.type(screen.getByLabelText("Price change % 1.1"), "-100");
    expect(runButton()).toBeDisabled();
    expect(screen.getByText(/a price change must be a number above -100/)).toBeInTheDocument();
    await userEvent.clear(screen.getByLabelText("Price change % 1.1"));
    await userEvent.type(screen.getByLabelText("Price change % 1.1"), "20");
    expect(runButton()).toBeEnabled();
    await userEvent.click(screen.getByRole("button", { name: "Add scenario" }));
    await userEvent.type(screen.getByLabelText("Scenario name 2"), "a");
    await userEvent.click(screen.getAllByRole("checkbox", { name: /Maize unavailable \(scenario 2\)/ })[0]);
    expect(screen.getByText("Scenario 2: names must be different from each other.")).toBeInTheDocument();
    expect(runButton()).toBeDisabled();
  });

  it("sends only what was filled in", async () => {
    const calls = open(() => response([dearer]));
    await chooseRun();
    await userEvent.type(screen.getByLabelText("Scenario name 1"), "Soya up 20%");
    await userEvent.click(screen.getByRole("button", { name: "Add price change" }));
    await userEvent.selectOptions(screen.getByLabelText("Price ingredient 1.1"), "2");
    await userEvent.type(screen.getByLabelText("Price change % 1.1"), "20");
    await userEvent.click(screen.getByRole("button", { name: "Add limit change" }));
    await userEvent.selectOptions(screen.getByLabelText("Limit nutrient 1.1"), "cp");
    await userEvent.type(screen.getByLabelText("Limit minimum 1.1"), "21");
    await userEvent.selectOptions(screen.getByLabelText("Transport in prices 1"), "yes");
    await userEvent.type(screen.getByLabelText(/^Transport cost change % 1/), "10");
    await userEvent.click(runButton());
    await screen.findByRole("heading", { name: "Soya up 20%" });
    expect(calls.find((c) => c.method === "POST" && c.path === "/sensitivity-analyses")?.body).toEqual({
      run_id: 7,
      scenarios: [
        {
          name: "Soya up 20%",
          price_changes: [{ ingredient_id: 2, change_pct: 20 }],
          include_transport: true,
          transport_change_pct: 10,
          target_changes: { cp: { minimum: "21" } },
        },
      ],
    });
  });

  it("offers only ingredients outside the run to add, and sends them with their limits", async () => {
    const calls = open(() => response([dearer]));
    await chooseRun();
    await userEvent.type(screen.getByLabelText("Scenario name 1"), "With beans");
    await userEvent.click(screen.getByRole("button", { name: "Add ingredient" }));
    const select = screen.getByLabelText("Added ingredient 1.1");
    expect(within(select).queryByRole("option", { name: "Maize" })).not.toBeInTheDocument();
    await userEvent.selectOptions(select, "3");
    await userEvent.type(screen.getByLabelText("Added maximum % 1.1"), "15");
    await userEvent.click(runButton());
    await screen.findByRole("heading", { name: "Soya up 20%" });
    expect(calls.find((c) => c.method === "POST")?.body).toMatchObject({
      scenarios: [{ added_ingredients: [{ ingredient_id: 3, max_inclusion_pct: 15 }] }],
    });
  });

  it("shows the cost change, the changed ingredients and what applies to each scenario", async () => {
    open(() => response([dearer, impossible]));
    await chooseRun();
    await userEvent.type(screen.getByLabelText("Scenario name 1"), "Soya up 20%");
    await userEvent.click(screen.getByRole("checkbox", { name: /Soya unavailable/ }));
    await userEvent.click(runButton());
    const dear = await screen.findByRole("region", { name: "Result: Soya up 20%" });
    expect(within(dear).getByText(/Per kg: MWK 6.00 more/)).toBeInTheDocument();
    expect(within(dear).getByText(/3.8%|3.7%/)).toBeInTheDocument();
    expect(within(dear).getByText("Soya price up 20%.")).toBeInTheDocument();
    const table = within(dear).getByRole("table", { name: "Ingredient changes" });
    expect(within(table).getByText("+5 kg")).toBeInTheDocument();
    expect(within(table).getByText("-5 kg")).toBeInTheDocument();
    const none = screen.getByRole("region", { name: "Result: No soya" });
    expect(within(none).getByText("Only one ingredient is left.")).toBeInTheDocument();
    expect(within(none).getByText("Not compared: This scenario has no valid formulation.")).toBeInTheDocument();
    expect(within(none).getByText("The ingredients cannot fill the batch.")).toBeInTheDocument();
    expect(screen.getByText("Prices changed since run 7.")).toBeInTheDocument();
    expect(screen.getByText("These figures are what the model gives, not advice.")).toBeInTheDocument();
  });

  it("says a cheaper scenario is cheaper, and a no-change one is no change", async () => {
    const cheaper = { ...dearer, name: "Cheaper", comparison: { ...dearer.comparison, cost_per_kg_change: "-4", cost_per_kg_change_pct: "-2.5", cost_per_50kg_change: "0", ingredients: [] } };
    open(() => response([cheaper]));
    await chooseRun();
    await userEvent.type(screen.getByLabelText("Scenario name 1"), "Cheaper");
    await userEvent.click(screen.getByRole("checkbox", { name: /Soya unavailable/ }));
    await userEvent.click(runButton());
    const card = await screen.findByRole("region", { name: "Result: Cheaper" });
    expect(within(card).getByText(/Per kg: MWK 4.00 less/)).toBeInTheDocument();
    expect(within(card).getByText("no change")).toBeInTheDocument();
    expect(within(card).queryByRole("table")).not.toBeInTheDocument();
  });

  it("tells the user when the inputs changed after the analysis", async () => {
    open(() => response([dearer]));
    await chooseRun();
    await userEvent.type(screen.getByLabelText("Scenario name 1"), "Soya up 20%");
    await userEvent.click(screen.getByRole("checkbox", { name: /Soya unavailable/ }));
    await userEvent.click(runButton());
    await screen.findByRole("heading", { name: "Soya up 20%" });
    expect(screen.queryByText(/You have changed the inputs/)).not.toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Scenario name 1"), "!");
    expect(screen.getByText(/You have changed the inputs/)).toBeInTheDocument();
  });

  it("shows the server's message when it refuses a scenario", async () => {
    open(() => apiError(422, "VALIDATION_ERROR", "The request is not valid", [{ field: "scenarios[0].transport_change_pct", issue: "Prices leave transport out" }]));
    await chooseRun();
    await userEvent.type(screen.getByLabelText("Scenario name 1"), "T");
    await userEvent.type(screen.getByLabelText(/^Transport cost change % 1/), "10");
    await userEvent.click(runButton());
    expect(await screen.findByText("The request is not valid")).toBeInTheDocument();
    expect(screen.getByText(/Prices leave transport out/)).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: /Result:/ })).not.toBeInTheDocument();
  });

  it("opens with the run named in the address and offers it from the optimiser", async () => {
    open(() => response([]), "/sensitivity?run=7");
    await waitFor(() => expect(screen.getByLabelText(/^Base run/)).toHaveValue("7"));
    expect(await screen.findByRole("checkbox", { name: /Soya unavailable/ })).toBeInTheDocument();
  });

  it("explains when the base run gave no mix", async () => {
    open(() => response([]), "/sensitivity", {
      "GET /optimisations/8": () => ({ ...run7, id: 8, status: "infeasible", result: { ...emptyResult, status: "infeasible", message: "none", diagnosis: null } }),
    });
    await screen.findByRole("option", { name: /Run 8/ });
    await userEvent.selectOptions(screen.getByLabelText(/^Base run/), "8");
    expect(await screen.findByText(/did not give a mix/)).toBeInTheDocument();
    // with no chosen ingredients to go by, any active ingredient can be changed
    await userEvent.click(screen.getByRole("button", { name: "Add price change" }));
    expect(within(screen.getByLabelText("Price ingredient 1.1")).getByRole("option", { name: "Beans" })).toBeInTheDocument();
  });

  it("keeps a run named in the address chosen even when it is not among the latest listed", async () => {
    open(() => response([]), "/sensitivity?run=99", { "GET /optimisations/99": () => ({ ...run7, id: 99 }) });
    await screen.findByRole("option", { name: /Run 7/ });
    await waitFor(() => expect(screen.getByLabelText(/^Base run/)).toHaveValue("99"));
    expect(screen.getByRole("option", { name: "Run 99" })).toBeInTheDocument();
  });

  it("clears ingredient picks, and only those, when the base run is changed", async () => {
    const other = { ...run7, id: 8, result: { ...optimalResult, ingredients: [{ key: "3", name: "Beans", quantity_kg: "100", inclusion_pct: "100", cost: "1" }] } };
    open(() => response([]), "/sensitivity", { "GET /optimisations/8": () => other });
    await chooseRun();
    await userEvent.type(screen.getByLabelText("Scenario name 1"), "Keep me");
    await userEvent.click(screen.getByRole("button", { name: "Add price change" }));
    await userEvent.selectOptions(screen.getByLabelText("Price ingredient 1.1"), "2");
    await userEvent.click(screen.getByRole("checkbox", { name: /Soya unavailable/ }));
    await userEvent.selectOptions(screen.getByLabelText(/^Base run/), "8");
    await screen.findByRole("checkbox", { name: /Beans unavailable/ });
    expect(screen.queryByLabelText("Price ingredient 1.1")).not.toBeInTheDocument();
    expect(screen.getByLabelText("Scenario name 1")).toHaveValue("Keep me");
    expect(screen.getByRole("checkbox", { name: /Beans unavailable/ })).not.toBeChecked();
  });
});
