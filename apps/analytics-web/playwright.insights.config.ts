import { randomUUID } from "node:crypto";
import { defineConfig, devices } from "@playwright/test";

// Playwright's launcher shares this project with its API subprocess and global teardown.
const project = "analytics-test-insights-" + randomUUID().replaceAll("-", "");
process.env.ANALYTICS_INSIGHTS_PROJECT = project;

export default defineConfig({
  testDir: "./tests/e2e",
  globalTeardown: "./tests/e2e/insights-teardown.ts",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: "list",
  use: { baseURL: "http://127.0.0.1:3000", trace: "retain-on-failure" },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: [
    {
      command: "node scripts/insights-test-api.mjs",
      env: { ANALYTICS_INSIGHTS_PROJECT: project },
      url: "http://127.0.0.1:8000/ready",
      reuseExistingServer: false,
      timeout: 180000,
    },
    {
      command: "npm.cmd run dev -- --strictPort",
      url: "http://127.0.0.1:3000",
      reuseExistingServer: false,
    },
  ],
});
