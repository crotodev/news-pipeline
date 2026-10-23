import { spawnSync } from "node:child_process";
import { test, expect, type Page } from "@playwright/test";
async function signIn(page: Page, search = "?sort=title&limit=25") {
  await page.goto("/explore" + search);
  await page.getByLabel("Email").fill("browser@example.test");
  await page
    .getByLabel("Password", { exact: true })
    .fill("browser-test-password-123");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Explore", exact: true }),
  ).toBeVisible();
  await expect(page.getByRole("table", { name: "Articles" })).toBeVisible();
}
test("chart-compatible cohort, bounded server pages, columns and virtual scrolling", async ({
  page,
}, info) => {
  await page.setViewportSize({ width: 1440, height: 1100 });
  const params = new URLSearchParams({
    "sources[]": "alpha",
    "category_labels[]": "politics",
    q: "Climate",
    sort: "title",
    limit: "25",
  });
  await signIn(page, "?" + params);
  const api = await page.request.get("/api/v1/articles?" + params);
  expect(api.ok()).toBeTruthy();
  const first = await api.json();
  expect(first.items).toHaveLength(25);
  expect(first.next_cursor).toBeTruthy();
  await expect(page.locator(".result-meta")).toContainText(
    "25 rows on this page",
  );
  await expect(page.getByLabel("Source filter")).toHaveValue("alpha");
  const rendered = await page.locator("tbody .article-title").allTextContents();
  expect(rendered.length).toBeGreaterThan(0);
  expect(rendered.length).toBeLessThan(25);
  expect(
    rendered.every((title) =>
      first.items.some((item: { title: string }) => item.title === title),
    ),
  ).toBeTruthy();
  await page.getByLabel("Select " + rendered[0], { exact: true }).check();
  await page.getByText("Columns", { exact: true }).click();
  await page.getByLabel("Show Source", { exact: true }).uncheck();
  await page.getByLabel("Title width", { exact: true }).fill("420");
  for (let move = 0; move < 3; move++)
    await page.getByRole("button", { name: "Move Sentiment left" }).click();
  await expect(page.locator("thead th").nth(2)).toContainText("Sentiment");
  await page.getByLabel("Pin title", { exact: true }).uncheck();
  await expect(page.locator("tbody tr:not([aria-hidden]) td").nth(1)).toHaveCSS(
    "position",
    "static",
  );
  await page.getByLabel("Pin title", { exact: true }).check();
  await expect(
    page.getByText("1 selected on this page", { exact: true }),
  ).toBeVisible();
  await expect(
    page
      .getByRole("columnheader")
      .filter({ has: page.getByRole("button", { name: "Sort Title" }) }),
  ).toHaveCSS("width", "420px");
  await page.getByText("Columns", { exact: true }).click();
  await page
    .getByRole("combobox", { name: "Density", exact: true })
    .selectOption("compact");
  await expect(page.locator("tbody tr:not([aria-hidden])").first()).toHaveCSS(
    "height",
    "48px",
  );
  await page.locator(".article-grid-scroll").evaluate((element) => {
    element.scrollTop = 2000;
  });
  await expect(page.locator("tbody .article-title").last()).toHaveText(
    first.items.at(-1).title,
  );
  await page.screenshot({
    path: info.outputPath("articles-desktop-light.png"),
    fullPage: true,
  });
  const changed = spawnSync(
    "docker",
    [
      "exec",
      "analytics-task08-api",
      "python",
      "-c",
      "from sqlalchemy import create_engine,update; from app.config import Settings; from app.models.articles import ingest_receipts; from datetime import datetime,timezone; engine=create_engine(Settings().database_url.get_secret_value()); connection=engine.connect(); connection.execute(update(ingest_receipts).values(updated_at=datetime.now(timezone.utc))); connection.commit(); connection.close()",
    ],
    { windowsHide: true, encoding: "utf8" },
  );
  expect(changed.status, changed.stderr).toBe(0);
  const nextResponse = page.waitForResponse(
    (response) =>
      response.url().includes("/api/v1/articles?") &&
      new URL(response.url()).searchParams.has("cursor"),
  );
  await page.getByRole("button", { name: "Next page", exact: true }).click();
  const next = await (await nextResponse).json();
  const continuationUrl = page.url();
  expect(next.items).toHaveLength(1);
  expect(next.refresh_required).toBe(true);
  await expect(
    page.getByRole("button", { name: "Refresh results", exact: true }),
  ).toBeVisible();
  expect(
    next.items.some((item: { id: string }) =>
      first.items.some((old: { id: string }) => old.id === item.id),
    ),
  ).toBeFalsy();
  await expect(
    page.getByText("0 selected on this page", { exact: true }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Previous page", exact: true })
    .click();
  await expect(page.locator(".result-meta")).toContainText(
    "25 rows on this page",
  );
  await page.getByRole("button", { name: "Sort Title", exact: true }).click();
  await expect(page).toHaveURL(/sort=-title/);
  await expect(
    page.getByRole("button", { name: "Previous page", exact: true }),
  ).toBeDisabled();
  const refreshed = page.waitForResponse(
    (response) =>
      response.url().includes("/api/v1/articles?") &&
      !new URL(response.url()).searchParams.has("cursor"),
  );
  // The old continuation advertised a changed database; refresh keeps this cohort.
  await page.goto(continuationUrl);
  await page
    .getByRole("button", { name: "Refresh results", exact: true })
    .click();
  await refreshed;
  await expect(page.getByRole("table", { name: "Articles" })).toBeVisible();
  await expect(page.getByLabel("Source filter")).toHaveValue("alpha");
  await expect(page.getByLabel("Search articles")).toHaveValue("Climate");
  await expect(page).not.toHaveURL(/cursor=/);
  await page.getByLabel("Theme", { exact: true }).selectOption("dark");
  await page.screenshot({
    path: info.outputPath("articles-desktop-dark.png"),
    fullPage: true,
  });
});
test("real article inspector keyboard, text safety, versions and incomplete lineage", async ({
  page,
}, info) => {
  await signIn(page);
  const row = page.getByRole("button", {
    name: "Climate policy 00",
    exact: true,
  });
  await row.focus();
  await page.keyboard.press("Enter");
  const dialog = page.getByRole("dialog", { name: "Article inspector" });
  await expect(dialog).toBeVisible();
  await expect(
    dialog.getByRole("button", { name: "Close inspector" }),
  ).toBeFocused();
  await expect(dialog.locator(".article-body")).toContainText(
    "<script>window.injected = true</script>",
  );
  expect(await page.evaluate(() => "injected" in window)).toBe(false);
  await expect(
    dialog.getByRole("link", { name: "Open source" }),
  ).toHaveAttribute("rel", "noopener noreferrer");
  await dialog.getByRole("tab", { name: "Versions", exact: true }).click();
  await expect(dialog.locator(".revision-list li")).toHaveCount(3);
  await dialog.getByRole("tab", { name: "Observed lineage" }).click();
  await expect(dialog).toContainText("Incomplete provenance");
  await expect(dialog.locator(".lineage-list li")).toHaveCount(3);
  await expect(dialog).toContainText(
    "Operational event traces are unavailable",
  );
  await page.screenshot({
    path: info.outputPath("article-inspector-desktop.png"),
    fullPage: false,
  });
  await dialog.getByRole("tab", { name: "Duplicates", exact: true }).click();
  await expect(dialog).toContainText("Duplicate classification is unavailable");
  await page.keyboard.press("Escape");
  await expect(dialog).not.toBeVisible();
  await expect(row).toBeFocused();
});
test("receipt grain, unavailable content and mobile layout", async ({
  page,
}, info) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await signIn(
    page,
    "?grain=receipt&quality_flags[]=quarantined_receipt&sort=title&limit=25",
  );
  await expect(page.getByLabel("Time basis")).toHaveValue("received");
  await expect(
    page.getByText(/Includes unresolved and quarantined deliveries/),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Untitled receipt", exact: true }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Untitled receipt", exact: true })
    .click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toContainText("Article body is unknown");
  await expect(dialog).toContainText("Source link unavailable");
  await dialog.getByRole("tab", { name: "Observed lineage" }).click();
  await expect(dialog.locator(".lineage-list")).toContainText("quarantined");
  await page.screenshot({
    path: info.outputPath("article-inspector-mobile.png"),
    fullPage: false,
  });
  await page.keyboard.press("Escape");
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBeTruthy();
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.screenshot({
    path: info.outputPath("articles-mobile.png"),
    fullPage: true,
  });
});

test("cursor history stays scoped through shell filters and browser Back Forward", async ({
  page,
}) => {
  const failures: number[] = [];
  page.on("response", (response) => {
    if (
      response.url().includes("/api/v1/articles?") &&
      response.status() >= 400
    )
      failures.push(response.status());
  });
  await signIn(page, "?source=alpha&limit=5&sort=title");
  const next = page.getByRole("button", { name: "Next page", exact: true }),
    previous = page.getByRole("button", { name: "Previous page", exact: true });
  await next.click();
  await expect(page.locator("tbody .article-title").first()).toHaveText(
    "Climate policy 12",
  );
  const alphaSecond = page.url();
  await next.click();
  await expect(page.locator("tbody .article-title").first()).toHaveText(
    "Climate policy 22",
  );
  const source = page.getByLabel("Source filter");
  await source.fill("beta");
  await source.press("Enter");
  await expect(page.locator("tbody .article-title").first()).toHaveText(
    "Climate policy 00",
  );
  await expect(previous).toBeDisabled();
  const betaFirst = page.url();
  await next.click();
  await expect(page.locator("tbody .article-title").first()).toHaveText(
    "Climate policy 09",
  );
  const betaSecond = page.url();
  await page.goBack();
  await expect(page).toHaveURL(betaFirst);
  await expect(previous).toBeDisabled();
  await page.goBack();
  await expect(page).toHaveURL(alphaSecond);
  await expect(previous).toBeEnabled();
  await page.goForward();
  await expect(page).toHaveURL(betaFirst);
  await expect(previous).toBeDisabled();
  await page.goForward();
  await expect(page).toHaveURL(betaSecond);
  await expect(previous).toBeEnabled();
  await previous.click();
  await expect(page.locator("tbody .article-title").first()).toHaveText(
    "Climate policy 00",
  );
  await expect(page).not.toHaveURL(/cursor=/);
  await expect(source).toHaveValue("beta");
  expect(failures).toEqual([]);
});
