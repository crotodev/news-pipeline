import { ArticleDrawer } from "../articles/ArticleDrawer";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { useSession } from "../../app/providers";
import { Link } from "react-router-dom";
import { DataState } from "../../components/DataState";
import { ApiProblem, type EventView, type MetricsView } from "../../lib/api";
import { formatInstant } from "../../lib/filters";
import "./operations.css";
export function Instant({
  value,
  zone,
}: {
  value?: string | null;
  zone?: string;
}) {
  const { identity } = useSession();
  return value ? (
    <time dateTime={value}>
      {formatInstant(value, zone || identity?.timezone || "UTC")}
    </time>
  ) : (
    <>Unknown observation time</>
  );
}
export function Status({ value }: { value: string }) {
  return (
    <span className={"ops-status status-" + value}>
      {value.replaceAll("_", " ")}
    </span>
  );
}
export function LiveHeader({
  title,
  paused,
  onPause,
  visible,
  asOf,
  zone,
}: {
  title: string;
  paused: boolean;
  onPause: () => void;
  visible: boolean;
  asOf?: string;
  zone: string;
}) {
  return (
    <div className="page-heading">
      <div>
        <p className="eyebrow">PIPELINE / OBSERVATIONS</p>
        <h1 id="page-title" tabIndex={-1}>
          {title}
        </h1>
        <p className="ops-asof">
          {paused
            ? "Paused"
            : visible
              ? "Live · every 12 seconds"
              : "Hidden · polling suspended"}{" "}
          · Observed time · As of <Instant value={asOf} zone={zone} />
        </p>
      </div>
      <button onClick={onPause}>
        {paused ? "Resume live updates" : "Pause live updates"}
      </button>
    </div>
  );
}
export function QueryState({
  query,
  error,
  zone,
  children,
}: {
  query: {
    isPending: boolean;
    isError: boolean;
    error: Error | null;
    data?: { as_of: string; observed_at: string | null };
  };
  error?: string;
  zone: string;
  children: ReactNode;
}) {
  const data = query.data,
    failed = error || query.isError;
  const detail =
    error ||
    (query.error instanceof ApiProblem
      ? `${query.error.message} (request ${query.error.problem.request_id || "unknown"})`
      : query.error?.message);
  return (
    <>
      {failed ? (
        <DataState
          state={
            error || query.error instanceof ApiProblem
              ? "error"
              : "disconnected"
          }
          observedAt={data?.observed_at || null}
          timezone={zone}
          detail={detail}
        />
      ) : query.isPending ? (
        <DataState state="loading" observedAt={null} />
      ) : null}
      {data && (
        <>
          {Date.now() - Date.parse(data.as_of) > 30000 && (
            <DataState
              state="stale"
              observedAt={data.observed_at}
              timezone={zone}
              detail="Stored evidence remains visible. Live status has not refreshed."
            />
          )}
          {children}
        </>
      )}
    </>
  );
}
export function MetricsState({
  metrics,
  zone,
}: {
  metrics: MetricsView;
  zone: string;
}) {
  return metrics.state !== "ok" ? (
    <DataState
      state={metrics.state}
      observedAt={metrics.observed_at ?? null}
      timezone={zone}
      detail={metrics.reason?.replaceAll("_", " ")}
    />
  ) : null;
}
export function EventLinks({
  event,
  search = "",
}: {
  event: EventView;
  search?: string;
}) {
  const [articleOpen, setArticleOpen] = useState(false);
  const eventSearch = new URLSearchParams(search);
  eventSearch.delete("cursor");
  eventSearch.delete("q");
  if (event.run_id) eventSearch.set("run_id", event.run_id);
  if (event.checkpoint_generation)
    eventSearch.set("checkpoint_generation", event.checkpoint_generation);
  if (event.batch_id !== null)
    eventSearch.set("batch_id", String(event.batch_id));
  const batch = new URLSearchParams(search);
  batch.delete("cursor");
  if (event.checkpoint_generation)
    batch.set("checkpoint_generation", event.checkpoint_generation);
  if (event.batch_id !== null) batch.set("batch_id", String(event.batch_id));
  const run = new URLSearchParams(search);
  run.delete("cursor");
  if (event.run_id) run.set("run_id", event.run_id);
  return (
    <span className="ops-links">
      {event.batch_id !== null && event.checkpoint_generation && (
        <Link to={"/streaming?" + batch}>Batch {event.batch_id}</Link>
      )}
      {event.run_id && <Link to={"/sources?" + run}>Run {event.run_id}</Link>}
      {event.article_revision_id ? (
        <button onClick={() => setArticleOpen(true)}>Exact article</button>
      ) : event.article_event_id ? (
        <span>
          Article reference {event.article_event_id} · revision unavailable
        </span>
      ) : (
        <span>No article correlation</span>
      )}
      {articleOpen && event.article_revision_id && (
        <ArticleDrawer
          id={"revision:" + event.article_revision_id}
          timezone="UTC"
          window={{}}
          onClose={() => setArticleOpen(false)}
        />
      )}
      <Link to={"/events?" + eventSearch}>Correlated events</Link>
    </span>
  );
}
export function EventsTable({
  items,
  zone,
  search = "",
}: {
  items: EventView[];
  zone: string;
  search?: string;
}) {
  return (
    <div className="ops-table-wrap">
      <table className="ops-table" aria-label="Structured events">
        <thead>
          <tr>
            <th>Observed</th>
            <th>Event / service</th>
            <th>Severity</th>
            <th>Message preview</th>
            <th>Correlation</th>
          </tr>
        </thead>
        <tbody>
          {items.map((event) => (
            <tr key={event.event_id}>
              <td>
                <Instant value={event.observed_at} zone={zone} />
              </td>
              <td>
                <strong>{event.kind}</strong>
                <small>{event.service}</small>
                <small className="ops-mono">{event.event_id}</small>
              </td>
              <td>
                <Status value={event.severity} />
              </td>
              <td>{event.message_preview}</td>
              <td>
                <EventLinks event={event} search={search} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
export function Pages({
  cursor,
  onNext,
  onFirst,
  hasCursor,
}: {
  cursor?: string | null;
  onNext: (cursor: string) => void;
  onFirst: () => void;
  hasCursor: boolean;
}) {
  return (
    <nav className="ops-pagination" aria-label="Result pages">
      <span>Bounded page · total count unavailable</span>
      {hasCursor && <button onClick={onFirst}>First page</button>}
      <button disabled={!cursor} onClick={() => cursor && onNext(cursor)}>
        Next page
      </button>
    </nav>
  );
}
export function OperationsDrawer({
  title,
  onClose,
  children,
}: {
  title: string;
  onClose: () => void;
  children: ReactNode;
}) {
  const dialog = useRef<HTMLDialogElement>(null),
    close = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    const previous = document.activeElement as HTMLElement,
      element = dialog.current!;
    if (element.showModal) element.showModal();
    else element.setAttribute("open", "");
    close.current?.focus();
    return () => {
      if (element.open && element.close) element.close();
      previous?.focus();
    };
  }, []);
  return (
    <dialog
      ref={dialog}
      className="ops-drawer"
      aria-label={title}
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
      onKeyDown={(event) => {
        if (event.key === "Escape") {
          event.preventDefault();
          onClose();
        }
        if (event.key === "Tab") {
          const items = [
              ...dialog.current!.querySelectorAll<HTMLElement>(
                'button:not([disabled]),input:not([disabled]),select:not([disabled]),textarea:not([disabled]),a[href],[tabindex="0"]',
              ),
            ],
            first = items[0],
            last = items.at(-1);
          if (event.shiftKey && document.activeElement === first) {
            event.preventDefault();
            last?.focus();
          } else if (!event.shiftKey && document.activeElement === last) {
            event.preventDefault();
            first?.focus();
          }
        }
      }}
    >
      <header className="ops-drawer-heading">
        <div>
          <p className="eyebrow">EVIDENCE INSPECTOR</p>
          <h2>{title}</h2>
        </div>
        <button ref={close} onClick={onClose}>
          Close inspector
        </button>
      </header>
      {children}
    </dialog>
  );
}

export function RefreshNotice({
  required,
  onRefresh,
}: {
  required: boolean;
  onRefresh: () => void;
}) {
  return required ? (
    <div className="dataset-change" role="status">
      <div>
        <strong>Observations changed while paging</strong>
        <p>
          These live pages are not a frozen snapshot. Database changes,
          including unrelated writes, can require a restart.
        </p>
      </div>
      <button onClick={onRefresh}>Refresh results</button>
    </div>
  ) : null;
}
