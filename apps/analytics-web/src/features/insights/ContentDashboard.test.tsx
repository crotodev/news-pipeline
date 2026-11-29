import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { drilldownSearch, clearChartFilters } from "./chartFilters";
import { decodeFilters } from "../articles/filterCodec";
import { ChartTable } from "../../components/charts/ChartTable";
import { MetricCard } from "../../components/charts/MetricCard";
const point = {
  key: "Other",
  value: 0,
  sample_count: 0,
  eligible_count: 0,
  state: "ok" as const,
  is_other: true,
  bin_upper_inclusive: false,
  drilldown_supported: true,
  drilldown: {
    category_score_max: null,
    category_score_min: null,
    sentiment_score_max: null,
    sentiment_score_min: null,
    has_error: null,
    from: "2026-10-01T00:00:00Z",
    to: "2026-10-02T00:00:00Z",
    grain: "receipt" as const,
    time_basis: "received" as const,
    q: "Climate",
    cohort: [
      {
        kind: "labels" as const,
        field: "source" as const,
        operator: "not_in" as const,
        values: ["alpha"],
        include_null: true,
      },
    ],
  },
};
describe("exact chart cohorts", () => {
  it("uses returned filters including Other/null membership and canonical codec", () => {
    const search = drilldownSearch(
      point,
      "?timezone=America%2FNew_York&cursor=old&source=wrong&category_labels[]=wrong",
    );
    const decoded = decodeFilters(new URLSearchParams(search!));
    expect(decoded.cohort).toEqual(point.drilldown.cohort);
    expect(Date.parse(decoded.from!)).toBe(Date.parse(point.drilldown.from));
    expect(Date.parse(decoded.to!)).toBe(Date.parse(point.drilldown.to));
    expect(decoded.grain).toBe("receipt");
    expect(decoded.q).toBe("Climate");
    expect(decoded.sources).toBeUndefined();
    expect(decoded.category_labels).toBeUndefined();
    expect(decoded.cursor).toBeUndefined();
    expect(new URLSearchParams(search!).get("timezone")).toBe(
      "America/New_York",
    );
  });
  it("does not approximate unsupported lexical selections", () => {
    expect(
      drilldownSearch({ ...point, drilldown_supported: false }, ""),
    ).toBeNull();
    expect(drilldownSearch({ ...point, drilldown: null }, "")).toBeNull();
  });
  it("clears analytical filters while retaining timezone and offers an exact undo value", () => {
    const original = new URLSearchParams(
      "timezone=UTC&cohort=%5B%5D&q=Climate&source=alpha&cursor=old",
    );
    const cleared = clearChartFilters(original);
    expect(cleared.get("timezone")).toBe("UTC");
    expect(cleared.has("q")).toBe(false);
    expect(cleared.has("cohort")).toBe(false);
    expect(original.get("q")).toBe("Climate");
  });
});
it("provides keyboard equivalent actions and distinguishes zero from unknown", async () => {
  const select = vi.fn();
  render(
    <ChartTable
      title="Sources"
      periods={[
        {
          period: "current",
          from: "2026-10-01T00:00:00Z",
          to: "2026-10-02T00:00:00Z",
          state: "ok",
          sample_count: 0,
          eligible_count: 0,
          coverage: {
            imports: [],
            imports_truncated: false,
            retention: {},
            status: "unknown",
            partitions: [],
            provenance: "partial",
            receipt_links: "unknown",
            truncated: false,
          },
          points: [
            point,
            {
              ...point,
              key: null,
              value: null,
              is_other: false,
              drilldown_supported: false,
            },
          ],
        },
      ]}
      onSelect={select}
    />,
  );
  expect(screen.getByRole("table", { name: "Sources data" })).toBeVisible();
  expect(screen.getByText("0")).toBeVisible();
  expect(screen.getByText("Unknown / missing label")).toBeVisible();
  expect(screen.getByText("Unknown")).toBeVisible();
  const button = screen.getByRole("button", {
    name: "Open articles: Other (remainder), current",
  });
  button.focus();
  await userEvent.keyboard("{Enter}");
  expect(select).toHaveBeenCalledWith(point);
  expect(screen.getByText("Drilldown unavailable")).toBeVisible();
});
it("exposes metric definitions, counts and comparison legend without confidence-as-accuracy", () => {
  render(
    <MetricCard
      title="Error proportion"
      definition="has_error numerator / every filtered row"
      value={0}
      sampleCount={8}
      eligibleCount={8}
      comparison={{
        state: "zero_denominator",
        absolute_change: 0,
        relative_change: null,
      }}
    />,
  );
  expect(
    screen.getByRole("button", { name: "Definition: Error proportion" }),
  ).toHaveAttribute("aria-describedby");
  expect(screen.getByRole("tooltip")).toHaveTextContent("has_error numerator");
  expect(screen.getByText(/Previous period/)).toBeVisible();
  expect(
    screen.getByText(/relative change unavailable.*prior zero/i),
  ).toBeVisible();
  expect(screen.getByText(/8 observed.*8 eligible/)).toBeVisible();
});
it.each([
  [
    "literal missing label",
    {
      kind: "labels",
      field: "source",
      operator: "in",
      values: ["Unknown / missing label"],
      include_null: false,
    },
    {
      kind: "labels",
      field: "source",
      operator: "in",
      values: [],
      include_null: true,
    },
  ],
  [
    "literal remainder label",
    {
      kind: "labels",
      field: "source",
      operator: "in",
      values: ["Other (remainder)"],
      include_null: false,
    },
    {
      kind: "labels",
      field: "source",
      operator: "not_in",
      values: ["Other (remainder)"],
      include_null: true,
    },
  ],
  [
    "known placeholder version",
    {
      kind: "model_version",
      model_kind: "sentiment",
      version: "unknown version",
    },
    { kind: "model_version", model_kind: "sentiment", version: null },
  ],
])(
  "transports each exact cohort despite colliding presentation: %s",
  (_name, literal, missing) => {
    for (const predicate of [literal, missing]) {
      const selected = {
        ...point,
        drilldown: { ...point.drilldown, cohort: [predicate] },
      } as import("../../lib/api").AnalyticsPoint;
      const decoded = decodeFilters(
        new URLSearchParams(drilldownSearch(selected, "")!),
      );
      expect(decoded.cohort).toEqual([predicate]);
    }
  },
);
