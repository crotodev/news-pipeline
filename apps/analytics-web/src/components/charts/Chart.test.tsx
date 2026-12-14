import { vi, it, expect, beforeEach } from "vitest";
import { render, screen, act } from "@testing-library/react";
import { Chart } from "./ChartRenderer";
import { exportContext } from "./ChartContext";
import type { AnalyticsResponse } from "../../lib/api";
const mocks = vi.hoisted(() => ({
  getDataURL: vi.fn(),
  setOption: vi.fn(),
  resize: vi.fn(),
  dispose: vi.fn(),
  on: vi.fn(),
  observe: vi.fn(),
  disconnect: vi.fn(),
}));
vi.mock("echarts/core", () => ({ use: vi.fn(), init: () => mocks }));
export const response = {
  as_of: "2026-10-01T12:00:00Z",
  observed_at: null,
  request_id: "test",
  coverage: {
    imports: [],
    imports_truncated: false,
    retention: {},
    status: "unknown",
    provenance: "partial",
    receipt_links: "unknown",
    partitions: [],
    truncated: false,
  },
  warnings: [],
  watermark: "w",
  watermark_scope: "database",
  execution: "direct",
  selected_model_versions: ["model-v1"],
  selected_model_versions_complete: true,
  spec: {
    metric: "count",
    dimension: "source",
    bucket: "day",
    bins: 10,
    top_n: 10,
    timezone: "America/New_York",
    comparison: "previous_period",
    filters: {
      category_score_max: null,
      category_score_min: null,
      sentiment_score_max: null,
      sentiment_score_min: null,
      has_error: null,
      from: "2026-09-30T00:00:00Z",
      to: "2026-10-01T00:00:00Z",
      grain: "receipt",
      time_basis: "received",
      q: "Climate",
      cohort: [],
    },
  },
  time_bucketing: {
    alignment: "UTC",
    timezone_role: "display_labels_only",
    hour_seconds: 3600,
    day_seconds: 86400,
    boundaries: "lower_inclusive_upper_exclusive",
    definition:
      "Fixed UTC intervals; a day is 24 hours, not a local calendar day.",
    empty_buckets: "omitted",
  },
  periods: [
    {
      period: "current",
      from: "2026-09-30T00:00:00Z",
      to: "2026-10-01T00:00:00Z",
      state: "ok",
      sample_count: 0,
      eligible_count: 0,
      coverage: {
        imports: [],
        imports_truncated: false,
        retention: {},
        status: "unknown",
        provenance: "partial",
        receipt_links: "unknown",
        partitions: [],
        truncated: false,
      },
      points: [],
    },
    {
      period: "prior",
      from: "2026-09-29T00:00:00Z",
      to: "2026-09-30T00:00:00Z",
      state: "insufficient_history",
      sample_count: 0,
      eligible_count: 0,
      coverage: {
        imports: [],
        imports_truncated: false,
        retention: {},
        status: "unknown",
        provenance: "partial",
        receipt_links: "unknown",
        partitions: [],
        truncated: false,
      },
      points: [],
    },
  ],
} as AnalyticsResponse;
beforeEach(() => {
  vi.clearAllMocks();
  vi.stubGlobal(
    "ResizeObserver",
    class {
      observe = mocks.observe;
      disconnect = mocks.disconnect;
    },
  );
  vi.stubGlobal("matchMedia", () => ({
    matches: true,
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
  }));
});
it("resizes and disposes the actual adapter boundary, disables motion, and retains comparison/table alternatives", () => {
  let resize: ResizeObserverCallback | undefined;
  vi.stubGlobal(
    "ResizeObserver",
    class {
      constructor(callback: ResizeObserverCallback) {
        resize = callback;
      }
      observe = mocks.observe;
      disconnect = mocks.disconnect;
    },
  );
  const { unmount } = render(
    <Chart
      title="Sources"
      definition="All rows"
      data={response}
      onSelect={vi.fn()}
    />,
  );
  expect(mocks.setOption.mock.calls[0][0].animation).toBe(false);
  expect(screen.getByRole("img", { name: "Sources chart" })).toHaveAttribute(
    "aria-describedby",
  );
  expect(screen.getByLabelText("Comparison legend")).toHaveTextContent(
    "Previous period",
  );
  expect(screen.getByRole("table", { name: "Sources data" })).toBeVisible();
  act(() => resize!([], {} as ResizeObserver));
  expect(mocks.resize).toHaveBeenCalled();
  unmount();
  expect(mocks.disconnect).toHaveBeenCalled();
  expect(mocks.dispose).toHaveBeenCalledOnce();
});
it("exports explicit title/timezone/as-of/filters and fixed UTC definition without session secrets", () => {
  const text = exportContext("Sources", response).join("\n");
  expect(text).toContain("Sources");
  expect(text).toContain("America/New_York (display labels only)");
  expect(text).toContain(response.as_of);
  expect(text).toContain('"q":"Climate"');
  expect(text).toContain("24 hours, not a local calendar day");
  expect(text).toContain("model-v1");
  expect(text).not.toMatch(/csrf|password|session_secret/i);
});
it("enables normal motion when the user's preference permits it", () => {
  vi.stubGlobal("matchMedia", () => ({
    matches: false,
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
  }));
  render(
    <Chart
      title="Sources"
      definition="All rows"
      data={response}
      onSelect={vi.fn()}
    />,
  );
  expect(mocks.setOption.mock.calls[0][0].animation).toBe(true);
});
it("composes a downloadable image with wrapped context and preserves the graph aspect ratio", async () => {
  const { fireEvent, waitFor } = await import("@testing-library/react");
  const drawImage = vi.fn(),
    fillText = vi.fn();
  const context = {
    font: "",
    fillStyle: "",
    measureText: (text: string) => ({ width: text.length * 12 }),
    fillRect: vi.fn(),
    fillText,
    drawImage,
  };
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(
    context as unknown as CanvasRenderingContext2D,
  );
  vi.spyOn(HTMLCanvasElement.prototype, "toDataURL").mockReturnValue(
    "data:image/png;base64,export",
  );
  const click = vi
    .spyOn(HTMLAnchorElement.prototype, "click")
    .mockImplementation(() => {});
  Object.defineProperty(document, "fonts", {
    configurable: true,
    value: { ready: Promise.resolve() },
  });
  vi.stubGlobal(
    "Image",
    class {
      width = 400;
      height = 300;
      src = "";
      async decode() {}
    },
  );
  mocks.getDataURL.mockReturnValue("data:image/png;base64,chart");
  render(
    <Chart
      title="Sources"
      definition="All rows"
      data={response}
      onSelect={vi.fn()}
    />,
  );
  fireEvent.click(screen.getByRole("button", { name: "Export Sources image" }));
  await waitFor(() => expect(click).toHaveBeenCalledOnce());
  expect(drawImage).toHaveBeenCalledWith(
    expect.anything(),
    0,
    expect.any(Number),
    1200,
    900,
  );
  expect(
    fillText.mock.calls.some(([text]) =>
      String(text).includes("Timezone: America/New_York"),
    ),
  ).toBe(true);
  expect(mocks.getDataURL).toHaveBeenCalledWith({ type: "png", pixelRatio: 2 });
});
it("includes the selected metric field in exported definitions", () => {
  const data: AnalyticsResponse = {
    ...response,
    spec: {
      ...response.spec,
      metric: "field_completeness",
      field: "sentiment_label",
    },
  };
  expect(exportContext("Source completeness", data).join("\n")).toContain(
    "field: sentiment_label",
  );
});

const collisionPoint = (
  patch: Partial<import("../../lib/api").AnalyticsPoint>,
): import("../../lib/api").AnalyticsPoint => ({
  key: "Other",
  value: 7,
  state: "ok",
  sample_count: 7,
  eligible_count: 7,
  is_other: false,
  bin_upper_inclusive: false,
  drilldown_supported: true,
  drilldown: {
    ...response.spec.filters!,
    cohort: [
      {
        kind: "labels",
        field: "source",
        operator: "in",
        values: ["literal"],
        include_null: false,
      },
    ],
  },
  ...patch,
});
it.each([
  [
    "literal remainder label",
    collisionPoint({ key: "Other (remainder)" }),
    collisionPoint({
      key: "Other",
      is_other: true,
      value: 3,
      drilldown: {
        ...response.spec.filters!,
        cohort: [
          {
            kind: "labels",
            field: "source",
            operator: "not_in",
            values: ["literal"],
            include_null: true,
          },
        ],
      },
    }),
  ],
  [
    "literal missing-label text",
    collisionPoint({ key: "Unknown / missing label" }),
    collisionPoint({
      key: null,
      value: 3,
      drilldown: {
        ...response.spec.filters!,
        cohort: [
          {
            kind: "labels",
            field: "source",
            operator: "in",
            values: [],
            include_null: true,
          },
        ],
      },
    }),
  ],
  [
    "known versus null model version",
    collisionPoint({
      key: "0–0.1",
      model_version_ids: { sentiment: "unknown version" },
    }),
    collisionPoint({
      key: "0–0.1",
      value: 3,
      model_version_ids: { sentiment: null },
      drilldown: {
        ...response.spec.filters!,
        cohort: [
          { kind: "model_version", model_kind: "sentiment", version: null },
        ],
      },
    }),
  ],
] as const)(
  "preserves both structural cohorts, original click payloads and period alignment: %s",
  (_name, first, second) => {
    const priorFirst = { ...first, value: 11 };
    const priorSecond = { ...second, value: 13 };
    const data: AnalyticsResponse = {
      ...response,
      periods: [
        { ...response.periods[0], points: [first, second] },
        {
          ...response.periods[1],
          state: "ok",
          points: [priorSecond, priorFirst],
        },
      ],
    };
    const onSelect = vi.fn();
    render(
      <Chart
        title="Collision"
        definition="All rows"
        data={data}
        onSelect={onSelect}
      />,
    );
    const option = mocks.setOption.mock.calls[0][0];
    expect(
      option.series[0].data.map((item: { value: number }) => item.value),
    ).toEqual([7, 3]);
    expect(
      option.series[1].data.map((item: { value: number }) => item.value),
    ).toEqual([11, 13]);
    expect(new Set(option.xAxis.data).size).toBe(2);
    expect(option.xAxis.data[0]).not.toBe(option.xAxis.data[1]);
    const click = mocks.on.mock.calls.find(([event]) => event === "click")![1];
    for (const point of [first, second, priorFirst, priorSecond]) {
      const datum = option.series
        .flatMap((series: { data: { point?: unknown }[] }) => series.data)
        .find((item: { point?: unknown }) => item.point === point);
      expect(datum).toBeDefined();
      click({ data: datum });
      expect(onSelect.mock.calls.at(-1)![0]).toBe(point);
    }
    const rows = screen
      .getByRole("table", { name: "Collision data" })
      .querySelectorAll("tbody tr");
    expect(rows[0].querySelector("th")!.textContent).toBe(option.xAxis.data[0]);
    expect(rows[1].querySelector("th")!.textContent).toBe(option.xAxis.data[1]);
    expect(rows[2].querySelector("th")!.textContent).toBe(option.xAxis.data[1]);
    expect(rows[3].querySelector("th")!.textContent).toBe(option.xAxis.data[0]);
  },
);
it("keeps distinct returned UTC buckets and exact confidence bin edges even if displayed keys are equal", () => {
  const points = [
    collisionPoint({
      key: "same",
      bucket_start: "2026-10-01T00:00:00Z",
      bucket_end: "2026-10-01T01:00:00Z",
    }),
    collisionPoint({
      key: "same",
      value: 3,
      bucket_start: "2026-10-01T01:00:00Z",
      bucket_end: "2026-10-01T02:00:00Z",
    }),
    collisionPoint({ key: "bin", bin_lower: 0, bin_upper: 0.5 }),
    collisionPoint({
      key: "bin",
      value: 3,
      bin_lower: 0.5,
      bin_upper: 1,
      bin_upper_inclusive: true,
    }),
  ];
  const data = { ...response, periods: [{ ...response.periods[0], points }] };
  render(
    <Chart
      title="Edges"
      definition="All rows"
      data={data}
      onSelect={vi.fn()}
    />,
  );
  expect(
    mocks.setOption.mock.calls[0][0].series[0].data.map(
      (item: { value: number }) => item.value,
    ),
  ).toEqual([7, 3, 7, 3]);
});
it("aligns model cohorts across metadata ordering without merging distinct versions", () => {
  const current = collisionPoint({
    key: "bin",
    model_version_ids: { sentiment: "v1", topic: "v2" },
  });
  const prior = {
    ...current,
    value: 3,
    model_version_ids: { topic: "v2", sentiment: "v1" },
  };
  render(
    <Chart
      title="Version alignment"
      definition="All rows"
      data={{
        ...response,
        periods: [
          { ...response.periods[0], points: [current] },
          { ...response.periods[1], points: [prior] },
        ],
      }}
      onSelect={vi.fn()}
    />,
  );
  const option = mocks.setOption.mock.calls[0][0];
  expect(option.xAxis.data).toHaveLength(1);
  expect(
    option.series.map(
      (series: { data: { value: number; point: unknown }[] }) =>
        series.data[0].value,
    ),
  ).toEqual([7, 3]);
  expect(option.series[0].data[0].point).toBe(current);
  expect(option.series[1].data[0].point).toBe(prior);
});
it("keeps qualified collision labels distinct from literal labels imitating the qualifier", () => {
  const literal = collisionPoint({ key: "Other (remainder)" }),
    remainder = collisionPoint({ key: "Other", is_other: true, value: 3 });
  const imitation = collisionPoint({
    key: "Other (remainder) · remainder cohort",
    value: 5,
  });
  render(
    <Chart
      title="Literal qualifier"
      definition="All rows"
      data={{
        ...response,
        periods: [
          { ...response.periods[0], points: [literal, remainder, imitation] },
        ],
      }}
      onSelect={vi.fn()}
    />,
  );
  const option = mocks.setOption.mock.calls[0][0];
  expect(new Set(option.xAxis.data).size).toBe(3);
  expect(
    option.series[0].data.map((item: { value: number }) => item.value),
  ).toEqual([7, 3, 5]);
});
it("honors composer presentation and collapsed tables while retaining exact cohort actions", async () => {
  const userEvent = (await import("@testing-library/user-event")).default;
  const point = {
    key: "Other",
    value: null,
    state: "insufficient_data" as const,
    sample_count: 0,
    eligible_count: 0,
    is_other: true,
    bin_upper_inclusive: false,
    drilldown_supported: true,
    drilldown: {
      ...response.spec.filters!,
      cohort: [
        {
          kind: "labels" as const,
          field: "source" as const,
          operator: "not_in" as const,
          values: ["Other"],
          include_null: true,
        },
      ],
    },
  };
  const data = {
    ...response,
    spec: { ...response.spec, dimension: "time" as const },
    periods: [{ ...response.periods[0], points: [point] }],
  };
  const select = vi.fn();
  render(
    <Chart
      title="Composer"
      definition="All filtered rows"
      data={data}
      presentation="bar"
      showTable={false}
      onSelect={select}
    />,
  );
  expect(mocks.setOption.mock.calls[0][0].series[0].type).toBe("bar");
  const summary = screen.getByText("Composer data & keyboard selections");
  expect(summary.parentElement).not.toHaveAttribute("open");
  await userEvent.click(summary);
  const action = screen.getByRole("button", {
    name: "Open articles: Other (remainder), current",
  });
  action.focus();
  await userEvent.keyboard("{Enter}");
  expect(select).toHaveBeenCalledWith(point);
  expect(data.spec.filters?.cohort).toEqual([]);
});
