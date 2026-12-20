import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { PricePanel } from "../src/features/ingredients/PricePanel";
import { mockApi, SignedInAs } from "./helpers";

afterEach(() => vi.unstubAllGlobals());

// Invented test data. Dates are far from today so that the periods do not change.
const row = (id: number, price: string, from: string, to: string | null) => ({
  id,
  ingredient_id: 7,
  supplier: { id: 1, name: "Test supplier" },
  price_per_kg: price,
  currency_code: "MWK",
  transport_cost_per_kg: "0",
  min_order_kg: null,
  available_quantity_kg: null,
  availability_status: "available",
  effective_from: from,
  effective_to: to,
  notes: null,
});
const rows = [
  row(3, "1500", "2999-01-01", null),
  row(2, "1100", "2020-01-01", "2998-12-31"),
  row(1, "1000", "2019-01-01", "2019-12-31"),
];

function show(extra: Parameters<typeof mockApi>[0] = {}) {
  const calls = mockApi({
    "GET /ingredients/7/prices": () => rows,
    "GET /currencies": () => [{ code: "MWK", name: "Kwacha", symbol: "MK", minor_units: 2 }],
    ...extra,
  });
  render(
    <SignedInAs>
      <PricePanel ingredientId={7} active />
    </SignedInAs>,
  );
  return calls;
}
const item = (price: string) => screen.getByText(price).closest("li") as HTMLElement;

describe("price history", () => {
  it("labels periods by date, so a future price does not replace today's", async () => {
    show();
    await screen.findByText("MWK 1,100.00");
    expect(within(item("MWK 1,100.00")).getByText("Current")).toBeInTheDocument();
    expect(within(item("MWK 1,500.00")).getByText("Upcoming")).toBeInTheDocument();
    expect(screen.queryByText("MWK 1,000.00")).not.toBeInTheDocument();
  });

  it("shows past prices and each change on request", async () => {
    show();
    await screen.findByText("MWK 1,100.00");
    await userEvent.click(screen.getByLabelText("Show price history"));
    expect(within(item("MWK 1,000.00")).getByText("Past")).toBeInTheDocument();
    expect(within(item("MWK 1,100.00")).getByText(/up 10%/)).toBeInTheDocument();
    expect(within(item("MWK 1,500.00")).getByText(/up 36\.4%/)).toBeInTheDocument();
  });

  it("corrects a mistake in place", async () => {
    const calls = show({ "PATCH /prices/2": () => rows[1] });
    await screen.findByText("MWK 1,100.00");
    await userEvent.click(within(item("MWK 1,100.00")).getByRole("button", { name: "Fix mistake" }));
    const form = screen.getByRole("form", { name: "Correct price" });
    const price = within(form).getByLabelText(/^Price per kg/);
    await userEvent.clear(price);
    await userEvent.type(price, "1150");
    await userEvent.click(within(form).getByRole("button", { name: "Save correction" }));
    await waitFor(() => expect(screen.queryByRole("form", { name: "Correct price" })).not.toBeInTheDocument());
    expect(calls.find((c) => c.method === "PATCH")?.body).toEqual({
      price_per_kg: "1150",
      transport_cost_per_kg: "0",
      min_order_kg: null,
      available_quantity_kg: null,
      availability_status: "available",
      notes: null,
    });
  });
});
