import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ComparePage } from "../src/features/compare/ComparePage";
import { mockApi } from "./helpers";

afterEach(() => vi.unstubAllGlobals());

// Invented test data.
const summary = (id: number, name: string, over: Record<string, unknown> = {}) => ({
  id, name, specification_id: 1, specification_name: "Test spec", feeding_stage: "Starter", batch_size_kg: 100,
  adequacy_status: "meets", currency: "MWK", total_cost: "71000.00", cost_per_kg: "710.00", updated_at: "2026-01-01T00:00:00Z", ...over,
});
const list = (n: number) => ({
  items: Array.from({ length: n }, (_, i) => summary(i + 1, `Mix ${i + 1}`)),
  page: 1, page_size: 200, total: n,
});
const formulation = (id: number, name: string, over: Record<string, unknown> = {}) => ({
  id, name, method: "manual", adequacy_status: "meets", specification_name: "Test spec", feeding_stage: "Starter",
  batch_size_kg: 100, currency: "MWK", price_date: "2026-06-01", transport_included: false, total_cost: "71000.00",
  cost_per_kg: "710.00", cost_per_50kg: "35500.00", cost_per_100kg: "71000.00", rank: 1, difference_per_kg: "0.00",
  difference_pct: 0, issues: [], ...over,
});
const answer = () => ({
  formulations: [
    formulation(1, "Mix 1"),
    formulation(2, "Mix 2", { rank: 2, cost_per_kg: "780.00", difference_per_kg: "70.00", difference_pct: 9.9 }),
    formulation(3, "Mix 3", {
      rank: null, adequacy_status: "fails", cost_per_kg: "570.00", cost_per_50kg: null, cost_per_100kg: null,
      difference_per_kg: null, difference_pct: null,
      issues: [{ code: "not_meeting_constraints", message: "Does not meet its nutritional constraints" }],
    }),
  ],
  cheapest_formulation_id: 1,
  ingredients: [
    { ingredient_id: 1, name: "Test maize", entries: [{ quantity_kg: 70, inclusion_pct: 70, price_per_kg: "500", supplier_name: null }, null, null] },
  ],
  nutrients: [
    {
      nutrient_code: "cp", nutrient_name: "Crude protein", unit: "%",
      entries: [
        { value: 20.1, status: "meets", minimum: 20, maximum: null },
        { value: 19, status: "below_min", minimum: 20, maximum: null },
        { value: null, status: "missing_data", minimum: null, maximum: null },
      ],
    },
  ],
  notes: ["The formulations use different nutritional specifications."],
  notice: "This compares saved figures only.",
});

function show(n = 3, compare: (body: unknown) => unknown = answer) {
  const calls = mockApi({
    "GET /formulations": () => list(n),
    "POST /comparisons": (_u, init) => compare(JSON.parse(init!.body as string)),
  });
  render(<ComparePage />);
  return calls;
}
const pick = (name: string) => userEvent.click(screen.getByLabelText(new RegExp(name)));

describe("compare formulations", () => {
  it("needs two choices, sends the ids and shows ranking, reasons and tables", async () => {
    const calls = show();
    await screen.findByLabelText(/Mix 1/);
    const button = screen.getByRole("button", { name: "Compare" });
    expect(button).toBeDisabled();
    await pick("Mix 1");
    expect(button).toBeDisabled();
    await pick("Mix 3");
    await pick("Mix 2");
    await userEvent.click(button);
    await screen.findByText("Cheapest");
    expect(calls.find((c) => c.method === "POST")?.body).toEqual({ formulation_ids: [1, 3, 2] });
    expect(screen.getByText("Rank 2")).toBeInTheDocument();
    expect(screen.getByText("Not ranked")).toBeInTheDocument();
    expect(screen.getByText("Does not meet its nutritional constraints")).toBeInTheDocument();
    expect(screen.getByText(/MWK 70.00 \(9.9%\) more than the cheapest/)).toBeInTheDocument();
    expect(screen.getByRole("note")).toHaveTextContent("different nutritional specifications");
    const tables = screen.getAllByRole("table");
    const maize = within(tables[0]).getByText("Test maize").closest("tr") as HTMLElement;
    expect(within(maize).getAllByText("–")).toHaveLength(2);
    expect(within(tables[1]).getByText("below minimum")).toBeInTheDocument();
    expect(within(tables[1]).getByText("no value")).toBeInTheDocument();
    expect(screen.getByText("This compares saved figures only.")).toBeInTheDocument();
  });

  it("clears the result when the choice changes, and ignores an answer for the old choice", async () => {
    let release: (v: unknown) => void = () => {};
    show(3, () => new Promise((resolve) => (release = resolve)));
    await screen.findByLabelText(/Mix 1/);
    await pick("Mix 1");
    await pick("Mix 2");
    await userEvent.click(screen.getByRole("button", { name: "Compare" }));
    await pick("Mix 3"); // changed while the request is out
    release(answer());
    await waitFor(() => expect(screen.getByRole("button", { name: "Compare" })).toBeEnabled());
    expect(screen.queryByText("Cheapest")).not.toBeInTheDocument();
  });

  it("allows at most six", async () => {
    show(7);
    await screen.findByLabelText(/Mix 1/);
    for (const n of [1, 2, 3, 4, 5, 6]) await pick(`Mix ${n}\\b`);
    expect(screen.getByLabelText(/Mix 7/)).toBeDisabled();
    expect(screen.getByLabelText(/Mix 6/)).toBeEnabled();
  });

  it("says so when fewer than two are saved", async () => {
    show(1);
    expect(await screen.findByText(/Save at least two formulations/)).toBeInTheDocument();
  });
});
