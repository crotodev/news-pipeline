import { chromium, expect } from "@playwright/test";

const [base, marker] = process.argv.slice(2);
const browser = await chromium.launch({
  headless: true,
  ...(process.env.ANALYTICS_BROWSER_CHANNEL ? { channel: process.env.ANALYTICS_BROWSER_CHANNEL } : {}),
});
try {
  const page = await browser.newPage();
  await page.goto(base + "/explore?q=" + encodeURIComponent(marker));
  await page.getByLabel("Email").fill(process.env.ANALYTICS_SMOKE_EMAIL);
  await page.getByLabel("Password", { exact: true }).fill(process.env.ANALYTICS_SMOKE_PASSWORD);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  const title = page.getByRole("table", { name: "Articles" }).getByText("Console smoke " + marker, { exact: true });
  await expect(title).toBeVisible({ timeout: 30000 });
  await expect(page.locator(".coverage-note").first()).toContainText("Coverage:");
  await title.click();
  await page.getByRole("tab", { name: "Body" }).click();
  await expect(page.locator(".article-body")).toHaveText("Local synthetic article for " + marker + ".");
  if (process.env.ANALYTICS_SMOKE_SCREENSHOT) {
    await page.screenshot({ path: process.env.ANALYTICS_SMOKE_SCREENSHOT });
  }
  console.log("Authenticated browser rendered article, body and coverage.");
} finally {
  await browser.close();
}
