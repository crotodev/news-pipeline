import { spawnSync } from "node:child_process";
import { test, expect } from "@playwright/test";
import { fileURLToPath } from "node:url";
const root = fileURLToPath(new URL("../../../../", import.meta.url));
const args = [
  "compose",
  "-p",
  "analytics-test-task14-browser",
  "-f",
  "compose.analytics-test.yml",
  "-f",
  "compose.analytics-operations-test.yml",
];
function isolated(extra: string[]) {
  const result = spawnSync("docker", [...args, ...extra], {
    cwd: root,
    encoding: "utf8",
    windowsHide: true,
  });
  expect(result.status, result.stderr).toBe(0);
  return result.stdout;
}
test("authenticated operations survive a real model-service stop", async ({
  page,
}, info) => {
  await page.setViewportSize({ width: 1440, height: 1100 });
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  const direct: string[] = [];
  page.on("request", (request) => {
    if (/9000|9108|9090/.test(request.url())) direct.push(request.url());
  });
  expect((await page.request.get("/api/v1/operations/overview")).status()).toBe(
    401,
  );
  await page.goto("/overview");
  await page.getByLabel("Email").fill("browser@example.test");
  await page
    .getByLabel("Password", { exact: true })
    .fill("browser-test-password-123");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Overview", exact: true }),
  ).toBeVisible();
  const model = page
    .locator(".ops-stage")
    .filter({
      has: page.getByRole("heading", { name: "model api", exact: true }),
    });
  await expect(model.locator(".ops-status")).toHaveText("healthy", {
    timeout: 40000,
  });
  await expect(page.getByText("sink.failed", { exact: true })).toBeVisible();
  await page.screenshot({
    path: info.outputPath("overview-healthy-light.png"),
    fullPage: true,
  });
  isolated(["stop", "news-model-api"]);
  expect(
    isolated(["exec", "-T", "tests", "python", "record_model_outage.py"]),
  ).toContain("Actual stopped model endpoint failed");
  await expect(model.locator(".ops-status")).toHaveText("unknown", {
    timeout: 45000,
  });
  await expect(
    page
      .locator(".ops-stage")
      .filter({
        has: page.getByRole("heading", { name: "analytics", exact: true }),
      })
      .locator(".ops-status"),
  ).toHaveText("healthy", { timeout: 15000 });
  await expect(
    page
      .locator(".ops-stage")
      .filter({
        has: page.getByRole("heading", { name: "kafka", exact: true }),
      })
      .locator(".ops-status"),
  ).toHaveText("healthy", { timeout: 15000 });
  await expect(page.getByText("batch.failed", { exact: true })).toBeVisible({
    timeout: 30000,
  });
  await expect(
    page.getByText("actual-model-stop", { exact: true }),
  ).toBeVisible();
  const payload = await (
    await page.request.get("/api/v1/operations/overview")
  ).text();
  expect(payload).not.toContain("private exception");
  expect(payload).not.toContain("private body");
  await page.screenshot({
    path: info.outputPath("overview-model-stopped.png"),
    fullPage: true,
  });
  await page.getByRole("button", { name: "Pause live updates" }).click();
  await expect(page.locator(".ops-asof")).toContainText("Paused");
  const asof = await page.locator(".ops-asof time").getAttribute("datetime");
  await page.waitForTimeout(12050);
  expect(await page.locator(".ops-asof time").getAttribute("datetime")).toBe(
    asof,
  );
  await page
    .getByRole("link", { name: "Batch 7", exact: true })
    .first()
    .click();
  await page.getByRole("button", { name: "Batch 7", exact: true }).click();
  const drawer = page.getByRole("dialog", { name: "Batch 7", exact: true });
  await expect(drawer.getByText("parquet", { exact: true })).toBeVisible();
  await expect(
    drawer.getByText("progress_input_rows", { exact: true }),
  ).toBeVisible();
  await page.screenshot({
    path: info.outputPath("batch-partial-sinks.png"),
    fullPage: true,
  });
  await drawer.getByRole("button", { name: "Close inspector" }).click();
  await page.getByRole("link", { name: /^Sources/ }).click();
  await expect(page.getByText("idle", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "browser-run", exact: true }).click();
  await expect(
    page.getByRole("dialog").getByText("completed", { exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Close inspector" }).click();
  await page.getByRole("link", { name: /^Events/ }).click();
  await expect(
    page.getByRole("table", { name: "Structured events" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Clear correlation" }).click();
  await page.getByRole("button", { name: "Next page" }).click();
  await expect(page).toHaveURL(/cursor=/);
  await expect(
    page.getByRole("table", { name: "Structured events" }),
  ).toBeVisible();
  await page.getByRole("link", { name: /^Explore/ }).click();
  await expect(page.getByRole("table", { name: "Articles" })).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Climate policy 00" }).first(),
  ).toBeVisible();
  await page.getByRole("link", { name: /^Overview/ }).click();
  await page.getByLabel("Theme").selectOption("dark");
  await page.screenshot({
    path: info.outputPath("overview-stopped-dark.png"),
    fullPage: true,
  });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({
    path: info.outputPath("overview-stopped-narrow.png"),
    fullPage: true,
  });
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
  expect(errors).toEqual([]);
  expect(direct).toEqual([]);
});
