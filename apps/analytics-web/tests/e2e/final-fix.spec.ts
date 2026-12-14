import { execFileSync } from "node:child_process";
import { test, expect, type Page } from "@playwright/test";
import path from "node:path";
async function login(page: Page, email = "exporter@example.test") {
  await page.getByLabel("Email").fill(email);
  await page
    .getByLabel("Password", { exact: true })
    .fill("local-insights-test-password");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
}
test("retained evidence, idle source, exact event and model absence remain honest", async ({
  page,
}) => {
  await page.goto("/overview");
  await login(page);
  await expect(
    page.getByRole("heading", { name: "Observed throughput and change" }),
  ).toBeVisible();
  await expect(page.getByText(/No active incidents recorded/)).toBeVisible();
  await page.goto("/sources");
  await page
    .getByRole("link", { name: "configured-idle", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Source · configured-idle" }),
  ).toBeVisible();
  await expect(
    page.getByText("No observed runs in this window."),
  ).toBeVisible();
  await page.goto("/events");
  await expect(page.getByText("No article correlation")).toBeVisible();
  await page
    .getByRole("button", { name: "Exact article", exact: true })
    .click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await expect(
    page.getByText("Local fixture body.", { exact: true }),
  ).toBeVisible();
  await page.goto("/models");
  await expect(
    page.getByRole("heading", { name: "Serving inference · last 5 minutes" }),
  ).toBeVisible();
  await expect(
    page.getByRole("table", {
      name: "Inference samples, percentiles and outcomes",
    }),
  ).toBeVisible();
  await expect(
    page.getByRole("cell", { name: "p95 seconds", exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("cell", { name: "samples", exact: true }),
  ).toBeVisible();
  await page.goto("/streaming");
  await expect(
    page.getByText("No observed partition diagnostics."),
  ).toBeVisible();
});
test("authors stacked and heatmap charts, publishes and reopens exact queries as reader", async ({
  page,
  browser,
}, info) => {
  await page.goto("/dashboards?composer=new&range=24h");
  await login(page);
  await page
    .getByRole("button", { name: "Use content template", exact: true })
    .click();
  const time = page.getByRole("region", {
    name: "Widget: Article volume",
    exact: true,
  });
  await time.getByRole("button", { name: "Edit widget", exact: true }).click();
  await page
    .getByRole("combobox", { name: "Presentation", exact: true })
    .selectOption("time_heatmap");
  await page.getByRole("button", { name: "Apply widget", exact: true }).click();
  const category = page.getByRole("region", {
    name: "Widget: Categories",
    exact: true,
  });
  await category
    .getByRole("button", { name: "Edit widget", exact: true })
    .click();
  await page
    .getByRole("combobox", { name: "Presentation", exact: true })
    .selectOption("stacked_bar");
  await page.getByRole("button", { name: "Apply widget", exact: true }).click();
  await page
    .getByLabel("Dashboard title", { exact: true })
    .fill("Final chart catalog");
  await page
    .getByRole("combobox", { name: "Dashboard visibility", exact: true })
    .selectOption("shared");
  await page.getByRole("button", { name: "Save draft", exact: true }).click();
  await expect(page).toHaveURL(/dashboard=/);
  await page
    .getByRole("button", { name: "Publish saved revision", exact: true })
    .click();
  await expect(page.getByText(/Published revision:/)).toBeVisible();
  const id = new URL(page.url()).searchParams.get("dashboard");
  const saved = (
    await (await page.request.get("/api/v1/dashboards/" + id)).json()
  ).item;
  expect(saved.document.widgets.map((w: any) => w.config.chart)).toContain(
    "time_heatmap",
  );
  expect(saved.document.widgets.map((w: any) => w.config.chart)).toContain(
    "stacked_bar",
  );
  const context = await browser.newContext(),
    reader = await context.newPage();
  await reader.goto("/dashboards?dashboard=" + id);
  await login(reader, "analyst@example.test");
  await expect(
    reader.getByRole("table", { name: "Article volume data", exact: true }),
  ).toBeVisible();
  await expect(
    reader.getByRole("table", { name: "Categories data", exact: true }),
  ).toBeVisible();
  await expect(reader.getByRole("img", { name: "Article volume chart", exact: true })).toBeVisible();
  await expect(reader.getByRole("img", { name: "Categories chart", exact: true })).toBeVisible();
  await expect(
    reader.getByRole("button", { name: "Save draft", exact: true }),
  ).toHaveCount(0);
  await reader.screenshot({
    path: path.resolve(
      "../../.superpowers/sdd/2026-10-17-pipeline-analytics-console/final-fix-console.png",
    ),
    fullPage: true,
  });
  await context.close();
  await page.goto("/dashboards?view=sources&range=24h");
  await expect(
    page.getByRole("region", {
      name: "Publication-to-scrape delay",
      exact: true,
    }),
  ).toBeVisible();
  await expect(
    page.getByRole("table", {
      name: "Publication-to-scrape delay data",
      exact: true,
    }),
  ).toBeVisible();
});

test("serving target loss is unavailable and recovers without invented zeros", async ({
  page,
}) => {
  await page.goto("/models");
  await login(page);
  await expect(
    page.getByRole("cell", { name: "samples", exact: true }),
  ).toBeVisible();
  const project = process.env.ANALYTICS_INSIGHTS_PROJECT!;
  expect(project).toMatch(/^analytics-test-insights-[a-f0-9]{32}$/);
  const target = project + "-news-model-api-1";
  try {
    execFileSync("docker", ["stop", target], {
      windowsHide: true,
      timeout: 30000,
    });
    await expect(page.getByText(/serving_target_down_or_stale/)).toBeVisible({
      timeout: 30000,
    });
  } finally {
    execFileSync("docker", ["start", target], {
      windowsHide: true,
      timeout: 30000,
    });
  }
  await expect(page.getByText(/Observed inference/)).toBeVisible({
    timeout: 45000,
  });
});
