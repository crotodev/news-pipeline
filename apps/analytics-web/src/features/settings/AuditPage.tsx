import { Instant } from "../operations/OperationsShared";
import { useState } from "react";
import {
  Panel,
  RequestState,
  usePaged,
  type S,
} from "../operations/ConsoleShared";
function AuditResults({ filters }: { filters: string }) {
  const { query, controls } = usePaged<S["AuditPage"]>(
    "/audit" + (filters ? "?" + filters : ""),
  );
  return (
    <>
      <RequestState query={query} />
      {query.data && (
        <>
          {query.data.items.length ? (
            <div className="ops-table-wrap">
              <table className="ops-table">
                <thead>
                  <tr>
                    <th>Time</th>
                    <th>Actor / action</th>
                    <th>Target</th>
                    <th>Reason / changes</th>
                  </tr>
                </thead>
                <tbody>
                  {query.data.items.map((e) => (
                    <tr key={e.id}>
                      <td>
                        <Instant value={e.created_at} />
                      </td>
                      <td>
                        {e.actor_id ?? "System worker"}
                        <br />
                        {e.action}
                      </td>
                      <td>{e.target}</td>
                      <td>
                        {e.reason ?? "Reason unavailable"}
                        <details>
                          <summary>Redacted changes</summary>
                          <pre>
                            {JSON.stringify(
                              {
                                before: e.before_redacted,
                                after: e.after_redacted,
                              },
                              null,
                              2,
                            )}
                          </pre>
                          <span>Request {e.request_id}</span>
                        </details>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p>No audit events match these filters.</p>
          )}
          {controls}
        </>
      )}
    </>
  );
}
export function AuditPage() {
  const [filters, setFilters] = useState("");
  return (
    <Panel title="Audit explorer">
      <form
        onSubmit={(event) => {
          event.preventDefault();
          const params = new URLSearchParams();
          new FormData(event.currentTarget).forEach((value, key) => {
            if (String(value).trim()) params.set(key, String(value).trim());
          });
          setFilters(params.toString());
        }}
      >
        <label>
          Actor ID
          <input name="actor_id" maxLength={128} />
        </label>
        <label>
          Action
          <input name="action" maxLength={128} />
        </label>
        <label>
          Target
          <input name="target" maxLength={512} />
        </label>
        <button>Apply audit filters</button>
      </form>
      <AuditResults key={filters} filters={filters} />
    </Panel>
  );
}
