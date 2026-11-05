import { useQuery } from "@tanstack/react-query";
import { useSession } from "../../app/providers";
import { DataState } from "../../components/DataState";
import { queryKeys } from "../../lib/queryKeys";
export function TrainingRuns() {
  const { api, identity } = useSession();
  const query = useQuery({
    queryKey: queryKeys.trainingRuns,
    queryFn: ({ signal }) => api.trainingRuns(signal),
    enabled: !!identity,
  });
  return (
    <section className="training-history" aria-label="Training history">
      <p className="eyebrow">TRAINING / RETAINED RUNS</p>
      <h2>Training history</h2>
      <p>
        Checkpoint hashes identify training artifacts. A serving conversion
        needs separate matching export evidence.
      </p>
      {query.isPending && <DataState state="loading" observedAt={null} />}
      {query.error && (
        <DataState
          state="error"
          observedAt={null}
          detail={query.error.message}
          onRetry={() => void query.refetch()}
        />
      )}
      {query.data && !query.error && (
        <>
          {!query.data.items.length && (
            <DataState
              state="empty"
              observedAt={query.data.observed_at}
              detail="No training manifests have been imported."
            />
          )}
          {query.data.items.map((run) => (
            <article key={run.id} className="training-run">
              <h3>{run.id}</h3>
              <p>
                Checkpoint{" "}
                <code className="model-hash">{run.model_version_id}</code>
              </p>
              <dl>
                <dt>Dataset</dt>
                <dd>{JSON.stringify(run.dataset)}</dd>
                <dt>Parameters</dt>
                <dd>{JSON.stringify(run.parameters)}</dd>
                <dt>Source</dt>
                <dd>
                  {String(
                    run.provenance.source ||
                      run.provenance.event_id ||
                      "unknown",
                  )}
                </dd>
              </dl>
              <h4>Held-out evaluation metrics</h4>
              {Object.keys(run.metrics).length ? (
                <dl>
                  {Object.entries(run.metrics).map(([k, v]) => (
                    <div key={k}>
                      <dt>{k}</dt>
                      <dd>{JSON.stringify(v)}</dd>
                    </div>
                  ))}
                </dl>
              ) : (
                <DataState
                  state="unavailable"
                  observedAt={query.data.observed_at}
                  detail="Evaluation metrics were not recorded."
                />
              )}
              <h4>Learning curves</h4>
              {run.series.length ? (
                <div className="model-table-scroll">
                  <table>
                    <caption>Recorded training series</caption>
                    <thead>
                      <tr>
                        <th>Point</th>
                        <th>Recorded values</th>
                      </tr>
                    </thead>
                    <tbody>
                      {run.series.map((p, i) => (
                        <tr key={i}>
                          <td>{i + 1}</td>
                          <td>{JSON.stringify(p)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <DataState
                  state="unavailable"
                  observedAt={query.data.observed_at}
                  detail="Learning curves were not recorded in this manifest."
                />
              )}
            </article>
          ))}
          {query.data.truncated && <p>Showing the latest 100 retained runs.</p>}
        </>
      )}
    </section>
  );
}
