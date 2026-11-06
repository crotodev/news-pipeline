import { test, expect, type Page } from "@playwright/test";
import path from "node:path";
const evidence = path.resolve(
  "../../.superpowers/sdd/2026-10-17-pipeline-analytics-console/task-20-evidence",
);
async function login(page: Page, email = "browser@example.test") {
  await page.getByLabel("Email address", { exact: true }).fill(email);
  await page
    .getByLabel("Password", { exact: true })
    .fill("browser-test-password-123");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(
    page.getByRole("button", { name: "Saved dashboards", exact: true }),
  ).toBeVisible();
}
async function headers(page: Page) {
  const me = await (await page.request.get("/api/v1/me")).json();
  return { "X-CSRF-Token": me.csrf_token, Origin: "http://127.0.0.1:3000" };
}
test("real authenticated composer persists exact queries and keyboard layout, publishes immutable snapshots, clones, compares and recovers conflicts", async ({
  page,
  browser,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const queries: Record<string, any>[] = [];
  page.on("request", (request) => {
    if (request.url().endsWith("/analytics/query"))
      queries.push(request.postDataJSON());
  });
  await page.goto(
    "/dashboards?composer=new&range=24h&timezone=America%2FNew_York",
  );
  await login(page);
  await page
    .getByRole("button", { name: "Use source template", exact: true })
    .click();
  const widget = page.getByRole("region", {
    name: "Widget: Source comparison",
    exact: true,
  });
  await widget
    .getByRole("button", { name: "Edit widget", exact: true })
    .focus();
  await page.keyboard.press("Enter");
  await widget.getByRole("button", { name: "Move right", exact: true }).focus();
  await page.keyboard.press("Enter");
  await widget.getByRole("button", { name: "Narrower", exact: true }).focus();
  await page.keyboard.press("Enter");
  await expect(widget).toHaveAttribute("data-x", "1");
  await expect(widget).toHaveAttribute("data-width", "5");
  await expect(
    page.getByRole("button", { name: "Save draft", exact: true }),
  ).toBeEnabled();
  await page
    .getByLabel("Widget title", { exact: true })
    .fill("Climate sources");
  await page
    .getByLabel("Search within widget", { exact: true })
    .fill("Climate");
  await page.screenshot({
    path: path.join(evidence, "dashboard-query-editor.png"),
    fullPage: true,
  });
  await page.getByRole("button", { name: "Apply widget", exact: true }).click();
  await page
    .getByLabel("Dashboard title", { exact: true })
    .fill("Morning signal desk");
  await page
    .getByRole("combobox", { name: "Dashboard visibility", exact: true })
    .selectOption("shared");
  await page.getByRole("button", { name: "Save draft", exact: true }).click();
  await expect(page).toHaveURL(/dashboard=/);
  const id = new URL(page.url()).searchParams.get("dashboard")!;
  const auth = await headers(page);
  let saved = (
    await (await page.request.get("/api/v1/dashboards/" + id)).json()
  ).item;
  expect(saved.document.widgets[0].layout).toEqual({
    x: 1,
    y: 0,
    width: 5,
    height: 4,
  });
  expect(saved.document.widgets[0].query.filters.q).toBe("Climate");
  expect(saved.document.widgets[0].query.filters.from).toBeNull();
  await page.reload();
  await expect(page.getByLabel("Dashboard title", { exact: true })).toHaveValue(
    "Morning signal desk",
  );
  const climate = page.getByRole("region", {
    name: "Widget: Climate sources",
    exact: true,
  });
  await expect(climate).toHaveAttribute("data-width", "5");
  await expect(
    climate.getByRole("table", { name: "Climate sources data", exact: true }),
  ).toBeVisible();
  // Confirmed discard must reset the same editor instance and re-arm the next edit.
  for (const target of ["same dashboard", "Saved dashboards"]) {
    await page
      .getByLabel("Dashboard title", { exact: true })
      .fill("Discard this title");
    await (
      target === "same dashboard"
        ? page.getByRole("button", { name: /Morning signal desk shared/ })
        : page.getByRole("button", { name: "Saved dashboards", exact: true })
    ).click();
    await page
      .getByRole("button", { name: "Discard and continue", exact: true })
      .click();
    await expect(
      page.getByLabel("Dashboard title", { exact: true }),
    ).toHaveValue("Morning signal desk");
    await page
      .getByLabel("Dashboard title", { exact: true })
      .fill("Later guarded title");
    await page
      .getByRole("button", { name: "New dashboard", exact: true })
      .click();
    await expect(
      page.getByRole("dialog", {
        name: "Discard unsaved changes?",
        exact: true,
      }),
    ).toBeVisible();
    await page
      .getByRole("button", { name: "Keep editing", exact: true })
      .click();
    await expect(
      page.getByLabel("Dashboard title", { exact: true }),
    ).toHaveValue("Later guarded title");
    await page
      .getByRole("button", { name: "Discard changes", exact: true })
      .click();
    await page
      .getByRole("button", { name: "Discard and continue", exact: true })
      .click();
  }
  const query = queries.filter((q) => q.filters.q === "Climate").at(-1)!;
  expect(Date.parse(query.filters.to) - Date.parse(query.filters.from)).toBe(
    86400000,
  );
  await page
    .getByRole("button", { name: /Morning signal desk shared/ })
    .click();
  await page
    .getByLabel("Dashboard title", { exact: true })
    .fill("Navigation draft");
  await page.evaluate(() => window.history.back());
  await expect(
    page.getByRole("dialog", { name: "Discard unsaved changes?", exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Keep editing", exact: true }).click();
  await expect(page.getByLabel("Dashboard title", { exact: true })).toHaveValue(
    "Navigation draft",
  );
  await expect(
    page.getByRole("combobox", { name: "Time range", exact: true }),
  ).toHaveValue("24h");
  await page
    .getByRole("button", { name: "Discard changes", exact: true })
    .click();
  await page
    .getByRole("button", { name: "Discard and continue", exact: true })
    .click();
  await page
    .getByRole("button", { name: "Publish saved revision", exact: true })
    .click();
  await expect(
    page.getByText(/Published revision: [a-f0-9-]{32,36}/),
  ).toBeVisible();
  saved = (await (await page.request.get("/api/v1/dashboards/" + id)).json())
    .item;
  const published = saved.published_revision_id;
  expect(published).toBeTruthy();
  const outsider = await browser.newContext(),
    reader = await outsider.newPage();
  await reader.goto("/dashboards?dashboard=" + id);
  await login(reader, "other@example.test");
  await expect(
    reader.getByLabel("Dashboard title", { exact: true }),
  ).toHaveValue("Morning signal desk");
  await expect(
    reader.getByRole("button", { name: "Save draft", exact: true }),
  ).toHaveCount(0);
  await page
    .getByLabel("Dashboard title", { exact: true })
    .fill("Unpublished title");
  await page.getByRole("button", { name: "Save draft", exact: true }).click();
  await expect(
    page.getByRole("status", { name: "Save status", exact: true }),
  ).toContainText("Saved");
  await reader.reload();
  await expect(
    reader.getByLabel("Dashboard title", { exact: true }),
  ).toHaveValue("Morning signal desk");
  await reader
    .getByRole("button", { name: "Clone dashboard", exact: true })
    .click();
  await expect(reader).not.toHaveURL(new RegExp("dashboard=" + id));
  const cloneId = new URL(reader.url()).searchParams.get("dashboard")!;
  const clone = (
    await (await reader.request.get("/api/v1/dashboards/" + cloneId)).json()
  ).item;
  expect(clone.owner_id).toBe("other");
  expect(clone.visibility).toBe("private");
  expect(clone.published_revision_id).toBeNull();
  expect(clone.document).toEqual(saved.document);
  const current = (
    await (await page.request.get("/api/v1/dashboards/" + id)).json()
  ).item;
  const changed = await page.request.put("/api/v1/dashboards/" + id, {
    headers: { ...auth, "If-Match": `"${current.version}"` },
    data: {
      title: "Concurrent desk",
      visibility: current.visibility,
      document: current.document,
    },
  });
  expect(changed.status()).toBe(200);
  await page
    .getByLabel("Dashboard title", { exact: true })
    .fill("Local stale desk");
  await page.getByRole("button", { name: "Save draft", exact: true }).click();
  await expect(page.getByRole("alert")).toContainText("Resource changed");
  await page.screenshot({
    path: path.join(evidence, "dashboard-conflict.png"),
    fullPage: true,
  });
  await page
    .getByRole("button", { name: "Reload latest dashboard", exact: true })
    .click();
  await page.getByRole("button", { name: "Keep editing", exact: true }).click();
  await expect(page.getByLabel("Dashboard title", { exact: true })).toHaveValue(
    "Local stale desk",
  );
  await page
    .getByRole("button", { name: "Reload latest dashboard", exact: true })
    .click();
  await page
    .getByRole("button", { name: "Discard and continue", exact: true })
    .click();
  await expect(page.getByLabel("Dashboard title", { exact: true })).toHaveValue(
    "Concurrent desk",
  );
  await page
    .getByRole("button", { name: "Compare revisions", exact: true })
    .click();
  await expect(
    page.getByRole("combobox", { name: "Earlier revision", exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("region", { name: "Revision comparison", exact: true }),
  ).toContainText("Climate sources");
  const history = (
    await (await page.request.get(`/api/v1/dashboards/${id}/revisions`)).json()
  ).items;
  expect(history.some((r: { id: string }) => r.id === published)).toBe(true);
  await page.screenshot({
    path: path.join(evidence, "dashboard-desktop.png"),
    fullPage: true,
  });
  await page.getByLabel("Theme", { exact: true }).selectOption("dark");
  await page.screenshot({
    path: path.join(evidence, "dashboard-dark.png"),
    fullPage: true,
  });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({
    path: path.join(evidence, "dashboard-mobile.png"),
    fullPage: true,
  });
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  await page
    .getByRole("button", { name: "Compare revisions", exact: true })
    .click();
  const selected = climate.getByRole("button", {
    name: /Open articles: alpha, current/,
  });
  await expect(selected).toBeVisible();
  await selected.focus();
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/explore\?/);
  expect(new URL(page.url()).searchParams.get("q")).toBe("Climate");
  const cohort = JSON.parse(new URL(page.url()).searchParams.get("cohort")!);
  expect(cohort).toContainEqual(
    expect.objectContaining({ field: "source", values: ["alpha"] }),
  );
  expect(errors).toEqual([]);
  await outsider.close();
});
test("real signed dashboard and revision pagination exposes refresh after database changes", async ({
  page,
}) => {
  await page.goto("/dashboards?workspace=saved");
  await login(page);
  const auth = await headers(page);
  const document = {
    schema_version: 1,
    time_semantics: "fixed_utc_intervals_display_timezone_only",
    widgets: [],
  };
  let last: any;
  for (let i = 0; i < 52; i++) {
    const response = await page.request.post("/api/v1/dashboards", {
      headers: auth,
      data: { title: `Page dashboard ${i}`, document },
    });
    expect(response.status()).toBe(200);
    last = (await response.json()).item;
  }
  await page.reload();
  await expect(
    page.getByRole("button", { name: "More dashboards", exact: true }),
  ).toBeEnabled();
  await page.request.post("/api/v1/dashboards", {
    headers: auth,
    data: { title: "Intervening dashboard", document },
  });
  await page
    .getByRole("button", { name: "More dashboards", exact: true })
    .click();
  await expect(
    page.getByText(
      "Dashboards changed while paging. Refresh to start a new traversal.",
      { exact: true },
    ),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "More dashboards", exact: true }),
  ).toBeDisabled();
  await page
    .getByRole("button", { name: "Refresh dashboard list", exact: true })
    .click();
  await expect(
    page.getByRole("button", { name: /Intervening dashboard/ }),
  ).toBeVisible();
  for (let i = 0; i < 51; i++) {
    const response = await page.request.put("/api/v1/dashboards/" + last.id, {
      headers: { ...auth, "If-Match": `"${last.version}"` },
      data: { title: `History ${i}`, document },
    });
    expect(response.status()).toBe(200);
    last = (await response.json()).item;
  }
  await page.goto("/dashboards?dashboard=" + last.id);
  await page
    .getByRole("button", { name: "Compare revisions", exact: true })
    .click();
  await expect(
    page.getByRole("button", { name: "More revisions", exact: true }),
  ).toBeEnabled();
  await page.request.put("/api/v1/dashboards/" + last.id, {
    headers: { ...auth, "If-Match": `"${last.version}"` },
    data: { title: "History latest", document },
  });
  await page
    .getByRole("button", { name: "More revisions", exact: true })
    .click();
  await expect(
    page.getByText(
      "Revision history changed while paging. Refresh to restart.",
      { exact: true },
    ),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "More revisions", exact: true }),
  ).toBeDisabled();
  await page
    .getByRole("button", { name: "Refresh revision history", exact: true })
    .click();
  await expect(
    page.getByRole("combobox", { name: "Later revision", exact: true }),
  ).toContainText("v53");
});
