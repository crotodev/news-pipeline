import { describe, it, expect } from "vitest";
import { readFilters, resolveWindow, validTimezone } from "./filters";
describe("shareable time filters", () => {
  it("uses operation clocks and bounded article defaults", () => {
    expect(readFilters(new URLSearchParams(), "/explore").timeBasis).toBe(
      "scraped",
    );
    expect(readFilters(new URLSearchParams(), "/operations").timeBasis).toBe(
      "observed",
    );
    const now = new Date("2026-10-22T12:00:00Z");
    expect(resolveWindow("7d", "", "", now)).toEqual({
      from: "2026-10-15T12:00:00.000Z",
      to: "2026-10-22T12:00:00.000Z",
    });
  });
  it("resolves custom intervals and rejects invalid windows", () => {
    expect(
      resolveWindow(
        "custom",
        "2026-10-01T01:00:00+01:00",
        "2026-10-02T00:00:00Z",
      ).from,
    ).toBe("2026-10-01T00:00:00.000Z");
    expect(() => resolveWindow("custom", "bad", "bad")).toThrow();
    expect(() =>
      resolveWindow("custom", "2026-10-02T00:00:00Z", "2026-10-01T00:00:00Z"),
    ).toThrow();
    expect(() =>
      resolveWindow("custom", "2024-01-01T00:00:00Z", "2026-01-01T00:00:00Z"),
    ).toThrow();
    expect(() => resolveWindow("custom", "2026-10-01", "2026-10-02")).toThrow();
    expect(() => resolveWindow("unknown", "", "")).toThrow();
    expect(validTimezone("invalid")).toBe("UTC");
  });
});
