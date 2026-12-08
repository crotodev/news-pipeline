import { test, expect, type Page } from "@playwright/test";
// Deterministic HTTP fixtures exist only in this test harness, never in the live app.
// Task08/14 own separate real-service integration gates.
const identity = {
  request_id: "fixture-r",
  csrf_token: "fixture-csrf",
  user: { id: "fixture-u", email: "operator@example.test", role: "admin" },
  permissions: ["read"],
  timezone: "UTC",
};
const capabilities = {
  auth_mode: "local",
  supported_fields: ["from", "to"],
  unavailable_features: ["operational_events", "prometheus", "model_registry"],
  integrations: [],
};
async function session(page: Page) {
  let preferences = { timezone: "UTC", theme: "system", preferences: {} };
  await page.route("**/api/v1/**", (route) =>
    route.fulfill({
      json: route.request().url().includes("/preferences")
        ? (preferences = { ...preferences, ...(route.request().postDataJSON() || {}) })
        : /\/api\/v1\/(views|annotations|alerts\/rules|alerts\/incidents|alert-rules|incidents)(?:[/?]|$)/.test(route.request().url())
        ? { request_id: "fixture-r", items: [], next_cursor: null }
        : route.request().url().endsWith("/me")
        ? identity
        : /\/api\/v1\/(overview|streaming|sources|events)(?:[/?]|$)/.test(
              route.request().url(),
            )
          ? {
              request_id: "fixture-r",
              as_of: new Date().toISOString(),
              observed_at: null,
              items: [],
              next_cursor: null,
              failures: [],
              stages: [],
              incidents_available: false,
              metrics: {
                state: "unavailable",
                observed_at: null,
                reason: "prometheus_unconfigured",
                series: [],
              },
              backlog: null,
              analytics_lag: null,
            }
          : route.request().url().includes("/articles?")
            ? {
                request_id: "fixture-r",
                as_of: "2026-10-23T00:00:00Z",
                observed_at: null,
                coverage: {
                  status: "unknown",
                  provenance: "partial",
                  receipt_links: "partial",
                  partitions: [],
                  truncated: false,
                },
                warnings: [],
                watermark: "fixture-w",
                watermark_scope: "database",
                items: [],
                next_cursor: null,
                refresh_required: false,
                count: { type: "unavailable", value: null },
              }
            : capabilities,
    }),
  );
}
test("desktop light/dark, keyboard, URL persistence and expiry", async ({
  page,
}, testInfo) => {
  await session(page);
  await page.setViewportSize({ width: 1440, height: 1050 });
  await page.goto("/overview");
  await expect(
    page.getByRole("heading", { name: "Overview", level: 1 }),
  ).toBeVisible();
  await expect(
    page.getByText(
      "Incident capability is unavailable. Stored operational failures are shown below; incident evaluation is not yet enabled.",
    ),
  ).toBeVisible();
  await page.keyboard.press("Tab");
  await expect(
    page.getByRole("link", { name: "Skip to content" }),
  ).toBeFocused();
  await page.getByLabel("Theme", { exact: true }).focus();
  await page.getByLabel("Theme", { exact: true }).selectOption("light");
  await page.screenshot({
    path: testInfo.outputPath("overview-light.png"),
    fullPage: true,
  });
  await page.getByLabel("Theme", { exact: true }).selectOption("dark");
  await page.screenshot({
    path: testInfo.outputPath("overview-dark.png"),
    fullPage: true,
  });
  await page
    .getByRole("combobox", { name: "Timezone", exact: true })
    .selectOption("America/New_York");
  await page
    .getByRole("combobox", { name: "Compare period", exact: true })
    .selectOption("previous");
  await page.getByRole("link", { name: "Explore", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Explore", level: 1 }),
  ).toBeFocused();
  await expect(page).toHaveURL(/compare=previous/);
  await page.reload();
  await expect(page.getByLabel("Theme", { exact: true })).toHaveValue("dark");
  await expect(
    page.getByRole("combobox", { name: "Timezone", exact: true }),
  ).toHaveValue("America/New_York");
  await page.route("**/api/v1/capabilities", (route) =>
    route.fulfill({
      status: 401,
      json: {
        type: "urn:news-analytics:problem:session_required",
        detail: "Session required",
        request_id: "expired",
      },
    }),
  );
  await page.getByRole("button", { name: "Check capabilities" }).click();
  await expect(
    page.getByRole("heading", { name: "Sign in to your workspace" }),
  ).toBeVisible();
  await expect(
    page.getByText("Your session expired. Sign in again."),
  ).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Workspace" })).toHaveCount(
    0,
  );
});
test("mobile navigation, no horizontal overflow, unavailable state", async ({
  page,
}, testInfo) => {
  await session(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/overview");
  await expect(
    page.getByRole("heading", { name: "Overview", level: 1 }),
  ).toBeVisible();
  await expect(
    page.getByRole("navigation", { name: "Workspace" }),
  ).toBeHidden();
  await page.getByRole("button", { name: "Open navigation" }).click();
  await page.getByRole("link", { name: "Alerts", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Alerts", level: 1 }),
  ).toBeFocused();
  await expect(
    page.getByRole("navigation", { name: "Workspace" }),
  ).toBeHidden();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
  await page.screenshot({
    path: testInfo.outputPath("alerts-mobile.png"),
    fullPage: true,
  });
});
test("unauthenticated login screen", async ({ page }, testInfo) => {
  await page.route("**/api/v1/me", (route) =>
    route.fulfill({
      status: 401,
      json: {
        type: "urn:news-analytics:problem:session_required",
        detail: "Session required",
        request_id: "r",
      },
    }),
  );
  await page.goto("/explore");
  await expect(page).toHaveURL("/login");
  await expect(
    page.getByRole("heading", { name: "Sign in to your workspace" }),
  ).toBeVisible();
  await page.screenshot({
    path: testInfo.outputPath("login-desktop.png"),
    fullPage: true,
  });
});

test("operational tables keep horizontal scrolling inside the narrow viewport", async ({
  page,
}, info) => {
  await session(page);
  await page.route("**/api/v1/overview**", (route) =>
    route.fulfill({
      json: {
        request_id: "fixture-r",
        as_of: new Date().toISOString(),
        observed_at: new Date().toISOString(),
        incidents_available: false,
        failures: [
          {
            event_id: "actual-model-stop",
            kind: "batch.failed",
            service: "news-streamer",
            severity: "error",
            observed_at: new Date().toISOString(),
            run_id: "browser-run",
            checkpoint_generation: "browser-gen",
            batch_id: 7,
            message_preview: "batch failed",
          },
        ],
        stages: [
          {
            id: "sources",
            state: "idle",
            observed_at: new Date().toISOString(),
          },
          {
            id: "model_api",
            state: "unknown",
            observed_at: new Date().toISOString(),
          },
        ],
        metrics: {
          state: "unavailable",
          observed_at: null,
          series: [],
          reason: "prometheus_unconfigured",
        },
        backlog: null,
        analytics_lag: null,
      },
    }),
  );
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/overview");
  await expect(page.getByText("batch.failed", { exact: true })).toBeVisible();
  await page.screenshot({
    path: info.outputPath("overview-narrow.png"),
    fullPage: true,
  });
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
});
