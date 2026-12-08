import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: "./tests/e2e",
  globalSetup: "./scripts/insights-test-api.mjs",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: "list",
  use: { baseURL: "http://127.0.0.1:3000", trace: "retain-on-failure" },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  // Playwright starts Vite before global setup. A port collision acquires no Docker resources.
  webServer: {
    command: "npm.cmd run dev -- --strictPort",
    url: "http://127.0.0.1:3000",
    reuseExistingServer: false,
  },
});
