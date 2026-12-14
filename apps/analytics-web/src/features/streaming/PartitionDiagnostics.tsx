import {
  Panel,
  RequestState,
  useRead,
  type S,
} from "../operations/ConsoleShared";
export function PartitionDiagnostics() {
  const query = useRead<S["MetricsView"]>(
    "/operations/metrics/pipeline_status",
    true,
    true,
  );
  const points =
    query.data?.series?.filter((p) =>
      p.name.startsWith("pipeline_partition_"),
    ) || [];
  return (
    <Panel title="Retained broker partitions and completed Spark offsets">
      <RequestState query={query} />
      {query.data && (
        <>
          <p>
            {query.data.state} · low is earliest retained; high and completed
            are exclusive offsets. Unknown samples are never zero.
          </p>
          {!points.length && <p>No observed partition diagnostics.</p>}
          <table className="ops-table">
            <thead>
              <tr>
                <th>Topic</th>
                <th>Partition</th>
                <th>Boundary</th>
                <th>Offset</th>
              </tr>
            </thead>
            <tbody>
              {points.map((p, i) => (
                <tr key={i}>
                  <td>{p.labels.topic}</td>
                  <td>{p.labels.partition}</td>
                  <td>{p.name.replace("pipeline_partition_", "")}</td>
                  <td>{p.value ?? "Unknown"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </Panel>
  );
}
