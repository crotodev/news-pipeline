import { describe, it, expect } from "vitest";
import { readFileSync } from "node:fs";
const css = readFileSync("src/styles/tokens.css", "utf8");

function styleRules(rules: CSSRuleList): CSSStyleRule[] {
  return Array.from(rules).flatMap((rule) => {
    if ("selectorText" in rule && "style" in rule)
      return [rule as CSSStyleRule];
    if ("cssRules" in rule)
      return styleRules((rule as CSSGroupingRule).cssRules);
    return [];
  });
}
const element = document.createElement("style");
element.textContent = css;
document.head.append(element);
const rules = styleRules(element.sheet!.cssRules);
element.remove();

function colors(token: string) {
  return [
    ...new Set(
      rules
        .map((rule) => rule.style.getPropertyValue(token).trim())
        .filter(Boolean),
    ),
  ];
}
function luminance(hex: string) {
  expect(hex).toMatch(/^#[0-9a-f]{6}$/i);
  const channels = hex
    .slice(1)
    .match(/../g)!
    .map((channel) => {
      const value = parseInt(channel, 16) / 255;
      return value <= 0.04045
        ? value / 12.92
        : ((value + 0.055) / 1.055) ** 2.4;
    });
  return channels[0] * 0.2126 + channels[1] * 0.7152 + channels[2] * 0.0722;
}
describe("keyboard focus on the navigation rail", () => {
  it("uses the dedicated rail focus token on sidebar controls", () => {
    expect(
      rules.some(
        (rule) =>
          rule.selectorText.includes(".sidebar") &&
          rule.selectorText.includes(":focus-visible") &&
          rule.style.getPropertyValue("outline-color") === "var(--rail-focus)",
      ),
    ).toBe(true);
  });
  it("keeps every theme's rail focus token at or above 3:1 against every rail background", () => {
    const indicators = colors("--rail-focus");
    const backgrounds = colors("--rail");
    expect(indicators.length).toBeGreaterThan(0);
    expect(backgrounds.length).toBeGreaterThan(0);
    for (const indicator of indicators)
      for (const background of backgrounds) {
        const light = Math.max(luminance(indicator), luminance(background));
        const dark = Math.min(luminance(indicator), luminance(background));
        expect(
          (light + 0.05) / (dark + 0.05),
          indicator + " on " + background,
        ).toBeGreaterThanOrEqual(3);
      }
  });
});
