import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { test, expect } from "@playwright/test";
const root = fileURLToPath(new URL("../../../../", import.meta.url));
const args = [
  "compose",
  "-p",
  "analytics-test-task24",
  "-f",
  "compose.analytics-test.yml",
  "-f",
  "compose.analytics-operations-test.yml",
  "-f",
  "compose.analytics-alerts-test.yml",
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
test("real model transport outage fires explicit no-data, ack retains condition, fresh readiness recovers one episode", async ({
  page,
}, info) => {
  const errors: string[] = [],
    direct: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("request", (request) => {
    if (/:(9000|9108|9090)\//.test(request.url())) direct.push(request.url());
  });
  await page.setViewportSize({ width: 1440, height: 1100 });
  expect((await page.request.get("/api/v1/incidents")).status()).toBe(401);
  await page.goto("/alerts");
  await page.getByLabel("Email").fill("browser@example.test");
  await page
    .getByLabel("Password", { exact: true })
    .fill("browser-test-password-123");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Alerts", exact: true }),
  ).toBeVisible();
  await page.goto("/overview");
  await expect(
    page.getByRole("link", { name: "Investigate pipeline incidents ↗" }),
  ).toBeVisible();
  await page
    .getByRole("link", { name: "Investigate pipeline incidents ↗" })
    .click();
  // Verify the upgraded real collector's binding is scraped by the actual Prometheus.
  const binding = isolated([
    "exec",
    "-T",
    "tests",
    "python",
    "-c",
    "import httpx; d=httpx.get('http://prometheus:9090/api/v1/query',params={'query':'pipeline_analytics_binding'},timeout=5).json(); r=d['data']['result']; assert len(r)==1 and r[0]['metric']['group_name']=='news-analytics-v1' and r[0]['metric']['cluster_generation']=='integration-1' and r[0]['value'][1]=='1',d; print('Real Prometheus binding scrape verified:',r[0]['metric'])",
  ]);
  console.log(binding);
  console.log(
    "Owned fixture containers",
    isolated(["ps", "--format", "{{.ID}} {{.Name}} {{.Service}} {{.Image}}"]),
  );
  await page.getByRole("button", { name: "New rule", exact: true }).click();
  await page.getByLabel("Rule title").fill("Isolated model readiness");
  await page.getByLabel("Rolling window (seconds)").fill("30");
  await page.getByLabel("Persistence (seconds)").fill("0");
  await page.getByLabel("No-data policy").selectOption("fire");
  await page.getByRole("button", { name: "Preview rule", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Preview · normal" }),
  ).toBeVisible({ timeout: 30000 });
  await page.getByRole("button", { name: "Save rule", exact: true }).click();
  await expect(
    page.getByText(
      "Rule saved. Existing incidents retain their original triggering rule.",
    ),
  ).toBeVisible();
  await page.getByRole("button", { name: "Close editor" }).click();
  await expect
    .poll(
      async () => {
        const data = await (
          await page.request.get("/api/v1/alert-rules")
        ).json();
        return data.items[0]?.state;
      },
      { timeout: 45000 },
    )
    .toBe("normal");
  let stopped = false;
  try {
    isolated(["stop", "news-model-api"]);
    stopped = true;
    await expect
      .poll(
        async () => {
          const data = await (
            await page.request.get("/api/v1/incidents")
          ).json();
          return data.items.length;
        },
        { timeout: 60000 },
      )
      .toBe(1);
    await page
      .getByRole("button", { name: "Refresh incidents", exact: true })
      .click();
    await page
      .getByRole("link", {
        name: "Isolated model readiness · firing",
        exact: true,
      })
      .click();
    await expect(
      page.getByText("Condition: firing", { exact: true }),
    ).toBeVisible();
    const id = new URL(page.url()).searchParams.get("incident")!;
    const trigger = (
      await (await page.request.get(`/api/v1/incidents/${id}`)).json()
    ).item;
    expect(trigger.cause).toBe("no_data");
    expect(trigger.trigger.evidence.value).toBeNull();
    expect(trigger.trigger.evidence.coverage).toBe("unknown");
    console.log("Actual outage trigger", JSON.stringify(trigger));
    await page.getByRole("button", { name: "Acknowledge incident" }).click();
    await expect(page.getByText(/Acknowledged at/)).toBeVisible();
    await expect(
      page.getByText("No-data condition · Acknowledged", { exact: true }),
    ).toBeVisible();
    await expect(page.getByText(/Latest evidence: unknown/)).toBeVisible();
    await expect(
      page.getByText("Awaiting first evaluation · unknown evidence", {
        exact: true,
      }),
    ).toHaveCount(0);
    await expect(
      page.getByText("Condition: firing", { exact: true }),
    ).toBeVisible();
    await page
      .getByLabel("Incident note")
      .fill("Investigating <model> transport outage.");
    await page.getByRole("button", { name: "Add note", exact: true }).click();
    await expect(
      page.getByText("Investigating <model> transport outage.", {
        exact: true,
      }),
    ).toBeVisible();
    await page
      .getByRole("button", { name: "Silence notifications", exact: true })
      .click();
    const dialog = page.getByRole("dialog", {
      name: "Silence notifications",
      exact: true,
    });
    await expect(dialog.getByLabel("Silence reason")).toBeFocused();
    await dialog.getByLabel("Silence reason").fill("Isolated maintenance only");
    await dialog.getByRole("button", { name: "Create silence" }).click();
    await expect(
      page.getByText("Active silence", { exact: true }),
    ).toBeVisible();
    await page.getByRole("button", { name: "Revoke silence" }).click();
    await expect(
      page.getByText("Revoked silence", { exact: true }),
    ).toBeVisible();
    await page.screenshot({
      path: info.outputPath("incident-firing-light.png"),
      fullPage: true,
    });
    await page.getByLabel("Theme").selectOption("dark");
    await page.screenshot({
      path: info.outputPath("incident-firing-dark.png"),
      fullPage: true,
    });
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.setViewportSize({ width: 390, height: 844 });
    await page.screenshot({
      path: info.outputPath("incident-firing-mobile.png"),
      fullPage: true,
    });
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBeLessThanOrEqual(390);
    // Operational evidence has no article query. Exact returned bounds link to stored events honestly.
    const drill = page
      .getByRole("link", { name: "Inspect events in exact affected window ↗" })
      .first();
    const href = new URL((await drill.getAttribute("href"))!, page.url());
    expect(href.searchParams.get("from")).toBe(
      trigger.trigger.evidence.window_from,
    );
    expect(href.searchParams.get("to")).toBe(
      trigger.trigger.evidence.window_to,
    );
    const exactRead = page.waitForResponse((response) =>
      response.url().includes("/api/v1/events?"),
    );
    await drill.click();
    const actualRead = await exactRead;
    expect(actualRead.ok()).toBe(true);
    const actualParams = new URL(actualRead.url()).searchParams;
    expect(Date.parse(actualParams.get("from")!)).toBe(
      Date.parse(trigger.trigger.evidence.window_from),
    );
    expect(Date.parse(actualParams.get("to")!)).toBe(
      Date.parse(trigger.trigger.evidence.window_to),
    );
    await expect(
      page.getByRole("heading", { name: "Events", exact: true }),
    ).toBeVisible();
    await expect(
      page.getByRole("table", { name: "Structured events" }).or(
        page.getByRole("heading", {
          name: "No observations in this window",
          exact: true,
        }),
      ),
    ).toBeVisible();
    await page.goto(`/alerts?incident=${id}`);
    isolated(["start", "news-model-api"]);
    stopped = false;
    await expect
      .poll(
        async () => {
          const data = await (
            await page.request.get(`/api/v1/incidents/${id}`)
          ).json();
          return data.item.state;
        },
        { timeout: 65000 },
      )
      .toBe("resolved");
    await page
      .getByRole("button", { name: "Refresh incident", exact: true })
      .click();
    await expect(
      page.getByText("Condition: resolved", { exact: true }),
    ).toBeVisible();
    const recovered = (
      await (await page.request.get(`/api/v1/incidents/${id}`)).json()
    ).item;
    expect(recovered.trigger).toEqual(trigger.trigger);
    expect(recovered.acknowledged_at).not.toBeNull();
    expect(recovered.latest_evaluation.evidence.value).toBe(1);
    expect(
      Date.parse(recovered.latest_evaluation.evidence.collector_observed_at),
    ).toBeGreaterThan(
      Date.parse(trigger.latest_evaluation.evidence.collector_observed_at),
    );
    const all = await (await page.request.get("/api/v1/incidents")).json();
    expect(all.items).toHaveLength(1);
    console.log("Fresh readiness recovery", JSON.stringify(recovered));
    await page.setViewportSize({ width: 1440, height: 1100 });
    await page.screenshot({
      path: info.outputPath("incident-recovered-dark.png"),
      fullPage: true,
    });
    expect(errors).toEqual([]);
    expect(direct).toEqual([]);
  } finally {
    if (stopped) isolated(["start", "news-model-api"]);
  }
});
