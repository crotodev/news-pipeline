import { SourceDirectory } from "./SourceDirectory";
import { IncidentLink } from "../alerts/IncidentLink";
import { useState } from "react";
import { DataState } from "../../components/DataState";
import { useOperations } from "../operations/useOperations";
import {
  Instant,
  LiveHeader,
  Pages,
  QueryState,
  Status,
  RefreshNotice,
} from "../operations/OperationsShared";
import { RunDrawer } from "./RunDrawer";
export function SourcesPage() {
  const ops = useOperations("sources"),
    data = ops.query.data,
    [selected, setSelected] = useState<string | null>(null);
  return (
    <section className="ops-page">
      <IncidentLink context="source" />
      <LiveHeader
        title="Sources"
        paused={ops.paused}
        onPause={() => ops.setPaused(!ops.paused)}
        visible={ops.visible}
        asOf={data?.as_of}
        zone={ops.zone}
      />
      <SourceDirectory />
      <p className="ops-intro">
        Expected schedules stay separate from observed activity. Completed
        one-shot sources can be idle; expired heartbeats never erase completed
        runs.
      </p>
      <QueryState query={ops.query} error={ops.error} zone={ops.zone}>
        {data && (
          <>
            <h2>Source runs</h2>
            <RefreshNotice
              required={data.refresh_required}
              onRefresh={ops.refresh}
            />
            {data.items.length ? (
              <div className="ops-table-wrap">
                <table className="ops-table" aria-label="Source runs">
                  <thead>
                    <tr>
                      <th>Source / run</th>
                      <th>Read state</th>
                      <th>Observed outcome</th>
                      <th>Extracted</th>
                      <th>Acknowledged</th>
                      <th>Expected interval</th>
                      <th>Last activity</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.items.map((run) => (
                      <tr key={run.run_id}>
                        <td>
                          <strong>{run.source ?? "Unknown source"}</strong>
                          <button onClick={() => setSelected(run.run_id)}>
                            {run.run_id}
                          </button>
                        </td>
                        <td>
                          <Status value={run.state} />
                        </td>
                        <td>{run.observed_status}</td>
                        <td>
                          {typeof run.counters.articles_extracted === "number"
                            ? run.counters.articles_extracted
                            : "Unknown"}
                        </td>
                        <td>
                          {typeof run.counters.delivery_acknowledged ===
                          "number"
                            ? run.counters.delivery_acknowledged
                            : "Unknown"}
                        </td>
                        <td>
                          {run.expectations.expected_interval_s
                            ? run.expectations.expected_interval_s + " s"
                            : "Unconfigured"}
                        </td>
                        <td>
                          <Instant
                            value={run.last_activity_at}
                            zone={ops.zone}
                          />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <DataState state="empty" observedAt={data.observed_at} />
            )}
            <Pages
              cursor={data.refresh_required ? null : data.next_cursor}
              hasCursor={!!ops.filters.cursor}
              onNext={ops.next}
              onFirst={() => ops.update({ cursor: null })}
            />
          </>
        )}
      </QueryState>
      {selected && (
        <RunDrawer
          id={selected}
          zone={ops.zone}
          search={ops.params.toString()}
          onClose={() => setSelected(null)}
        />
      )}
    </section>
  );
}
