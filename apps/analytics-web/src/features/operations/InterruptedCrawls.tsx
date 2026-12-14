import {
  Panel,
  RequestState,
  Result,
  useRead,
  useWrite,
  type S,
} from "./ConsoleShared";
import { Instant } from "./OperationsShared";
export function InterruptedCrawls() {
  const query = useRead<S["InterruptedCrawls"]>(
      "/operations/crawls/interrupted",
      true,
      true,
    ),
    action = useWrite();
  return (
    <Panel title="Resolve interrupted crawls · administrator">
      <p>
        Lease expiry alone does not prove shutdown. Verify the worker and every
        owned child have stopped before attesting. False verification can cause
        overlapping external work. Resolution preserves the original owner and
        unknown outcome; it does not launch or transfer the old job.
      </p>
      <RequestState query={query} />
      <Result action={action} />
      {query.data?.items.map((item) => (
        <form
          key={item.id + ":" + item.epoch}
          onSubmit={(event) => {
            event.preventDefault();
            const data = new FormData(event.currentTarget);
            action.mutate({
              path: `/operations/crawls/${encodeURIComponent(item.id)}/resolve-interrupted`,
              body: {
                expected_epoch: item.epoch,
                verified_shutdown: data.get("verified") === "on",
                reason: data.get("reason"),
                shutdown_evidence: data.get("evidence"),
              },
            });
          }}
        >
          <h3>
            {item.spider} · attempt {item.epoch}
          </h3>
          <p>
            Job {item.id} · owner {item.owner_id} · worker {item.worker} ·
            original outcome {item.worker_outcome || "Unknown"} · attempt ended{" "}
            <Instant value={item.finished_at} />
          </p>
          <label>
            Reason
            <input name="reason" required maxLength={160} />
          </label>
          <label>
            Verified shutdown evidence
            <textarea name="evidence" required maxLength={1000} />
          </label>
          <label>
            <input type="checkbox" name="verified" required />I externally
            verified this worker and all owned children are stopped.
          </label>
          <button disabled={action.isPending}>
            Resolve interrupted occurrence
          </button>
        </form>
      ))}
      {query.data && !query.data.items.length && <p>No interrupted crawls.</p>}
      {query.data?.truncated && (
        <p>
          First 100 interrupted occurrences shown; resolve these and refresh for
          older entries.
        </p>
      )}
    </Panel>
  );
}
