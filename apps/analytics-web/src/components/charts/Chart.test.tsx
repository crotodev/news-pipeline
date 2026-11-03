import { vi, it, expect, beforeEach } from "vitest";
import { render, screen, act } from "@testing-library/react";
import { Chart, exportContext } from "./Chart";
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
