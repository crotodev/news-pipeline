import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { useSession } from "../../app/providers";
import type { ArticleQuery } from "../../lib/api";
import { reportApi, type Job } from "./reportsApi";
import "./reports.css";
export function ExportDialog({
  filters,
  columns,
  rowIds,
  sort = "-scraped_at",
}: {
  filters: ArticleQuery;
  columns: string[];
  rowIds: string[];
  sort?: string;
}) {
  const { api, identity } = useSession(),
    client = reportApi(api);
  const [open, setOpen] = useState(false),
    [scope, setScope] = useState(rowIds.length ? "selected" : "filtered"),
    [format, setFormat] = useState("csv"),
    [confirm, setConfirm] = useState(false),
    [job, setJob] = useState<Job | null>(null),
    [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  const dialog = useRef<HTMLDialogElement>(null),
    trigger = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (open && dialog.current && !dialog.current.open) {
      if (dialog.current.showModal) dialog.current.showModal();
      else dialog.current.setAttribute("open", "");
    }
  }, [open]);
  const polled = useQuery({
    queryKey: ["export-job", job?.id],
    enabled: !!job && open,
    queryFn: ({ signal }) => client.job(job!.id, signal),
    refetchInterval: (q) =>
      q.state.data && ["queued", "running"].includes(q.state.data.item.state)
        ? 1000
        : false,
  });
  const current = polled.data?.item ?? job;
  function close() {
    dialog.current?.close?.();
    setOpen(false);
    trigger.current?.focus();
  }
  async function submit() {
    setBusy(true);
    setError("");
    try {
      const result = await client.export(
        filters,
        columns,
        rowIds,
        format,
        scope,
        sort,
      );
      setJob(result.item);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <button
        ref={trigger}
        disabled={!identity?.permissions.includes("analyze") || !columns.length}
        onClick={() => {
          setScope(rowIds.length ? "selected" : "filtered");
          setConfirm(false);
          setJob(null);
          setError("");
          setOpen(true);
        }}
      >
        Export rows
      </button>
      {open && (
        <dialog
          ref={dialog}
          className="report-dialog"
          aria-labelledby="export-title"
          onCancel={(e) => {
            e.preventDefault();
            close();
          }}
        >
          <h2 id="export-title">Export rows</h2>
          <p>
            One consistent snapshot when execution starts. UTC filter bounds are
            fixed when accepted. Downloads expire after the configured TTL; byte
            retention follows administrator policy.
          </p>
          <label>
            Rows to export
            <select
              value={scope}
              onChange={(e) => setScope(e.target.value)}
              disabled={!!job}
            >
              <option value="filtered">All filtered rows</option>
              <option value="selected" disabled={!rowIds.length}>
                {rowIds.length} selected row{rowIds.length === 1 ? "" : "s"} on
                this page
              </option>
            </select>
          </label>
          <p>
            Columns: {columns.join(", ")}. Grain:{" "}
            {filters.grain ?? "latest_article"}.
          </p>
          <p>
            Window: {filters.from || "relative start resolved on acceptance"} →{" "}
            {filters.to || "acceptance time"}. Sources:{" "}
            {filters.sources?.join(", ") || "all"}. Model versions:{" "}
            {filters.model_version_ids?.join(", ") ||
              "all / unknown where absent"}
            .
          </p>
          <details>
            <summary>Full export filters</summary>
            <pre>{JSON.stringify(filters, null, 2)}</pre>
          </details>
          <label>
            File format
            <select
              value={format}
              onChange={(e) => setFormat(e.target.value)}
              disabled={!!job}
            >
              <option value="csv">CSV</option>
              <option value="jsonl">JSONL</option>
              <option value="parquet">Parquet</option>
            </select>
          </label>
          {!job && (
            <>
              <label>
                <input
                  type="checkbox"
                  checked={confirm}
                  onChange={(e) => setConfirm(e.target.checked)}
                />
                I confirm this bounded asynchronous export
              </label>
              <p>
                Row, byte, execution, and disk limits apply. Narrow the filters
                if a limit is reached.
              </p>
              <button disabled={!confirm || busy} onClick={() => void submit()}>
                {busy ? "Submitting…" : "Create export"}
              </button>
            </>
          )}
          {current && (
            <div role="status">
              <strong>{current.state}</strong>
              {["queued", "running"].includes(current.state) && (
                <button
                  onClick={() =>
                    void client
                      .cancel(current.id)
                      .then((result) => {
                        setJob(result.item);
                        void polled.refetch();
                      })
                      .catch((e) => setError(e.message))
                  }
                >
                  Cancel export
                </button>
              )}
              {current.state === "succeeded" && current.artifact_id && (
                <p>
                  <a
                    href={
                      "/api/v1/artifacts/" + current.artifact_id + "/download"
                    }
                  >
                    Download export
                  </a>{" "}
                  ·{" "}
                  <a
                    href={"/api/v1/artifacts/" + current.artifact_id}
                    target="_blank"
                    rel="noreferrer"
                  >
                    View manifest
                  </a>
                </p>
              )}
              {["failed", "interrupted", "cancelled"].includes(
                current.state,
              ) && (
                <p>
                  No downloadable result.{" "}
                  {current.error_code?.replaceAll("_", " ")}. Adjust the filters
                  and submit again.
                </p>
              )}
              <Link to="/reports" onClick={close}>
                View reports and jobs
              </Link>
            </div>
          )}
          {(error || polled.isError) && (
            <p role="alert">{error || polled.error?.message}</p>
          )}
          <button onClick={close}>Close export</button>
        </dialog>
      )}
    </>
  );
}
