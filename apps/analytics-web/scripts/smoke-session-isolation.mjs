import { chromium, expect } from "@playwright/test";

const [live, demo] = process.argv.slice(2);
const browser = await chromium.launch({ channel: process.env.ANALYTICS_BROWSER_CHANNEL || undefined });
try {
  const context = await browser.newContext();
  const page = await context.newPage();
  async function signIn(origin, prefix) {
    await page.goto(origin);
    await page.getByLabel("Email").fill(process.env[prefix + "_EMAIL"]);
    await page.getByLabel("Password", { exact: true }).fill(process.env[prefix + "_PASSWORD"]);
    const login = page.waitForResponse(r => r.url() === origin + "/api/v1/auth/login");
    await page.getByRole("button", { name: "Sign in", exact: true }).click();
    expect((await login).status()).toBe(200);
  }
  const me = origin => origin + "/api/v1/me";
  await signIn(live, "ANALYTICS_SMOKE");
  const liveId = (await (await context.request.get(me(live))).json()).user.id;
  expect((await context.cookies(me(demo))).some(c => c.name === "analytics_session")).toBe(false);
  expect((await context.request.get(me(demo))).status()).toBe(401);
  await signIn(demo, "ANALYTICS_DEMO");
  const demoId = (await (await context.request.get(me(demo))).json()).user.id;
  expect(demoId).not.toBe(liveId);
  expect((await (await context.request.get(me(live))).json()).user.id).toBe(liveId);
  const sessions = (await context.cookies()).filter(c => c.name === "analytics_session");
  expect(sessions.map(c => c.domain).sort()).toEqual([new URL(live).hostname, new URL(demo).hostname].sort());
  expect(new Set(sessions.map(c => c.value)).size).toBe(2);
  console.log("One browser context retained both authenticated sessions on", sessions.map(c => c.domain).join(", "));
} finally {
  await browser.close();
}
