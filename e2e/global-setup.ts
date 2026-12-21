import { request, type APIRequestContext } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { PASSWORD, USERS, state, type Role } from "./support";

const CLIENT = { "X-FeedForm-Client": "1" };
const API = "/api/v1";

async function ok(r: Awaited<ReturnType<APIRequestContext["post"]>>, what: string) {
  if (!r.ok()) throw new Error(`${what}: ${r.status()} ${await r.text()}`);
  return (await r.json()) as any; // eslint-disable-line @typescript-eslint/no-explicit-any
}

// Invented data. Names start with "E2E" so they are easy to tell from anything real.
const INGREDIENTS = [
  { name: "E2E Maize", cp: 9, me: 3300, price: 500 },
  { name: "E2E Soya meal", cp: 46, me: 2400, price: 1200 },
  { name: "E2E Sunflower cake", cp: 32, me: 1800, price: 400 },
];

export default async function globalSetup(config: { projects: { use: { baseURL?: string } }[] }) {
  const baseURL = config.projects[0]?.use.baseURL ?? `http://127.0.0.1:${process.env.E2E_WEB_PORT ?? 4173}`;
  mkdirSync(".auth", { recursive: true });

  // A signed-in browser state for each role, so the tests do not sign in again and again.
  for (const role of Object.keys(USERS) as Role[]) {
    const ctx = await request.newContext({ baseURL, extraHTTPHeaders: CLIENT });
    await ok(
      await ctx.post(`${API}/auth/login`, { data: { username: USERS[role], password: PASSWORD } }),
      `sign in as ${role}`,
    );
    await ctx.storageState({ path: state(role) });
    await ctx.dispose();
  }

  const admin = await request.newContext({ baseURL, storageState: state("admin"), extraHTTPHeaders: CLIENT });
  const existing = await ok(await admin.get(`${API}/ingredients?page_size=200`), "list ingredients");
  if (existing.items.some((i: { name: string }) => i.name === INGREDIENTS[0]!.name)) {
    await admin.dispose();
    return;
  }
  const source = await ok(
    await admin.post(`${API}/data-sources`, { data: { source_type: "user_estimate", title: "E2E source (invented)" } }),
    "source",
  );
  const supplier = await ok(await admin.post(`${API}/suppliers`, { data: { name: "E2E Supplier" } }), "supplier");
  const categories = await ok(await admin.get(`${API}/ingredient-categories`), "categories");
  for (const item of INGREDIENTS) {
    const made = await ok(
      await admin.post(`${API}/ingredients`, { data: { name: item.name, category_id: categories[0].id } }),
      item.name,
    );
    for (const [code, value] of [["cp", item.cp], ["me_poultry", item.me]] as const) {
      await ok(
        await admin.post(`${API}/ingredients/${made.id}/nutrient-values`, {
          data: { nutrient_code: code, value, data_source_id: source.id },
        }),
        `${item.name} ${code}`,
      );
    }
    await ok(
      await admin.post(`${API}/ingredients/${made.id}/prices`, {
        data: { supplier_id: supplier.id, price_per_kg: item.price, currency_code: "MWK", effective_from: "2026-01-01" },
      }),
      `${item.name} price`,
    );
  }
  await admin.dispose();
}
