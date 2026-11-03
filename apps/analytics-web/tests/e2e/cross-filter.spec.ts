import { readFile } from "node:fs/promises";
import { test, expect, type Page } from "@playwright/test";
import type { AnalyticsResponse, AnalyticsPoint } from "../../src/lib/api";
import { articleParams } from "../../src/lib/api";
const search = "?range=24h&timezone=America%2FNew_York&compare=previous";
async function signIn(page: Page) {
  await page.goto("/dashboards" + search);
  await page.getByLabel("Email").fill("analyst@example.test");
  await page
    .getByLabel("Password", { exact: true })
    .fill("local-insights-test-password");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Read the signal." }),
  ).toBeVisible();
}
async function exactArticles(page: Page, point: AnalyticsPoint) {
  expect(point.drilldown_supported).toBe(true);
  expect(point.drilldown).toBeTruthy();
  const result = await page.request.get(
    "/api/v1/articles?" + articleParams({ ...point.drilldown, limit: 200 }),
  );
  expect(result.ok()).toBeTruthy();
  const data = await result.json();
  expect(data.items).toHaveLength(point.sample_count);
  expect(data.next_cursor).toBeNull();
  return data.items.map((row: { id: string }) => row.id).sort();
}
async function openAndCompare(
  page: Page,
  point: AnalyticsPoint,
  action: () => Promise<void>,
) {
  const ids = await exactArticles(page, point);
  const waiting = page.waitForResponse(
    (response) => response.url().includes("/api/v1/articles?") && response.ok(),
  );
  await action();
  const response = await (await waiting).json();
  expect(response.items.map((row: { id: string }) => row.id).sort()).toEqual(
    ids,
  );
  const url = new URL(page.url());
  expect(JSON.parse(url.searchParams.get("cohort") || "[]")).toEqual(
    point.drilldown?.cohort || [],
  );
  expect(Date.parse(url.searchParams.get("from")!)).toBe(
    Date.parse(point.drilldown!.from!),
  );
  expect(Date.parse(url.searchParams.get("to")!)).toBe(
    Date.parse(point.drilldown!.to!),
  );
  await expect(
    page.getByRole("table", { name: "Articles", exact: true }),
  ).toBeVisible();
}
test("authenticated PostgreSQL chart and keyboard cohorts equal explorer rows; themes, narrow layout and image export", async ({
  page,
}, info) => {
  test.setTimeout(120000);
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  const queries: AnalyticsResponse[] = [];
  const pending: Promise<void>[] = [];
  page.on("response", (response) => {
    if (response.url().endsWith("/api/v1/analytics/query") && response.ok())
      pending.push(
        response.json().then((data) => {
          queries.push(data);
        }),
      );
  });
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.setViewportSize({ width: 1440, height: 1100 });
  await signIn(page);
  await expect(
    page.getByRole("table", { name: "Categories data" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Pause live updates" }).click();
  await Promise.all(pending);
  const category = queries
    .find((result) => result.spec.dimension === "category")!
    .periods[0].points.find((point) => point.key === "politics")!;
  const categoryButton = page.getByRole("button", {
    name: "Open articles: politics, current",
  });
  await categoryButton.focus();
  await openAndCompare(page, category, () => page.keyboard.press("Enter"));
  await page.goto("/dashboards" + search);
  await expect(
    page.getByRole("table", { name: "Article volume data" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Pause live updates" }).click();
  await Promise.all(pending);
  const time = [...queries]
    .reverse()
    .find((result) => result.spec.dimension === "time")!.periods[0].points[0];
  // Real canvas hit: all current fixture rows share one UTC-day point. Legend occupies the top strip.
  const canvas = page.getByRole("img", { name: "Article volume chart" });
  const box = await canvas.boundingBox();
  expect(box).toBeTruthy();
  // Locate a rendered copper mark, then exercise the real canvas pointer handler.
  const mark = await canvas
    .locator("canvas")
    .first()
    .evaluate((element) => {
      const node = element as HTMLCanvasElement;
      const ratio = node.width / node.getBoundingClientRect().width;
      const pixels = node
        .getContext("2d")!
        .getImageData(0, 0, node.width, node.height).data;
      for (let y = Math.ceil(46 * ratio); y < node.height - 80 * ratio; y++)
        for (let x = Math.ceil(60 * ratio); x < node.width - 20 * ratio; x++) {
          const at = (y * node.width + x) * 4;
          if (
            pixels[at] === 174 &&
            pixels[at + 1] === 102 &&
            pixels[at + 2] === 71
          )
            return { x: x / ratio + 1, y: y / ratio + 1 };
        }
      throw new Error("Current-period canvas mark absent");
    });
  await openAndCompare(page, time, () => canvas.click({ position: mark }));
  await page.goto("/dashboards" + search + "&view=sources");
  await expect(
    page.getByRole("table", { name: "Source volume data" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Pause live updates" }).click();
  await Promise.all(pending);
  const source = [...queries]
    .reverse()
    .find(
      (result) =>
        result.spec.metric === "count" && result.spec.dimension === "source",
    )!;
  const other = source.periods[0].points.find((point) => point.is_other)!;
  expect(other).toBeTruthy();
  expect(
    other.drilldown?.cohort?.some(
      (predicate) =>
        predicate.kind === "labels" && predicate.operator === "not_in",
    ),
  ).toBe(true);
  await page.screenshot({
    path: info.outputPath("insights-desktop-light.png"),
    fullPage: true,
  });
  const downloadPromise = page.waitForEvent("download");
  await page
    .getByRole("button", { name: "Export Source volume image", exact: true })
    .click();
  const download = await downloadPromise;
  const artifact = info.outputPath("source-volume-context.png");
  await download.saveAs(artifact);
  const bytes = await readFile(artifact);
  expect(bytes.subarray(1, 4).toString()).toBe("PNG");
  expect(bytes.length).toBeGreaterThan(10000);
  await info.attach("Export with title, timezone, as-of and exact filters", {
    path: artifact,
    contentType: "image/png",
  });
  await page.getByLabel("Theme", { exact: true }).selectOption("dark");
  await page.screenshot({
    path: info.outputPath("insights-desktop-dark.png"),
    fullPage: true,
  });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole("heading", { name: "Read the signal." }).focus();
  await expect
    .poll(() => page.evaluate(() => document.documentElement.scrollWidth))
    .toBeLessThanOrEqual(390);
  await page.screenshot({
    path: info.outputPath("insights-mobile-dark.png"),
    fullPage: true,
  });
  await openAndCompare(page, other, () =>
    page
      .getByRole("region", { name: "Source volume", exact: true })
      .getByRole("button", {
        name: "Open articles: Other (remainder), current",
        exact: true,
      })
      .click(),
  );
  await page.goto("/dashboards" + search + "&view=confidence");
  await expect(
    page.getByRole("table", { name: "Confidence by model version data" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Pause live updates" }).click();
  await Promise.all(pending);
  const confidence = [...queries]
    .reverse()
    .find((result) => result.spec.metric === "confidence_histogram")!;
  expect(confidence.selected_model_versions).toContain("sentiment-v1");
  expect(confidence.selected_model_versions).toContain("sentiment-v2");
  const missing = confidence.periods[0].points.find(
    (point) => point.key === "missing",
  )!;
  expect(missing).toBeTruthy();
  const button = page
    .getByRole("button", { name: /Open articles: missing.*current/ })
    .first();
  await openAndCompare(page, missing, () => button.click());
  await page.goto("/dashboards" + search);
  await expect(
    page.getByRole("table", { name: "Lexical title terms data" }),
  ).toBeVisible();
  const lexical = page.getByRole("region", { name: "Lexical title terms" });
  await expect(
    lexical.getByText("Drilldown unavailable").first(),
  ).toBeVisible();
  await expect(
    lexical.getByRole("button", { name: /Open articles:/ }),
  ).toHaveCount(0);
  expect(errors).toEqual([]);
});
