import { test, expect } from "@playwright/test";
import { PASSWORD, USERS, ready, state } from "../support";

test.describe("signed out", () => {
  test.use({ storageState: { cookies: [], origins: [] } });

  test("a stranger sees only the sign-in page, on every address", async ({ page }) => {
    for (const path of ["/", "/ingredients", "/formulation", "/users", "/audit"]) {
      await page.goto(path);
      await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
      await expect(page.getByRole("navigation", { name: "Main" })).toHaveCount(0);
      await expect(page.getByText("E2E Maize")).toHaveCount(0);
    }
  });

  test("a wrong password is refused with a message and the form stays", async ({ page }) => {
    await page.goto("/");
    await page.getByLabel("Username").fill(USERS.admin);
    await page.getByLabel("Password").fill("not the password");
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page.getByRole("alert")).toBeVisible();
    await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
    await expect(page.getByLabel("Password")).toHaveValue("");
    await expect(page.getByRole("navigation", { name: "Main" })).toHaveCount(0);
  });

  test("the right password opens the app, and it stays open after a reload", async ({ page }) => {
    await page.goto("/ingredients");
    await page.getByLabel("Username").fill(USERS.nutritionist);
    await page.getByLabel("Password").fill(PASSWORD);
    await page.keyboard.press("Enter"); // the keyboard is enough
    await expect(page.getByRole("navigation", { name: "Main" })).toBeVisible();
    await expect(page.locator(".whoami-role")).toHaveText("Nutritionist");
    await page.reload();
    await ready(page);
    await expect(page.getByRole("link", { name: "E2E Maize" })).toBeVisible();
  });

  test("the password is not left in the address, the page or storage", async ({ page }) => {
    await page.goto("/");
    await page.getByLabel("Username").fill(USERS.viewer);
    await page.getByLabel("Password").fill(PASSWORD);
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page.getByRole("navigation", { name: "Main" })).toBeVisible();
    expect(page.url()).not.toContain(PASSWORD);
    expect(await page.content()).not.toContain(PASSWORD);
    const stored = await page.evaluate(() => JSON.stringify([{ ...localStorage }, { ...sessionStorage }]));
    expect(stored).not.toContain(PASSWORD);
    const cookie = (await page.context().cookies()).find((c) => c.name.toLowerCase().includes("session")) ?? (await page.context().cookies())[0];
    expect(cookie?.httpOnly).toBe(true);
    expect(cookie?.sameSite).not.toBe("None");
  });
});

test.describe("signing out", () => {
  // Signs in afresh: signing out ends that session only, and must not spoil the shared ones.
  test.use({ storageState: { cookies: [], origins: [] } });

  test("signing out ends the session for good", async ({ page, context }) => {
    await page.goto("/");
    await page.getByLabel("Username").fill(USERS.nutritionist);
    await page.getByLabel("Password").fill(PASSWORD);
    await page.getByRole("button", { name: "Sign in" }).click();
    const nav = page.getByRole("navigation", { name: "Main" });
    await nav.getByRole("link", { name: "Ingredients" }).click();
    await ready(page);
    await nav.getByRole("link", { name: "Formulation" }).click();
    await expect(page.getByRole("heading", { level: 1, name: "Formulation" })).toBeVisible();
    await page.getByRole("button", { name: "Sign out" }).click();
    await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
    await page.goBack();
    await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
    await page.goto("/ingredients");
    await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
    // The old cookie no longer works against the API either.
    const r = await context.request.get("/api/v1/ingredients");
    expect(r.status()).toBe(401);
  });
});

test.describe("a viewer", () => {
  test.use({ storageState: state("viewer") });

  test("sees no way to change data, and no administrator pages", async ({ page }) => {
    await page.goto("/ingredients");
    await ready(page);
    await expect(page.getByRole("link", { name: /new ingredient|add ingredient/i })).toHaveCount(0);
    await expect(page.getByRole("link", { name: /import/i })).toHaveCount(0);
    const nav = page.getByRole("navigation", { name: "Main" });
    await expect(nav.getByRole("link", { name: "Users" })).toHaveCount(0);
    await expect(nav.getByRole("link", { name: /audit/i })).toHaveCount(0);

    await page.goto("/formulation");
    await ready(page);
    await expect(page.getByRole("button", { name: "Save", exact: true })).toHaveCount(0);
  });

  test("is told plainly when opening an administrator page by its address", async ({ page }) => {
    for (const path of ["/users", "/audit", "/ingredients/new"]) {
      await page.goto(path);
      await expect(page.getByRole("heading", { name: "No access" })).toBeVisible();
    }
  });

  test("is refused by the server too, whatever the screen shows", async ({ context }) => {
    const r = await context.request.post("/api/v1/suppliers", {
      data: { name: "E2E sneaky" },
      headers: { "X-FeedForm-Client": "1" },
    });
    expect(r.status()).toBe(403);
  });
});

test.describe("an administrator", () => {
  test.use({ storageState: state("admin") });

  test("sees the administrator pages", async ({ page }) => {
    await page.goto("/users");
    await expect(page.getByRole("heading", { level: 1, name: /users/i })).toBeVisible();
    await expect(page.getByText(USERS.viewer)).toBeVisible();
    await page.goto("/audit");
    await expect(page.getByRole("heading", { level: 1, name: /audit/i })).toBeVisible();
  });
});
