import { useState } from "react";
import { useSession } from "../../app/providers";
import { OperationsDrawer, Status, Instant } from "./OperationsShared";
import {
  useRead,
  useWrite,
  RequestState,
  Result,
  type S,
} from "./ConsoleShared";
export function jobStatus(job: S["JobItem"]) {
  if (job.state === "cancelled") return "Cancellation confirmed";
  if (job.state === "interrupted") return "Interrupted · effects uncertain";
  if (job.cancel_requested && job.state === "running")
    return "Cancellation requested";
  return job.state;
}
export function JobDetail({
  id,
  onClose,
}: {
  id: string;
  onClose: () => void;
}) {
  const { identity } = useSession(),
    query = useRead<S["JobActivity"]>(
      "/jobs/" + encodeURIComponent(id) + "/activity",
      true,
      true,
    );
  const item = query.data?.item,
    manage = !!identity?.permissions.includes("operate"),
    action = useWrite();
  const outcomes = useRead<S["ReplayOutcomes"]>(
    "/operations/replays/" + encodeURIComponent(id) + "/items",
    item?.kind === "replay",
    true,
  );
  const artifact = useRead<{ item: { id: string } }>(
    "/artifacts/" + encodeURIComponent(item?.artifact_id || ""),
    !!item?.artifact_id && item.state === "succeeded",
  );
  const [ack, setAck] = useState(false);
  const canCancel =
    item &&
    !item.kind.startsWith("alert_") &&
    ["preview", "queued", "running"].includes(item.state) &&
    !item.cancel_requested &&
    (manage ||
      (identity?.permissions.includes("analyze") &&
        ["export", "report"].includes(item.kind)));
  return (
    <OperationsDrawer title="Job detail" onClose={onClose}>
      <RequestState query={query} />
      {item && query.data && (
        <>
          <h3>
            {item.kind} <Status value={jobStatus(item)} />
          </h3>
          <p>{item.id}</p>
          <p>
            Created <Instant value={item.created_at} /> · Updated{" "}
            <Instant value={item.updated_at} />
          </p>
          {item.error_code && <p role="status">{item.error_code}</p>}
          {item.state === "interrupted" && (
            <p>
              The worker lost its lease. External effects may already have
              occurred.
            </p>
          )}
          {item.state === "preview" && (
            <p>Inert preview. Use its signed confirmation to queue a replay.</p>
          )}
          <h3>Progress</h3>
          {Object.entries(query.data.progress).length ? (
            <dl>
              {Object.entries(query.data.progress).map(([k, v]) => (
                <div key={k}>
                  <dt>{k.replaceAll("_", " ")}</dt>
                  <dd>{v}</dd>
                </div>
              ))}
            </dl>
          ) : (
            <p>No progress reported.</p>
          )}
          {query.data.worker_outcome && (
            <p>Worker outcome · {query.data.worker_outcome}</p>
          )}
          {query.data.last_chunk_payloads != null && (
            <p>
              Last chunk · {query.data.last_chunk_payloads} payloads ·{" "}
              {query.data.last_chunk_artifacts} artifacts
            </p>
          )}
          <h3>Recent attempts</h3>
          {query.data.history.length ? (
            <ol>
              {query.data.history.map((a) => (
                <li key={a.attempt}>
                  Attempt {a.attempt} · {a.outcome} ·{" "}
                  <Instant value={a.started_at} />
                  {a.finished_at && (
                    <>
                      {" "}
                      – <Instant value={a.finished_at} />
                    </>
                  )}
                </li>
              ))}
            </ol>
          ) : (
            <p>No attempts recorded.</p>
          )}
          {item.kind === "replay" && (
            <>
              <h3>Delivery certainty</h3>
              <RequestState query={outcomes} />
              {outcomes.data && (
                <>
                  <dl>
                    {[
                      ["Acknowledged lower bound", "acknowledged"],
                      ["Historical uncertainty", "uncertain"],
                      ["Unavailable", "unavailable"],
                      ["Unsent", "unsent"],
                      ["Send intents", "send_attempts"],
                    ].map(([label, k]) => (
                      <div key={k}>
                        <dt>{label}</dt>
                        <dd>{outcomes.data.counts[k] ?? "Unknown"}</dd>
                      </div>
                    ))}
                  </dl>
                  <p>{outcomes.data.delivery_semantics}</p>
                </>
              )}
            </>
          )}
          {item.artifact_id && item.state === "succeeded" && (
            <>
              <RequestState query={artifact} />
              {artifact.data && !artifact.error && (
                <a
                  href={
                    "/api/v1/artifacts/" +
                    encodeURIComponent(item.artifact_id) +
                    "/download"
                  }
                >
                  Download artifact
                </a>
              )}
            </>
          )}
          <button
            disabled={!canCancel || action.isPending}
            onClick={() =>
              action.mutate({
                path: "/jobs/" + encodeURIComponent(id) + "/cancel",
                body: {},
              })
            }
          >
            Request cancellation
          </button>
          {["failed", "interrupted"].includes(item.state) &&
            !item.kind.startsWith("alert_") && (
              <>
                <label>
                  <input
                    type="checkbox"
                    checked={ack}
                    disabled={!manage}
                    onChange={(e) => setAck(e.target.checked)}
                  />
                  I acknowledge possible prior side effects
                </label>
                <button
                  disabled={!manage || !ack || action.isPending}
                  onClick={() =>
                    action.mutate({
                      path: "/jobs/" + encodeURIComponent(id) + "/retry",
                      body: { acknowledge_side_effects: ack },
                    })
                  }
                >
                  Retry job
                </button>
              </>
            )}
          <Result action={action} />
        </>
      )}
    </OperationsDrawer>
  );
}
