import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

for (const [theme, width] of [["light", 1440], ["dark", 390]] as const) {
  test(`dashboard keyboard, accessible chart and contrast in ${theme} at ${width}px`, async ({ page }, info) => {
    await page.setViewportSize({ width, height: 960 });
    await page.emulateMedia({ reducedMotion: "reduce", colorScheme: theme });
    await page.goto("/dashboards?range=24h");
    await page.getByLabel("Email").fill("analyst@example.test");
    await page.getByLabel("Password", { exact: true }).fill("local-insights-test-password");
    await page.getByRole("button", { name: "Sign in", exact: true }).click();
    const chart = page.getByRole("img", { name: "Categories chart", exact: true });
    await expect(chart).toBeVisible();
    await page.getByLabel("Theme", { exact: true }).selectOption(theme);
    await expect(chart).toHaveAccessibleDescription(/Open articles/);
    const data = page.getByRole("table", { name: "Categories data", exact: true });
    await expect(data.getByRole("columnheader").first()).toBeVisible();
    const action = data.getByRole("button", { name: /Open articles: politics, current/i });
    await expect(action).toBeVisible();
    await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
    const result = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"]).analyze();
    await info.attach("accessibility-results", { body: JSON.stringify(result.violations), contentType: "application/json" });
    expect(result.violations.map(v => ({ id: v.id, elements: v.nodes.map(n => n.target) }))).toEqual([]);
    await action.focus();
    await page.keyboard.press("Shift+Tab");
    await page.keyboard.press("Tab");
    await expect(action).toBeFocused();
    expect(await action.evaluate(el => getComputedStyle(el).outlineStyle)).not.toBe("none");
    await page.keyboard.press("Enter");
    await expect(page.getByRole("table", { name: "Articles", exact: true })).toBeVisible();
  });
}
