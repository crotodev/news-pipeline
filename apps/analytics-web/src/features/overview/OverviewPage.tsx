import { IncidentLink } from "../alerts/IncidentLink";
import { Link } from "react-router-dom";
import { DataState } from "../../components/DataState";
import { useOperations } from "../operations/useOperations";
import {
  EventsTable,
  Instant,
  LiveHeader,
  MetricsState,
  QueryState,
  Status,
} from "../operations/OperationsShared";
export function OverviewPage() {
  const ops = useOperations("overview"),
    data = ops.query.data;
  return (
    <section className="ops-page">
      <LiveHeader
        title="Overview"
        paused={ops.paused}
        onPause={() => ops.setPaused(!ops.paused)}
        visible={ops.visible}
        asOf={data?.as_of}
        zone={ops.zone}
      />
      <QueryState query={ops.query} error={ops.error} zone={ops.zone}>
        {data && (
          <>
            <section className="ops-attention">
              <div className="ops-section-heading">
                <div>
                  <p className="eyebrow">01 / NEEDS ATTENTION</p>
                  <h2>Operational evidence</h2>
                </div>
                <Link to={"/events?" + ops.params}>Inspect events ↗</Link>
              </div>
              {data.incidents_available ? (
                <div>
                  <IncidentLink context="pipeline" />
                  <h3>Active incidents</h3>
                  {data.active_incidents?.length ? (
                    <ul>
                      {data.active_incidents.map((i) => (
                        <li key={i.id}>
                          <Link
                            to={"/alerts?incident=" + encodeURIComponent(i.id)}
                          >
                            {i.state} · {i.cause}
                          </Link>
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p>No active incidents recorded.</p>
                  )}
                  {data.incidents_truncated && (
                    <Link to="/alerts">More active incidents</Link>
                  )}
                </div>
              ) : (
                <DataState
                  state="unavailable"
                  observedAt={null}
                  detail="Incident capability is unavailable. Stored operational failures are shown below; incident evaluation is not yet enabled."
                />
              )}
              {data.failures.length ? (
                <EventsTable
                  items={data.failures}
                  zone={ops.zone}
                  search={ops.params.toString()}
                />
              ) : (
                <DataState
                  state="empty"
                  observedAt={data.observed_at}
                  detail="No stored operational failures in this window. Live readiness is shown separately."
                />
              )}
            </section>
            <section>
              <div className="ops-section-heading">
                <div>
                  <p className="eyebrow">02 / CURRENT READINESS</p>
                  <h2>Follow the pipeline</h2>
                </div>
              </div>
              <MetricsState metrics={data.metrics} zone={ops.zone} />
              <div className="ops-topology">
                {data.stages.map((stage, index) => (
                  <Link
                    key={stage.id}
                    className="ops-stage"
                    to={{
                      pathname:
                        {
                          sources: "/sources",
                          kafka: "/streaming",
                          spark: "/streaming",
                          model_api: "/models",
                          analytics: "/settings",
                        }[stage.id] || "/events",
                      search:
                        stage.id === "analytics"
                          ? "tab=storage"
                          : ops.params.toString(),
                    }}
                  >
                    <span className="eyebrow">
                      {String(index + 1).padStart(2, "0")}
                    </span>
                    <h3>{stage.id.replaceAll("_", " ")}</h3>
                    <Status value={stage.state} />
                    <small>
                      Last observed{" "}
                      <Instant value={stage.observed_at} zone={ops.zone} />
                    </small>
                    <span aria-hidden="true">↗</span>
                  </Link>
                ))}
              </div>
              <div className="ops-stat-grid">
                <article>
                  <p className="eyebrow">SPARK COMPLETED-OFFSET BACKLOG</p>
                  <strong>
                    {data.backlog == null
                      ? "Unknown"
                      : data.backlog.toLocaleString()}
                  </strong>
                  <p>Raw topic · complete partition evidence required</p>
                </article>
                <article>
                  <p className="eyebrow">ANALYTICS DURABLE-CURSOR LAG</p>
                  <strong>
                    {data.analytics_lag == null
                      ? "Unknown"
                      : data.analytics_lag.toLocaleString()}
                  </strong>
                  <p>Raw, enriched and event topics · independent from Spark</p>
                </article>
              </div>
              {(data.metrics.series ?? [])
                .filter(
                  (point) =>
                    point.name === "pipeline_offset_unavailable" &&
                    point.value === 1,
                )
                .map((point, index) => (
                  <p className="ops-reason" key={index}>
                    {point.labels.stage} / {point.labels.topic}:{" "}
                    {point.labels.reason?.replaceAll("_", " ")}
                  </p>
                ))}
              {data.comparison && (
                <section>
                  <h3>Observed throughput and change</h3>
                  <p>
                    Current{" "}
                    <Instant value={data.comparison.from} zone={ops.zone} /> to{" "}
                    <Instant value={data.comparison.to} zone={ops.zone} /> ·
                    prior starts{" "}
                    <Instant
                      value={data.comparison.prior_from}
                      zone={ops.zone}
                    />
                  </p>
                  <p>
                    Stored article receipts: {data.comparison.current_receipts}{" "}
                    current / {data.comparison.prior_receipts} prior ·{" "}
                    {data.comparison.receipts_per_second.toFixed(3)} receipts/s
                    current /{" "}
                    {data.comparison.prior_receipts_per_second.toFixed(3)}{" "}
                    prior.
                  </p>
                  <p>
                    {data.comparison.comparison_state.replaceAll("_", " ")} ·
                    observed counts do not certify upstream completeness.
                  </p>
                  <p>
                    Last confirmed sink delivery in this window (pipeline-wide):{" "}
                    <Instant
                      value={data.comparison.last_successful_delivery}
                      zone={ops.zone}
                    />
                  </p>
                </section>
              )}
            </section>
          </>
        )}
      </QueryState>
    </section>
  );
}
