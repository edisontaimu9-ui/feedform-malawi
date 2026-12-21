// The Content-Security-Policy in frontend/nginx.conf, exercised in a real browser (SECURITY.md,
// item 5 of the 10B review). The test server sends exactly the header that nginx.conf holds.
import { readFileSync } from "node:fs";
import { test, expect, type Page } from "@playwright/test";
import { ROUTES, ready, state } from "../support";

test.use({ storageState: state("admin") });

const nginx = readFileSync("../frontend/nginx.conf", "utf8");
const POLICY = /add_header Content-Security-Policy "([^"]*)" always;/.exec(nginx)![1]!;

/** Collects what the browser reports about the policy and about the page's own health. */
function watch(page: Page) {
  const found: string[] = [];
  page.on("console", (m) => {
    if (m.type() === "error") found.push(`console: ${m.text()}`);
  });
  page.on("pageerror", (e) => found.push(`exception: ${e.message}`));
  page.on("requestfailed", (r) => found.push(`failed: ${r.url()} ${r.failure()?.errorText}`));
  page.on("response", (r) => {
    // 401 before sign-in is expected; nothing else should be refused while browsing.
    if (r.status() >= 400 && r.status() !== 404) found.push(`status ${r.status()}: ${r.url()}`);
  });
  return found;
}

test("the page is served under the policy in nginx.conf", async ({ request }) => {
  const r = await request.get("/");
  expect(r.headers()["content-security-policy"]).toBe(POLICY);
  expect(r.headers()["x-frame-options"]).toBe("DENY");
  expect(r.headers()["x-content-type-options"]).toBe("nosniff");
  expect(r.headers()["referrer-policy"]).toBe("no-referrer");
});

test("the policy allows nothing that could run foreign code", () => {
  const directives = Object.fromEntries(POLICY.split(";").map((d) => d.trim().split(/\s+/)).map(([k, ...v]) => [k, v]));
  expect(directives["default-src"]).toEqual(["'self'"]);
  expect(directives["script-src"]).toEqual(["'self'"]);
  expect(directives["object-src"]).toEqual(["'none'"]);
  expect(directives["frame-ancestors"]).toEqual(["'none'"]);
  for (const [name, values] of Object.entries(directives)) {
    expect(values, name).not.toContain("'unsafe-inline'");
    expect(values, name).not.toContain("'unsafe-eval'");
    expect(values, name).not.toContain("*");
  }
});

test("the browser enforces the policy: an injected inline script does not run", async ({ page }) => {
  await page.goto("/");
  await ready(page);
  const outcome = await page.evaluate(
    () =>
      new Promise<{ ran: boolean; violated: string | null }>((resolve) => {
        const w = window as unknown as { __ran?: boolean };
        document.addEventListener("securitypolicyviolation", (e) => resolve({ ran: !!w.__ran, violated: e.violatedDirective }), {
          once: true,
        });
        const s = document.createElement("script");
        s.textContent = "window.__ran = true";
        document.body.appendChild(s);
        setTimeout(() => resolve({ ran: !!w.__ran, violated: null }), 1500);
      }),
  );
  expect(outcome).toEqual({ ran: false, violated: expect.stringContaining("script-src") });
});

test("the browser enforces the policy: a style attribute written into the page is ignored", async ({ page }) => {
  await page.goto("/");
  await ready(page);
  const colour = await page.evaluate(() => {
    document.querySelector("h1")!.insertAdjacentHTML("afterend", '<p id="probe" style="color: rgb(255, 0, 0)">x</p>');
    return getComputedStyle(document.getElementById("probe")!).color;
  });
  expect(colour).not.toBe("rgb(255, 0, 0)");
});

test("the browser enforces the policy: a request to another site is blocked", async ({ page }) => {
  await page.goto("/");
  await ready(page);
  const blocked = await page.evaluate(async () => {
    try {
      await fetch("https://example.org/");
      return false;
    } catch {
      return true;
    }
  });
  expect(blocked).toBe(true);
});

for (const route of ROUTES) {
  test(`${route} loads under the policy with no violation, error or refused request`, async ({ page }) => {
    const found = watch(page);
    await page.addInitScript(() => {
      (window as unknown as { __csp: string[] }).__csp = [];
      document.addEventListener("securitypolicyviolation", (e) =>
        (window as unknown as { __csp: string[] }).__csp.push(`${e.violatedDirective} ${e.blockedURI}`),
      );
    });
    await page.goto(route);
    await ready(page);
    const violations = await page.evaluate(() => (window as unknown as { __csp: string[] }).__csp);
    expect(violations).toEqual([]);
    expect(found).toEqual([]);
  });
}
