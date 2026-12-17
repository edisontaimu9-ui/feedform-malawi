import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { PricePanel } from "../src/features/ingredients/PricePanel";
import { mockApi } from "./helpers";

afterEach(() => vi.unstubAllGlobals());

// Invented test data.
const supplier = (id: number, name: string) => ({
  id, name, contact_person: null, phone: id === 2 ? "0999 000 000" : null, email: null, address: null,
  district: null, notes: null, is_active: true,
});
const price = (id: number, sup: ReturnType<typeof supplier>) => ({
  id, ingredient_id: 7, supplier: sup, price_per_kg: "500", currency_code: "MWK", transport_cost_per_kg: "0",
  min_order_kg: null, available_quantity_kg: null, availability_status: "available",
  effective_from: "2020-01-01", effective_to: null, notes: null,
});
const row = (over: Record<string, unknown>) => ({
  price_id: 1, supplier: supplier(1, "Alpha"), price_per_kg: "500.0000", transport_cost_per_kg: "80.0000",
  comparison_price_per_kg: "500.0000", delivered_price_per_kg: "580.0000", transport_share_pct: 13.8,
  availability_status: "available", min_order_kg: null, available_quantity_kg: null, effective_from: "2020-01-01",
  rank: 1, difference_per_kg: "0.0000", difference_pct: 0, total_cost: null, issues: [], ...over,
});
const comparison = (over: Record<string, unknown> = {}) => ({
  ingredient_id: 7, ingredient_name: "Test grain", price_date: "2026-01-01", currency_code: "MWK",
  include_transport: false, quantity_kg: null, rows: [], cheapest_supplier_id: 1,
  cheapest_without_transport_supplier_id: 1, cheapest_with_transport_supplier_id: 2,
  transport_changes_cheapest: true, other_currency_prices: 0, notes: [], ...over,
});

function show(compare: (url: URL) => unknown) {
  const calls = mockApi({
    "GET /ingredients/7/prices": () => [price(1, supplier(1, "Alpha")), price(2, supplier(2, "Bravo"))],
    "GET /currencies": () => [{ code: "MWK", name: "Kwacha", symbol: "MK", minor_units: 2 }],
    "GET /ingredients/7/price-comparison": compare,
  });
  render(<PricePanel ingredientId={7} active />);
  return calls;
}

describe("supplier comparison", () => {
  it("shows the server's ranking, difference, transport share and reasons", async () => {
    show(() =>
      comparison({
        notes: ["The cheapest supplier changes once transport is included."],
        rows: [
          row({}),
          row({
            price_id: 2, supplier: supplier(2, "Bravo"), comparison_price_per_kg: "540.0000", rank: 2,
            difference_per_kg: "40.0000", difference_pct: 8,
          }),
          row({
            price_id: 3, supplier: supplier(3, "Charlie"), rank: null, difference_per_kg: null, difference_pct: null,
            issues: [{ code: "marked_unavailable", message: "Marked unavailable", blocking: true }],
          }),
        ],
      }),
    );
    await screen.findByText("Cheapest");
    expect(screen.getByText("Rank 2")).toBeInTheDocument();
    expect(screen.getByText("Not ranked")).toBeInTheDocument();
    expect(screen.getByText(/MWK 40.00 \(8%\) more than the cheapest/)).toBeInTheDocument();
    expect(screen.getByText("Marked unavailable")).toBeInTheDocument();
    expect(screen.getByText(/cheapest supplier changes once transport/)).toBeInTheDocument();
    expect(screen.getByText(/0999 000 000/)).toBeInTheDocument();
  });

  it("asks again with the transport choice and the quantity, and shows totals", async () => {
    const calls = show((url) =>
      comparison({
        include_transport: url.searchParams.get("include_transport") === "true",
        rows: [row({ total_cost: url.searchParams.get("quantity_kg") ? "125000.00" : null })],
      }),
    );
    await screen.findByText("Cheapest");
    await userEvent.click(screen.getByLabelText("Include transport in the comparison"));
    await waitFor(() =>
      expect(calls.some((c) => c.path.includes("price-comparison?include_transport=true"))).toBe(true),
    );
    await userEvent.type(screen.getByLabelText(/Quantity to buy/), "250");
    await screen.findByText(/total MWK 125,000.00/);
    expect(calls.at(-1)?.path).toContain("quantity_kg=250");
  });

  it("does not ask the server for an invalid quantity", async () => {
    const calls = show(() => comparison({ rows: [row({})] }));
    await screen.findByText("Cheapest");
    const before = calls.length;
    await userEvent.type(screen.getByLabelText(/Quantity to buy/), "-5");
    expect(await screen.findByText(/above zero/)).toBeInTheDocument();
    expect(calls.slice(before).every((c) => !c.path.includes("quantity_kg"))).toBe(true);
  });
});
