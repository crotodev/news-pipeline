import { test, expect } from "@playwright/test";
import path from "node:path";
const SHA = "a".repeat(64);
test("actual analytics API model provenance, drift and explicitly selected reviewed history", async ({
  page,
}, info) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const external: string[] = [];
  page.on("request", (r) => {
    if (
      !r.url().startsWith("http://127.0.0.1:") &&
      !r.url().startsWith("data:")
    )
      external.push(r.url());
  });
  await page.goto("/models?range=24h&grain=revision&time_basis=received");
  await page.getByLabel("Email").fill("analyst@example.test");
  await page
    .getByLabel("Password", { exact: true })
    .fill("local-models-test-password");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Models", exact: true }),
  ).toBeVisible();
  const me = await (await page.request.get("/api/v1/me")).json();
  const quality = await (
    await page.request.get("/api/v1/quality?grain=revision&time_basis=received")
  ).json();
  const articles = await (
    await page.request.get(
      "/api/v1/articles?grain=revision&time_basis=received",
    )
  ).json();
  const id = articles.items[0].id;
  const article = (
    await (
      await page.request.get("/api/v1/articles/" + encodeURIComponent(id))
    ).json()
  ).item;
  const spec = {
    article_id: id,
    expected_evidence: {
      revision_id: article.revision_id,
      result_id: article.result_id,
      model_version_ids: article.model_version_ids,
    },
    dimension: "category",
    label: "Artist",
    model_version_id: SHA,
    expected_version: 0,
    sample: {
      filters: quality.filters,
      watermark: quality.watermark,
      rule_version: 1,
    },
  };
  const first = await page.request.post("/api/v1/reviews", {
    data: spec,
    headers: { "X-CSRF-Token": me.csrf_token, Origin: "http://127.0.0.1:3000" },
  });
  expect(first.status()).toBe(200);
  const review = (await first.json()).item;
  const second = await page.request.post("/api/v1/reviews", {
    data: {
      ...spec,
      label: "Company",
      review_id: review.id,
      expected_version: 1,
    },
    headers: { "X-CSRF-Token": me.csrf_token, Origin: "http://127.0.0.1:3000" },
  });
  expect(second.status()).toBe(200);
  const serving = page
    .locator(".model-card")
    .filter({ has: page.getByText(SHA, { exact: true }) });
  await expect(serving.getByText("Company", { exact: true })).toBeVisible();
  await expect(serving.getByText("Artist", { exact: true })).toBeVisible();
  await expect(
    serving.getByText("Verified export linkage", { exact: true }),
  ).toBeVisible();
  await serving
    .getByRole("button", { name: "Inspect topic " + SHA, exact: true })
    .click();
  await expect(page.locator(".model-distributions")).toContainText("0.00000");
  await expect(page.locator(".model-distributions")).toContainText(
    "Current 30 / baseline 30 eligible samples",
  );
  await expect(
    page.getByText("Learning curves were not recorded in this manifest."),
  ).toBeVisible();
  const choices = page.locator(".review-choice");
  await expect(choices).toHaveCount(2);
  await choices.filter({ hasText: "v1" }).getByRole("checkbox").check();
  const request = page.waitForRequest((r) => r.url().includes("/evaluation?"));
  await page
    .getByRole("button", { name: "Evaluate selected reviews (1)", exact: true })
    .click();
  const actual = await request;
  expect(
    JSON.parse(new URL(actual.url()).searchParams.get("selection")!),
  ).toEqual([{ review_id: review.id, version: 1 }]);
  await expect(page.locator(".selected-evaluation")).toContainText(
    "sample accuracy 0.0%",
  );
  await choices.filter({ hasText: "v2" }).getByRole("checkbox").check();
  await expect(
    choices.filter({ hasText: "v1" }).getByRole("checkbox"),
  ).not.toBeChecked();
  await page
    .getByRole("button", { name: "Evaluate selected reviews (1)", exact: true })
    .click();
  await expect(page.locator(".selected-evaluation")).toContainText(
    "sample accuracy 100.0%",
  );
  await page.getByText("Selected sample provenance", { exact: true }).click();
  await expect(page.locator(".selected-evaluation")).toContainText(
    "matched_at_review_time",
  );
  await expect(page.locator(".model-evaluation")).toContainText(
    "no probability or representativeness claim",
  );
  const evidence = path.resolve(
    "../../.superpowers/sdd/2026-10-17-pipeline-analytics-console/task-18-evidence",
  );
  await page.screenshot({
    path: path.join(evidence, "task-18-models-light.png"),
    fullPage: true,
  });
  await page.getByLabel("Theme", { exact: true }).selectOption("dark");
  await page.screenshot({
    path: path.join(evidence, "task-18-models-dark.png"),
    fullPage: true,
  });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({
    path: path.join(evidence, "task-18-models-mobile.png"),
    fullPage: true,
  });
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
  expect(errors).toEqual([]);
  expect(external).toEqual([]);
});
