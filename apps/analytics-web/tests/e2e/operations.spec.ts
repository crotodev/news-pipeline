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
  expect((await page.request.get("/api/v1/overview")).status()).toBe(401);
  await page.goto("/overview");
  await page.getByLabel("Email").fill("browser@example.test");
  await page
    .getByLabel("Password", { exact: true })
    .fill("browser-test-password-123");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Overview", exact: true }),
  ).toBeVisible();
  const model = page.locator(".ops-stage").filter({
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
  const payload = await (await page.request.get("/api/v1/overview")).text();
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

async function consoleSession(
  page: import("@playwright/test").Page,
  role: string,
) {
  await page.goto("/operations");
  await page
    .getByLabel("Email address", { exact: true })
    .fill(role + "@example.test");
  await page
    .getByLabel("Password", { exact: true })
    .fill("console-test-password-29");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Operations", exact: true }),
  ).toBeVisible();
}

test("@console viewer uses private reads and receives server denial", async ({
  page,
}) => {
  await consoleSession(page, "viewer");
  await expect(
    page.getByRole("button", { name: "Launch crawl" }),
  ).toBeDisabled();
  await expect(page.getByText("No jobs for this account.")).toBeVisible();
  const me = await (await page.request.get("/api/v1/me")).json();
  const denied = await page.request.post("/api/v1/operations/crawls", {
    headers: {
      Origin: "http://127.0.0.1:3000",
      "X-CSRF-Token": me.csrf_token,
      "Idempotency-Key": "viewer-denied",
    },
    data: { spider: "cnn" },
  });
  expect(denied.status()).toBe(403);
  expect((await page.request.get("/api/v1/audit")).status()).toBe(403);
  await page.goto("/settings?tab=storage");
  await expect(page.getByText("Latest verified backup")).toBeVisible();
  await expect(
    page.getByText("No backup verification evidence is connected."),
  ).toBeVisible();
});

test("@console operator reviews bounded jobs and confirms a frozen replay", async ({
  page,
}) => {
  await consoleSession(page, "operator");
  await page.getByRole("button", { name: "Launch crawl" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Maximum requests").fill("2");
  await dialog.screenshot({ path: test.info().outputPath("bounded-crawl-form.png") });
  await dialog.getByRole("button", { name: "Review crawl" }).click();
  await expect(dialog.getByText("2", { exact: true })).toBeVisible();
  await dialog.getByRole("button", { name: "Confirm crawl" }).click();
  await page
    .getByRole("button", { name: /^crawl ·/ })
    .first()
    .click();
  await dialog.getByRole("button", { name: "Request cancellation" }).click();
  await expect(
    dialog.getByText("Cancellation confirmed", { exact: true }),
  ).toBeVisible();
  await dialog.getByRole("button", { name: "Close inspector" }).click();
  await page.getByRole("button", { name: "Schedule crawl" }).click();
  await dialog.getByRole("button", { name: "Review schedule" }).click();
  await dialog.getByRole("button", { name: "Confirm schedule" }).click();
  await page.getByRole("button", { name: "Pause schedule" }).click();
  await expect(
    page.getByRole("button", { name: "Resume schedule" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Import archive" }).click();
  await dialog.getByLabel("Catalog entry").selectOption("static-news");
  await dialog.getByRole("button", { name: "Confirm import" }).click();
  await expect(
    page.getByRole("button", { name: /^import ·/ }).first(),
  ).toBeVisible();
  await page.getByRole("button", { name: "Replay receipts" }).click();
  const receipts = await page.request.get("/api/v1/articles?grain=receipt&time_basis=received");
  expect(receipts.ok()).toBeTruthy();
  const [source] = (await receipts.json()).items;
  expect(source.receipt_id).toBeTruthy();
  await dialog
    .getByLabel("Receipt IDs", { exact: true })
    .fill(source.receipt_id);
  await dialog.getByRole("button", { name: "Freeze preview" }).click();
  await expect(
    dialog.getByText("1 selected · 1 retained · 0 unavailable"),
  ).toBeVisible();
  await expect(
    dialog.getByRole("button", { name: "Confirm replay" }),
  ).toBeDisabled();
  await dialog.screenshot({ path: test.info().outputPath("frozen-selection.png") });
  await dialog.getByLabel("Replay this frozen selection").check();
  await dialog.getByRole("button", { name: "Confirm replay" }).click();
  await page
    .getByRole("button", { name: /^replay ·/ })
    .first()
    .click();
  await expect(
    dialog.getByText("Acknowledged lower bound", { exact: true }),
  ).toBeVisible();
  await expect(dialog.getByText("Historical uncertainty")).toBeVisible();
});

test("@console administrator saves retention, changes preferences and inspects filtered audit", async ({
  page,
}) => {
  await consoleSession(page, "admin");
  await page.goto("/settings?tab=retention");
  await page.getByLabel("Raw payload age in days (blank disables)").fill("");
  await page.getByLabel("Reason for change").fill("fixture maintenance");
  await page.getByRole("button", { name: "Save retention policy" }).click();
  await expect(
    page.getByText(/Effective policy · administrator · version 1/),
  ).toBeVisible();
  await page.getByRole("link", { name: "Audit", exact: true }).click();
  await page.getByLabel("Action", { exact: true }).fill("settings.retention");
  await page.getByRole("button", { name: "Apply audit filters" }).click();
  await expect(
    page.getByRole("cell", { name: /fixture maintenance/ }),
  ).toBeVisible();
  await page.getByText("Redacted changes", { exact: true }).click();
  await page.locator(".ops-console").screenshot({ path: test.info().outputPath("retention-audit.png") });
  await page.getByRole("link", { name: "Preferences", exact: true }).click();
  await page.getByLabel("Display timezone").fill("America/New_York");
  await page.getByLabel("Table density").selectOption("compact");
  const stored = page.waitForResponse(
    (r) =>
      r.url().endsWith("/settings/preferences") &&
      r.request().method() === "PUT",
  );
  await page.getByRole("button", { name: "Save preferences" }).click();
  expect((await stored).status()).toBe(200);
  await expect(page.locator("html")).toHaveAttribute("data-density", "compact");
  expect((await (await page.request.get("/api/v1/me")).json()).timezone).toBe(
    "America/New_York",
  );
});
