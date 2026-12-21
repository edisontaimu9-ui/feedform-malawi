import { defineConfig } from "@playwright/test";

// A browser is downloaded by `npx playwright install chromium` (as CI does). Where that is not
// possible, PW_CHROMIUM_PATH names an existing Chromium and PW_CHROMIUM_ARGS (comma separated)
// its launch flags.
const executablePath = process.env.PW_CHROMIUM_PATH || undefined;
const args = process.env.PW_CHROMIUM_ARGS ? process.env.PW_CHROMIUM_ARGS.split(",") : [];
const port = process.env.E2E_WEB_PORT ?? "4173";

export default defineConfig({
  testDir: "tests",
  globalSetup: "./global-setup.ts",
  // One worker: the tests share one database and some of them create records.
  workers: 1,
  fullyParallel: false,
  retries: process.env.CI ? 1 : 0,
  timeout: 30_000,
  expect: { timeout: 7_000 },
  reporter: [["list"]],
  outputDir: "test-results",
  use: {
    baseURL: `http://127.0.0.1:${port}`,
    viewport: { width: 1280, height: 800 },
    acceptDownloads: true,
    trace: "retain-on-failure",
    launchOptions: { executablePath, args },
  },
  webServer: {
    command: "node server.mjs",
    url: `http://127.0.0.1:${port}/`,
    reuseExistingServer: !process.env.CI,
    timeout: 20_000,
  },
});
