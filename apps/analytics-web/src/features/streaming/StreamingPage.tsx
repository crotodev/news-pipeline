import { PartitionDiagnostics } from "./PartitionDiagnostics";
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
import { BatchDrawer } from "./BatchDrawer";
export function StreamingPage() {
  const ops = useOperations("batches"),
    data = ops.query.data,
    [selected, setSelected] = useState<{
      id: string;
      generation: string;
      batch: number;
    } | null>(null);
  return (
    <section className="ops-page">
      <LiveHeader
        title="Streaming"
        paused={ops.paused}
        onPause={() => ops.setPaused(!ops.paused)}
        visible={ops.visible}
        asOf={data?.as_of}
        zone={ops.zone}
      />
      <PartitionDiagnostics />
      <p className="ops-intro">
        Completed source offsets describe Spark progress. Analytics durable
        cursors and Kafka consumer group commits are separate evidence.
      </p>
      <QueryState query={ops.query} error={ops.error} zone={ops.zone}>
        {data && (
          <>
            <div className="ops-section-heading">
              <h2>Batch ledger</h2>
              <span>Independent sink outcomes retained</span>
            </div>
            <RefreshNotice
              required={data.refresh_required}
              onRefresh={ops.refresh}
            />
            {data.items.length ? (
              <div className="ops-table-wrap">
                <table className="ops-table" aria-label="Spark batches">
                  <thead>
                    <tr>
                      <th>Batch / generation</th>
                      <th>State</th>
                      <th>Input rows</th>
                      <th>Output rows</th>
                      <th>Progress input</th>
                      <th>Throughput</th>
                      <th>Last observed</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.items.map((item) => (
                      <tr
                        key={item.checkpoint_generation + ":" + item.batch_id}
                      >
                        <td>
                          <button
                            onClick={() =>
                              setSelected({
                                id: item.id,
                                generation: item.checkpoint_generation,
                                batch: item.batch_id,
                              })
                            }
                          >
                            Batch {item.batch_id}
                          </button>
                          <small className="ops-mono">
                            {item.checkpoint_generation}
                          </small>
                        </td>
                        <td>
                          <Status value={item.status} />
                        </td>
                        <td>{item.counters.input_rows ?? "Unknown"}</td>
                        <td>{item.counters.output_rows ?? "Unknown"}</td>
                        <td>
                          {item.counters.progress_input_rows ?? "Unknown"}
                        </td>
                        <td>
                          {item.counters.processed_rows_per_second ?? "Unknown"}{" "}
                          rows/s
                        </td>
                        <td>
                          <Instant value={item.observed_at} zone={ops.zone} />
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
        <BatchDrawer
          id={selected.id}
          generation={selected.generation}
          batch={selected.batch}
          zone={ops.zone}
          search={ops.params.toString()}
          onClose={() => setSelected(null)}
        />
      )}
    </section>
  );
}
