import { InterruptedCrawls } from "./InterruptedCrawls";
import { useState } from "react";
import { Link } from "react-router-dom";
import { useSession } from "../../app/providers";
import { JobDetail, jobStatus } from "./JobDetail";
import { CrawlDialog } from "./CrawlDialog";
import { ReplayPreview } from "./ReplayPreview";
import { OperationsDrawer } from "./OperationsShared";
import {
  Panel,
  RequestState,
  Result,
  useRead,
  usePaged,
  useWrite,
  type S,
} from "./ConsoleShared";
import "./console.css";
function ImportDialog({ onClose }: { onClose: () => void }) {
  const catalog = useRead<S["Catalog"]>("/imports/catalog"),
    action = useWrite(),
    [selection, setSelection] = useState(""),
    [key, setKey] = useState("");
  const item = catalog.data?.items.find((row) => row.id === selection);
  return (
    <OperationsDrawer title="Import archive" onClose={onClose}>
      <RequestState query={catalog} />
      {catalog.data &&
        (!catalog.data.items.length ? (
          <p>
            No catalog entries configured.{" "}
            <Link to="/settings?tab=integrations">Integration setup</Link>
          </p>
        ) : (
          <>
            <label>
              Catalog entry
              <select
                value={selection}
                onChange={(e) => {
                  setSelection(e.target.value);
                  setKey(crypto.randomUUID());
                }}
              >
                <option value="">Choose an archive</option>
                {catalog.data.items.map((x) => (
                  <option key={x.id}>{x.id}</option>
                ))}
              </select>
            </label>
            {item && (
              <p>
                Import {item.id} · {item.kind} · {item.format}
              </p>
            )}
            <button
              disabled={!item || action.isPending}
              onClick={() =>
                action.mutate(
                  {
                    path: "/operations/imports",
                    body: { catalog_id: selection },
                    key,
                  },
                  { onSuccess: onClose },
                )
              }
            >
              Confirm import
            </button>
          </>
        ))}
      <Result action={action} />
    </OperationsDrawer>
  );
}
export function OperationsPage() {
  const { identity } = useSession(),
    operate = !!identity?.permissions.includes("operate"),
    [dialog, setDialog] = useState(""),
    [detail, setDetail] = useState("");
  const jobs = usePaged<S["JobPage"]>("/jobs", true, true),
    cap = useRead<S["CrawlCapability"]>("/operations/crawls/capabilities");
  const schedules = usePaged<S["CrawlSchedulePage"]>(
    "/operations/crawls/schedules",
  );
  const imports = usePaged<S["ImportHistory"]>("/imports/coverage");
  const action = useWrite(),
    close = () => setDialog("");
  return (
    <section className="ops-console">
      <header className="page-heading">
        <div>
          <h1 id="page-title" tabIndex={-1}>
            Operations
          </h1>
          <p>Manage your jobs and daily crawl schedules.</p>
        </div>
      </header>
      {identity?.permissions.includes("admin") && <InterruptedCrawls />}
      <div className="console-toolbar">
        <button
          disabled={!operate || !cap.data?.configured}
          onClick={() => setDialog("crawl")}
        >
          Launch crawl
        </button>
        <button
          disabled={!operate || !cap.data?.configured}
          onClick={() => setDialog("schedule")}
        >
          Schedule crawl
        </button>
        <button disabled={!operate} onClick={() => setDialog("import")}>
          Import archive
        </button>
        <button disabled={!operate} onClick={() => setDialog("replay")}>
          Replay receipts
        </button>
      </div>
      {!operate && <p>Operator access required to launch work.</p>}
      <RequestState query={cap} />
      {cap.data && !cap.data.configured && (
        <p>
          No managed crawl workers configured.{" "}
          <Link to="/settings?tab=integrations">Setup instructions</Link>
        </p>
      )}
      <Panel title="Your jobs">
        <RequestState query={jobs.query} />
        {jobs.query.data && (
          <>
            {jobs.query.data.items.length ? (
              <div className="ops-table-wrap">
                <table className="ops-table">
                  <thead>
                    <tr>
                      <th>Job</th>
                      <th>Outcome</th>
                      <th>Attempts</th>
                      <th>Updated</th>
                    </tr>
                  </thead>
                  <tbody>
                    {jobs.query.data.items.map((j) => (
                      <tr key={j.id}>
                        <td>
                          <button onClick={() => setDetail(j.id)}>
                            {j.kind} · {j.id}
                          </button>
                        </td>
                        <td>{jobStatus(j)}</td>
                        <td>{j.attempts}</td>
                        <td>{j.updated_at}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p>No jobs for this account.</p>
            )}
            {jobs.controls}
          </>
        )}
      </Panel>
      <Panel title="Daily crawl schedules">
        <RequestState query={schedules.query} />
        {schedules.query.data && (
          <>
            {!schedules.query.data.items.length && (
              <p>No daily crawls scheduled.</p>
            )}
            {schedules.query.data.items.map((s) => (
              <div className="console-row" key={s.id}>
                <strong>{s.spec?.spider || "Invalid specification"}</strong>
                <span>
                  {String(s.schedule.hour).padStart(2, "0")}:
                  {String(s.schedule.minute).padStart(2, "0")} {s.timezone} ·{" "}
                  {s.paused ? "Paused" : "Active"} · next{" "}
                  {s.next_run_at || "unknown"}
                </span>
                <button
                  disabled={!operate || action.isPending}
                  onClick={() =>
                    action.mutate({
                      method: "PATCH",
                      path:
                        "/operations/crawls/schedules/" +
                        encodeURIComponent(s.id),
                      body: { paused: !s.paused },
                    })
                  }
                >
                  {s.paused ? "Resume" : "Pause"} schedule
                </button>
              </div>
            ))}
            <p>{schedules.query.data.policy}</p>
            {schedules.controls}
            <Result action={action} />
          </>
        )}
      </Panel>
      <Panel title="Import coverage">
        <p>
          Manifests describe catalog files. Original Kafka coordinates may be
          unavailable for imported receipts.
        </p>
        <RequestState query={imports.query} />
        {imports.query.data && (
          <>
            {!imports.query.data.items.length && (
              <p>No archive manifests recorded.</p>
            )}
            {imports.query.data.items.map((m) => (
              <article key={m.id}>
                <h3>{m.path_id}</h3>
                <p>
                  {m.status} · {m.row_cursor} rows ·{" "}
                  {m.status === "completed" &&
                  m.coverage.partial === false &&
                  m.coverage.complete_through_scope === "catalog_files_only" &&
                  m.coverage.complete_through
                    ? "Catalog file complete"
                    : "Partial coverage"}
                </p>
                <p>
                  Source clock range {m.coverage.earliest || "unknown"} –{" "}
                  {m.coverage.latest || "unknown"} · Complete through{" "}
                  {m.coverage.complete_through || "unknown"}
                </p>
              </article>
            ))}
            {imports.controls}
          </>
        )}
      </Panel>
      {cap.data && (dialog === "crawl" || dialog === "schedule") && (
        <CrawlDialog
          capability={cap.data}
          schedule={dialog === "schedule"}
          onClose={close}
        />
      )}
      {dialog === "import" && <ImportDialog onClose={close} />}{" "}
      {dialog === "replay" && <ReplayPreview onClose={close} />}{" "}
      {detail && <JobDetail id={detail} onClose={() => setDetail("")} />}
    </section>
  );
}
