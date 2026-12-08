import { test, expect, type Page } from "@playwright/test";
import path from "node:path";
async function signIn(page: Page, email = "browser@example.test") {
  await page.getByLabel("Email").fill(email);
  await page
    .getByLabel("Password", { exact: true })
    .fill("browser-test-password-123");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Explore", exact: true }),
  ).toBeVisible();
}
test("authenticated saved filters and columns restore across sessions with stale-edit recovery", async ({
  page,
  browser,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto(
    "/explore?range=24h&grain=revision&time_basis=scraped&timezone=America%2FNew_York&q=Climate&sort=title&limit=25",
  );
  await signIn(page);
  await expect(
    page.getByRole("table", { name: "Articles", exact: true }),
  ).toBeVisible();
  await page.getByText("Columns", { exact: true }).click();
  await page.getByLabel("Show Source", { exact: true }).uncheck();
  await page.getByLabel("Title width", { exact: true }).fill("440");
  await page.getByLabel("View name", { exact: true }).fill("Morning desk");
  await page
    .getByRole("button", { name: "Save new view", exact: true })
    .click();
  await page
    .getByRole("button", { name: "Restore Morning desk", exact: true })
    .click();
  await expect(page).toHaveURL(/view=/);
  expect(new URL(page.url()).searchParams.get("timezone")).toBe(
    "America/New_York",
  );
  const id = new URL(page.url()).searchParams.get("view")!;
  const saved = (await (await page.request.get("/api/v1/views/" + id)).json())
    .item;
  expect(
    saved.column_spec.find((c: { id: string }) => c.id === "source").visible,
  ).toBe(false);
  expect(
    saved.column_spec.find((c: { id: string }) => c.id === "title").width,
  ).toBe(440);
  expect(saved.filter_spec.q).toBe("Climate");
  expect(saved.filter_spec.limit).toBe(25);
  expect(new URL(page.url()).searchParams.get("from")).toBe(
    saved.filter_spec.from,
  );
  await page.getByText("Columns", { exact: true }).click();
  await page.getByLabel("Show Source", { exact: true }).check();
  await page.getByLabel("Title width", { exact: true }).fill("300");
  await page
    .getByRole("button", { name: "Restore Morning desk", exact: true })
    .click();
  await expect(
    page.getByRole("button", { name: "Sort Source", exact: true }),
  ).toHaveCount(0);
  await expect(page.getByLabel("Title width", { exact: true })).toHaveValue(
    "440",
  );
  const context = await browser.newContext();
  const second = await context.newPage();
  await second.goto("/explore?view=" + id);
  await signIn(second);
  await expect(
    second.getByLabel("Search articles", { exact: true }),
  ).toHaveValue("Climate");
  await second.getByText("Columns", { exact: true }).click();
  await expect(
    second.getByLabel("Show Source", { exact: true }),
  ).not.toBeChecked();
  await expect(second.getByLabel("Title width", { exact: true })).toHaveValue(
    "440",
  );
  await second.getByLabel("View name", { exact: true }).fill("Second desk");
  await second
    .getByRole("button", { name: "Update selected view", exact: true })
    .click();
  await expect(
    second.getByText("Selected: Second desk · v2", { exact: true }),
  ).toBeVisible();
  await page.getByLabel("View name", { exact: true }).fill("Stale desk");
  await page
    .getByRole("button", { name: "Update selected view", exact: true })
    .click();
  await expect(page.getByRole("alert")).toContainText("Resource changed");
  await page.screenshot({
    path: path.resolve(
      "../../.superpowers/sdd/2026-10-17-pipeline-analytics-console/task-19-evidence/workspace-conflict.png",
    ),
    fullPage: true,
  });
  await page
    .getByRole("button", { name: "Reload selected view", exact: true })
    .click();
  await expect(page.getByLabel("View name", { exact: true })).toHaveValue(
    "Second desk",
  );
  await expect(
    page.getByRole("button", { name: "Restore Second desk", exact: true }),
  ).toContainText("v2");
  // Inspect the first visible content revision; verify its exact ID is used by the annotation.
  const detailResponse = page.waitForResponse(
    (r) =>
      r.request().method() === "GET" &&
      /\/api\/v1\/articles\/[^/?]+$/.test(new URL(r.url()).pathname),
  );
  await page
    .getByRole("button", { name: "Climate policy 00", exact: true })
    .first()
    .click();
  const inspected = (await (await detailResponse).json()).item;
  const annotation = page.waitForResponse(
    (r) => r.url().endsWith("/api/v1/annotations") && r.request().method() === "POST",
  );
  const inspector = page.getByRole("dialog", { name: "Article inspector" });
  await inspector
    .getByLabel("Annotation text", { exact: true })
    .fill("<img src=x onerror=alert(1)> **plain**");
  await inspector
    .getByRole("button", { name: "Add note", exact: true })
    .click();
  const savedNote = await annotation;
  expect(savedNote.ok()).toBeTruthy();
  expect((await savedNote.json()).item.target_id).toBe(inspected.id);
  await expect(
    inspector.getByText("<img src=x onerror=alert(1)> **plain**", {
      exact: true,
    }),
  ).toBeVisible();
  await expect(inspector.locator(".annotation-list img")).toHaveCount(0);
  await page
    .getByRole("button", { name: "Close inspector", exact: true })
    .click();
  const outsider = await browser.newContext();
  const other = await outsider.newPage();
  await other.goto("/explore?view=" + id);
  await signIn(other, "other@example.test");
  await expect(other.getByRole("alert")).toContainText("Resource not found");
  expect((await other.request.get("/api/v1/views/" + id)).status()).toBe(404);
  const evidence = path.resolve(
    "../../.superpowers/sdd/2026-10-17-pipeline-analytics-console/task-19-evidence",
  );
  await page.screenshot({
    path: path.join(evidence, "workspace-light.png"),
    fullPage: true,
  });
  await page.getByLabel("Theme", { exact: true }).selectOption("dark");
  await page.screenshot({
    path: path.join(evidence, "workspace-dark.png"),
    fullPage: true,
  });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({
    path: path.join(evidence, "workspace-mobile.png"),
    fullPage: true,
  });
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
  expect(errors).toEqual([]);
  await context.close();
  await outsider.close();
});

test("signed saved-view paging detects a real intervening mutation and refreshes explicitly", async ({
  page,
}) => {
  await page.goto("/explore?range=24h");
  await signIn(page);
  const me = await (await page.request.get("/api/v1/me")).json();
  const headers = {
    "X-CSRF-Token": me.csrf_token,
    Origin: "http://127.0.0.1:3000",
  };
  for (let i = 0; i < 52; i++) {
    const created = await page.request.post("/api/v1/views", {
      headers,
      data: { title: "Page view " + i, filter_spec: {}, column_spec: [] },
    });
    expect(created.status()).toBe(200);
  }
  const firstResponse = page.waitForResponse(
    (r) =>
      r.request().method() === "GET" &&
      new URL(r.url()).pathname === "/api/v1/views" &&
      !new URL(r.url()).searchParams.has("cursor"),
  );
  await page.reload();
  const first = await (await firstResponse).json();
  expect(first.items).toHaveLength(50);
  expect(first.next_cursor).toBeTruthy();
  expect(first.refresh_required).toBe(false);
  expect(
    (
      await page.request.post("/api/v1/views", {
        headers,
        data: { title: "Intervening view", filter_spec: {}, column_spec: [] },
      })
    ).status(),
  ).toBe(200);
  const continuedResponse = page.waitForResponse(
    (r) =>
      r.request().method() === "GET" &&
      new URL(r.url()).pathname === "/api/v1/views" &&
      new URL(r.url()).searchParams.has("cursor"),
  );
  await page.getByRole("button", { name: "More views", exact: true }).click();
  const continued = await continuedResponse;
  expect(new URL(continued.url()).searchParams.get("cursor")).toBe(
    first.next_cursor,
  );
  expect(new URL(continued.url()).searchParams.has("offset")).toBe(false);
  expect((await continued.json()).refresh_required).toBe(true);
  await expect(
    page.getByText(
      "Saved views changed while paging. These results are live; refresh to start again.",
      { exact: true },
    ),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "More views", exact: true }),
  ).toBeDisabled();
  await page.screenshot({
    path: path.resolve(
      "../../.superpowers/sdd/2026-10-17-pipeline-analytics-console/task-19-evidence/workspace-pagination-refresh.png",
    ),
    fullPage: true,
  });
  const refreshedResponse = page.waitForResponse(
    (r) =>
      r.request().method() === "GET" &&
      new URL(r.url()).pathname === "/api/v1/views" &&
      !new URL(r.url()).searchParams.has("cursor"),
  );
  await page
    .getByRole("button", { name: "Refresh saved views", exact: true })
    .click();
  expect((await (await refreshedResponse).json()).refresh_required).toBe(false);
  await expect(
    page.getByRole("button", { name: "Restore Intervening view", exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Refresh saved views", exact: true }),
  ).toHaveCount(0);
});
