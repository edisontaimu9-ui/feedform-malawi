/**
 * Phase 10B2e: what each role sees. The server is what refuses a change from a viewer (checked
 * for every route in backend/tests/integration/test_access_10b2c.py); these tests check that the
 * screens do not offer what the server would refuse, and that nothing a role may do is hidden.
 */
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "../src/App";
import type { Role } from "../src/types/api";
import { category, mockApi, nutrient, source, SignedInAs, type Handler } from "./helpers";

afterEach(() => vi.unstubAllGlobals());

const page = (items: unknown[]) => ({ items, page: 1, page_size: 50, total: items.length });

function renderAs(role: Role, path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <SignedInAs role={role}>
        <App />
      </SignedInAs>
    </MemoryRouter>,
  );
}

const CHANGERS: Role[] = ["nutritionist", "admin"];
const ALL: Role[] = ["viewer", "nutritionist", "admin"];

// ------------------------------------------------------------------------------ navigation

describe("the menu", () => {
  const ADMIN_ONLY = ["Users", "Audit trail"];

  it.each(ALL)("%s: shows Users and Audit trail only to an administrator", (role) => {
    mockApi({ "GET /meta/version": () => ({}), "GET /health/ready": () => ({}) });
    renderAs(role, "/");
    const nav = screen.getByRole("navigation", { name: "Main" });
    for (const label of ADMIN_ONLY) {
      const found = nav.querySelector(`a[href="${label === "Users" ? "/users" : "/audit"}"]`);
      expect(found !== null, `${label} for ${role}`).toBe(role === "admin");
    }
    // Everything else is there for everybody.
    expect(nav.querySelector('a[href="/ingredients"]')).not.toBeNull();
    expect(nav.querySelector('a[href="/optimiser"]')).not.toBeNull();
  });

  it.each(ALL)("%s: names the person and their role in the top bar", (role) => {
    mockApi({ "GET /meta/version": () => ({}), "GET /health/ready": () => ({}) });
    renderAs(role, "/");
    expect(screen.getByText(`Test ${role}`)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Sign out" })).toBeInTheDocument();
  });
});

describe("the dashboard", () => {
  const status = { "GET /meta/version": () => ({ version: "0.1.0", environment: "test" }), "GET /health/ready": () => ({ database: "ok", schema_revision: "0009" }) };

  it.each(["viewer", "nutritionist"] as Role[])("%s: sees a welcome and no system status, and never asks for it", (role) => {
    const calls = mockApi(status);
    renderAs(role, "/");
    expect(screen.getByRole("heading", { name: `Welcome, Test ${role}` })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "System status" })).not.toBeInTheDocument();
    expect(screen.queryByText("Schema revision")).not.toBeInTheDocument();
    expect(calls.filter((c) => c.path.startsWith("/meta") || c.path.startsWith("/health"))).toEqual([]);
  });

  it("admin: sees the system status", async () => {
    mockApi(status);
    renderAs("admin", "/");
    expect(await screen.findByRole("heading", { name: "System status" })).toBeInTheDocument();
    expect(await screen.findByText("0009")).toBeInTheDocument();
  });

  it.each(ALL)("%s: links only to pages the role can use", (role) => {
    mockApi(status);
    renderAs(role, "/");
    const where = screen.getByRole("heading", { name: "Where to go" }).closest("section")!;
    const hrefs = Array.from(where.querySelectorAll("a")).map((a) => a.getAttribute("href"));
    expect(hrefs).toContain("/ingredients");
    expect(hrefs).toContain("/reports");
    expect(hrefs.includes("/users"), `Users for ${role}`).toBe(role === "admin");
    expect(hrefs.includes("/audit"), `Audit for ${role}`).toBe(role === "admin");
  });
});

describe("pages that need a role", () => {
  const cases: [string, Role, boolean][] = [
    ["/users", "viewer", false],
    ["/users", "nutritionist", false],
    ["/users", "admin", true],
    ["/users/5", "nutritionist", false],
    ["/audit", "viewer", false],
    ["/audit", "nutritionist", false],
    ["/audit", "admin", true],
    ["/ingredients/new", "viewer", false],
    ["/ingredients/new", "nutritionist", true],
    ["/ingredients/import", "viewer", false],
    ["/ingredients/import", "nutritionist", true],
  ];
  it.each(cases)("%s as %s: allowed = %s", async (path, role, allowed) => {
    mockApi({
      "GET /users": () => page([]),
      "GET /audit-events": () => page([]),
      "GET /ingredient-categories": () => [category],
      "GET /currencies": () => [],
    });
    renderAs(role, path);
    if (allowed) {
      expect(screen.queryByRole("heading", { name: "No access" })).not.toBeInTheDocument();
    } else {
      expect(await screen.findByRole("heading", { name: "No access" })).toBeInTheDocument();
      expect(screen.getByText(/Ask an administrator if you need it/)).toBeInTheDocument();
    }
  });

  it("names the role that is needed and the one the person has", () => {
    renderAs("viewer", "/users");
    expect(screen.getByText(/needs the Administrator role; you are signed in as Viewer/)).toBeInTheDocument();
  });

  it("never asks the server for what a refused page would have shown", () => {
    const calls = mockApi({ "GET /users": () => page([]), "GET /audit-events": () => page([]) });
    renderAs("viewer", "/users");
    renderAs("nutritionist", "/audit");
    expect(calls.filter((c) => c.path.startsWith("/users") || c.path.startsWith("/audit"))).toEqual([]);
  });
});

// -------------------------------------------------------------------------- list screens

const supplier = { id: 1, name: "Test supplier", contact_person: null, phone: null, email: null, address: null, district: "Zomba", notes: null, is_active: true };

describe("suppliers", () => {
  it.each(ALL)("%s", async (role) => {
    mockApi({ "GET /suppliers": () => page([supplier]) });
    renderAs(role, "/suppliers");
    await screen.findByText("Test supplier");
    const mayChange = CHANGERS.includes(role);
    for (const name of ["Add supplier", "Edit", "Deactivate", "Delete"]) {
      expect(screen.queryByRole("button", { name }) !== null, `${name} for ${role}`).toBe(mayChange);
    }
  });
});

describe("data sources", () => {
  it.each(ALL)("%s", async (role) => {
    mockApi({ "GET /data-sources": () => page([source({ id: 3, title: "Lab report" })]) });
    renderAs(role, "/data-sources");
    await screen.findByText("Lab report");
    const mayChange = CHANGERS.includes(role);
    for (const name of ["Add data source", "Edit", "Delete"]) {
      expect(screen.queryByRole("button", { name }) !== null, `${name} for ${role}`).toBe(mayChange);
    }
  });
});

describe("ingredient list", () => {
  const row = {
    id: 1,
    name: "Test maize",
    category,
    availability_status: "available",
    is_active: true,
    default_min_inclusion_pct: null,
    default_max_inclusion_pct: null,
    cp: null,
    me_poultry: null,
    missing_core_count: 1,
    updated_at: "2026-01-01T00:00:00Z",
  };
  it.each(ALL)("%s", async (role) => {
    mockApi({ "GET /ingredient-categories": () => [category], "GET /ingredients": () => page([row]) });
    renderAs(role, "/ingredients");
    await screen.findByText("Test maize");
    const mayChange = CHANGERS.includes(role);
    expect(screen.queryByRole("link", { name: "Add ingredient" }) !== null).toBe(mayChange);
    // Everybody may export, so the link stays, named for what the person can do there.
    expect(screen.getByRole("link", { name: mayChange ? "Import / export" : "Export" })).toBeInTheDocument();
  });

  it("does not suggest adding or importing to a viewer who finds nothing", async () => {
    mockApi({ "GET /ingredient-categories": () => [category], "GET /ingredients": () => page([]) });
    renderAs("viewer", "/ingredients");
    expect(await screen.findByText(/No ingredients found/)).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Add one" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /import a CSV/ })).not.toBeInTheDocument();
  });

  it("does suggest it to a nutritionist", async () => {
    mockApi({ "GET /ingredient-categories": () => [category], "GET /ingredients": () => page([]) });
    renderAs("nutritionist", "/ingredients");
    expect(await screen.findByRole("link", { name: "Add one" })).toBeInTheDocument();
  });
});

// ------------------------------------------------------------------------- one ingredient

const value = (id: number, v: number, selected: boolean) => ({
  id,
  nutrient: nutrient("cp", "Crude protein"),
  species_id: null,
  value: v,
  data_source: source({ id, title: `Source ${id}` }),
  verification_status: "unverified",
  analysis_date: null,
  is_selected: selected,
  notes: null,
});
const ingredient = {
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
  missing_core_nutrients: ["fat"],
  core_complete: false,
  nutrients: [
    { nutrient: nutrient("cp", "Crude protein"), status: "ok", selected: value(11, 9.5, true), alternatives: [value(12, 8, false)] },
    { nutrient: nutrient("fat", "Crude fat"), status: "missing", selected: null, alternatives: [] },
  ],
};
const price = {
  id: 3,
  ingredient_id: 7,
  supplier: { id: 1, name: "Test supplier" },
  price_per_kg: "1500",
  currency_code: "MWK",
  transport_cost_per_kg: "0",
  min_order_kg: null,
  available_quantity_kg: null,
  availability_status: "available",
  effective_from: "2020-01-01",
  effective_to: null,
  notes: null,
};
const ingredientRoutes: Record<string, Handler> = {
  "GET /ingredients/7": () => ingredient,
  "GET /ingredient-categories": () => [category],
  "GET /nutrients": () => [nutrient("cp", "Crude protein"), nutrient("fat", "Crude fat")],
  "GET /ingredients/7/prices": () => [price],
  "GET /ingredients/7/price-comparison": () => ({
    ingredient_id: 7,
    ingredient_name: "Test grain",
    price_date: "2026-12-20",
    currency_code: "MWK",
    include_transport: false,
    quantity_kg: null,
    rows: [],
    cheapest_supplier_id: null,
    cheapest_without_transport_supplier_id: null,
    cheapest_with_transport_supplier_id: null,
    transport_changes_cheapest: false,
    other_currency_prices: 0,
    notes: [],
  }),
  "GET /currencies": () => [{ code: "MWK", name: "Malawian kwacha", symbol: "MK", minor_units: 2 }],
};

describe("one ingredient", () => {
  it.each(ALL)("%s", async (role) => {
    mockApi(ingredientRoutes);
    renderAs(role, "/ingredients/7");
    await screen.findByTestId("nutrient-cp");
    await screen.findByText("MWK 1,500.00");
    const mayChange = CHANGERS.includes(role);
    const present = (name: string | RegExp) => screen.queryAllByRole("button", { name }).length > 0;

    // Everybody reads the values and the prices.
    expect(screen.getByText("9.5 %")).toBeInTheDocument();
    expect(screen.getByText("Used in calculations")).toBeInTheDocument();

    for (const name of [
      "Edit",
      "Add value",
      "Use this value",
      "Delete",
      "Add / update price",
      "Fix mistake",
      "Deactivate",
      "Delete permanently",
    ]) {
      expect(present(name), `${name} for ${role}`).toBe(mayChange);
    }
    expect(screen.queryByRole("heading", { name: "Manage" }) !== null).toBe(mayChange);
  });
});

// ------------------------------------------------------------------------ specifications

const spec = {
  id: 7,
  name: "Test starter",
  version: "1",
  feeding_stage: { id: 1, code: "starter", name: "Starter" },
  breed_or_strain: null,
  source: { id: 1, title: "My estimate", source_type: "user_estimate", publisher: null, publication_year: 2020, edition: null },
  publication_year: 2020,
  status: "draft",
  is_user_edited: false,
  requirement_count: 1,
  digestible_basis: null,
  created_at: "2026-01-01T00:00:00Z",
  updated_at: "2026-01-01T00:00:00Z",
};
const requirement = { nutrient_code: "cp", nutrient_name: "Crude protein", unit: "pct", basis: "not_applicable", minimum: 20, target: null, maximum: null, notes: null };
const specRoutes: Record<string, Handler> = {
  "GET /feeding-stages": () => [{ id: 1, code: "starter", name: "Starter", sort_order: 1 }],
  "GET /data-sources": () => page([source()]),
  "GET /nutrients": () => [nutrient("cp", "Crude protein")],
  "GET /specifications": () => page([spec]),
  "GET /specifications/7": () => ({ ...spec, notes: null, requirements: [requirement] }),
};

describe("specifications", () => {
  it.each(ALL)("%s: the list", async (role) => {
    mockApi(specRoutes);
    renderAs(role, "/specifications");
    await screen.findByText("Test starter");
    const mayChange = CHANGERS.includes(role);
    expect(screen.queryByRole("button", { name: "New specification" }) !== null).toBe(mayChange);
    expect(screen.queryByRole("button", { name: "Copy Test starter" }) !== null).toBe(mayChange);
    expect(screen.queryByRole("button", { name: "Delete" }) !== null).toBe(mayChange);
    // Everybody can open one; a viewer is told it is only for looking.
    expect(screen.getByRole("button", { name: "Open Test starter" })).toHaveTextContent(mayChange ? "Open" : "View");
  });

  it.each(ALL)("%s: an open specification", async (role) => {
    mockApi(specRoutes);
    renderAs(role, "/specifications");
    screen.getByRole("heading", { name: "Specifications" });
    (await screen.findByRole("button", { name: "Open Test starter" })).click();
    await screen.findByRole("region", { name: "Edit Test starter" });
    await screen.findByText(/Crude protein \(%\)/);
    const mayChange = CHANGERS.includes(role);
    for (const name of ["Approve", "Archive", "Add requirement", "Edit Crude protein", "Remove Crude protein", "Save details"]) {
      expect(screen.queryByRole("button", { name }) !== null, `${name} for ${role}`).toBe(mayChange);
    }
    // The requirement itself is there for everybody to read, and a viewer cannot type over the details.
    expect(screen.getByText("20")).toBeInTheDocument();
    const nameBox = screen.getByRole("textbox", { name: /^Name/ });
    if (mayChange) expect(nameBox).toBeEnabled();
    else expect(nameBox).toBeDisabled();
    // A viewer is not told the specification is archived, because it is not.
    expect(screen.queryByText(/archived specification is read-only/)).not.toBeInTheDocument();
  });
});

// --------------------------------------------------- calculators and the optimiser

describe("the optimiser", () => {
  const routes: Record<string, Handler> = {
    "GET /ingredients": () => page([]),
    "GET /specifications": () => page([]),
    "GET /optimisations": () => page([]),
    "GET /nutrients": () => [],
    "GET /currencies": () => [],
    "GET /settings": () => ({ default_currency_code: "MWK", decimal_places: 2 }),
  };

  it.each(ALL)("%s", async (role) => {
    mockApi(routes);
    renderAs(role, "/optimiser");
    await screen.findByRole("heading", { name: "Optimiser" });
    const mayChange = CHANGERS.includes(role);
    expect(screen.queryByRole("button", { name: /Run optimiser|Optimising/ }) !== null).toBe(mayChange);
    expect(screen.queryByText(/running it needs the Nutritionist role/) !== null).toBe(!mayChange);
  });
});

describe("the formulation page", () => {
  const routes: Record<string, Handler> = {
    "GET /ingredients": () => page([]),
    "GET /specifications": () => page([]),
    "GET /formulations": () => page([]),
    "GET /nutrients": () => [],
    "GET /currencies": () => [],
    "GET /settings": () => ({ default_currency_code: "MWK", decimal_places: 2 }),
  };

  it.each(ALL)("%s: the calculator is for everybody, saving for those who may change data", async (role) => {
    mockApi(routes);
    renderAs(role, "/formulation");
    await screen.findByRole("heading", { name: "Formulation" });
    const mayChange = CHANGERS.includes(role);
    expect(screen.queryByRole("region", { name: "Save" }) !== null).toBe(mayChange);
    expect(screen.queryByRole("button", { name: "Save" }) !== null).toBe(mayChange);
    // Adding rows to the calculator stores nothing, so every role has it.
    expect(screen.getByRole("button", { name: "Add target" })).toBeInTheDocument();
  });
});
