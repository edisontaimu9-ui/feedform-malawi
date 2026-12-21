// The app at a phone, a tablet and a desktop width. Nothing may spill sideways, every menu item
// must be reachable, and everything pressable must be large enough to press (WCAG 2.2, 2.5.8:
// at least 24 by 24 CSS pixels).
import { test, expect, type Page } from "@playwright/test";
import { ROUTES, control, ready, state } from "../support";

test.use({ storageState: state("admin") });

const SIZES = [
  { name: "phone", width: 360, height: 740 },
  { name: "tablet", width: 768, height: 1024 },
  { name: "desktop", width: 1280, height: 800 },
] as const;

/**
 * What a person would find: tries to scroll the page sideways, after making the browser lay the page out
 * afresh (on a very tall page the first reading of scrollWidth can be stale).
 */
async function sidewaysScroll(page: Page): Promise<{ scrolled: number; width: number }> {
  return page.evaluate(() => {
    window.scrollTo(10_000, 0);
    const scrolled = window.scrollX;
    window.scrollTo(0, 0);
    return { scrolled, width: document.documentElement.scrollWidth };
  });
}

/** Elements whose right edge is past the window, and that no scrolling box of their own contains. */
async function spillingElements(page: Page): Promise<string[]> {
  return page.evaluate(() => {
    const width = document.documentElement.clientWidth;
    const out: string[] = [];
    const scrolls = (el: Element) => {
      for (let p = el.parentElement; p && p !== document.body; p = p.parentElement) {
        const o = getComputedStyle(p).overflowX;
        if (o === "auto" || o === "scroll" || o === "hidden") return true;
      }
      return false;
    };
    for (const el of document.querySelectorAll("body *")) {
      const r = el.getBoundingClientRect();
      if (r.width === 0 || r.height === 0) continue;
      const style = getComputedStyle(el);
      if (style.visibility === "hidden" || style.display === "none") continue;
      if (r.right > width + 1 && !scrolls(el)) {
        out.push(`${el.tagName.toLowerCase()}.${(el as HTMLElement).className} ends at ${Math.round(r.right)} of ${width}: ${(el.textContent ?? "").trim().slice(0, 40)}`);
      }
    }
    return out.slice(0, 8);
  });
}

/** Pressable things smaller than 24 by 24 pixels (inline links in a sentence are exempt by the rule). */
async function tooSmall(page: Page): Promise<string[]> {
  return page.evaluate(() => {
    const out: string[] = [];
    const nodes = document.querySelectorAll<HTMLElement>("button, input:not([type=hidden]), select, textarea, summary, nav a, a.btn, [role=button]");
    for (const el of nodes) {
      const r = el.getBoundingClientRect();
      const s = getComputedStyle(el);
      if (r.width === 0 || r.height === 0 || s.visibility === "hidden" || s.display === "none") continue;
      if ((el as HTMLInputElement).type === "checkbox" || (el as HTMLInputElement).type === "radio") continue;
      if (r.width < 24 || r.height < 24) {
        out.push(`${el.tagName.toLowerCase()} "${(el.getAttribute("aria-label") ?? el.textContent ?? "").trim().slice(0, 30)}" ${Math.round(r.width)}x${Math.round(r.height)}`);
      }
    }
    return out;
  });
}

for (const size of SIZES) {
  test.describe(`${size.name} (${size.width} px)`, () => {
    test.use({ viewport: { width: size.width, height: size.height } });

    for (const route of ROUTES) {
      test(`${route}: nothing spills sideways and every control can be pressed`, async ({ page }) => {
        await page.goto(route);
        await ready(page);
        const sideways = await sidewaysScroll(page);
        expect(sideways.scrolled, "the page scrolls sideways").toBe(0);
        expect(sideways.width, "the page is wider than the window").toBeLessThanOrEqual(size.width);
        expect(await spillingElements(page)).toEqual([]);
        expect(await tooSmall(page)).toEqual([]);
      });
    }

    test("the menu: every item is reachable and goes where it says", async ({ page }) => {
      await page.goto("/");
      await ready(page);
      const nav = page.getByRole("navigation", { name: "Main" });
      const links = nav.getByRole("link");
      const count = await links.count();
      expect(count).toBeGreaterThanOrEqual(10);
      for (let i = 0; i < count; i++) {
        const link = links.nth(i);
        await link.scrollIntoViewIfNeeded();
        const box = await link.boundingBox();
        expect(box, "menu item has a position").not.toBeNull();
        expect(box!.x).toBeGreaterThanOrEqual(-1);
        expect(box!.x + box!.width).toBeLessThanOrEqual(size.width + 1);
        const href = await link.getAttribute("href");
        await link.click();
        await expect(page).toHaveURL(new RegExp(`${href === "/" ? "/$" : href!.replace(/[/]/g, "\\/")}$`));
        await expect(page.getByRole("heading", { level: 1 }).first()).toBeVisible();
      }
    });

    test("short menu labels below the 900 px side-menu breakpoint, full labels at and above it", async ({ page }) => {
      await page.goto("/");
      await ready(page);
      const long = page.locator(".nav-link .label-long").first();
      const short = page.locator(".nav-link .label-short").first();
      if (size.width < 900) {
        await expect(short).toBeVisible();
        await expect(long).toBeHidden();
      } else {
        await expect(long).toBeVisible();
      }
    });

    test("the formulation form can be filled in and its result read", async ({ page }) => {
      await page.goto("/formulation");
      await ready(page);
      await control(page, "Ingredient 1").selectOption({ label: "E2E Maize" });
      await control(page, "Quantity 1 (kg)").fill("100");
      const result = page.getByRole("heading", { name: "Ingredients and cost" });
      await result.scrollIntoViewIfNeeded();
      await expect(result).toBeVisible();
      const box = await page.getByLabel("Ingredient 1").first().boundingBox().catch(() => null);
      if (box) expect(box.x + box.width).toBeLessThanOrEqual(size.width + 1);
      expect((await sidewaysScroll(page)).scrolled).toBe(0);
    });
  });
}

test("the small-control check does find a control that is too small", async ({ page }) => {
  await page.goto("/");
  await ready(page);
  await page.evaluate(() => {
    const tiny = document.createElement("button");
    tiny.textContent = "x";
    tiny.style.cssText = "width:10px;height:10px;min-width:0;min-height:0;padding:0";
    document.querySelector("main")!.append(tiny);
  });
  expect((await tooSmall(page)).join()).toContain("10x10");
});

test("the sideways-scroll check does find a page that is too wide", async ({ page }) => {
  await page.goto("/");
  await ready(page);
  await page.evaluate(() => {
    const wide = document.createElement("div");
    wide.textContent = "wide";
    wide.style.cssText = "width:2000px;max-width:none;height:10px";
    document.querySelector("main")!.append(wide);
  });
  const sideways = await sidewaysScroll(page);
  expect(sideways.scrolled).toBeGreaterThan(0);
});

test("the page can be zoomed: the viewport tag does not forbid it", async ({ page }) => {
  await page.goto("/");
  const content = await page.locator('meta[name="viewport"]').getAttribute("content");
  expect(content).toContain("width=device-width");
  expect(content ?? "").not.toMatch(/user-scalable\s*=\s*(no|0)/i);
  expect(content ?? "").not.toMatch(/maximum-scale\s*=\s*1(\.0)?\b/i);
});

test("at 200 % zoom on a phone the page still does not scroll sideways", async ({ browser }) => {
  // 200 % zoom of a 360 px phone is a 180 px wide window (WCAG 1.4.10 uses 320 px at 400 %: 1280/4).
  const context = await browser.newContext({ storageState: state("admin"), viewport: { width: 320, height: 256 } });
  const page = await context.newPage();
  for (const route of ["/", "/ingredients", "/formulation", "/optimiser"]) {
    await page.goto(route);
    await ready(page);
    const sideways = await sidewaysScroll(page);
    expect(sideways.scrolled, route).toBe(0);
    expect(sideways.width, route).toBeLessThanOrEqual(320);
  }
  await context.close();
});
