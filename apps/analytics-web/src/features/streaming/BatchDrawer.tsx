import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { useSession } from "../../app/providers";
import { queryKeys } from "../../lib/queryKeys";
import { DataState } from "../../components/DataState";
import {
  Instant,
  OperationsDrawer,
  QueryState,
  Status,
} from "../operations/OperationsShared";
export function BatchDrawer({
  generation,
  batch,
  zone,
  search,
  onClose,
}: {
  generation: string;
  batch: number;
  zone: string;
  search: string;
  onClose: () => void;
}) {
  const { api } = useSession(),
    query = useQuery({
      queryKey: queryKeys.batch(generation, batch),
      queryFn: ({ signal }) => api.batch(generation, batch, signal),
      staleTime: 0,
    }),
    item = query.data?.item;
  const params = new URLSearchParams(search);
  params.delete("cursor");
  params.set("checkpoint_generation", generation);
  params.set("batch_id", String(batch));
  return (
    <OperationsDrawer title={"Batch " + batch} onClose={onClose}>
      <QueryState query={query} zone={zone}>
        {item && (
          <>
            <p className="ops-mono">{generation}</p>
            <Status value={item.status} />
            <p>
              Last observed <Instant value={item.observed_at} zone={zone} />
            </p>
            <Link to={"/events?" + params}>Correlated batch events ↗</Link>
            <h3>Independent counters</h3>
            <dl className="ops-facts">
              {Object.entries(item.counters).map(([key, value]) => (
                <div key={key}>
                  <dt>{key}</dt>
                  <dd>{value}</dd>
                </div>
              ))}
            </dl>
            <h3>Sink attempts</h3>
            {item.sinks.length ? (
              <div className="ops-table-wrap">
                <table className="ops-table" aria-label="Sink attempts">
                  <thead>
                    <tr>
                      <th>Sink</th>
                      <th>Attempt</th>
                      <th>State</th>
                      <th>Rows</th>
                      <th>Completed</th>
                    </tr>
                  </thead>
                  <tbody>
                    {item.sinks.map((sink) => (
                      <tr key={sink.sink + sink.attempt}>
                        <td>{sink.sink}</td>
                        <td>{sink.attempt}</td>
                        <td>
                          <Status value={sink.status} />
                        </td>
                        <td>{sink.rows ?? "Unknown"}</td>
                        <td>
                          <Instant value={sink.completed_at} zone={zone} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <DataState
                state="unavailable"
                observedAt={item.observed_at}
                detail="No sink outcome was observed. A missing sink is not a successful delivery."
              />
            )}
            <h3>Completed Spark partition offsets</h3>
            {item.source_offsets.length ? (
              <div className="ops-table-wrap">
                <table
                  className="ops-table"
                  aria-label="Completed partition offsets"
                >
                  <thead>
                    <tr>
                      <th>Topic</th>
                      <th>Partition</th>
                      <th>Completed end offset</th>
                      <th>Cluster generation</th>
                    </tr>
                  </thead>
                  <tbody>
                    {item.source_offsets.map((offset, index) => (
                      <tr key={index}>
                        <td>{String(offset.topic ?? "Unknown")}</td>
                        <td>{String(offset.partition ?? "Unknown")}</td>
                        <td>{String(offset.end_offset ?? "Unknown")}</td>
                        <td>
                          {String(offset.cluster_generation ?? "Unknown")}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <DataState
                state="unavailable"
                observedAt={item.observed_at}
                detail="No completed partition evidence. Backlog cannot be inferred as zero."
              />
            )}
          </>
        )}
      </QueryState>
    </OperationsDrawer>
  );
}
