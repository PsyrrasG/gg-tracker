import { defineConfig, devices } from "@playwright/test";

/**
 * Browser end-to-end tests (ADR-0010). They run against `vite preview` of a production
 * build in dist-e2e/, with the golden fixture data staged into dist-e2e/data/ the same way
 * the Pages deploy stages the data branch. `pnpm e2e` builds, stages and runs them.
 */
const PORT = 4173;
const CI = Boolean(process.env.CI);

export default defineConfig({
  testDir: "e2e",
  testMatch: "**/*.spec.ts",
  fullyParallel: true,
  forbidOnly: CI,
  retries: CI ? 1 : 0,
  reporter: [["list"], ["html", { open: "never" }]],
  use: {
    baseURL: `http://127.0.0.1:${PORT}/gg-tracker/`,
    trace: "on-first-retry",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: {
    command: "pnpm e2e:serve",
    url: `http://127.0.0.1:${PORT}/gg-tracker/`,
    reuseExistingServer: !CI,
    timeout: 60_000,
  },
});
