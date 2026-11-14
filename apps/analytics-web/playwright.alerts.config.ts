import { defineConfig, devices } from "@playwright/test";
export default defineConfig({
  testDir: "./tests/e2e",
  testMatch: "incident-triage.spec.ts",
  globalTeardown: "./tests/e2e/alerts-teardown.ts",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: "list",
  timeout: 180000,
  use: { baseURL: "http://127.0.0.1:3000", trace: "retain-on-failure" },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: [
    {
      command: "node scripts/alerts-test-api.mjs",
      url: "http://127.0.0.1:8000/ready",
      reuseExistingServer: false,
      timeout: 240000,
    },
    {
      command: "npm.cmd run dev -- --strictPort",
      url: "http://127.0.0.1:3000",
      reuseExistingServer: false,
    },
  ],
});
