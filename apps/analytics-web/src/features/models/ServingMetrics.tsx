import {
  Panel,
  RequestState,
  useRead,
  type S,
} from "../operations/ConsoleShared";
import { Instant } from "../operations/OperationsShared";
export function ServingMetrics() {
  const serving = useRead<S["MetricsView"]>(
    "/operations/metrics/model_serving",
    true,
    true,
  );
  const probe = useRead<S["MetricsView"]>(
    "/operations/metrics/model_latency",
    true,
    true,
  );
  return (
    <Panel title="Serving inference · last 5 minutes">
      <p>
        Aggregated across serving workers. Request latency includes failed
        requests. Item and batch errors are separate scopes; counts are
        Prometheus window estimates.
      </p>
      <RequestState query={serving} />
      {serving.data && (
        <>
          <p role="status">
            {serving.data.state} · {serving.data.reason || "Observed inference"}{" "}
            · <Instant value={serving.data.observed_at} />
          </p>
          <table className="ops-table">
            <caption>Inference samples, percentiles and outcomes</caption>
            <thead>
              <tr>
                <th>Model</th>
                <th>Measurement</th>
                <th>Scope / outcome</th>
                <th>Value</th>
              </tr>
            </thead>
            <tbody>
              {(serving.data.series || []).map((p, i) => (
                <tr key={i}>
                  <td>{p.labels.model || "All"}</td>
                  <td>{p.name.replace("serving_", "").replaceAll("_", " ")}</td>
                  <td>{p.labels.scope || p.labels.outcome || "request"}</td>
                  <td>
                    {p.value == null
                      ? "Unknown / no samples"
                      : p.value.toLocaleString(undefined, {
                          maximumFractionDigits: 3,
                        })}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
      <h3>Readiness probe latency (not inference latency)</h3>
      <RequestState query={probe} />
      {probe.data && (
        <p>
          {probe.data.state} ·{" "}
          {(probe.data.series || [])
            .filter((p) => p.name === "pipeline_probe_latency_ms")
            .map((p) =>
              p.value == null ? "Unknown" : `${p.value.toFixed(1)} ms`,
            )
            .join(" · ") || "No probe samples"}
        </p>
      )}
    </Panel>
  );
}
