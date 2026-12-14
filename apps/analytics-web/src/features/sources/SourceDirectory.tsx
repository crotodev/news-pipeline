import { Link, useParams, useSearchParams } from "react-router-dom";
import {
  Panel,
  RequestState,
  useRead,
  type S,
} from "../operations/ConsoleShared";
import { Instant } from "../operations/OperationsShared";
export function SourceDirectory() {
  const query = useRead<S["SourceDirectory"]>("/sources/directory");
  return (
    <Panel title="Source directory">
      <RequestState query={query} />
      {query.data && (
        <>
          {!query.data.items.length && (
            <p>No configured or observed sources.</p>
          )}
          <table className="ops-table">
            <thead>
              <tr>
                <th>Source</th>
                <th>Configuration</th>
                <th>Latest observed run</th>
                <th>Last activity</th>
              </tr>
            </thead>
            <tbody>
              {query.data.items.map((item) => (
                <tr key={item.source_id}>
                  <td>
                    <Link to={"/sources/" + encodeURIComponent(item.source_id)}>
                      {item.source_id}
                    </Link>
                  </td>
                  <td>{item.configured ? "Configured" : "Observed only"}</td>
                  <td>{item.latest_run?.state || "No observed activity"}</td>
                  <td>
                    <Instant value={item.latest_run?.last_activity_at} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {query.data.truncated && <p>Directory limited to 200 sources.</p>}
        </>
      )}
    </Panel>
  );
}
export function SourceDetail() {
  const { sourceId } = useParams(),
    [params] = useSearchParams();
  const query = useRead<S["RunPage"]>(
    "/sources?" +
      new URLSearchParams({
        sources: sourceId || "",
        limit: "50",
        ...(params.get("from") ? { from: params.get("from")! } : {}),
        ...(params.get("to") ? { to: params.get("to")! } : {}),
      }),
  );
  return (
    <section>
      <h1 id="page-title" tabIndex={-1}>
        Source · {sourceId}
      </h1>
      <Link to="/sources">Source directory</Link>
      <p>
        Latest 50 observed runs in the selected window. Configured idle sources
        can have no runs.
      </p>
      <RequestState query={query} />
      {query.data && (
        <>
          {!query.data.items.length && <p>No observed runs in this window.</p>}
          <ul>
            {query.data.items.map((run) => (
              <li key={run.run_id}>
                <Link
                  to={
                    "/sources?" +
                    new URLSearchParams({
                      sources: sourceId || "",
                      run_id: run.run_id,
                    })
                  }
                >
                  {run.run_id}
                </Link>{" "}
                · {run.state} · <Instant value={run.last_activity_at} />
              </li>
            ))}
          </ul>
          {query.data.next_cursor && (
            <Link
              to={
                "/sources?" + new URLSearchParams({ sources: sourceId || "" })
              }
            >
              Browse all matching runs
            </Link>
          )}
        </>
      )}
    </section>
  );
}
