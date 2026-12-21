import { expect, type Page } from "@playwright/test";

export const PASSWORD = "e2e-correct-horse-1";
export const USERS = {
  admin: "e2e.admin",
  nutritionist: "e2e.nutritionist",
  viewer: "e2e.viewer",
} as const;
export type Role = keyof typeof USERS;

export const state = (role: Role) => `.auth/${role}.json`;

/** Every route of the app that a signed-in administrator can open without an id. */
export const ROUTES = [
  "/",
  "/ingredients",
  "/ingredients/new",
  "/ingredients/import",
  "/suppliers",
  "/data-sources",
  "/specifications",
  "/pearson-square",
  "/formulation",
  "/compare",
  "/optimiser",
  "/sensitivity",
  "/assistant",
  "/account",
  "/users",
  "/audit",
  "/no-such-page",
] as const;

/** Waits until the page has finished its first load and shows a heading. */
export async function ready(page: Page): Promise<void> {
  await expect(page.getByRole("heading", { level: 1 }).first()).toBeVisible();
  await page.waitForLoadState("networkidle");
}

/** The input or select inside the field whose visible label is exactly `label`. */
export function control(page: Page, label: string) {
  return page
    .locator("label.field")
    .filter({ has: page.locator(".field-label", { hasText: new RegExp(`^${label.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}( \\*)?$`) }) })
    .locator("input, select, textarea");
}
