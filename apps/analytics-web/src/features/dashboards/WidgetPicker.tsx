import type {
  DashboardDocument,
  DashboardWidget,
} from "../workspace/workspaceApi";
import type { AnalyticsQuery } from "../../lib/api";
export type ComposerDocument = DashboardDocument & {
  widgets: DashboardWidget[];
};
export function widgetQuery(
  query: Partial<AnalyticsQuery> = {},
): DashboardWidget["query"] {
  const filters: NonNullable<DashboardWidget["query"]["filters"]> = {
    from: null,
    to: null,
    time_basis: "scraped",
    grain: "latest_article",
    q: null,
    has_error: null,
    sentiment_score_min: null,
    sentiment_score_max: null,
    category_score_min: null,
    category_score_max: null,
    ...query.filters,
  };
  return {
    metric: "count",
    dimension: "none",
    bucket: "day",
    bins: 10,
    top_n: 10,
    timezone: "UTC",
    comparison: "none",
    ...query,
    filters,
  };
}
export const MAX_WIDGETS = 24;
export function dashboardTemplate(
  kind: "blank" | "content" | "sources",
): ComposerDocument {
  const dimensions =
    kind === "blank"
      ? []
      : kind === "content"
        ? (["time", "category", "sentiment"] as const)
        : (["source", "none"] as const);
  const titles =
    kind === "content"
      ? ["Article volume", "Categories", "Sentiment labels"]
      : ["Source comparison", "Observed articles"];
  return {
    schema_version: 1,
    time_semantics: "fixed_utc_intervals_display_timezone_only",
    widgets: dimensions.map((dimension, i) => ({
      id: `widget-${i + 1}`,
      schema_version: 1,
      kind: "chart",
      title: titles[i],
      query_schema_version: 1,
      query: widgetQuery({ metric: "count", operator: "count", dimension }),
      layout: { x: (i % 2) * 6, y: Math.floor(i / 2) * 4, width: 6, height: 4 },
      config: {
        chart:
          dimension === "time"
            ? "line"
            : dimension === "none"
              ? "metric"
              : "bar",
        show_table: true,
        drilldown: "exact_when_supported",
      },
    })),
  };
}
export function nextWidget(widgets: DashboardWidget[]): DashboardWidget {
  const base = dashboardTemplate("sources").widgets[0];
  let n = 1;
  while (widgets.some((w) => w.id === `widget-${n}`)) n++;
  return {
    ...base,
    id: `widget-${n}`,
    title: `Widget ${n}`,
    layout: {
      x: 0,
      y: Math.min(
        116,
        Math.max(
          0,
          ...widgets.map((w) => (w.layout?.y || 0) + (w.layout?.height || 4)),
        ),
      ),
      width: 6,
      height: 4,
    },
  };
}
export function WidgetPicker({
  count,
  onAdd,
  onTemplate,
}: {
  count: number;
  onAdd: () => void;
  onTemplate: (kind: "blank" | "content" | "sources") => void;
}) {
  return (
    <section className="composer-picker" aria-label="Dashboard templates">
      <div>
        <p className="eyebrow">START WITH A PERSPECTIVE</p>
        <p>Choose a starting layout. Every query remains editable.</p>
      </div>
      <div className="workspace-actions">
        <button onClick={() => onTemplate("blank")}>Use blank template</button>
        <button onClick={() => onTemplate("content")}>
          Use content template
        </button>
        <button onClick={() => onTemplate("sources")}>
          Use source template
        </button>
        <button disabled={count >= MAX_WIDGETS} onClick={onAdd}>
          Add widget
        </button>
        <span className="mono">
          {count} / {MAX_WIDGETS} widgets
        </span>
      </div>
    </section>
  );
}
