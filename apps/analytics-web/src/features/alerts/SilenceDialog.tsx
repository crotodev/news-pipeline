import { useEffect, useRef, useState } from "react";
import { useSession } from "../../app/providers";
import { alertApi } from "./alertsApi";
export function SilenceDialog({
  ruleId,
  onSaved,
  onClose,
}: {
  ruleId: string;
  onSaved: () => Promise<unknown>;
  onClose: () => void;
}) {
  const { api } = useSession(),
    dialog = useRef<HTMLDialogElement>(null);
  const [reason, setReason] = useState(""),
    [minutes, setMinutes] = useState(60),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    const previous = document.activeElement as HTMLElement;
    dialog.current?.showModal?.();
    if (!dialog.current?.open) dialog.current?.setAttribute("open", "");
    dialog.current?.querySelector<HTMLTextAreaElement>("textarea")?.focus();
    return () => {
      mounted.current = false;
      previous?.focus();
    };
  }, []);
  return (
    <dialog
      className="alert-silence"
      ref={dialog}
      aria-labelledby="silence-title"
      onCancel={(e) => {
        e.preventDefault();
        if (!busy) onClose();
      }}
    >
      <h2 id="silence-title">Silence notifications</h2>
      <p>
        Silences apply to this rule. Evaluation continues; acknowledgement and
        recovery remain separate.
      </p>
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          if (!reason.trim() || minutes < 1 || minutes > 43200) return;
          setBusy(true);
          setError("");
          try {
            await alertApi(api).silence({
              rule_id: ruleId,
              reason,
              ends_at: new Date(Date.now() + minutes * 60000).toISOString(),
            });
            if (mounted.current) {
              await onSaved();
              onClose();
            }
          } catch (e) {
            if (mounted.current) setError((e as Error).message);
          } finally {
            if (mounted.current) setBusy(false);
          }
        }}
      >
        <label>
          Silence reason
          <textarea
            required
            maxLength={2000}
            value={reason}
            onChange={(e) => setReason(e.target.value)}
          />
        </label>
        <label>
          Silence duration (minutes)
          <input
            type="number"
            min={1}
            max={43200}
            required
            value={minutes}
            onChange={(e) => setMinutes(e.target.valueAsNumber)}
          />
        </label>
        {error && <p role="alert">{error}</p>}
        <div className="alert-actions">
          <button
            disabled={
              busy ||
              !reason.trim() ||
              !Number.isFinite(minutes) ||
              minutes < 1 ||
              minutes > 43200
            }
          >
            Create silence
          </button>
          <button type="button" disabled={busy} onClick={onClose}>
            Cancel silence
          </button>
        </div>
      </form>
    </dialog>
  );
}
