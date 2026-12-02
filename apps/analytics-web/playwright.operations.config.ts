import { defineConfig, devices } from "@playwright/test";
export default defineConfig({
  testDir: "./tests/e2e",
  globalTeardown: "./tests/e2e/operations-teardown.ts",
  grepInvert: /@console/,
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: "list",
  timeout: 90000,
  use: { baseURL: "http://127.0.0.1:3000", trace: "retain-on-failure" },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: [
    {
      command: "node scripts/operations-test-api.mjs",
      url: "http://127.0.0.1:8000/ready",
      reuseExistingServer: false,
      timeout: 240000,
    },
    {
      command: "npm run dev -- --strictPort",
      url: "http://127.0.0.1:3000",
      reuseExistingServer: false,
    },
  ],
});
