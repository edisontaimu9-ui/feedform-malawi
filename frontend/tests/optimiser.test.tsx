import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "../src/App";
import { apiError, mockApi, nutrient, type Handler, SignedInAs } from "./helpers";

afterEach(() => vi.unstubAllGlobals());

// Invented test data.
const base = {
  solver: "scipy test",
  price_date: "2026-12-01",
  currency: "MWK",
  batch_size_kg: 100,
  formulation_id: null,
  created_at: "2026-12-17T08:00:00Z",
  specification: null,
  nutrients: [
    { code: "cp", name: "Crude protein", unit: "pct" },
    { code: "me", name: "Metabolisable energy", unit: "kcal_per_kg" },
  ],
  warnings: ["No maximum inclusion is recorded, so none was applied: Soya."],
  notice: "This is the cheapest mix that meets only the limits listed.",
};
const empty = {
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
const optimal = {
  ...base,
  id: 7,
  status: "optimal",
  result: {
    ...empty,
    status: "optimal",
    message: "Least-cost mix found.",
    ingredients: [
      { key: "1", name: "Maize", quantity_kg: "70", inclusion_pct: "70", cost: "7000" },
      { key: "2", name: "Soya", quantity_kg: "30", inclusion_pct: "30", cost: "9000" },
      { key: "3", name: "Salt", quantity_kg: "0", inclusion_pct: "0", cost: "0" },
    ],
    total_cost: "16000",
    cost_per_kg: "160",
    cost_per_50kg: "8000",
    cost_per_100kg: "16000",
    nutrient_margins: [
      {
        code: "cp",
        value: "20.5",
        minimum: "20",
        maximum: null,
        margin_to_minimum: "0.5",
        margin_to_maximum: null,
        minimum_binding: true,
        maximum_binding: false,
      },
    ],
    ingredient_limits: [{ key: "1", name: "Maize", limit: "maximum_inclusion", quantity_kg: "70" }],
  },
};
const infeasible = {
  ...base,
  id: 8,
  status: "infeasible",
  result: {
    ...empty,
    status: "infeasible",
    message: "No mix meets every limit.",
    diagnosis: {
      total_minimum_kg: "0",
      total_maximum_kg: "100",
      batch_problem: null,
      nutrient_reach: [
        {
          code: "cp",
          minimum: "30",
          maximum: null,
          attainable_minimum: "8",
          attainable_maximum: "24",
          minimum_unreachable: true,
          maximum_unreachable: false,
        },
      ],
      conflict: [
        { limit: { kind: "nutrient_minimum", value: "30", nutrient_code: "cp", ingredient_key: null, ingredient_name: null }, relaxed_to: "24" },
        { limit: { kind: "maximum_inclusion", value: "10", nutrient_code: null, ingredient_key: "2", ingredient_name: "Soya" }, relaxed_to: null },
      ],
      explanation: ["cp: the minimum of 30 cannot be reached"],
    },
  },
};
const missing = {
  ...base,
  id: 9,
  status: "missing_data",
  result: {
    ...empty,
    status: "missing_data",
    message: "Some data is missing.",
    missing: [
      { ingredient_key: "1", ingredient_name: "Maize", item: "price" },
      { ingredient_key: "2", ingredient_name: "Soya", item: "cp" },
    ],
  },
};

const ingredientItem = (id: number, name: string, over: Record<string, unknown> = {}) => ({
  id,
  name,
  availability_status: "available",
  default_min_inclusion_pct: null,
  default_max_inclusion_pct: null,
  ...over,
});

function open(run: Handler, extra: Record<string, Handler> = {}) {
  const calls = mockApi({
    ...extra,
    "GET /ingredients": () => ({
      items: [ingredientItem(1, "Maize", { default_max_inclusion_pct: 70 }), ingredientItem(2, "Soya"), ingredientItem(3, "Gone", { availability_status: "unavailable" })],
      total: 3,
      page: 1,
      page_size: 200,
    }),
    "GET /nutrients": () => [nutrient("cp", "Crude protein")],
    "GET /specifications": () => ({
      items: [{ id: 5, name: "Broiler starter", version: "1", status: "approved", feeding_stage: { id: 1, code: "starter", name: "Starter" } }],
      total: 1,
      page: 1,
      page_size: 200,
    }),
    "GET /optimisations": extra["GET /optimisations"] ?? (() => ({ items: [], total: 0, page: 1, page_size: 10 })),
    "POST /optimisations": run,
  });
  render(
    <MemoryRouter initialEntries={["/optimiser"]}>
      <SignedInAs><App /></SignedInAs>
    </MemoryRouter>,
  );
  return calls;
}

async function fillMinimum() {
  await screen.findAllByRole("option", { name: "Maize" });
  await screen.findByRole("option", { name: /Broiler starter/ });
  await userEvent.selectOptions(screen.getByLabelText("Ingredient 1"), "1");
  await userEvent.selectOptions(screen.getByLabelText(/^Nutritional specification/), "5");
}

const runButton = () => screen.getByRole("button", { name: "Run optimiser" });

describe("Optimiser page", () => {
  it("is a real page now, not a placeholder", async () => {
    open(() => optimal);
    expect(await screen.findByRole("heading", { name: "Optimiser" })).toBeInTheDocument();
    expect(screen.queryByText(/Planned/)).not.toBeInTheDocument();
  });

  it("will not run without an ingredient and a specification or target, and says why", async () => {
    open(() => optimal);
    await screen.findAllByRole("option", { name: "Maize" });
    await screen.findByRole("option", { name: /Broiler starter/ });
    expect(runButton()).toBeDisabled();
    expect(screen.getByText("Choose at least one ingredient.")).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText("Ingredient 1"), "1");
    expect(screen.getByText("Choose a specification or add at least one target.")).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText(/^Nutritional specification/), "5");
    expect(runButton()).toBeEnabled();
  });

  it("blocks non-numeric inclusion limits", async () => {
    open(() => optimal);
    await fillMinimum();
    await userEvent.type(screen.getByLabelText(/^Maximum % 1/), "lots");
    expect(runButton()).toBeDisabled();
    expect(screen.getByText("Inclusion limits must be numbers.")).toBeInTheDocument();
  });

  it("sends only what was filled in, leaving blank limits to the recorded defaults", async () => {
    const calls = open(() => optimal);
    await fillMinimum();
    await userEvent.type(screen.getByLabelText(/^Maximum % 1/), "60");
    await userEvent.type(screen.getByLabelText(/^Available kg 1/), "500");
    await userEvent.click(screen.getByRole("button", { name: "Add target" }));
    await userEvent.selectOptions(screen.getByLabelText("Nutrient 1"), "cp");
    await userEvent.type(screen.getByLabelText("Minimum 1"), "20");
    await userEvent.click(runButton());
    await screen.findByText("Least-cost mix found");
    expect(calls.find((c) => c.method === "POST" && c.path === "/optimisations")?.body).toEqual({
      ingredients: [{ ingredient_id: 1, max_inclusion_pct: 60, available_kg: "500" }],
      batch_kg: "100",
      specification_id: 5,
      targets: { cp: { minimum: "20" } },
    });
  });

  it("shows recorded defaults beside each limit", async () => {
    open(() => optimal);
    await fillMinimum();
    expect(screen.getByText("default 70")).toBeInTheDocument();
    expect(screen.getByText("default 0")).toBeInTheDocument();
  });

  it("adds every ingredient that is not marked unavailable", async () => {
    open(() => optimal);
    await screen.findAllByRole("option", { name: "Maize" });
    await userEvent.click(screen.getByRole("button", { name: "Add all available ingredients" }));
    expect(screen.getByLabelText("Ingredient 1")).toHaveValue("1");
    expect(screen.getByLabelText("Ingredient 2")).toHaveValue("2");
    expect(screen.queryByLabelText("Ingredient 3")).not.toBeInTheDocument();
  });

  it("shows the mix, costs, margins with binding limits, and limits reached", async () => {
    open(() => optimal);
    await fillMinimum();
    await userEvent.click(runButton());
    expect(await screen.findByText("Least-cost mix found")).toBeInTheDocument();
    const mix = screen.getByRole("region", { name: "Ingredients and cost" });
    expect(within(mix).getByText("Maize")).toBeInTheDocument();
    expect(within(mix).getByText("Soya")).toBeInTheDocument();
    expect(within(mix).queryByText("Salt")).not.toBeInTheDocument();
    expect(within(mix).getByText(/1 selected ingredient\(s\) were not needed/)).toBeInTheDocument();
    expect(within(mix).getByText("MWK 160.00")).toBeInTheDocument();
    expect(within(mix).getByText("MWK 8,000.00")).toBeInTheDocument();
    const margins = screen.getByRole("region", { name: "Nutrient margins" });
    expect(within(margins).getByText(/Crude protein/)).toBeInTheDocument();
    expect(within(margins).getByText("Binding")).toBeInTheDocument();
    expect(screen.getByText(/held at its maximum inclusion/)).toBeInTheDocument();
    expect(screen.getByText(/No maximum inclusion is recorded/)).toBeInTheDocument();
  });

  it("explains an infeasible run with nutrient names and what would fix it", async () => {
    open(() => infeasible);
    await fillMinimum();
    await userEvent.click(runButton());
    const why = await screen.findByRole("region", { name: "Why no mix exists" });
    expect(within(why).getByText(/The minimum of 30 % cannot be reached/)).toBeInTheDocument();
    expect(within(why).getByText(/the minimum Crude protein \(30 %\)/)).toBeInTheDocument();
    expect(within(why).getByText(/Changing it to 24 % would allow a mix/)).toBeInTheDocument();
    expect(within(why).getByText(/the maximum inclusion of Soya \(10 kg\)/)).toBeInTheDocument();
    expect(within(why).getByText("Changing this alone is not enough.")).toBeInTheDocument();
    // The suggested value is the exact boundary, and the screen says so.
    expect(within(why).getByText(/need a little more room than shown/)).toBeInTheDocument();
    // Never offered for saving.
    expect(screen.queryByRole("button", { name: "Save as formulation" })).not.toBeInTheDocument();
  });

  it("lists what is missing without assuming any value", async () => {
    open(() => missing);
    await fillMinimum();
    await userEvent.click(runButton());
    const box = await screen.findByRole("region", { name: "Missing data" });
    expect(within(box).getByText(/no price/)).toBeInTheDocument();
    expect(within(box).getByText(/no value for Crude protein/)).toBeInTheDocument();
  });

  it("shows the server's error message when the run is refused", async () => {
    open(() => apiError(422, "DOMAIN_RULE_VIOLATION", "Give a specification or at least one nutrient limit"));
    await fillMinimum();
    await userEvent.click(runButton());
    expect(await screen.findByRole("alert")).toHaveTextContent("Give a specification or at least one nutrient limit");
  });

  it("saves an optimal run under a name", async () => {
    const calls = open(() => optimal, {
      "POST /optimisations/7/save": () => ({ id: 41, name: "Starter v1" }),
    });
    await fillMinimum();
    await userEvent.click(runButton());
    await screen.findByText("Least-cost mix found");
    const save = screen.getByRole("button", { name: "Save as formulation" });
    expect(save).toBeDisabled();
    await userEvent.type(screen.getByLabelText("Formulation name"), "Starter v1");
    await userEvent.click(save);
    expect(await screen.findByText("Saved “Starter v1”.")).toBeInTheDocument();
    expect(calls.find((c) => c.path === "/optimisations/7/save")?.body).toEqual({ name: "Starter v1" });
    expect(screen.queryByRole("button", { name: "Save as formulation" })).not.toBeInTheDocument();
  });

  it("shows the server's refusal when saving is not allowed", async () => {
    open(() => optimal, {
      "POST /optimisations/7/save": () => apiError(409, "CONFLICT", "Prices, nutrient values or limits have changed since this run. Run it again."),
    });
    await fillMinimum();
    await userEvent.click(runButton());
    await screen.findByText("Least-cost mix found");
    await userEvent.type(screen.getByLabelText("Formulation name"), "X");
    await userEvent.click(screen.getByRole("button", { name: "Save as formulation" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("have changed since this run");
    expect(screen.getByRole("button", { name: "Save as formulation" })).toBeEnabled();
  });

  it("warns when inputs change after a run", async () => {
    open(() => optimal);
    await fillMinimum();
    await userEvent.click(runButton());
    await screen.findByText("Least-cost mix found");
    expect(screen.queryByText(/changed the inputs/)).not.toBeInTheDocument();
    await userEvent.type(screen.getByLabelText(/^Maximum % 1/), "50");
    expect(await screen.findByText(/changed the inputs since this run/)).toBeInTheDocument();
  });

  it("opens an earlier run from the list", async () => {
    open(() => optimal, {
      "GET /optimisations": () => ({
        items: [{ id: 8, status: "infeasible", batch_size_kg: 100, currency: "MWK", formulation_id: null, created_at: "2026-12-16T09:00:00Z" }],
        total: 1,
        page: 1,
        page_size: 10,
      }),
      "GET /optimisations/8": () => infeasible,
    });
    await userEvent.click(await screen.findByRole("button", { name: "Open run 8" }));
    expect(await screen.findByText("No mix meets every limit", { selector: ".pill" })).toBeInTheDocument();
    await waitFor(() => expect(screen.getByRole("region", { name: "Why no mix exists" })).toBeInTheDocument());
    // An opened run is not compared with the form.
    expect(screen.queryByText(/changed the inputs/)).not.toBeInTheDocument();
  });
});

const earlierRun = {
  "GET /optimisations": () => ({
    items: [{ id: 8, status: "infeasible", batch_size_kg: 100, currency: "MWK", formulation_id: null, created_at: "2026-12-16T09:00:00Z" }],
    total: 1,
    page: 1,
    page_size: 10,
  }),
  "GET /optimisations/8": () => infeasible,
};

/** A response the test releases when it chooses. */
function held<T>(value: T) {
  let release = () => {};
  const promise = new Promise<T>((resolve) => {
    release = () => resolve(value);
  });
  return { handler: () => promise, release };
}

describe("Optimiser page: late responses", () => {
  it("does not let a slow run replace a run opened after it", async () => {
    const slow = held(optimal);
    open(slow.handler, earlierRun);
    await fillMinimum();
    await userEvent.click(runButton());
    await userEvent.click(await screen.findByRole("button", { name: "Open run 8" }));
    await screen.findByRole("region", { name: "Why no mix exists" });
    slow.release();
    await waitFor(() => expect(runButton()).toBeEnabled());
    expect(screen.getByRole("region", { name: "Why no mix exists" })).toBeInTheDocument();
    expect(screen.queryByText("Least-cost mix found")).not.toBeInTheDocument();
  });

  it("does not let a finishing save bring back the run that was saved", async () => {
    const slow = held({ id: 41, name: "Starter v1" });
    open(() => optimal, { ...earlierRun, "POST /optimisations/7/save": slow.handler });
    await fillMinimum();
    await userEvent.click(runButton());
    await screen.findByText("Least-cost mix found");
    await userEvent.type(screen.getByLabelText("Formulation name"), "Starter v1");
    await userEvent.click(screen.getByRole("button", { name: "Save as formulation" }));
    await userEvent.click(screen.getByRole("button", { name: "Open run 8" }));
    await screen.findByRole("region", { name: "Why no mix exists" });
    slow.release();
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(screen.getByRole("region", { name: "Why no mix exists" })).toBeInTheDocument();
    expect(screen.queryByText("Least-cost mix found")).not.toBeInTheDocument();
  });
});
