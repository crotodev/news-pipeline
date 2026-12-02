import { useState } from "react";
import { useSession } from "../../app/providers";
import { OperationsDrawer } from "./OperationsShared";
import { type S, useWrite, Result } from "./ConsoleShared";
export function ReplayPreview({ onClose }: { onClose: () => void }) {
  const { api } = useSession(),
    action = useWrite();
  const [frozen, setFrozen] = useState<{
    query: S["ReplayQuery"];
    preview: S["ReplayPreview"];
  } | null>(null);
  const [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [mode, setMode] = useState("receipts");
  const [reason, setReason] = useState("investigation"),
    [confirmed, setConfirmed] = useState(false);
  return (
    <OperationsDrawer title="Replay receipts" onClose={onClose}>
      {frozen ? (
        <>
          <h3>Frozen selection</h3>
          <p>
            {frozen.preview.count} selected · {frozen.preview.retained_count}{" "}
            retained · {frozen.preview.unavailable_count} unavailable
          </p>
          <p>
            Expires <time>{frozen.preview.expires_at}</time> ·{" "}
            {frozen.preview.limits.rate_per_second} receipts per second
          </p>
          <details>
            <summary>Exact selection and examples</summary>
            <pre>{JSON.stringify(frozen.query, null, 2)}</pre>
            <ul>
              {frozen.preview.examples.map((x) => (
                <li key={x.receipt_id}>
                  {x.receipt_id} · {x.retained ? "retained" : "unavailable"}
                </li>
              ))}
            </ul>
          </details>
          <label>
            Replay reason
            <select value={reason} onChange={(e) => setReason(e.target.value)}>
              {["investigation", "recovery", "model_validation"].map((v) => (
                <option key={v}>{v}</option>
              ))}
            </select>
          </label>
          <label>
            <input
              type="checkbox"
              checked={confirmed}
              onChange={(e) => setConfirmed(e.target.checked)}
            />
            Replay this frozen selection
          </label>
          <button
            disabled={
              !confirmed ||
              action.isPending ||
              Date.parse(frozen.preview.expires_at) <= Date.now()
            }
            onClick={() =>
              action.mutate(
                {
                  path: "/operations/replays",
                  body: {
                    preview_id: frozen.preview.preview_id,
                    preview_token: frozen.preview.preview_token,
                    query: frozen.query,
                    confirm: true,
                    reason,
                  },
                },
                { onSuccess: onClose },
              )
            }
          >
            Confirm replay
          </button>
          <button
            disabled={action.isPending}
            onClick={() => {
              setFrozen(null);
              setConfirmed(false);
              action.reset();
            }}
          >
            New preview
          </button>
        </>
      ) : (
        <form
          onSubmit={async (event) => {
            event.preventDefault();
            const data = new FormData(event.currentTarget);
            setError("");
            setBusy(true);
            try {
              const query: S["ReplayQuery"] = {
                origin: data.get("origin") as "raw" | "enriched",
              };
              if (mode === "receipts")
                query.receipt_ids = String(data.get("ids"))
                  .trim()
                  .split(/[\s,]+/);
              else {
                query.received_from = new Date(
                  String(data.get("from")) + "Z",
                ).toISOString();
                query.received_to = new Date(
                  String(data.get("to")) + "Z",
                ).toISOString();
                query.sources = String(data.get("sources"))
                  .split(",")
                  .map((v) => v.trim())
                  .filter(Boolean);
              }
              const preview = await api.request<S["ReplayPreview"]>(
                "/operations/replay-preview",
                {
                  method: "POST",
                  headers: { "Idempotency-Key": crypto.randomUUID() },
                  body: JSON.stringify({
                    query,
                    rate_per_second: Number(data.get("rate")),
                  }),
                },
              );
              setFrozen({ query, preview });
            } catch (e) {
              setError((e as Error).message);
            } finally {
              setBusy(false);
            }
          }}
        >
          <label>
            Selection
            <select value={mode} onChange={(e) => setMode(e.target.value)}>
              <option value="receipts">Receipt IDs</option>
              <option value="window">Received time window</option>
            </select>
          </label>
          {mode === "receipts" ? (
            <label>
              Receipt IDs
              <textarea name="ids" required maxLength={65000} />
            </label>
          ) : (
            <>
              <label>
                Received from (UTC)
                <input type="datetime-local" name="from" required />
              </label>
              <label>
                Received until (UTC)
                <input type="datetime-local" name="to" required />
              </label>
              <label>
                Sources (comma separated)
                <input name="sources" maxLength={2048} />
              </label>
            </>
          )}
          <label>
            Origin
            <select name="origin">
              <option>raw</option>
              <option>enriched</option>
            </select>
          </label>
          <label>
            Receipts per second
            <input
              name="rate"
              type="number"
              min={1}
              max={100}
              defaultValue={10}
              required
            />
          </label>
          <button disabled={busy}>Freeze preview</button>
        </form>
      )}
      {error && <p role="alert">{error}</p>}
      <Result action={action} />
    </OperationsDrawer>
  );
}
