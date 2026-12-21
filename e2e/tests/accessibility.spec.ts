// Automated accessibility checks (axe-core, WCAG 2.2 level AA) on every page at a phone and a
// desktop width, and the keyboard checks that a scanner cannot make.
import AxeBuilder from "@axe-core/playwright";
import { test, expect, type Page } from "@playwright/test";
import { PASSWORD, ROUTES, USERS, ready, state } from "../support";

const TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];

async function scan(page: Page) {
  const results = await new AxeBuilder({ page }).withTags(TAGS).analyze();
  return results.violations.map((v) => `${v.id} (${v.impact}): ${v.nodes.length} place(s), e.g. ${v.nodes[0]?.target.join(" ")}`);
}

test.describe("signed in", () => {
  test.use({ storageState: state("admin") });
  for (const [name, viewport] of [["phone", { width: 360, height: 740 }], ["desktop", { width: 1280, height: 800 }]] as const) {
    test.describe(name, () => {
      test.use({ viewport });
      for (const route of ROUTES) {
        test(`${route} has no accessibility violations`, async ({ page }) => {
          await page.goto(route);
          await ready(page);
          expect(await scan(page)).toEqual([]);
        });
      }
    });
  }

  test("the scanner does find problems (so a clean result means something)", async ({ page }) => {
    await page.goto("/");
    await ready(page);
    await page.evaluate(() => {
      // Styles are set through the DOM: the page's policy refuses a style attribute in markup.
      const main = document.querySelector("main")!;
      main.insertAdjacentHTML("beforeend", '<input id="bad1"><img id="bad2" src="data:image/gif;base64,R0lGODlhAQABAAAAACw=">');
      const faint = document.createElement("p");
      faint.textContent = "faint text";
      faint.style.color = "#ccc";
      faint.style.backgroundColor = "#fff";
      main.append(faint);
    });
    const found = (await scan(page)).join("\n");
    expect(found).toContain("label");
    expect(found).toContain("image-alt");
    expect(found).toContain("color-contrast");
  });

  test.describe("dark colour scheme", () => {
    test.use({ colorScheme: "dark" });
    for (const route of ROUTES) {
      test(`${route} has no accessibility violations in dark mode`, async ({ page }) => {
        await page.goto(route);
        await ready(page);
        expect(await scan(page)).toEqual([]);
      });
    }
  });

  test("each page has one main heading, a language and a title", async ({ page }) => {
    for (const route of ROUTES) {
      await page.goto(route);
      await ready(page);
      await expect(page.getByRole("heading", { level: 1 }), route).toHaveCount(1);
      expect(await page.locator("html").getAttribute("lang"), route).toBeTruthy();
      expect((await page.title()).length, route).toBeGreaterThan(0);
    }
  });

  test("the keyboard reaches the menu, shows where it is, and activates a link", async ({ page }) => {
    await page.goto("/");
    await ready(page);
    const seen = new Set<string>();
    for (let i = 0; i < 40 && seen.size < 6; i++) {
      await page.keyboard.press("Tab");
      const info = await page.evaluate(() => {
        const el = document.activeElement as HTMLElement | null;
        if (!el || el === document.body) return null;
        const s = getComputedStyle(el);
        const visible = (s.outlineStyle !== "none" && parseFloat(s.outlineWidth) > 0) || s.boxShadow !== "none";
        return { text: (el.textContent ?? "").trim().slice(0, 30), visible };
      });
      if (info) {
        expect(info.visible, `focus is visible on "${info.text}"`).toBe(true);
        seen.add(info.text);
      }
    }
    expect(seen.size).toBeGreaterThanOrEqual(6);
    await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Suppliers" }).focus();
    await page.keyboard.press("Enter");
    await expect(page.getByRole("heading", { level: 1, name: /suppliers/i })).toBeVisible();
  });

  test("a formulation can be built with the keyboard alone", async ({ page }) => {
    await page.goto("/formulation");
    await ready(page);
    await page.getByLabel(/^Ingredient 1/).first().focus();
    await page.keyboard.type("E2E Maize"); // typing on a focused select picks the option
    await page.keyboard.press("Tab");
    await page.keyboard.type("100");
    await expect(page.getByRole("heading", { name: "Ingredients and cost" })).toBeVisible();
  });
});

test.describe("signed out", () => {
  test.use({ storageState: { cookies: [], origins: [] } });

  for (const [name, viewport] of [["phone", { width: 360, height: 740 }], ["desktop", { width: 1280, height: 800 }]] as const) {
    test(`the sign-in page has no accessibility violations (${name})`, async ({ page }) => {
      await page.setViewportSize(viewport);
      await page.goto("/");
      await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
      expect(await scan(page)).toEqual([]);
    });
  }

  test("sign-in errors are announced, and the form works from the keyboard", async ({ page }) => {
    await page.goto("/");
    await page.getByLabel("Username").fill(USERS.viewer);
    await page.getByLabel("Password").fill("wrong wrong wrong");
    await page.keyboard.press("Enter");
    await expect(page.getByRole("alert")).toBeVisible(); // role=alert is read out by screen readers
    await page.getByLabel("Password").fill(PASSWORD);
    await page.keyboard.press("Tab");
    await page.keyboard.press("Enter");
    await expect(page.getByRole("navigation", { name: "Main" })).toBeVisible();
  });
});
