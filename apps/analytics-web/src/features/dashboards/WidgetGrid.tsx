import { useCallback, useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { resolveWindow } from "../../lib/filters";
import { useSession } from "../../app/providers";
import type {
  AnalyticsCatalog,
  AnalyticsQuery,
  AnalyticsResponse,
  AnalyticsPoint,
} from "../../lib/api";
import type { DashboardWidget } from "../workspace/workspaceApi";
import { Chart, exportContext } from "../../components/charts/Chart";
import { ChartTable } from "../../components/charts/ChartTable";
import { MetricCard } from "../../components/charts/MetricCard";
import { DataState } from "../../components/DataState";
import { drilldownSearch } from "../insights/chartFilters";
export type QueryState = {
  data?: AnalyticsResponse;
  error?: Error;
  loading: boolean;
};
const setFields = new Set([
  "sources",
  "category_labels",
  "sentiment_labels",
  "quality_flags",
  "model_version_ids",
  "values",
  "cohort",
]);
function ordered(value: unknown, key = ""): unknown {
  if (Array.isArray(value)) {
    const result = value.map((v) => ordered(v));
    return setFields.has(key)
      ? result.sort((a, b) =>
          JSON.stringify(a).localeCompare(JSON.stringify(b)),
        )
      : result;
  }
  if (value && typeof value === "object")
    return Object.fromEntries(
      Object.entries(value)
        .filter(([, v]) => v !== undefined)
        .sort(([a], [b]) => a.localeCompare(b))
        .map(([k, v]) => [k, ordered(v, k)]),
    );
  return value;
}
export function canonicalQuery(query: Partial<AnalyticsQuery>): string {
  return JSON.stringify(
    ordered({
      dimension: "none",
      operator: null,
      field: null,
      label: null,
      top_n: 10,
      bins: 10,
      bucket: "day",
      timezone: "UTC",
      comparison: "none",
      ...query,
      filters: {
        from: null,
        to: null,
        time_basis: "scraped",
        grain: "latest_article",
        sources: [],
        category_labels: [],
        sentiment_labels: [],
        quality_flags: [],
        model_version_ids: [],
        cohort: [],
        q: null,
        has_error: null,
        sentiment_score_min: null,
        sentiment_score_max: null,
        category_score_min: null,
        category_score_max: null,
        ...query.filters,
      },
    }),
  );
}
export function resolveDashboardQueries(
  widgets: DashboardWidget[],
  global: NonNullable<AnalyticsQuery["filters"]>,
  anchor: Date,
  range = "7d",
): AnalyticsQuery[] {
  const shared =
    range === "custom"
      ? global
      : { ...global, ...resolveWindow(range, "", "", anchor) };
  return widgets.map((widget) => {
    const local: NonNullable<AnalyticsQuery["filters"]> =
      widget.query.filters || {};
    const filters = { ...local, ...shared };
    // Explicit widget windows are intentional comparisons; dashboard bounds control inherited windows.
    const to = local.to || shared.to || anchor.toISOString();
    const from =
      local.from ||
      shared.from ||
      new Date(Date.parse(to) - 7 * 86400000).toISOString();
    return { ...widget.query, filters: { ...filters, from, to } };
  });
}
export async function runDashboardQueries(
  queries: AnalyticsQuery[],
  request: (
    query: AnalyticsQuery,
    signal: AbortSignal,
  ) => Promise<AnalyticsResponse>,
  signal: AbortSignal,
  onResult: (key: string, state: QueryState) => void,
) {
  const unique = [
    ...new Map(
      queries.map((query) => [canonicalQuery(query), query]),
    ).entries(),
  ];
  let next = 0;
  async function worker() {
    while (!signal.aborted && next < unique.length) {
      const [key, spec] = unique[next++];
      try {
        const data = await request(spec, signal);
        if (!signal.aborted) onResult(key, { data, loading: false });
      } catch (error) {
        if (!signal.aborted)
          onResult(key, {
            error:
              error instanceof Error ? error : new Error("Query unavailable"),
            loading: false,
          });
      }
    }
  }
  await Promise.all(
    Array.from({ length: Math.min(3, unique.length) }, () => worker()),
  );
}
function WidgetResult({
  widget,
  state,
  search,
  metricDefinition,
  onNavigate,
}: {
  widget: DashboardWidget;
  state: QueryState;
  search: string;
  metricDefinition?: string;
  onNavigate?: (action: () => void) => void;
}) {
  const navigate = useNavigate();
  const select = useCallback(
    (point: AnalyticsPoint) => {
      const next = drilldownSearch(point, search);
      if (next) {
        const action = () => {
          void navigate({ pathname: "/explore", search: next });
        };
        if (onNavigate) onNavigate(action);
        else action();
      }
    },
    [navigate, search, onNavigate],
  );
  const data = state.data,
    current = data?.periods.find((p) => p.period === "current");
  const definition = data
    ? `Metric: ${data.spec.metric}. ${metricDefinition || "Definition unavailable in catalog."} ${data.spec.field ? `Field: ${data.spec.field}. ` : ""}Unknown values remain distinct from zero.`
    : "";
  return (
    <>
      {state.loading && (
        <DataState
          state={data ? "stale" : "loading"}
          observedAt={data?.observed_at || null}
          detail={
            data
              ? "Refreshing this dashboard generation; previous observation remains visible."
              : undefined
          }
        />
      )}
      {state.error && (
        <DataState
          state={
            data
              ? "stale"
              : state.error instanceof TypeError
                ? "disconnected"
                : "error"
          }
          observedAt={data?.observed_at || null}
          detail={state.error.message}
        />
      )}
      {data && current && (
        <>
          <p className="insight-observation">
            As of {data.as_of} · observed {data.observed_at || "unknown"}
          </p>
          <p className="insight-coverage">
            {current.sample_count} observed · {current.eligible_count} eligible
            · coverage {current.coverage.status} — provenance{" "}
            {current.coverage.provenance} · receipt links{" "}
            {current.coverage.receipt_links}
          </p>
          {data.warnings.length > 0 && (
            <p className="insight-warning">{data.warnings.join(" · ")}</p>
          )}
          <p>
            Selected model versions:{" "}
            {data.selected_model_versions.join(", ") || "unknown"}
          </p>
          {current.state !== "ok" && (
            <DataState
              state="empty"
              observedAt={data.observed_at}
              detail="No eligible observations; unknown metric values remain unknown."
            />
          )}
          {data.periods.some((p) => p.state === "insufficient_history") && (
            <DataState
              state="insufficient-history"
              observedAt={data.observed_at}
            />
          )}
          {widget.config?.chart === "metric" ? (
            <>
              <MetricCard
                title={widget.title}
                definition={definition}
                value={current.points[0]?.value ?? null}
                sampleCount={current.sample_count}
                eligibleCount={current.eligible_count}
                comparison={data.comparison}
              />
              <details open={widget.config.show_table !== false}>
                <summary>Data and exact selections</summary>
                <ChartTable
                  title={widget.title}
                  periods={data.periods}
                  onSelect={select}
                />
              </details>
            </>
          ) : widget.config?.chart === "table" ? (
            <ChartTable
              title={widget.title}
              periods={data.periods}
              onSelect={select}
            />
          ) : (
            <Chart
              title={widget.title}
              definition={definition}
              data={data}
              onSelect={select}
              presentation={widget.config?.chart}
              showTable={widget.config?.show_table !== false}
            />
          )}
          <details className="composer-export-context">
            <summary>Query and export context</summary>
            <pre>{exportContext(widget.title, data).join("\n")}</pre>
          </details>
        </>
      )}
    </>
  );
}
export function WidgetGrid({
  widgets,
  onChange,
  onEdit,
  editable,
  globalFilters = {},
  refresh = 0,
  search = "",
  execute = true,
  windowRange = "7d",
  catalog,
  unavailable = {},
  onNavigate,
}: {
  widgets: DashboardWidget[];
  onChange: (widgets: DashboardWidget[]) => void;
  onEdit: (id: string) => void;
  editable: boolean;
  globalFilters?: NonNullable<AnalyticsQuery["filters"]>;
  refresh?: number;
  search?: string;
  execute?: boolean;
  windowRange?: string;
  catalog?: AnalyticsCatalog;
  unavailable?: Record<string, string>;
  onNavigate?: (action: () => void) => void;
}) {
  const { api } = useSession();
  const [states, setStates] = useState<Record<string, QueryState>>({});
  const definitions = JSON.stringify(widgets.map((w) => w.query)),
    globalKey = JSON.stringify(globalFilters);
  const queries = useMemo(
    () =>
      resolveDashboardQueries(widgets, globalFilters, new Date(), windowRange),
    [definitions, globalKey, refresh, windowRange],
  );
  const keys = queries.map(canonicalQuery);
  const activeQueries = queries.filter(
    (_, index) => !unavailable[widgets[index].id],
  );
  const executionKey = activeQueries.map(canonicalQuery).join("\n");
  useEffect(() => {
    if (!execute) return;
    const controller = new AbortController();
    setStates((previous) =>
      Object.fromEntries(
        keys.map((key) => [key, { data: previous[key]?.data, loading: true }]),
      ),
    );
    void runDashboardQueries(
      activeQueries,
      (q, signal) => api.analyticsQuery(q, signal),
      controller.signal,
      (key, result) =>
        setStates((previous) => ({
          ...previous,
          [key]: { ...result, data: result.data || previous[key]?.data },
        })),
    );
    return () => controller.abort();
  }, [executionKey, execute, api]);
  function layout(
    index: number,
    patch: Partial<NonNullable<DashboardWidget["layout"]>>,
  ) {
    onChange(
      widgets.map((w, i) =>
        i === index
          ? {
              ...w,
              layout: {
                x: 0,
                y: 0,
                width: 6,
                height: 4,
                ...w.layout,
                ...patch,
              },
            }
          : w,
      ),
    );
  }
  function reorder(index: number, delta: number) {
    const result = [...widgets];
    const first = result[index],
      second = result[index + delta];
    result[index] = { ...second, layout: first.layout };
    result[index + delta] = { ...first, layout: second.layout };
    onChange(result);
  }
  return (
    <div className="composer-grid" aria-label="Dashboard widget layout">
      {widgets.length === 0 && (
        <p className="composer-empty">
          Your canvas is ready. Add a widget or choose a template.
        </p>
      )}
      {widgets.map((widget, index) => {
        const l = { x: 0, y: 0, width: 6, height: 4, ...widget.layout };
        return (
          <section
            key={widget.id}
            className="insight-panel composer-widget"
            aria-label={`Widget: ${widget.title}`}
            data-x={l.x}
            data-width={l.width}
            style={{
              gridColumn: `${l.x + 1} / span ${l.width}`,
              gridRow: `${l.y + 1} / span ${l.height}`,
            }}
          >
            <div className="section-heading">
              <h2>{widget.title}</h2>
              <span className="mono">{String(index + 1).padStart(2, "0")}</span>
            </div>
            <p className="composer-widget-context">
              {widget.query.metric} / {widget.query.dimension || "none"} ·{" "}
              {widget.query.filters?.from || widget.query.filters?.to
                ? "Explicit widget bounds"
                : "Shared dashboard window"}{" "}
              · columns {l.x + 1}–{l.x + l.width}, row {l.y + 1}, {l.width}×
              {l.height}
            </p>
            {editable && (
              <div
                className="composer-controls"
                aria-label={`Layout controls for ${widget.title}`}
              >
                <button onClick={() => onEdit(widget.id)}>Edit widget</button>
                <button
                  onClick={() =>
                    onChange(widgets.filter((w) => w.id !== widget.id))
                  }
                >
                  Remove widget
                </button>
                <button
                  disabled={index === 0}
                  onClick={() => reorder(index, -1)}
                >
                  Move earlier
                </button>
                <button
                  disabled={index === widgets.length - 1}
                  onClick={() => reorder(index, 1)}
                >
                  Move later
                </button>
                <button
                  disabled={l.x === 0}
                  onClick={() => layout(index, { x: l.x - 1 })}
                >
                  Move left
                </button>
                <button
                  disabled={l.x + l.width >= 12}
                  onClick={() => layout(index, { x: l.x + 1 })}
                >
                  Move right
                </button>
                <button
                  disabled={l.y === 0}
                  onClick={() => layout(index, { y: l.y - 1 })}
                >
                  Move up
                </button>
                <button
                  disabled={l.y + l.height >= 120}
                  onClick={() => layout(index, { y: l.y + 1 })}
                >
                  Move down
                </button>
                <button
                  disabled={l.width <= 1}
                  onClick={() => layout(index, { width: l.width - 1 })}
                >
                  Narrower
                </button>
                <button
                  disabled={l.x + l.width >= 12}
                  onClick={() => layout(index, { width: l.width + 1 })}
                >
                  Wider
                </button>
                <button
                  disabled={l.height <= 2}
                  onClick={() => layout(index, { height: l.height - 1 })}
                >
                  Shorter
                </button>
                <button
                  disabled={l.height >= 12 || l.y + l.height >= 120}
                  onClick={() => layout(index, { height: l.height + 1 })}
                >
                  Taller
                </button>
              </div>
            )}
            {unavailable[widget.id] ? (
              <DataState
                state="unavailable"
                observedAt={null}
                detail={unavailable[widget.id]}
              />
            ) : (
              execute && (
                <WidgetResult
                  widget={widget}
                  onNavigate={onNavigate}
                  metricDefinition={
                    catalog?.metrics.find((m) => m.id === widget.query.metric)
                      ?.denominator
                  }
                  state={states[keys[index]] || { loading: true }}
                  search={search}
                />
              )
            )}
          </section>
        );
      })}
    </div>
  );
}
