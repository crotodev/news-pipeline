import { defineConfig, devices } from "@playwright/test";
// Start serve_console_api.py in the isolated PostgreSQL/browser compose fixture.
export default defineConfig({
  testDir: "./tests/e2e",
  grep: /@console/,
  workers: 1,
  retries: 0,
  timeout: 45000,
  use: { baseURL: "http://127.0.0.1:3000", trace: "off", video: "off" },
  projects: [
    {
      name: "chromium",
      use: {
        ...devices["Desktop Chrome"],
        channel: process.env.ANALYTICS_BROWSER_CHANNEL,
      },
    },
  ],
  webServer: {
    command: "npm run dev -- --strictPort",
    url: "http://127.0.0.1:3000",
    reuseExistingServer: false,
  },
});
