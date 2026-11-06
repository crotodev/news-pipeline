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
  await page
    .getByLabel("Published dashboard")
    .selectOption(item.draft_revision_id);
  await page.getByRole("button", { name: "Save report definition" }).click();
  await expect(
    page.getByRole("button", { name: "Capture Daily source report" }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Capture Daily source report" })
    .click();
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
  await page.getByRole("button", { name: "Save schedule" }).click();
  await expect(page.getByText(/America\/New_York daily/)).toBeVisible();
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
