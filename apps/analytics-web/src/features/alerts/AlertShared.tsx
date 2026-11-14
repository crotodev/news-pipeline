import { Link } from "react-router-dom";
import { articleParams } from "../../lib/api";
import type { ReactNode } from "react";
import type { S } from "./alertsApi";
export function AlertState({
  pending,
  error,
  children,
}: {
  pending: boolean;
  error: Error | null;
  children?: ReactNode;
}) {
  return (
    <>
      {pending && <p role="status">Loading alert evidence…</p>}
      {error && <p role="alert">{error.message}</p>}
      {error && children && (
        <p role="status">
          Retained evidence is stale. Refresh explicitly to retry.
        </p>
      )}
      {!pending && children}
    </>
  );
}
export function Evidence({ value }: { value: S["Evidence"] }) {
  const age = value.observed_at
    ? Math.max(
        0,
        Math.floor((Date.now() - Date.parse(value.observed_at)) / 1000),
      )
    : null;
  return (
    <div className="alert-evidence">
      <p className="alert-value">
        {value.value == null ? "Unknown value" : value.value} · {value.unit}
      </p>
      <p>
        {value.definition} · {value.definition_version}
      </p>
      <dl className="alert-facts">
        <div>
          <dt>Effective window from (UTC)</dt>
          <dd>
            <time dateTime={value.window_from}>{value.window_from}</time>
          </dd>
        </div>
        <div>
          <dt>Effective window to (UTC)</dt>
          <dd>
            <time dateTime={value.window_to}>{value.window_to}</time>
          </dd>
        </div>
        <div>
          <dt>Coverage</dt>
          <dd>
            {value.coverage}
            {value.dataset_coverage &&
              " · dataset " + value.dataset_coverage.status}
          </dd>
        </div>
        <div>
          <dt>Observation</dt>
          <dd>
            {value.observed_at ?? "Unavailable"}
            {age != null && ` · ${age}s old`}
          </dd>
        </div>
        <div>
          <dt>Collector observation</dt>
          <dd>{value.collector_observed_at ?? "Unavailable"}</dd>
        </div>
        <div>
          <dt>Samples / eligible</dt>
          <dd>
            {value.sample_count} / {value.eligible_count}
          </dd>
        </div>
        <div>
          <dt>Affected stage</dt>
          <dd>
            {value.stage ?? "Analytics"}
            {value.source_id && " · " + value.source_id}
          </dd>
        </div>
        <div>
          <dt>Model versions</dt>
          <dd>
            {value.selected_model_versions?.join(", ") ||
              "No explicit model selection"}
          </dd>
        </div>
      </dl>
      {value.reason && <p role="status">{value.reason}</p>}
      {value.expected_schedule && (
        <details>
          <summary>Expected source schedule</summary>
          <p>
            Freshness threshold:{" "}
            {value.source_freshness_threshold_seconds ?? "Unconfigured"} seconds
          </p>
          <pre>{JSON.stringify(value.expected_schedule, null, 2)}</pre>
        </details>
      )}
      {value.query?.filters?.from && value.query.filters.to ? (
        <>
          <p>
            Grain: {value.query.filters.grain} · time basis:{" "}
            {value.query.filters.time_basis} · metric: {value.query.metric}
          </p>
          <Link to={"/explore?" + articleParams(value.query.filters)}>
            Explore exact affected window ↗
          </Link>
          <details>
            <summary>Exact triggering query</summary>
            <pre>{JSON.stringify(value.query, null, 2)}</pre>
          </details>
        </>
      ) : (
        <p>
          Article drill-down unavailable for this operational signal.{" "}
          <Link
            to={
              "/events?" +
              new URLSearchParams({
                range: "custom",
                from: value.window_from,
                to: value.window_to,
                ...(value.source_id ? { source: value.source_id } : {}),
              })
            }
          >
            Inspect events in exact affected window ↗
          </Link>
        </p>
      )}
    </div>
  );
}
