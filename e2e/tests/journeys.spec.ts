// The main jobs of the app, done through the screen the way a person does them, then checked
// against what the server really holds. Ingredient values and prices are invented (global-setup.ts):
// maize 9 % protein at 500, soya 46 % at 1,200 (MWK per kg), so 70 kg + 30 kg costs 71,000 and
// is 20.1 % protein.
import { readFileSync } from "node:fs";
import { test, expect, type Page } from "@playwright/test";
import { control, ready, state } from "../support";

test.use({ storageState: state("nutritionist") });

const stamp = () => `E2E ${Date.now()}`;
const created: { formulations: number[]; ingredients: number[] } = { formulations: [], ingredients: [] };

test.afterAll(async ({ playwright, baseURL }) => {
  const api = await playwright.request.newContext({
    baseURL,
    storageState: state("admin"),
    extraHTTPHeaders: { "X-FeedForm-Client": "1" },
  });
  for (const id of created.formulations) await api.delete(`/api/v1/formulations/${id}`);
  for (const id of created.ingredients) await api.delete(`/api/v1/ingredients/${id}?confirm=true`);
  await api.dispose();
});

async function pick(page: Page, label: string, option: string) {
  await control(page, label).selectOption({ label: option });
}

async function fillMix(page: Page) {
  await page.goto("/formulation");
  await ready(page);
  await pick(page, "Ingredient 1", "E2E Maize");
  await control(page, "Quantity 1 (kg)").fill("70");
  await page.getByRole("button", { name: "Add ingredient" }).click();
  await pick(page, "Ingredient 2", "E2E Soya meal");
  await control(page, "Quantity 2 (kg)").fill("30");
}

async function addProteinTarget(page: Page, minimum: string) {
  await page.getByRole("button", { name: "Add target" }).click();
  await control(page, "Nutrient 1").selectOption({ label: "Crude protein (%)" });
  await control(page, "Minimum 1").fill(minimum);
}

test("formulation: the analysis shows the right cost and protein", async ({ page }) => {
  await fillMix(page);
  await addProteinTarget(page, "20");
  const result = page.getByRole("heading", { name: "Ingredients and cost" }).locator("..");
  await expect(result).toContainText(/71,?000/);
  await expect(result).toContainText(/710(\.00)?\b/);
  const checks = page.getByRole("list", { name: "Target checks" });
  await expect(checks).toContainText("Crude protein");
  await expect(checks).toContainText("Meets requirement");
  await expect(checks).toContainText("20.1");
  await expect(page.getByText("Meets the targets set")).toBeVisible();
});

test("formulation: a target that is missed is shown as missed", async ({ page }) => {
  await fillMix(page);
  await addProteinTarget(page, "25");
  const checks = page.getByRole("list", { name: "Target checks" });
  await expect(checks).toContainText("Below requirement");
  await expect(checks).toContainText(/short by 4\.9/); // 25 - 20.1
  await expect(page.getByText("Meets the targets set")).toHaveCount(0);
});

test("formulation: quantities that do not add up to the batch cannot be saved", async ({ page }) => {
  await fillMix(page);
  await control(page, "Quantity 2 (kg)").fill("20");
  await control(page, "Formulation name").fill(stamp());
  await expect(page.getByRole("button", { name: "Save", exact: true })).toBeDisabled();
});

test("formulation: save, reload, open again, and download the report in three formats", async ({ page, request }) => {
  const name = stamp();
  await fillMix(page);
  await addProteinTarget(page, "20");
  await control(page, "Formulation name").fill(name);
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await expect(page.getByRole("status").filter({ hasText: `Saved “${name}”` })).toBeVisible();

  // What the server holds is what the screen showed.
  const list = await (await request.get("/api/v1/formulations?page_size=200")).json();
  const saved = list.items.find((f: { name: string }) => f.name === name);
  expect(saved).toBeTruthy();
  created.formulations.push(saved.id);
  expect(Number(saved.total_cost)).toBeCloseTo(71000, 2);
  expect(Number(saved.cost_per_kg)).toBeCloseTo(710, 2);
  expect(saved.adequacy_status).toBe("meets");

  // After a reload it is still there and opens with the same quantities.
  await page.reload();
  await ready(page);
  await page.getByText(/Saved formulations \(/).click();
  await page.getByRole("listitem").filter({ hasText: name }).getByRole("button", { name: "Open" }).click();
  await expect(control(page, "Quantity 1 (kg)")).toHaveValue("70");
  await expect(control(page, "Quantity 2 (kg)")).toHaveValue("30");

  // The three downloads are real files with the right content.
  const get = async (button: string) => {
    const [download] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: button }).click()]);
    const path = await download.path();
    return { file: download.suggestedFilename(), bytes: readFileSync(path) };
  };
  const csv = await get("Download CSV");
  expect(csv.file).toMatch(/\.csv$/);
  expect(csv.bytes.toString("utf8")).toContain("E2E Maize");
  expect(csv.bytes.toString("utf8")).toContain("E2E Soya meal");
  const xlsx = await get("Download Excel");
  expect(xlsx.file).toMatch(/\.xlsx$/);
  expect(xlsx.bytes.subarray(0, 2).toString()).toBe("PK");
  const pdf = await get("Download PDF");
  expect(pdf.file).toMatch(/\.pdf$/);
  expect(pdf.bytes.subarray(0, 5).toString()).toBe("%PDF-");
  expect(pdf.bytes.length).toBeGreaterThan(1500);
});

test("optimiser: finds the cheapest mix, which can be saved and downloaded", async ({ page, request }) => {
  await page.goto("/optimiser");
  await ready(page);
  await page.getByRole("button", { name: "Add all available ingredients" }).click();
  await page.getByRole("button", { name: "Add target" }).click();
  await control(page, "Nutrient 1").selectOption({ label: "Crude protein (%)" });
  await control(page, "Minimum 1").fill("20");
  await page.getByRole("button", { name: "Run optimiser" }).click();

  const result = page.getByRole("heading", { name: "Ingredients and cost" }).locator("..");
  await expect(result).toBeVisible();
  const status = await (await request.get("/api/v1/optimisations?page_size=1")).json();
  const run = await (await request.get(`/api/v1/optimisations/${status.items[0].id}`)).json();
  expect(run.status).toBe("optimal");
  const quantities = run.result.ingredients.map((i: { quantity_kg: string }) => Number(i.quantity_kg));
  expect(quantities.reduce((a: number, b: number) => a + b, 0)).toBeCloseTo(100, 3);
  expect(Number(run.result.nutrients.cp)).toBeGreaterThanOrEqual(20);
  // Every ingredient the run used is on the screen, with its cost.
  for (const i of run.result.ingredients.filter((x: { quantity_kg: string }) => Number(x.quantity_kg) > 0)) {
    await expect(result).toContainText(i.name);
  }
  await expect(result).toContainText(/Total/);

  const name = stamp();
  await control(page, "Formulation name").fill(name);
  await page.getByRole("button", { name: "Save as formulation" }).click();
  await expect(page.getByRole("status").filter({ hasText: name })).toBeVisible();
  const after = await (await request.get(`/api/v1/optimisations/${run.id}`)).json();
  expect(after.formulation_id).not.toBeNull();
  created.formulations.push(after.formulation_id);
  const saved = await (await request.get(`/api/v1/formulations/${after.formulation_id}`)).json();
  expect(saved.method).toBe("optimised");
  expect(Number(saved.total_cost)).toBeCloseTo(Number(run.result.total_cost), 1);

  const [download] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "Download CSV" }).click()]);
  expect(readFileSync(await download.path(), "utf8")).toContain(run.result.ingredients[0].name);
});

test("optimiser: an impossible target is explained, not saved", async ({ page }) => {
  await page.goto("/optimiser");
  await ready(page);
  await page.getByRole("button", { name: "Add all available ingredients" }).click();
  await page.getByRole("button", { name: "Add target" }).click();
  await control(page, "Nutrient 1").selectOption({ label: "Crude protein (%)" });
  await control(page, "Minimum 1").fill("60"); // no ingredient has more than 46
  await page.getByRole("button", { name: "Run optimiser" }).click();
  await expect(page.getByRole("heading", { name: "Why no mix exists" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Save as formulation" })).toHaveCount(0);
});

test("ingredients: search, open one, and add a new one", async ({ page, request }) => {
  await page.goto("/ingredients");
  await ready(page);
  await control(page, "Search by name").fill("soya");
  await page.getByRole("button", { name: "Search" }).click();
  await expect(page.getByRole("link", { name: "E2E Soya meal" })).toBeVisible();
  await expect(page.getByRole("link", { name: "E2E Maize" })).toHaveCount(0);
  await page.getByRole("link", { name: "E2E Soya meal" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "E2E Soya meal" })).toBeVisible();
  await expect(page.getByText("E2E source (invented)").first()).toBeVisible();

  const name = stamp();
  await page.goto("/ingredients/new");
  await control(page, "Name").fill(name);
  await control(page, "Category").selectOption({ index: 1 });
  await page.getByRole("button", { name: "Create ingredient" }).click();
  await expect(page.getByRole("heading", { level: 1, name })).toBeVisible();
  const found = await (await request.get(`/api/v1/ingredients?q=${encodeURIComponent(name)}`)).json();
  expect(found.items.map((i: { name: string }) => i.name)).toContain(name);
  created.ingredients.push(found.items[0].id);
});

test("an unknown address says so and offers a way back", async ({ page }) => {
  await page.goto("/no-such-page");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await expect(page.getByRole("link", { name: /dashboard|home/i }).first()).toBeVisible();
});
