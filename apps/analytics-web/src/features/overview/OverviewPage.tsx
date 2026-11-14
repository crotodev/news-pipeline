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
                <IncidentLink context="pipeline" />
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
                        stage.id === "sources" ? "/sources" : "/streaming",
                      search: ops.params.toString(),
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
              <DataState
                state="insufficient-history"
                observedAt={data.metrics.observed_at ?? null}
                detail="Historical readiness comparison needs multiple observations. Current status does not imply historical availability."
              />
            </section>
          </>
        )}
      </QueryState>
    </section>
  );
}
