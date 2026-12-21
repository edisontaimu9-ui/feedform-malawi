import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../src/App";
import { apiError, mockApi, SignedInAs } from "./helpers";

// Invented test data.
const saved: string[] = [];
beforeEach(() => {
  saved.length = 0;
  URL.createObjectURL = vi.fn(() => "blob:test");
  URL.revokeObjectURL = vi.fn();
  vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) {
    saved.push(this.download);
  });
});
afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

const summary = (id: number, name: string, over: Record<string, unknown> = {}) => ({
  id, name, specification_id: 1, specification_name: "Test spec", feeding_stage: "Starter", batch_size_kg: 100,
  adequacy_status: "meets", currency: "MWK", total_cost: "71000.00", cost_per_kg: "710.00", updated_at: "2026-01-01T00:00:00Z", ...over,
});
const page = (items: unknown[]) => ({ items, page: 1, page_size: 200, total: items.length });
const file = (name: string, type: string) => () =>
  new Response("data", { status: 200, headers: { "Content-Type": type, "Content-Disposition": `attachment; filename="${name}"` } });

function show(items: unknown[], extra: Record<string, () => unknown> = {}) {
  const calls = mockApi({
    "GET /formulations": () => page(items),
    "GET /formulations/7/report.pdf": file("feedform-report-7.pdf", "application/pdf"),
    "GET /formulations/7/export": (url) => file(`feedform-formulation-7.${url.searchParams.get("format")}`, "text/csv")(),
    ...extra,
  });
  render(
    <MemoryRouter initialEntries={["/reports"]}>
      <SignedInAs>
        <App />
      </SignedInAs>
    </MemoryRouter>,
  );
  return calls;
}

describe("Reports page", () => {
  it("is a working page, not a planned one", async () => {
    show([]);
    expect(await screen.findByRole("heading", { name: "Reports" })).toBeInTheDocument();
    expect(screen.queryByText(/Planned/)).not.toBeInTheDocument();
    expect(screen.queryByText("This module has not been built yet.")).not.toBeInTheDocument();
  });

  it("says so when nothing is saved", async () => {
    show([]);
    expect(await screen.findByText(/No formulations are saved yet/)).toBeInTheDocument();
    expect(screen.queryByRole("combobox")).not.toBeInTheDocument();
  });

  it("offers no download until a formulation is chosen, then downloads PDF, CSV and Excel", async () => {
    const calls = show([summary(7, "Starter mix"), summary(8, "Grower mix", { adequacy_status: "fails" })]);
    await screen.findByRole("combobox");
    expect(screen.queryByRole("button", { name: "Download PDF" })).not.toBeInTheDocument();

    await userEvent.selectOptions(screen.getByRole("combobox"), "7");
    expect(screen.getByText("meets its constraints")).toBeInTheDocument();
    expect(screen.getByText(/100 kg batch/)).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Download PDF" }));
    await screen.findByText("Downloaded feedform-report-7.pdf.");
    await userEvent.click(screen.getByRole("button", { name: "Download CSV" }));
    await screen.findByText("Downloaded feedform-formulation-7.csv.");
    await userEvent.click(screen.getByRole("button", { name: "Download Excel" }));
    await screen.findByText("Downloaded feedform-formulation-7.xlsx.");

    expect(saved).toEqual(["feedform-report-7.pdf", "feedform-formulation-7.csv", "feedform-formulation-7.xlsx"]);
    expect(calls.filter((c) => c.path === "/formulations/7/report.pdf")).toHaveLength(1);
    expect(calls.filter((c) => c.path === "/formulations/7/export?format=csv")).toHaveLength(1);
    expect(calls.filter((c) => c.path === "/formulations/7/export?format=xlsx")).toHaveLength(1);
  });

  it("clears the last download message when another formulation is chosen", async () => {
    show([summary(7, "Starter mix"), summary(8, "Grower mix")]);
    await userEvent.selectOptions(await screen.findByRole("combobox"), "7");
    await userEvent.click(screen.getByRole("button", { name: "Download PDF" }));
    await screen.findByText("Downloaded feedform-report-7.pdf.");
    await userEvent.selectOptions(screen.getByRole("combobox"), "8");
    expect(screen.queryByText("Downloaded feedform-report-7.pdf.")).not.toBeInTheDocument();
  });

  it("shows the server's refusal and saves nothing", async () => {
    show([summary(7, "Starter mix")], {
      "GET /formulations/7/report.pdf": () => apiError(404, "NOT_FOUND", "Formulation not found"),
    });
    await userEvent.selectOptions(await screen.findByRole("combobox"), "7");
    await userEvent.click(screen.getByRole("button", { name: "Download PDF" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Formulation not found");
    expect(saved).toEqual([]);
  });

  it("shows the error when the saved formulations cannot be loaded", async () => {
    show([], { "GET /formulations": () => apiError(503, "SERVICE_UNAVAILABLE", "Database is not reachable") });
    expect(await screen.findByRole("alert")).toHaveTextContent("Database is not reachable");
  });
});
