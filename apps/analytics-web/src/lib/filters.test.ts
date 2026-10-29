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

it.each([
  "2026-02-30T00:00:00Z",
  "2025-02-29T00:00:00Z",
  "2026-04-31T12:00:00Z",
  "2026-13-01T00:00:00Z",
  "2026-10-00T00:00:00Z",
  "2026-10-01T24:00:00Z",
  "2026-10-01T00:60:00Z",
  "2026-10-01T00:00:60Z",
  "2026-10-01T00:00:00+24:00",
  "2026-10-01T00:00:00+01:60",
])("rejects invalid calendar instant %s", (value) => {
  expect(() =>
    resolveWindow("custom", value, "2026-12-01T00:00:00Z"),
  ).toThrow();
});
it("accepts leap days and aware offsets without calendar normalization", () => {
  expect(
    resolveWindow("custom", "2024-02-29T00:00:00+05:30", "2024-03-01T00:00:00Z")
      .from,
  ).toBe("2024-02-28T18:30:00.000Z");
});

import { navigationSearch } from "./filters";
it("drops endpoint-bound cursors on navigation while preserving shared filters", () => {
  const search = navigationSearch(
    "?cursor=events-token&from=2026-10-01T00:00:00Z&source=alpha&timezone=UTC",
  );
  expect(search).not.toContain("cursor=");
  expect(search).toContain("source=alpha");
  expect(search).toContain("timezone=UTC");
});

it.each(["/overview", "/sources"])("uses observed defaults on %s", (path) => {
  expect(readFilters(new URLSearchParams(), path).timeBasis).toBe("observed");
});
