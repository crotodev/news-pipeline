import { test, expect, type Page } from "@playwright/test";
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";
async function login(page: Page, user = "analyst", grain = "revision") {
  await page.goto(`/quality?range=24h&grain=${grain}&time_basis=received`);
  await page.getByLabel("Email").fill(user + "@example.test");
  await page
    .getByLabel("Password", { exact: true })
    .fill("local-quality-test-password");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Quality", exact: true }),
  ).toBeVisible();
}
test("actual API analyst review, stale conflict recovery, immutable model and viewer read only", async ({
  page,
  browser,
}, info) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await login(page);
  await page
    .getByRole("button", {
      name: "Inspect Missing publication date",
      exact: true,
    })
    .click();
  await expect(
    page.getByText("Quality record 0", { exact: true }),
  ).toBeVisible();
  const records = page.locator(".quality-records tbody tr");
  await expect(records).toHaveCount(2);
  await records
    .filter({ hasText: "Quality record 0" })
    .getByRole("button", { name: "Review record" })
    .click();
  await expect(page.getByLabel("Article evidence")).toContainText(
    "Private browser fixture body",
  );
  await expect(
    page.getByText(/Model prediction.*positive.*sentiment-review-v1/),
  ).toBeVisible();
  await page.getByLabel("Reviewed label", { exact: true }).fill("negative");
  const posted = page.waitForRequest(
    (r) => r.url().endsWith("/api/v1/reviews") && r.method() === "POST",
  );
  await page.getByRole("button", { name: "Save reviewed label" }).click();
  const spec = (await posted).postDataJSON();
  expect(spec.expected_evidence.revision_id).toBeTruthy();
  expect(spec.expected_evidence.result_id).toBeTruthy();
  expect(spec.expected_evidence.model_version_ids.sentiment).toBe(
    "sentiment-review-v1",
  );
  await expect(
    page.getByText("Saved version 1", { exact: true }),
  ).toBeVisible();
  await expect(page.locator(".review-history")).toContainText("negative");
  const history = await page.request.get(
    "/api/v1/reviews?revision_id=" +
      (
        await (
          await page.request.get(
            "/api/v1/articles/" + encodeURIComponent(spec.article_id),
          )
        ).json()
      ).item.revision_id,
  );
  const current = (await history.json()).items[0];
  expect(current.model_version_id).toBe("sentiment-review-v1");
  expect(current.sample_provenance.filter_membership).toBe(
    "verified_at_review_time",
  );
  expect(current.sample_provenance.watermark_status).toBe(
    "client_reported_not_verified",
  );
  const identity = await (await page.request.get("/api/v1/me")).json();
  const external = await page.request.post("/api/v1/reviews", {
    data: {
      ...spec,
      review_id: current.id,
      expected_version: 1,
      label: "neutral",
    },
    headers: {
      "X-CSRF-Token": identity.csrf_token,
      Origin: "http://127.0.0.1:3000",
    },
  });
  expect(external.status()).toBe(200);
  await page.getByLabel("Reviewed label", { exact: true }).fill("positive");
  await page.getByRole("button", { name: "Save reviewed label" }).click();
  await expect(page.getByRole("alert")).toContainText("Review changed");
  await expect(page.locator(".review-history")).toContainText("version 2");
  await page.getByRole("button", { name: "Save reviewed label" }).click();
  await expect(
    page.getByText("Saved version 3", { exact: true }),
  ).toBeVisible();
  await expect(page.locator(".review-history li")).toHaveCount(3);
  await expect(
    page.getByText(/Model prediction.*positive.*sentiment-review-v1/),
  ).toBeVisible();
  // Insert a competing prediction only in this disposable fixture database.
  const originalResult = spec.expected_evidence.result_id;
  expect(originalResult).toMatch(/^[a-f0-9]{64}$/);
  const sql = `INSERT INTO inference_results (id,input_event_id,revision_id,model_version_ids,sentiment_label,sentiment_score,category_label,category_score,inferred_at,errors,llm_json,provenance,result_order) SELECT 'quality-browser-replacement-result',input_event_id,revision_id,model_version_ids,'neutral',0.9,category_label,category_score,now(),errors,llm_json,provenance,'[2,"9999-01-01T00:00:00Z","replacement"]'::jsonb FROM inference_results WHERE id='${originalResult}'`;
  execFileSync(
    "docker",
    [
      "compose",
      "-p",
      "analytics-test-task17-browser",
      "-f",
      "compose.analytics-test.yml",
      "exec",
      "-T",
      "postgres",
      "psql",
      "-U",
      "analytics_test",
      "-d",
      "analytics_test",
      "--set",
      "ON_ERROR_STOP=1",
      "--command",
      sql,
    ],
    {
      cwd: fileURLToPath(new URL("../../../../", import.meta.url)),
      windowsHide: true,
      stdio: "pipe",
    },
  );
  await page.getByLabel("Reviewed label", { exact: true }).fill("negative");
  await page.getByRole("button", { name: "Save reviewed label" }).click();
  await expect(page.getByRole("alert")).toContainText(
    "Article evidence changed",
  );
  await expect(
    page.getByText(/Model prediction.*neutral.*sentiment-review-v1/),
  ).toBeVisible();
  await expect(page.getByLabel("Reviewed label", { exact: true })).toHaveValue(
    "",
  );
  await expect(
    page.getByRole("button", { name: "Save reviewed label" }),
  ).toBeDisabled();
  await expect(page.locator(".review-history li")).toHaveCount(3);
  const manualSave = page.waitForRequest(
    (r) => r.url().endsWith("/api/v1/reviews") && r.method() === "POST",
  );
  await page.getByLabel("Reviewed label", { exact: true }).fill("positive");
  await page.getByRole("button", { name: "Save reviewed label" }).click();
  const freshSpec = (await manualSave).postDataJSON();
  expect(freshSpec.expected_evidence.result_id).toBe(
    "quality-browser-replacement-result",
  );
  await expect(
    page.getByText("Saved version 4", { exact: true }),
  ).toBeVisible();
  await expect(page.locator(".review-history li")).toHaveCount(4);
  await page.screenshot({
    path: info.outputPath("task-17-analyst-review.png"),
    fullPage: true,
  });
  await page.getByLabel("Theme", { exact: true }).selectOption("dark");
  await page.screenshot({
    path: info.outputPath("task-17-analyst-dark.png"),
    fullPage: true,
  });
  const viewer = await browser.newContext();
  const v = await viewer.newPage();
  await login(v, "viewer");
  await v
    .getByRole("button", {
      name: "Inspect Missing publication date",
      exact: true,
    })
    .click();
  await v
    .locator(".quality-records tbody tr")
    .filter({ hasText: "Quality record 0" })
    .getByRole("button", { name: "Review record" })
    .click();
  await expect(v.getByText(/Analyze permission is required/)).toBeVisible();
  await expect(
    v.getByRole("button", { name: "Save reviewed label" }),
  ).toHaveCount(0);
  await expect(v.locator(".review-history li")).toHaveCount(4);
  await v.setViewportSize({ width: 390, height: 844 });
  await v.screenshot({
    path: info.outputPath("task-17-viewer-mobile.png"),
    fullPage: true,
  });
  expect(
    await v.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
  await viewer.close();
  expect(errors).toEqual([]);
});
test("actual API quarantined payload stays bounded and safely redacted", async ({
  page,
}, info) => {
  await login(page, "viewer", "receipt");
  await page
    .getByRole("button", {
      name: "Inspect Quarantined required fields",
      exact: true,
    })
    .click();
  await page.getByRole("button", { name: "Inspect payload" }).click();
  await expect(page.locator(".quality-selected pre")).toContainText("REDACTED");
  await expect(page.locator(".quality-selected pre")).not.toContainText(
    "private-browser-token",
  );
  await page.screenshot({
    path: info.outputPath("task-17-quarantine.png"),
    fullPage: true,
  });
});
