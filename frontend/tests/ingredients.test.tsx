import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "../src/App";
import { apiError, category, mockApi, nutrient, source, SignedInAs } from "./helpers";

afterEach(() => vi.unstubAllGlobals());

const summary = (over: Record<string, unknown> = {}) => ({
  id: 1,
  name: "Test maize",
  category,
  availability_status: "available",
  is_active: true,
  default_min_inclusion_pct: null,
  default_max_inclusion_pct: null,
  cp: null,
  me_poultry: null,
  missing_core_count: 13,
  updated_at: "2026-01-01T00:00:00Z",
  ...over,
});

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <SignedInAs><App /></SignedInAs>
    </MemoryRouter>,
  );
}

const page = (items: unknown[]) => ({ items, page: 1, page_size: 25, total: items.length });

describe("ingredient list", () => {
  it("shows missing values as missing, never as zero, and flags incomplete data", async () => {
    mockApi({
      "GET /ingredient-categories": () => [category],
      "GET /ingredients": () =>
        page([
          summary(),
          summary({ id: 2, name: "Test soya", cp: 44, me_poultry: 2500, missing_core_count: 0 }),
        ]),
    });
    renderAt("/ingredients");
    const maize = (await screen.findByText("Test maize")).closest("tr")!;
    expect(within(maize).getAllByText("Missing")).toHaveLength(2);
    expect(within(maize).getByText("13 missing")).toBeInTheDocument();
    expect(within(maize).queryByText(/^0 %/)).not.toBeInTheDocument();
    const soya = screen.getByText("Test soya").closest("tr")!;
    expect(within(soya).getByText("44 %")).toBeInTheDocument();
    expect(within(soya).getByText("2,500 kcal/kg")).toBeInTheDocument();
    expect(within(soya).getByText("Complete")).toBeInTheDocument();
  });

  it("sends the search term to the API", async () => {
    const calls = mockApi({
      "GET /ingredient-categories": () => [category],
      "GET /ingredients": () => page([]),
    });
    renderAt("/ingredients");
    await userEvent.type(await screen.findByLabelText("Search by name"), "soya");
    await userEvent.click(screen.getByRole("button", { name: "Search" }));
    await screen.findByText(/No ingredients found/);
    expect(calls.some((c) => c.path.includes("q=soya"))).toBe(true);
  });

  it("shows API errors", async () => {
    mockApi({
      "GET /ingredient-categories": () => [category],
      "GET /ingredients": () => apiError(500, "INTERNAL_ERROR", "An unexpected error occurred"),
    });
    renderAt("/ingredients");
    expect(await screen.findByRole("alert")).toHaveTextContent("An unexpected error occurred");
  });
});

const detail = (over: Record<string, unknown> = {}) => ({
  id: 7,
  name: "Test grain",
  category,
  description: null,
  availability_status: "available",
  is_active: true,
  default_min_inclusion_pct: null,
  default_max_inclusion_pct: null,
  max_inclusion_rationale: null,
  quality_notes: null,
  created_at: "2026-01-01T00:00:00Z",
  updated_at: "2026-01-01T00:00:00Z",
  missing_core_nutrients: ["cp", "fat"],
  core_complete: false,
  nutrients: [
    {
      nutrient: nutrient("cp", "Crude protein"),
      status: "ok",
      selected: {
        id: 11,
        nutrient: nutrient("cp", "Crude protein"),
        species_id: null,
        value: 9.5,
        data_source: source({ id: 1, title: "Lab report A", source_type: "laboratory", lab_name: "L" }),
        verification_status: "verified",
        analysis_date: "2025-02-03",
        is_selected: true,
        notes: null,
      },
      alternatives: [
        {
          id: 12,
          nutrient: nutrient("cp", "Crude protein"),
          species_id: null,
          value: 8,
          data_source: source({ id: 2, title: "Old table", source_type: "published_reference", publication_year: 2001 }),
          verification_status: "unverified",
          analysis_date: null,
          is_selected: false,
          notes: null,
        },
      ],
    },
    { nutrient: nutrient("fat", "Crude fat (ether extract)"), status: "missing", selected: null, alternatives: [] },
  ],
  ...over,
});

const detailRoutes = (d = detail()) => ({
  "GET /ingredients/7": () => d,
  "GET /ingredient-categories": () => [category],
  "GET /nutrients": () => [nutrient("cp", "Crude protein"), nutrient("fat", "Crude fat (ether extract)")],
  "GET /ingredients/7/prices": () => [],
  "GET /currencies": () => [{ code: "MWK", name: "Malawian kwacha", symbol: "MK", minor_units: 2 }],
});

describe("ingredient detail", () => {
  it("shows provenance for the used value and a clear missing-data state", async () => {
    mockApi(detailRoutes());
    renderAt("/ingredients/7");
    const cp = await screen.findByTestId("nutrient-cp");
    expect(within(cp).getByText("9.5 %")).toBeInTheDocument();
    expect(within(cp).getByText("Laboratory-verified")).toBeInTheDocument();
    expect(within(cp).getByText("Used in calculations")).toBeInTheDocument();
    expect(within(cp).getByText(/analysed 2025-02-03/)).toBeInTheDocument();
    expect(within(cp).getByText("1 other value")).toBeInTheDocument();

    const fat = screen.getByTestId("nutrient-fat");
    expect(within(fat).getByText("Missing data")).toBeInTheDocument();
    expect(within(fat).queryByText(/%/)).not.toBeInTheDocument();
    expect(screen.getByText(/Missing data is never treated as zero/)).toBeInTheDocument();
  });

  it("requires typing the ingredient name before permanent deletion", async () => {
    const calls = mockApi({ ...detailRoutes(), "DELETE /ingredients/7": () => undefined, "GET /ingredients": () => page([]) });
    renderAt("/ingredients/7");
    await screen.findByText("Manage");
    await userEvent.click(screen.getByRole("button", { name: "Delete permanently" }));
    const confirm = screen.getByRole("button", { name: "Delete permanently", hidden: false, description: undefined });
    expect(confirm).toBeDisabled();
    await userEvent.type(screen.getByLabelText(/Type “Test grain” to confirm/), "Test grain");
    expect(confirm).toBeEnabled();
    await userEvent.click(confirm);
    expect(calls.some((c) => c.method === "DELETE" && c.path.includes("confirm=true"))).toBe(true);
  });

  it("shows the server's reason when a delete is blocked", async () => {
    mockApi({
      ...detailRoutes(),
      "DELETE /ingredients/7": () => apiError(409, "CONFLICT", "Ingredient is in use", [{ field: "usage", issue: "formulations: 2" }]),
    });
    renderAt("/ingredients/7");
    await screen.findByText("Manage");
    await userEvent.click(screen.getByRole("button", { name: "Delete permanently" }));
    await userEvent.type(screen.getByLabelText(/to confirm/), "Test grain");
    await userEvent.click(screen.getAllByRole("button", { name: "Delete permanently" })[0]!);
    expect(await screen.findByRole("alert")).toHaveTextContent("formulations: 2");
  });
});

describe("add value form", () => {
  const routes = (extra: Record<string, () => unknown> = {}) => ({
    ...detailRoutes(),
    "GET /data-sources": () => page([
      source({ id: 1, title: "My estimate", source_type: "user_estimate" }),
      source({ id: 2, title: "Lab one", source_type: "laboratory", lab_name: "L" }),
      source({ id: 3, title: "Supplier sheet", source_type: "supplier_provided" }),
    ]),
    ...extra,
  });

  async function openForm() {
    renderAt("/ingredients/7");
    const fat = await screen.findByTestId("nutrient-fat");
    await userEvent.click(within(fat).getByRole("button", { name: "Add value" }));
    return screen.findByRole("form", { name: "Nutrient value" });
  }

  it("limits verification status to what the source type allows", async () => {
    mockApi(routes());
    const form = await openForm();
    const src = within(form).getByLabelText(/Data source/);
    await userEvent.selectOptions(src, "1");
    let status = within(form).getByLabelText(/Verification status/) as HTMLSelectElement;
    expect([...status.options].map((o) => o.text)).toEqual(["Estimated"]);
    await userEvent.selectOptions(src, "3");
    status = within(form).getByLabelText(/Verification status/) as HTMLSelectElement;
    expect([...status.options].map((o) => o.text)).toEqual(["Unverified"]);
    await userEvent.selectOptions(src, "2");
    status = within(form).getByLabelText(/Verification status/) as HTMLSelectElement;
    expect([...status.options].map((o) => o.text)).toEqual(["Unverified", "Verified"]);
    expect(within(form).getByLabelText(/Analysis date/)).toBeRequired();
  });

  it("does not submit an invalid value", async () => {
    const calls = mockApi(routes());
    const form = await openForm();
    await userEvent.type(within(form).getByLabelText(/^Value/), "abc");
    await userEvent.selectOptions(within(form).getByLabelText(/Data source/), "1");
    await userEvent.click(within(form).getByRole("button", { name: "Save value" }));
    expect(await within(form).findByRole("alert")).toHaveTextContent(/stays 'missing'/);
    expect(calls.filter((c) => c.method === "POST")).toHaveLength(0);
  });

  it("will not submit without a value (the browser blocks an empty required field)", async () => {
    const calls = mockApi(routes());
    const form = await openForm();
    expect(within(form).getByLabelText(/^Value/)).toBeRequired();
    await userEvent.click(within(form).getByRole("button", { name: "Save value" }));
    expect(calls.filter((c) => c.method === "POST")).toHaveLength(0);
  });

  it("posts the value with its source and status", async () => {
    const calls = mockApi(routes({ "POST /ingredients/7/nutrient-values": () => ({}) }));
    const form = await openForm();
    await userEvent.type(within(form).getByLabelText(/^Value/), "4.5");
    await userEvent.selectOptions(within(form).getByLabelText(/Data source/), "1");
    await userEvent.click(within(form).getByRole("button", { name: "Save value" }));
    const post = calls.find((c) => c.method === "POST" && c.path.endsWith("/nutrient-values"));
    expect(post?.body).toMatchObject({
      nutrient_code: "fat",
      value: 4.5,
      data_source_id: 1,
      verification_status: "estimated",
      select: true,
    });
  });
});
