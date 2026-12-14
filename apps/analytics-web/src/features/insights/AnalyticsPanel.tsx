import { useCallback, useRef } from "react";
import { useQuery } from "@tanstack/react-query";
import type { NavigateFunction } from "react-router-dom";
import { useSession } from "../../app/providers";
import type {
  AnalyticsCatalog,
  AnalyticsPoint,
  AnalyticsQuery,
} from "../../lib/api";
import { ApiProblem } from "../../lib/api";
import { queryKeys } from "../../lib/queryKeys";
import { formatInstant } from "../../lib/filters";
import { DataState } from "../../components/DataState";
import { Chart } from "../../components/charts/Chart";
import { MetricCard } from "../../components/charts/MetricCard";
import { drilldownSearch } from "./chartFilters";
export type DashboardContext = {
  filters: NonNullable<AnalyticsQuery["filters"]>;
  zone: string;
  comparison: AnalyticsQuery["comparison"];
  catalog: AnalyticsCatalog;
  paused: boolean;
  visible: boolean;
  search: string;
  navigate: NavigateFunction;
  refresh?: () => void;
};
export function AnalyticsPanel({
  title,
  metric,
  dimension = "none",
  field,
  context,
}: {
  title: string;
  metric: AnalyticsQuery["metric"];
  dimension?: AnalyticsQuery["dimension"];
  field?: AnalyticsQuery["field"];
  context: DashboardContext;
}) {
  const { api } = useSession();
  const spec: AnalyticsQuery = {
    metric,
    dimension,
    bins: 10,
    bucket: "day",
    top_n: 10,
    filters: context.filters,
    timezone: context.zone,
    comparison: context.comparison,
    ...(field ? { field } : {}),
  };
  const definition = context.catalog.metrics.find((item) => item.id === metric);
  const metricDefinition = definition
    ? definition.denominator + (field ? ` Field: ${field}.` : "")
    : "";
  const supported = !!definition && definition.dimensions.includes(dimension);
  const query = useQuery({
    queryKey: queryKeys.analytics(spec),
    queryFn: ({ signal }) => api.analyticsQuery(spec, signal),
    enabled: supported && context.visible && !context.paused,
    refetchInterval: false,
    refetchIntervalInBackground: false,
    staleTime: 0,
  });
  const select = useCallback(
    (point: AnalyticsPoint) => {
      const search = drilldownSearch(point, context.search);
      if (search) void context.navigate({ pathname: "/explore", search });
    },
    [context.search, context.navigate],
  );
  const previous = useRef(query.data);
  if (query.data) previous.current = query.data;
  const data = query.data || previous.current,
    current = data?.periods.find((period) => period.period === "current"),
    prior = data?.periods.find((period) => period.period === "prior");
  const detail =
    query.error instanceof ApiProblem
      ? `${query.error.message} (request ${query.error.problem.request_id || "unknown"}). Narrow the window or cohort when a query limit is exceeded.`
      : query.error?.message;
  return (
    <section className="insight-panel" aria-label={title}>
      <div className="section-heading">
        <h2>{title}</h2>
        <span className="mono">{definition?.unit || "UNKNOWN"}</span>
      </div>
      {!supported ? (
        <DataState
          state="unavailable"
          observedAt={null}
          detail="This metric and dimension are unavailable in the catalog."
        />
      ) : query.isPending && !data ? (
        <DataState
          state="loading"
          observedAt={null}
          detail={
            context.paused
              ? "Updates paused before the first observation. Resume to load."
              : undefined
          }
        />
      ) : (
        <>
          {query.isError && (
            <DataState
              state={
                data
                  ? "stale"
                  : query.error instanceof TypeError
                    ? "disconnected"
                    : "error"
              }
              observedAt={data?.observed_at || null}
              detail={detail}
            />
          )}
          <button
            className="insight-refresh"
            onClick={() =>
              context.refresh ? context.refresh() : void query.refetch()
            }
          >
            Refresh {title}
          </button>
          {data && current && (
            <>
              {!query.data && (
                <p role="status">
                  Showing the previous successful interval while refresh is
                  pending or unavailable.
                </p>
              )}
              <p className="insight-observation">
                As of{" "}
                <time dateTime={data.as_of}>
                  {formatInstant(data.as_of, context.zone)}
                </time>{" "}
                · observed{" "}
                {data.observed_at
                  ? formatInstant(data.observed_at, context.zone)
                  : "unknown"}
              </p>
              <p className="insight-coverage">
                {current.sample_count} observed · {current.eligible_count}{" "}
                eligible · coverage {current.coverage.status} — provenance{" "}
                {current.coverage.provenance} · receipt links{" "}
                {current.coverage.receipt_links}
              </p>
              {data.warnings.length > 0 && (
                <p className="insight-warning">{data.warnings.join(" · ")}</p>
              )}
              {data.selected_model_versions.length > 0 && (
                <p className="insight-versions">
                  Selected model versions:{" "}
                  {data.selected_model_versions.join(", ")}
                </p>
              )}
              {current.state !== "ok" && (
                <DataState
                  state="empty"
                  observedAt={data.observed_at}
                  detail="No eligible rows for this metric in this window. Observed counts and unknown metric values remain distinct."
                />
              )}
              {prior?.state === "insufficient_history" && (
                <DataState
                  state="insufficient-history"
                  observedAt={data.observed_at}
                />
              )}
              <MetricCard
                title={
                  dimension === "none" &&
                  metric !== "confidence_histogram" &&
                  metric !== "lexical_terms"
                    ? title
                    : "Observed rows"
                }
                definition={metricDefinition}
                value={
                  dimension === "none" &&
                  metric !== "confidence_histogram" &&
                  metric !== "lexical_terms"
                    ? (current.points[0]?.value ?? null)
                    : current.sample_count
                }
                sampleCount={current.sample_count}
                eligibleCount={current.eligible_count}
                comparison={metric === "count" ? data.comparison : undefined}
              />
              <Chart
                title={title}
                definition={metricDefinition}
                data={data}
                onSelect={select}
              />
            </>
          )}
        </>
      )}
    </section>
  );
}
