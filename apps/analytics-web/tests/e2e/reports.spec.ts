import { test, expect } from "@playwright/test";
test("selected export download, pinned report chart and table, IANA schedule", async ({
  page,
}, info) => {
  await page.goto("/explore?sort=title&limit=25");
  await page.getByLabel("Email").fill("browser@example.test");
  await page
    .getByLabel("Password", { exact: true })
    .fill("browser-test-password-123");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(
    page.getByRole("table", { name: "Articles", exact: true }),
  ).toBeVisible();
  await page.getByLabel("Select Climate policy 00", { exact: true }).check();
  await page.getByText("Columns", { exact: true }).click();
  await page.getByLabel("Show Source", { exact: true }).uncheck();
  await page.getByText("Columns", { exact: true }).click();
  await page.getByRole("button", { name: "Export rows", exact: true }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByLabel("Rows to export")).toHaveValue("selected");
  await expect(dialog).toContainText("1 selected row on this page");
  await dialog.getByLabel("File format").selectOption("jsonl");
  await dialog.getByLabel("I confirm this bounded asynchronous export").check();
  await dialog.getByRole("button", { name: "Create export" }).click();
  const pendingDownload = page.waitForEvent("download");
  await dialog
    .getByRole("link", { name: "Download export", exact: true })
    .click();
  const download = await pendingDownload;
  const file = await download.path();
  const fs = await import("node:fs/promises");
  const rows = (await fs.readFile(file!, "utf8"))
    .trim()
    .split("\n")
    .map((line) => JSON.parse(line));
  expect(rows).toHaveLength(1);
  expect(rows[0].title).toBe("Climate policy 00");
  expect(rows[0]).not.toHaveProperty("source");
  await dialog.getByRole("button", { name: "Close export" }).click();
  const csrf = await page.request
    .get("/api/v1/me")
    .then((r) => r.json())
    .then((r) => r.csrf_token);
  const reportDocument = {
    widgets: [
      {
        id: "sources",
        title: "Frozen source counts",
        query: { metric: "count", dimension: "source" },
        config: { chart: "bar" },
      },
      {
        id: "table",
        title: "Frozen table",
        query: { metric: "count", dimension: "source" },
        config: { chart: "table" },
      },
    ],
  };
  const saved = await page.request.post("/api/v1/dashboards", {
    data: {
      title: "Published report source",
      visibility: "private",
      document: reportDocument,
    },
    headers: { "X-CSRF-Token": csrf, Origin: "http://127.0.0.1:3000" },
  });
  expect(saved.ok(), await saved.text()).toBeTruthy();
  const item = (await saved.json()).item;
  const published = await page.request.post(
    "/api/v1/dashboards/" + item.id + "/publish",
    {
      data: { revision_id: item.draft_revision_id },
      headers: {
        "X-CSRF-Token": csrf,
        "If-Match": '"' + item.version + '"',
        Origin: "http://127.0.0.1:3000",
      },
    },
  );
  expect(published.ok(), await published.text()).toBeTruthy();
  await page.getByRole("link", { name: "Reports", exact: true }).click();
  await page.getByLabel("Report title").fill("Daily source report");
  const dashboard = page.getByRole("combobox", {
    name: "Published dashboard",
    exact: true,
  });
  await expect(dashboard.locator("option")).toHaveCount(1);
  await page.getByRole("button", { name: "Next published dashboards" }).click();
  await expect(dashboard.locator("option")).toHaveCount(2);
  await dashboard.selectOption(item.draft_revision_id);
  const [savedReport] = await Promise.all([
    page.waitForResponse(
      (response) =>
        response.url().endsWith("/api/v1/reports") &&
        response.request().method() === "POST",
    ),
    page.getByRole("button", { name: "Save report definition" }).click(),
  ]);
  expect(savedReport.ok(), await savedReport.text()).toBeTruthy();
  await page
    .getByRole("button", { name: "Next reports for scheduling" })
    .click();
  await expect(
    page.getByRole("button", { name: "Capture Daily source report" }),
  ).toBeVisible();
  const [capture] = await Promise.all([
    page.waitForResponse(
      (response) =>
        response.url().endsWith("/run") &&
        response.request().method() === "POST",
    ),
    page.getByRole("button", { name: "Capture Daily source report" }).click(),
  ]);
  expect(capture.ok(), await capture.text()).toBeTruthy();
  const capturedJob = (await capture.json()).item.id;
  await expect
    .poll(async () => {
      const response = await page.request.get("/api/v1/jobs/" + capturedJob);
      return (await response.json()).item.state;
    })
    .toBe("succeeded");
  const jobPage = page.getByRole("navigation", { name: "jobs pages" });
  await jobPage.getByRole("button", { name: "Refresh jobs" }).click();
  await jobPage.getByRole("button", { name: "Next jobs" }).click();
  const olderDownload = page.waitForEvent("download");
  await page
    .getByRole("link", { name: "Download export", exact: true })
    .click();
  const olderFile = await (await olderDownload).path();
  expect(await fs.readFile(olderFile!, "utf8")).toBe(
    await fs.readFile(file!, "utf8"),
  );
  await page.getByRole("button", { name: "View snapshot" }).click();
  await expect(
    page.getByRole("img", { name: "Frozen source counts chart" }),
  ).toBeVisible();
  await expect(
    page.getByRole("table", { name: "Frozen table data" }),
  ).toBeVisible();
  await page
    .getByRole("combobox", { name: "Report", exact: true })
    .selectOption({ label: "Daily source report" });
  await page.getByLabel("IANA timezone").fill("America/New_York");
  const [savedSchedule] = await Promise.all([
    page.waitForResponse(
      (response) =>
        response.url().endsWith("/api/v1/schedules") &&
        response.request().method() === "POST",
    ),
    page.getByRole("button", { name: "Save schedule" }).click(),
  ]);
  expect(savedSchedule.ok(), await savedSchedule.text()).toBeTruthy();
  await page.getByRole("button", { name: "Next schedules" }).click();
  await expect(page.getByText(/America\/New_York daily/)).toBeVisible();
  const failedSchedule = page
    .getByRole("listitem")
    .filter({ hasText: "Expired range report · paused" });
  await expect(failedSchedule).toContainText("paused");
  await expect(failedSchedule).toContainText(
    "The report query is invalid for the scheduled time.",
  );
  const activeSchedule = page
    .getByRole("listitem")
    .filter({ hasText: "Archived schedule report · active" });
  await expect(activeSchedule).toHaveCount(1);
  await activeSchedule.getByRole("button", { name: "Pause schedule" }).click();
  await expect(
    page.getByText("Archived schedule report · paused").last(),
  ).toBeVisible();
  await page.screenshot({
    path: info.outputPath("reports-desktop.png"),
    fullPage: true,
  });
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.getByRole("heading", { name: "Reports." })).toBeVisible();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBeTruthy();
  await page.screenshot({
    path: info.outputPath("reports-mobile.png"),
    fullPage: true,
  });
});
