import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, filenameFrom, requestFile } from "../src/api/client";
import { App } from "../src/App";
import { DownloadButtons } from "../src/components/DownloadButtons";
import { apiError, mockApi, nutrient, type Handler, SignedInAs } from "./helpers";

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

const file = (name: string | null, type = "text/csv") => () =>
  new Response("data", {
    status: 200,
    headers: {
      "Content-Type": type,
      ...(name === null ? {} : { "Content-Disposition": `attachment; filename="${name}"` }),
    },
  });
const download = (label: string) => userEvent.click(screen.getByRole("button", { name: `Download ${label}` }));
const only = (calls: { method: string; path: string; body: unknown }[], method: string, path: string) =>
  calls.filter((c) => c.method === method && c.path === path);

describe("requestFile", () => {
  it("returns the file and the name the server gave it", async () => {
    mockApi({ "GET /x": file("feedform-run-7.csv") });
    const out = await requestFile("/x", "fallback.csv");
    expect(out.filename).toBe("feedform-run-7.csv");
    expect(await out.blob.text()).toBe("data");
  });

  it("uses the fallback name when the server gives none", async () => {
    mockApi({ "GET /x": file(null) });
    expect((await requestFile("/x", "fallback.csv")).filename).toBe("fallback.csv");
  });

  it("reads quoted and unquoted file names", () => {
    expect(filenameFrom('attachment; filename="a b.xlsx"', "f")).toBe("a b.xlsx");
    expect(filenameFrom("attachment; filename=a.csv", "f")).toBe("a.csv");
    expect(filenameFrom(null, "f")).toBe("f");
    expect(filenameFrom("attachment", "f")).toBe("f");
  });

  it("sends a body as JSON", async () => {
    const calls = mockApi({ "POST /x": file("a.csv") });
    await requestFile("/x", "a.csv", { method: "POST", body: JSON.stringify({ a: 1 }) });
    expect(calls[0].body).toEqual({ a: 1 });
  });

  it("turns a refusal into the usual ApiError", async () => {
    mockApi({ "GET /x": () => apiError(404, "NOT_FOUND", "Optimisation run not found") });
    const err = (await requestFile("/x", "a.csv").catch((e: unknown) => e)) as ApiError;
    expect(err).toBeInstanceOf(ApiError);
    expect(err.status).toBe(404);
    expect(err.message).toBe("Optimisation run not found");
  });

  it("handles an error that is not an envelope, and a network failure", async () => {
    vi.stubGlobal("fetch", async () => new Response("<html>bad gateway</html>", { status: 502 }));
    expect(((await requestFile("/x", "a").catch((e: unknown) => e)) as ApiError).code).toBe("HTTP_ERROR");
    vi.stubGlobal("fetch", async () => {
      throw new TypeError("Failed to fetch");
    });
    expect(((await requestFile("/x", "a").catch((e: unknown) => e)) as ApiError).code).toBe("NETWORK_ERROR");
  });
});

describe("DownloadButtons", () => {
  const ok = (name: string) => async () => ({ blob: new Blob(["x"]), filename: name });

  it("saves the file under its name and says so", async () => {
    render(<DownloadButtons title="Get it" options={[{ label: "CSV", get: ok("one.csv") }]} />);
    await download("CSV");
    expect(await screen.findByText("Downloaded one.csv.")).toBeInTheDocument();
    expect(saved).toEqual(["one.csv"]);
    expect(URL.createObjectURL).toHaveBeenCalledTimes(1);
  });

  it("shows a failure, saves nothing and can be tried again", async () => {
    let fail = true;
    const get = async () => {
      if (fail) throw new ApiError(404, "NOT_FOUND", "Not found");
      return { blob: new Blob(["x"]), filename: "two.csv" };
    };
    render(<DownloadButtons title="Get it" options={[{ label: "CSV", get }]} />);
    await download("CSV");
    expect(await screen.findByRole("alert")).toHaveTextContent("Not found");
    expect(saved).toEqual([]);
    fail = false;
    await download("CSV");
    expect(await screen.findByText("Downloaded two.csv.")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("runs one download at a time", async () => {
    let release: () => void = () => undefined;
    const slow = () =>
      new Promise<{ blob: Blob; filename: string }>((resolve) => {
        release = () => resolve({ blob: new Blob(["x"]), filename: "slow.csv" });
      });
    render(
      <DownloadButtons
        title="Get it"
        options={[
          { label: "CSV", get: slow },
          { label: "Excel", get: ok("two.xlsx") },
        ]}
      />,
    );
    await download("CSV");
    expect(screen.getByRole("button", { name: "Preparing…" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Download Excel" })).toBeDisabled();
    release();
    await screen.findByText("Downloaded slow.csv.");
    expect(screen.getByRole("button", { name: "Download Excel" })).toBeEnabled();
  });

  it("shows a message for an unexpected failure", async () => {
    const get = async () => {
      throw new Error("boom");
    };
    render(<DownloadButtons title="Get it" options={[{ label: "CSV", get }]} />);
    await download("CSV");
    expect(await screen.findByRole("alert")).toHaveTextContent("Unexpected error");
  });
});

// ---- the screens ----

const emptyResult = {
  batch_kg: "100", ingredients: [], total_cost: null, cost_per_kg: null, cost_per_50kg: null, cost_per_100kg: null,
  tightened_for_rounding: false, nutrients: {}, nutrient_margins: [], ingredient_limits: [], missing: [], diagnosis: null,
};
const optimalResult = {
  ...emptyResult,
  status: "optimal",
  message: "Least-cost mix found.",
  ingredients: [
    { key: "1", name: "Maize", quantity_kg: "70", inclusion_pct: "70", cost: "7000" },
    { key: "2", name: "Soya", quantity_kg: "30", inclusion_pct: "30", cost: "9000" },
  ],
  total_cost: "16000", cost_per_kg: "160", cost_per_50kg: "8000", cost_per_100kg: "16000",
};
const run7 = {
  id: 7, status: "optimal", solver: "scipy test", price_date: "2026-12-01", currency: "MWK", batch_size_kg: 100,
  formulation_id: null, created_at: "2026-12-17T08:00:00Z", specification: null,
  nutrients: [{ code: "cp", name: "Crude protein", unit: "pct" }], warnings: [], notice: "notice", result: optimalResult,
};
const page = (items: unknown[]) => ({ items, total: items.length, page: 1, page_size: 200 });
const ingredientItem = (id: number, name: string) => ({
  id, name, availability_status: "available", default_min_inclusion_pct: null, default_max_inclusion_pct: null,
});
const routerApp = (path: string) =>
  render(
    <MemoryRouter initialEntries={[path]}>
      <SignedInAs><App /></SignedInAs>
    </MemoryRouter>,
  );

describe("Compare page downloads", () => {
  const summary = (id: number) => ({
    id, name: `Mix ${id}`, specification_id: 1, specification_name: "Test spec", feeding_stage: "Starter", batch_size_kg: 100,
    adequacy_status: "meets", currency: "MWK", total_cost: "71000.00", cost_per_kg: "710.00", updated_at: "2026-01-01T00:00:00Z",
  });
  const entry = (id: number) => ({
    id, name: `Mix ${id}`, method: "manual", adequacy_status: "meets", specification_name: "Test spec", feeding_stage: "Starter",
    batch_size_kg: 100, currency: "MWK", price_date: "2026-06-01", transport_included: false, total_cost: "71000.00",
    cost_per_kg: "710.00", cost_per_50kg: "35500.00", cost_per_100kg: "71000.00", rank: id, difference_per_kg: "0.00",
    difference_pct: 0, issues: [],
  });
  const comparison = (ids: number[]) => ({
    formulations: ids.map(entry), cheapest_formulation_id: ids[0], ingredients: [], nutrients: [], notes: [], notice: "Saved figures only.",
  });

  function show(extra: Record<string, Handler> = {}) {
    const calls = mockApi({
      "GET /formulations": () => page([summary(1), summary(2), summary(3)]),
      "POST /comparisons": (_u, init) => comparison((JSON.parse(init!.body as string) as { formulation_ids: number[] }).formulation_ids),
      "POST /comparisons/export": (url) => file(`feedform-comparison.${url.searchParams.get("format")}`)(),
      ...extra,
    });
    routerApp("/compare");
    return calls;
  }
  async function compare() {
    await screen.findByLabelText(/Mix 1/);
    await userEvent.click(screen.getByLabelText(/Mix 1/));
    await userEvent.click(screen.getByLabelText(/Mix 3/));
    await userEvent.click(screen.getByRole("button", { name: "Compare" }));
    await screen.findByRole("button", { name: "Download CSV" });
  }

  it("offers downloads only once there is a comparison, and sends the ids that were compared", async () => {
    const calls = show();
    await screen.findByLabelText(/Mix 1/);
    expect(screen.queryByRole("button", { name: "Download CSV" })).not.toBeInTheDocument();
    await compare();
    await download("CSV");
    await screen.findByText("Downloaded feedform-comparison.csv.");
    await download("Excel");
    await screen.findByText("Downloaded feedform-comparison.xlsx.");
    expect(only(calls, "POST", "/comparisons/export?format=csv")[0].body).toEqual({ formulation_ids: [1, 3] });
    expect(only(calls, "POST", "/comparisons/export?format=xlsx")[0].body).toEqual({ formulation_ids: [1, 3] });
    expect(saved).toEqual(["feedform-comparison.csv", "feedform-comparison.xlsx"]);
  });

  it("takes the buttons away when the choice changes", async () => {
    show();
    await compare();
    await userEvent.click(screen.getByLabelText(/Mix 2/));
    expect(screen.queryByRole("button", { name: "Download CSV" })).not.toBeInTheDocument();
  });

  it("shows a refusal and saves nothing", async () => {
    show({ "POST /comparisons/export": () => apiError(404, "NOT_FOUND", "Formulation not found") });
    await compare();
    await download("CSV");
    expect(await screen.findByRole("alert")).toHaveTextContent("Formulation not found");
    expect(saved).toEqual([]);
  });
});

describe("Formulation page downloads", () => {
  const summary = { id: 5, name: "Old mix", batch_size_kg: 100, adequacy_status: "fails", currency: "MWK", total_cost: null, cost_per_kg: "710.00", updated_at: "2026-01-02T10:00:00Z" };
  function show() {
    const calls = mockApi({
      "GET /formulations": () => page([summary]),
      "GET /formulations/5": () => ({
        ...summary,
        ingredients: [{ ingredient_id: 1, name: "Maize", quantity_kg: 100 }],
        nutrients: [{ nutrient_code: "cp", minimum: 20, maximum: null }],
      }),
      "GET /formulations/5/report.pdf": file("feedform-report-5.pdf", "application/pdf"),
      "GET /formulations/5/export": (url) => file(`feedform-formulation-5.${url.searchParams.get("format")}`)(),
      "GET /ingredients": () => page([{ id: 1, name: "Maize" }]),
      "GET /nutrients": () => [nutrient("cp", "Crude protein")],
      "GET /specifications": () => page([]),
      "POST /calculations/evaluate": () => new Response(JSON.stringify({ error: { code: "X", message: "no", details: [], request_id: null } }), { status: 500 }),
    });
    routerApp("/formulation");
    return calls;
  }

  it("has no report for a mix that is not saved, and downloads the saved report once one is open", async () => {
    const calls = show();
    await screen.findAllByRole("option", { name: "Maize" });
    expect(screen.queryByRole("button", { name: "Download PDF" })).not.toBeInTheDocument();
    await userEvent.click(await screen.findByText("Saved formulations (1)"));
    await userEvent.click(screen.getByRole("button", { name: "Open Old mix" }));
    await screen.findByRole("button", { name: "Download PDF" });
    expect(screen.getByText(/built from the saved version/)).toBeInTheDocument();

    await download("PDF");
    await screen.findByText("Downloaded feedform-report-5.pdf.");
    await download("CSV");
    await screen.findByText("Downloaded feedform-formulation-5.csv.");
    await download("Excel");
    await screen.findByText("Downloaded feedform-formulation-5.xlsx.");
    expect(only(calls, "GET", "/formulations/5/report.pdf")).toHaveLength(1);
    expect(only(calls, "GET", "/formulations/5/export?format=csv")).toHaveLength(1);
    expect(only(calls, "GET", "/formulations/5/export?format=xlsx")).toHaveLength(1);
    expect(saved).toEqual(["feedform-report-5.pdf", "feedform-formulation-5.csv", "feedform-formulation-5.xlsx"]);
  });
});

describe("Optimiser page downloads", () => {
  function show(run: unknown, extra: Record<string, Handler> = {}) {
    const calls = mockApi({
      "GET /ingredients": () => page([ingredientItem(1, "Maize"), ingredientItem(2, "Soya")]),
      "GET /nutrients": () => [nutrient("cp", "Crude protein")],
      "GET /specifications": () =>
        page([{ id: 5, name: "Broiler starter", version: "1", status: "approved", feeding_stage: { id: 1, code: "starter", name: "Starter" } }]),
      "GET /optimisations": () => ({ items: [], total: 0, page: 1, page_size: 10 }),
      "POST /optimisations": () => run,
      "GET /optimisations/7/export": (url) => file(`feedform-run-7.${url.searchParams.get("format")}`)(),
      ...extra,
    });
    routerApp("/optimiser");
    return calls;
  }
  async function runIt() {
    await screen.findAllByRole("option", { name: "Maize" });
    await screen.findByRole("option", { name: /Broiler starter/ });
    await userEvent.selectOptions(screen.getByLabelText("Ingredient 1"), "1");
    await userEvent.selectOptions(screen.getByLabelText(/^Nutritional specification/), "5");
    await userEvent.click(screen.getByRole("button", { name: "Run optimiser" }));
    await screen.findByRole("button", { name: "Download CSV" });
  }

  it("downloads the recorded run as CSV and Excel", async () => {
    const calls = show(run7);
    await runIt();
    await download("CSV");
    await screen.findByText("Downloaded feedform-run-7.csv.");
    await download("Excel");
    await screen.findByText("Downloaded feedform-run-7.xlsx.");
    expect(only(calls, "GET", "/optimisations/7/export?format=csv")).toHaveLength(1);
    expect(only(calls, "GET", "/optimisations/7/export?format=xlsx")).toHaveLength(1);
  });

  it("offers the download for a run with no mix as well", async () => {
    const infeasible = { ...run7, status: "infeasible", result: { ...emptyResult, status: "infeasible", message: "No mix meets every limit." } };
    show(infeasible, { "GET /optimisations/7/export": file("feedform-run-7.csv") });
    await runIt();
    await download("CSV");
    await screen.findByText("Downloaded feedform-run-7.csv.");
  });

  it("shows a refusal and saves nothing", async () => {
    show(run7, { "GET /optimisations/7/export": () => apiError(404, "NOT_FOUND", "Optimisation run not found") });
    await runIt();
    await download("CSV");
    expect(await screen.findByRole("alert")).toHaveTextContent("Optimisation run not found");
    expect(saved).toEqual([]);
  });
});

describe("Sensitivity page downloads", () => {
  const dearer = {
    name: "Soya gone", changes: ["Soya is not available."], warnings: [], result: optimalResult, comparison: null,
    not_compared_reason: "No mix.",
  };
  const analysis = {
    run_id: 7, price_date: "2026-12-01", currency: "MWK", include_transport: false, specification: null,
    nutrients: [{ code: "cp", name: "Crude protein", unit: "pct" }],
    base: { name: "Base", changes: [], warnings: [], result: optimalResult, comparison: null, not_compared_reason: null },
    scenarios: [dearer], warnings: [], notes: [], notice: "Not advice.",
  };
  function show(extra: Record<string, Handler> = {}) {
    const calls = mockApi({
      "GET /optimisations": () => ({ items: [{ id: 7, status: "optimal", batch_size_kg: 100, currency: "MWK", formulation_id: null, created_at: "2026-12-17T08:00:00Z" }], total: 1, page: 1, page_size: 50 }),
      "GET /optimisations/7": () => run7,
      "GET /ingredients": () => page([ingredientItem(1, "Maize"), ingredientItem(2, "Soya")]),
      "GET /nutrients": () => [nutrient("cp", "Crude protein")],
      "POST /sensitivity-analyses": () => analysis,
      "POST /sensitivity-analyses/export": (url) => file(`feedform-sensitivity.${url.searchParams.get("format")}`)(),
      ...extra,
    });
    routerApp("/sensitivity");
    return calls;
  }
  async function analyse() {
    await screen.findByRole("option", { name: /Run 7/ });
    await userEvent.selectOptions(screen.getByLabelText(/^Base run/), "7");
    await screen.findByRole("checkbox", { name: /Soya unavailable/ });
    await userEvent.type(screen.getByLabelText("Scenario name 1"), "Soya gone");
    await userEvent.click(screen.getByRole("checkbox", { name: /Soya unavailable/ }));
    await userEvent.click(screen.getByRole("button", { name: "Run analysis" }));
    await screen.findByRole("button", { name: "Download CSV" });
  }

  it("downloads the analysis that is on screen, with the request that produced it", async () => {
    const calls = show();
    await analyse();
    expect(screen.getByText(/solved again on the data stored now/)).toBeInTheDocument();
    await download("CSV");
    await screen.findByText("Downloaded feedform-sensitivity.csv.");
    await download("Excel");
    await screen.findByText("Downloaded feedform-sensitivity.xlsx.");
    const sent = only(calls, "POST", "/sensitivity-analyses")[0].body;
    expect(sent).toMatchObject({ run_id: 7, scenarios: [{ name: "Soya gone", unavailable_ingredient_ids: [2] }] });
    expect(only(calls, "POST", "/sensitivity-analyses/export?format=csv")[0].body).toEqual(sent);
    expect(only(calls, "POST", "/sensitivity-analyses/export?format=xlsx")[0].body).toEqual(sent);
  });

  it("still downloads the analysis on screen after the inputs are edited", async () => {
    const calls = show();
    await analyse();
    await userEvent.clear(screen.getByLabelText("Scenario name 1"));
    await userEvent.type(screen.getByLabelText("Scenario name 1"), "Renamed");
    expect(screen.getByText(/You have changed the inputs/)).toBeInTheDocument();
    await download("CSV");
    await screen.findByText("Downloaded feedform-sensitivity.csv.");
    expect(only(calls, "POST", "/sensitivity-analyses/export?format=csv")[0].body).toMatchObject({
      scenarios: [{ name: "Soya gone" }],
    });
  });

  it("shows a refusal and saves nothing", async () => {
    show({ "POST /sensitivity-analyses/export": () => apiError(422, "VALIDATION_ERROR", "A scenario must change at least one thing") });
    await analyse();
    await download("CSV");
    expect(await screen.findByRole("alert")).toHaveTextContent("A scenario must change at least one thing");
    expect(saved).toEqual([]);
    await waitFor(() => expect(screen.getByRole("button", { name: "Download CSV" })).toBeEnabled());
  });
});

// ---- a new result must not inherit the last download's message (9G) ----

describe("a new result starts with a clean download row", () => {
  it("Optimiser: a second run does not show the first run's message", async () => {
    let n = 6;
    const calls = mockApi({
      "GET /ingredients": () => page([ingredientItem(1, "Maize"), ingredientItem(2, "Soya")]),
      "GET /nutrients": () => [nutrient("cp", "Crude protein")],
      "GET /specifications": () =>
        page([{ id: 5, name: "Broiler starter", version: "1", status: "approved", feeding_stage: { id: 1, code: "starter", name: "Starter" } }]),
      "GET /optimisations": () => ({ items: [], total: 0, page: 1, page_size: 10 }),
      "POST /optimisations": () => ({ ...run7, id: ++n }),
      "GET /optimisations/7/export": file("feedform-run-7.csv"),
      "GET /optimisations/8/export": () => apiError(404, "NOT_FOUND", "Optimisation run not found"),
    });
    routerApp("/optimiser");
    await screen.findAllByRole("option", { name: "Maize" });
    await screen.findByRole("option", { name: /Broiler starter/ });
    await userEvent.selectOptions(screen.getByLabelText("Ingredient 1"), "1");
    await userEvent.selectOptions(screen.getByLabelText(/^Nutritional specification/), "5");
    await userEvent.click(screen.getByRole("button", { name: "Run optimiser" }));
    await screen.findByRole("button", { name: "Download CSV" });
    await download("CSV");
    await screen.findByText("Downloaded feedform-run-7.csv.");
    await userEvent.click(screen.getByRole("button", { name: "Run optimiser" }));
    await waitFor(() => expect(only(calls, "POST", "/optimisations")).toHaveLength(2));
    await screen.findByRole("button", { name: "Download CSV" });
    expect(screen.queryByText("Downloaded feedform-run-7.csv.")).not.toBeInTheDocument();
    // And an error belongs to the result it happened on.
    await download("CSV");
    await screen.findByRole("alert");
    await userEvent.click(screen.getByRole("button", { name: "Run optimiser" }));
    await waitFor(() => expect(only(calls, "POST", "/optimisations")).toHaveLength(3));
    await waitFor(() => expect(screen.queryByRole("alert")).not.toBeInTheDocument());
  });

  it("What-if: a second analysis does not show the first one's message", async () => {
    const calls = mockApi({
      "GET /optimisations": () => ({ items: [{ id: 7, status: "optimal", batch_size_kg: 100, currency: "MWK", formulation_id: null, created_at: "2026-12-17T08:00:00Z" }], total: 1, page: 1, page_size: 50 }),
      "GET /optimisations/7": () => run7,
      "GET /ingredients": () => page([ingredientItem(1, "Maize"), ingredientItem(2, "Soya")]),
      "GET /nutrients": () => [nutrient("cp", "Crude protein")],
      "POST /sensitivity-analyses": () => ({
        run_id: 7, price_date: "2026-12-01", currency: "MWK", include_transport: false, specification: null,
        nutrients: [{ code: "cp", name: "Crude protein", unit: "pct" }],
        base: { name: "Base", changes: [], warnings: [], result: optimalResult, comparison: null, not_compared_reason: null },
        scenarios: [], warnings: [], notes: [], notice: "Not advice.",
      }),
      "POST /sensitivity-analyses/export": file("feedform-sensitivity.csv"),
    });
    routerApp("/sensitivity");
    await screen.findByRole("option", { name: /Run 7/ });
    await userEvent.selectOptions(screen.getByLabelText(/^Base run/), "7");
    await screen.findByRole("checkbox", { name: /Soya unavailable/ });
    await userEvent.type(screen.getByLabelText("Scenario name 1"), "Soya gone");
    await userEvent.click(screen.getByRole("checkbox", { name: /Soya unavailable/ }));
    await userEvent.click(screen.getByRole("button", { name: "Run analysis" }));
    await screen.findByRole("button", { name: "Download CSV" });
    await download("CSV");
    await screen.findByText("Downloaded feedform-sensitivity.csv.");
    await userEvent.click(screen.getByRole("button", { name: "Run analysis" }));
    await waitFor(() => expect(only(calls, "POST", "/sensitivity-analyses")).toHaveLength(2));
    await screen.findByRole("button", { name: "Download CSV" });
    expect(screen.queryByText("Downloaded feedform-sensitivity.csv.")).not.toBeInTheDocument();
  });

  it("Formulation: opening another saved formulation does not show the first one's message", async () => {
    const row = (id: number, name: string) => ({ id, name, batch_size_kg: 100, adequacy_status: "fails", currency: "MWK", total_cost: null, cost_per_kg: "710.00", updated_at: "2026-01-02T10:00:00Z" });
    mockApi({
      "GET /formulations": () => page([row(5, "Old mix"), row(6, "Newer mix")]),
      "GET /formulations/5": () => ({ ...row(5, "Old mix"), ingredients: [{ ingredient_id: 1, name: "Maize", quantity_kg: 100 }], nutrients: [{ nutrient_code: "cp", minimum: 20, maximum: null }] }),
      "GET /formulations/6": () => ({ ...row(6, "Newer mix"), ingredients: [{ ingredient_id: 1, name: "Maize", quantity_kg: 100 }], nutrients: [{ nutrient_code: "cp", minimum: 20, maximum: null }] }),
      "GET /formulations/5/report.pdf": file("feedform-report-5.pdf", "application/pdf"),
      "GET /ingredients": () => page([{ id: 1, name: "Maize" }]),
      "GET /nutrients": () => [nutrient("cp", "Crude protein")],
      "GET /specifications": () => page([]),
    });
    routerApp("/formulation");
    await screen.findAllByRole("option", { name: "Maize" });
    await userEvent.click(await screen.findByText("Saved formulations (2)"));
    await userEvent.click(screen.getByRole("button", { name: "Open Old mix" }));
    await screen.findByRole("button", { name: "Download PDF" });
    await download("PDF");
    await screen.findByText("Downloaded feedform-report-5.pdf.");
    await userEvent.click(screen.getByRole("button", { name: "Open Newer mix" }));
    await waitFor(() => expect(screen.queryByText("Downloaded feedform-report-5.pdf.")).not.toBeInTheDocument());
  });

  it("Compare: comparing again does not show the previous message", async () => {
    const entry = (id: number) => ({
      id, name: `Mix ${id}`, method: "manual", adequacy_status: "meets", specification_name: "Test spec", feeding_stage: "Starter",
      batch_size_kg: 100, currency: "MWK", price_date: "2026-06-01", transport_included: false, total_cost: "71000.00",
      cost_per_kg: "710.00", cost_per_50kg: "35500.00", cost_per_100kg: "71000.00", rank: id, difference_per_kg: "0.00", difference_pct: 0, issues: [],
    });
    const summary = (id: number) => ({ id, name: `Mix ${id}`, specification_id: 1, specification_name: "Test spec", feeding_stage: "Starter", batch_size_kg: 100, adequacy_status: "meets", currency: "MWK", total_cost: "71000.00", cost_per_kg: "710.00", updated_at: "2026-01-01T00:00:00Z" });
    const calls = mockApi({
      "GET /formulations": () => page([summary(1), summary(2)]),
      "POST /comparisons": () => ({ formulations: [entry(1), entry(2)], cheapest_formulation_id: 1, ingredients: [], nutrients: [], notes: [], notice: "Saved figures only." }),
      "POST /comparisons/export": file("feedform-comparison.csv"),
    });
    routerApp("/compare");
    await screen.findByLabelText(/Mix 1/);
    await userEvent.click(screen.getByLabelText(/Mix 1/));
    await userEvent.click(screen.getByLabelText(/Mix 2/));
    await userEvent.click(screen.getByRole("button", { name: "Compare" }));
    await screen.findByRole("button", { name: "Download CSV" });
    await download("CSV");
    await screen.findByText("Downloaded feedform-comparison.csv.");
    await userEvent.click(screen.getByRole("button", { name: "Compare" }));
    await waitFor(() => expect(only(calls, "POST", "/comparisons")).toHaveLength(2));
    await screen.findByRole("button", { name: "Download CSV" });
    expect(screen.queryByText("Downloaded feedform-comparison.csv.")).not.toBeInTheDocument();
  });
});
