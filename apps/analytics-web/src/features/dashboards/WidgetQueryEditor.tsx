import { useEffect, useState } from "react";
import type { AnalyticsCatalog, AnalyticsQuery } from "../../lib/api";
import { widgetQuery } from "./WidgetPicker";
import { resolveWindow } from "../../lib/filters";
import type { DashboardWidget } from "../workspace/workspaceApi";
export function validateWidget(
  widget: DashboardWidget,
  catalog: AnalyticsCatalog,
): string {
  const q = widget.query,
    metric = catalog.metrics.find((m) => m.id === q.metric),
    dimension = q.dimension || "none";
  if (!widget.title.trim() || widget.title.length > 120)
    return "Use a widget title of 1 to 120 characters.";
  if (!metric) return "Metric unavailable in the catalog.";
  if (!metric.dimensions.includes(dimension))
    return "This dimension is unavailable for the metric.";
  if (q.operator && q.operator !== metric.operator)
    return "Unsupported metric/operator combination.";
  if (metric.fields?.length && (!q.field || !metric.fields.includes(q.field)))
    return "Choose an allowlisted field.";
  if (q.field && !metric.fields?.includes(q.field))
    return "This metric does not accept this field.";
  if (metric.requires_label && !q.label?.trim())
    return "This metric requires a label.";
  if (q.label && !metric.requires_label)
    return "This metric does not accept a label.";
  if (q.label && q.label.length > 128)
    return "Labels allow at most 128 characters.";
  const chart = widget.config?.chart || "bar";
  if ((chart === "line" || chart === "time_heatmap") && dimension !== "time")
    return "Line charts require time grouping.";
  if (
    chart === "metric" &&
    (dimension !== "none" ||
      ![
        "count",
        "error_proportion",
        "sentiment_proportion",
        "category_proportion",
        "field_completeness",
      ].includes(q.metric))
  )
    return "Metric cards require a scalar metric.";
  if (
    !Number.isInteger(q.top_n ?? 10) ||
    (q.top_n ?? 10) < 1 ||
    (q.top_n ?? 10) > (catalog.limits?.max_top_n ?? 50)
  )
    return "Top N must be between 1 and 50.";
  if (
    !Number.isInteger(q.bins ?? 10) ||
    (q.bins ?? 10) < 2 ||
    (q.bins ?? 10) > (catalog.limits?.max_bins ?? 20)
  )
    return "Bins must be between 2 and 20.";
  try {
    new Intl.DateTimeFormat("en", { timeZone: q.timezone || "UTC" });
  } catch {
    return "Choose a supported timezone.";
  }
  const f = q.filters || widgetQuery().filters!;
  if (
    (f.cohort?.length || 0) +
      (q.metric === "confidence_histogram"
        ? 2
        : ["source", "category", "sentiment"].includes(dimension)
          ? 1
          : 0) >
    8
  )
    return "No cohort capacity for exact drilldown.";
  if (f.q && f.q.length > 256) return "Search allows at most 256 characters.";
  try {
    const end = f.to || new Date().toISOString(),
      start = f.from || new Date(Date.parse(end) - 7 * 86400000).toISOString();
    const window = resolveWindow("custom", start, end);
    if (
      dimension === "time" &&
      q.bucket === "hour" &&
      Date.parse(window.to) - Date.parse(window.from) > 399 * 3600000
    )
      return "Hourly grouping allows at most 399 hours.";
  } catch (e) {
    return (e as Error).message;
  }
  return "";
}
type WidgetEdits = Pick<DashboardWidget, "title" | "query" | "config">;
const editableFields = ({
  title,
  query,
  config,
}: DashboardWidget): WidgetEdits => ({ title, query, config });
export function WidgetQueryEditor({
  widget,
  catalog,
  onApply,
  onCancel,
  onDirtyChange,
}: {
  widget: DashboardWidget;
  catalog: AnalyticsCatalog;
  onApply: (edits: WidgetEdits) => void;
  onCancel: () => void;
  onDirtyChange?: (dirty: boolean) => void;
}) {
  const [draft, setDraft] = useState(() =>
    structuredClone(editableFields(widget)),
  );
  const dirty =
    JSON.stringify(draft) !== JSON.stringify(editableFields(widget));
  useEffect(() => {
    onDirtyChange?.(dirty);
    return () => onDirtyChange?.(false);
  }, [dirty, onDirtyChange]);
  const query = draft.query,
    definition = catalog.metrics.find((m) => m.id === query.metric),
    error = validateWidget({ ...widget, ...draft }, catalog);
  const change = (patch: Partial<AnalyticsQuery>) =>
    setDraft({ ...draft, query: widgetQuery({ ...query, ...patch }) });
  const filters = query.filters || widgetQuery().filters!;
  return (
    <section
      className="composer-query"
      role="dialog"
      aria-label="Edit widget query"
    >
      <h3>Edit widget query</h3>
      <p>
        Only catalog metrics and typed filters. Existing exact cohort predicates
        are preserved.
      </p>
      <div className="composer-form">
        <label>
          Widget title
          <input
            maxLength={120}
            value={draft.title}
            onChange={(e) => setDraft({ ...draft, title: e.target.value })}
          />
        </label>
        <label>
          Metric
          <select
            value={query.metric}
            onChange={(e) => {
              const metric = catalog.metrics.find(
                (m) => m.id === e.target.value,
              )!;
              change({
                metric: metric.id,
                operator: metric.operator,
                field: null,
                label: null,
              });
            }}
          >
            {catalog.metrics.map((m) => (
              <option key={m.id} value={m.id}>
                {m.id}
              </option>
            ))}
          </select>
        </label>
        <label>
          Dimension
          <select
            value={query.dimension || "none"}
            onChange={(e) =>
              change({
                dimension: e.target.value as AnalyticsQuery["dimension"],
              })
            }
          >
            {["none", "source", "category", "sentiment", "time"].map((d) => (
              <option
                key={d}
                value={d}
                disabled={
                  !definition?.dimensions.includes(
                    d as NonNullable<AnalyticsQuery["dimension"]>,
                  )
                }
              >
                {d}
              </option>
            ))}
          </select>
        </label>
        {!!definition?.fields?.length && (
          <label>
            Field
            <select
              value={query.field || ""}
              onChange={(e) =>
                change({ field: e.target.value as AnalyticsQuery["field"] })
              }
            >
              <option value="">Choose field</option>
              {definition.fields.map((f) => (
                <option key={f}>{f}</option>
              ))}
            </select>
          </label>
        )}
        {definition?.requires_label && (
          <label>
            Label
            <input
              maxLength={128}
              value={query.label || ""}
              onChange={(e) => change({ label: e.target.value })}
            />
          </label>
        )}
        <label>
          Presentation
          <select
            value={draft.config?.chart || "bar"}
            onChange={(e) =>
              setDraft({
                ...draft,
                config: {
                  ...({
                    chart: "bar",
                    show_table: true,
                    drilldown: "exact_when_supported",
                  } as const),
                  ...draft.config,
                  chart: e.target.value as
                    | "bar"
                    | "line"
                    | "stacked_bar"
                    | "time_heatmap"
                    | "table"
                    | "metric",
                },
              })
            }
          >
            {[
              "bar",
              "line",
              "stacked_bar",
              "time_heatmap",
              "table",
              "metric",
            ].map((c) => (
              <option key={c}>{c}</option>
            ))}
          </select>
        </label>
        <label>
          Top N
          <input
            type="number"
            min={1}
            max={50}
            value={query.top_n ?? 10}
            onChange={(e) => change({ top_n: Number(e.target.value) })}
          />
        </label>
        <label>
          Bins
          <input
            type="number"
            min={2}
            max={20}
            value={query.bins ?? 10}
            onChange={(e) => change({ bins: Number(e.target.value) })}
          />
        </label>
        <label>
          UTC bucket
          <select
            value={query.bucket || "day"}
            onChange={(e) =>
              change({ bucket: e.target.value as "day" | "hour" })
            }
          >
            <option>day</option>
            <option>hour</option>
          </select>
        </label>
        <label>
          Comparison
          <select
            value={query.comparison || "none"}
            onChange={(e) =>
              change({
                comparison: e.target.value as "none" | "previous_period",
              })
            }
          >
            <option value="none">None</option>
            <option value="previous_period">Previous period</option>
          </select>
        </label>
        <label>
          Display timezone
          <input
            value={query.timezone || "UTC"}
            onChange={(e) => change({ timezone: e.target.value })}
          />
        </label>
        <label>
          Grain
          <select
            value={filters.grain || "latest_article"}
            onChange={(e) =>
              change({
                filters: {
                  ...filters,
                  grain: e.target.value as
                    "latest_article" | "revision" | "receipt",
                  time_basis:
                    e.target.value === "receipt"
                      ? "received"
                      : filters.time_basis || "scraped",
                },
              })
            }
          >
            {["latest_article", "revision", "receipt"].map((v) => (
              <option key={v}>{v}</option>
            ))}
          </select>
        </label>
        <label>
          Time basis
          <select
            value={filters.time_basis || "scraped"}
            onChange={(e) =>
              change({
                filters: {
                  ...filters,
                  time_basis: e.target.value as
                    "scraped" | "published" | "received",
                },
              })
            }
          >
            {["scraped", "published", "received"].map((v) => (
              <option key={v}>{v}</option>
            ))}
          </select>
        </label>
        <label>
          Search within widget
          <input
            maxLength={256}
            value={filters.q || ""}
            onChange={(e) =>
              change({ filters: { ...filters, q: e.target.value || null } })
            }
          />
        </label>
        <label>
          Window scope
          <select
            value={filters.from || filters.to ? "explicit" : "shared"}
            onChange={(e) =>
              change({
                filters: {
                  ...filters,
                  ...(e.target.value === "shared"
                    ? { from: null, to: null }
                    : resolveWindow("7d", "", "")),
                },
              })
            }
          >
            <option value="shared">Shared dashboard window</option>
            <option value="explicit">Explicit widget bounds</option>
          </select>
        </label>
        <label>
          Widget from (UTC ISO)
          <input
            disabled={!filters.from && !filters.to}
            placeholder="Inherit dashboard window"
            value={filters.from || ""}
            onChange={(e) =>
              change({ filters: { ...filters, from: e.target.value || null } })
            }
          />
        </label>
        <label>
          Widget to (UTC ISO)
          <input
            disabled={!filters.from && !filters.to}
            placeholder="Inherit dashboard window"
            value={filters.to || ""}
            onChange={(e) =>
              change({ filters: { ...filters, to: e.target.value || null } })
            }
          />
        </label>
        <label className="composer-checkbox">
          <input
            type="checkbox"
            checked={draft.config?.show_table !== false}
            onChange={(e) =>
              setDraft({
                ...draft,
                config: {
                  ...({
                    chart: "bar",
                    show_table: true,
                    drilldown: "exact_when_supported",
                  } as const),
                  ...draft.config,
                  show_table: e.target.checked,
                },
              })
            }
          />
          Show equivalent data table
        </label>
      </div>
      <p>{definition?.denominator}</p>
      {query.metric === "confidence_histogram" && (
        <p>
          Model output confidence is not accuracy. Model versions remain
          separate cohorts.
        </p>
      )}
      {error && <p role="alert">{error}</p>}
      <div className="workspace-actions">
        <button disabled={!!error} onClick={() => onApply(draft)}>
          Apply widget
        </button>
        <button onClick={onCancel}>Cancel widget edit</button>
      </div>
    </section>
  );
}
