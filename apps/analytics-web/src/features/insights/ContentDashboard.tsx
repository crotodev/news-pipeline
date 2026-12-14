import { useEffect, useMemo, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useSearchParams, useNavigate } from "react-router-dom";
import { useSession } from "../../app/providers";
import { queryKeys } from "../../lib/queryKeys";
import { readFilters } from "../../lib/filters";
import { decodeFilters } from "../articles/filterCodec";
import { clearChartFilters } from "./chartFilters";
import { DataState } from "../../components/DataState";
import { AnalyticsPanel, type DashboardContext } from "./AnalyticsPanel";
import { SourceComparison } from "./SourceComparison";
import { ConfidenceDashboard } from "./ConfidenceDashboard";
import "./insights.css";
export function ContentDashboard() {
  const { api, identity } = useSession(),
    client = useQueryClient(),
    navigate = useNavigate();
  const [params, setParams] = useSearchParams(),
    search = params.toString();
  const [anchor, setAnchor] = useState(() => new Date()),
    [paused, setPaused] = useState(false),
    [visible, setVisible] = useState(
      () => document.visibilityState !== "hidden",
    ),
    [undo, setUndo] = useState<string | null>(null);
  const global = readFilters(params, "/dashboards", identity?.timezone);
  const decoded = useMemo(() => {
    try {
      const {
        sort: _sort,
        limit: _limit,
        cursor: _cursor,
        ...filters
      } = decodeFilters(new URLSearchParams(search), anchor);
      return { filters, error: "" };
    } catch (error) {
      return { filters: null, error: (error as Error).message };
    }
  }, [search, anchor]);
  useEffect(() => {
    const change = () => setVisible(document.visibilityState !== "hidden");
    document.addEventListener("visibilitychange", change);
    return () => document.removeEventListener("visibilitychange", change);
  }, []);
  useEffect(() => {
    if (paused || !visible)
      void client.cancelQueries({ queryKey: ["analytics"] });
  }, [paused, visible, client]);
  useEffect(() => {
    if (paused || !visible) return;
    const timer = window.setInterval(() => setAnchor(new Date()), 12000);
    return () => window.clearInterval(timer);
  }, [paused, visible]);
  const catalog = useQuery({
    queryKey: queryKeys.analyticsCatalog,
    queryFn: ({ signal }) => api.analyticsCatalog(signal),
    enabled: !!identity,
  });
  const view = params.get("view") || "content";
  const context: DashboardContext | null =
    decoded.filters && catalog.data
      ? {
          filters: decoded.filters,
          zone: global.timezone,
          comparison:
            global.compare === "previous" ? "previous_period" : "none",
          catalog: catalog.data,
          paused,
          visible,
          search: "?" + search,
          navigate,
          refresh: () => setAnchor(new Date()),
        }
      : null;
  return (
    <>
      <div className="page-heading">
        <div>
          <p className="eyebrow">ANALYST WORKSPACE / 03</p>
          <h1 id="page-title" tabIndex={-1}>
            Read the signal<span className="heading-period">.</span>
          </h1>
          <p>Follow a cohort from the overview to the articles behind it.</p>
        </div>
        <button onClick={() => setPaused(!paused)}>
          {paused ? "Resume live updates" : "Pause live updates"}
        </button>
      </div>
      <div className="insight-navigation" aria-label="Dashboard templates">
        {[
          ["content", "Content overview"],
          ["sources", "Source comparison"],
          ["confidence", "Model confidence"],
        ].map(([key, label]) => (
          <button
            key={key}
            aria-pressed={view === key}
            onClick={() => {
              const next = new URLSearchParams(params);
              next.set("view", key);
              setParams(next);
            }}
          >
            {label}
          </button>
        ))}
      </div>
      <section className="insight-context" aria-label="Analytics context">
        <p className="mono">
          {paused
            ? "PAUSED"
            : visible
              ? "LIVE · EVERY 12 SECONDS"
              : "HIDDEN · UPDATES SUSPENDED"}{" "}
          / {global.timezone}
        </p>
        <p>
          Fixed UTC hours and 24-hour UTC days. Timezone changes display labels
          only; empty time buckets are omitted.
        </p>
        <div className="insight-actions">
          <button
            onClick={() => {
              setUndo(search);
              setParams(clearChartFilters(params));
            }}
          >
            Clear chart filters
          </button>
          {undo !== null && (
            <button
              onClick={() => {
                setParams(new URLSearchParams(undo));
                setUndo(null);
              }}
            >
              Undo clear filters
            </button>
          )}
        </div>
        {decoded.filters && (
          <details>
            <summary>Active article filters</summary>
            <pre className="active-filters">
              {JSON.stringify(decoded.filters, null, 2)}
            </pre>
          </details>
        )}
      </section>
      {decoded.error ? (
        <DataState state="error" observedAt={null} detail={decoded.error} />
      ) : catalog.isPending ? (
        <DataState state="loading" observedAt={null} />
      ) : catalog.isError ? (
        <DataState
          state={
            catalog.error instanceof TypeError ? "disconnected" : "unavailable"
          }
          observedAt={null}
          detail={catalog.error.message}
          onRetry={() => void catalog.refetch()}
        />
      ) : (
        context && (
          <>
            {view === "content" ? (
              <div className="insight-grid">
                <AnalyticsPanel
                  title="Article volume"
                  metric="count"
                  dimension="time"
                  context={context}
                />
                <AnalyticsPanel
                  title="Categories"
                  metric="count"
                  dimension="category"
                  context={context}
                />
                <AnalyticsPanel
                  title="Sentiment labels"
                  metric="count"
                  dimension="sentiment"
                  context={context}
                />
                <AnalyticsPanel
                  title="Lexical title terms"
                  metric="lexical_terms"
                  context={context}
                />
              </div>
            ) : view === "sources" ? (
              <SourceComparison context={context} />
            ) : view === "confidence" ? (
              <ConfidenceDashboard context={context} />
            ) : (
              <DataState
                state="unavailable"
                observedAt={null}
                detail="Choose a supported dashboard template."
              />
            )}
            <details className="analytics-limits">
              <summary>Query bounds & definitions</summary>
              <p>
                Requests reject limits instead of substituting samples. Maximum{" "}
                {catalog.data!.limits?.max_window_days} days,{" "}
                {catalog.data!.limits?.max_time_buckets} time buckets,{" "}
                {catalog.data!.limits?.max_confidence_cohorts} confidence
                cohorts, {catalog.data!.limits?.max_model_versions} actual model
                versions. Narrow the selection if a bound is exceeded.
              </p>
              <p>
                Lexical terms use title prefixes of{" "}
                {catalog.data!.lexical_policy.max_title_characters} characters,
                ASCII lowercase tokens, distinct row frequency, at most{" "}
                {catalog.data!.limits?.lexical_max_rows} rows. Terms overlap;
                drilldown is unavailable.
              </p>
            </details>
          </>
        )
      )}
    </>
  );
}
