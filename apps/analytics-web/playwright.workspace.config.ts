import { defineConfig, devices } from "@playwright/test";
export default defineConfig({
  testDir: "./tests/e2e",
  globalTeardown: "./tests/e2e/workspace-teardown.ts",
  fullyParallel: false,
  timeout: 90000,
  workers: 1,
  retries: 0,
  reporter: "list",
  use: { baseURL: "http://127.0.0.1:3000", trace: "retain-on-failure" },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: [
    {
      command: "node scripts/workspace-test-api.mjs",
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
