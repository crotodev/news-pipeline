import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useSession } from "../../app/providers";
import { ApiProblem } from "../../lib/api";
import { queryKeys } from "../../lib/queryKeys";
import { DataState } from "../../components/DataState";
import {
  workspaceApi,
  type AnnotationTarget,
  type AnnotationItem,
} from "./workspaceApi";
import "./workspace.css";
export function Annotations({ target }: { target: AnnotationTarget }) {
  const { api, identity } = useSession(),
    cache = useQueryClient(),
    workspace = workspaceApi(api);
  const [body, setBody] = useState(""),
    [editing, setEditing] = useState<AnnotationItem | null>(null),
    [error, setError] = useState(""),
    [conflict, setConflict] = useState(false),
    [deleteConflict, setDeleteConflict] = useState<AnnotationItem | null>(null),
    [busy, setBusy] = useState(false),
    [pages, setPages] = useState<(string | null)[]>([null]);
  const cursor = pages[pages.length - 1];
  const query = useQuery({
    queryKey: queryKeys.annotations(target, cursor),
    queryFn: ({ signal }) => workspace.annotations(target, cursor, signal),
    enabled: !!identity,
    staleTime: 0,
  });
  async function save() {
    setBusy(true);
    setError("");
    try {
      await workspace.saveAnnotation({ ...target, body }, editing || undefined);
      setBody("");
      setEditing(null);
      await cache.invalidateQueries({ queryKey: ["workspace-annotations"] });
    } catch (e) {
      setError((e as Error).message);
      setConflict(e instanceof ApiProblem && e.problem.status === 409);
    } finally {
      setBusy(false);
    }
  }
  async function remove(item: AnnotationItem) {
    setBusy(true);
    try {
      await workspace.deleteAnnotation(item);
      await cache.invalidateQueries({ queryKey: ["workspace-annotations"] });
    } catch (e) {
      setError((e as Error).message);
      if (e instanceof ApiProblem && e.problem.status === 409)
        setDeleteConflict(item);
    } finally {
      setBusy(false);
    }
  }
  async function reload() {
    if (!editing) return;
    try {
      const item = (await workspace.annotation(editing.id)).item;
      setEditing(item);
      setBody(item.body);
      setError("");
      setConflict(false);
    } catch (e) {
      setError((e as Error).message);
    }
  }
  return (
    <section
      className="workspace-panel annotations-panel"
      aria-label="Annotations"
    >
      <h2>Private annotations</h2>
      <p>
        Plain text notes for this {target.target_type.replaceAll("_", " ")}.
        Incident annotations are unavailable.
      </p>
      {query.isPending ? (
        <DataState state="loading" observedAt={null} />
      ) : query.isError ? (
        <DataState
          state={query.error instanceof ApiProblem ? "error" : "disconnected"}
          observedAt={null}
          detail={query.error.message}
          onRetry={() => void query.refetch()}
        />
      ) : (
        <>
          {query.data.refresh_required && (
            <div className="refresh-banner" role="status">
              <p>
                Notes changed while paging. These results are live; refresh to
                start again.
              </p>
              <button
                disabled={query.isFetching}
                onClick={() => {
                  setPages([null]);
                  void cache.invalidateQueries({
                    queryKey: ["workspace-annotations"],
                  });
                }}
              >
                Refresh notes
              </button>
            </div>
          )}
          <ul className="annotation-list">
            {query.data.items.map((item) => (
              <li key={item.id}>
                <p>{item.body}</p>
                <span>
                  v{item.version} · {new Date(item.updated_at).toLocaleString()}
                </span>
                {identity?.permissions.includes("analyze") && (
                  <div className="workspace-actions">
                    <button
                      disabled={busy}
                      onClick={() => {
                        setEditing(item);
                        setBody(item.body);
                        setError("");
                        setConflict(false);
                      }}
                    >
                      Edit note
                    </button>
                    <button disabled={busy} onClick={() => void remove(item)}>
                      Delete note
                    </button>
                  </div>
                )}
              </li>
            ))}
          </ul>
          {!query.data.items.length && <p>No notes for this target yet.</p>}
          {(pages.length > 1 || query.data.next_cursor) && (
            <div className="workspace-actions">
              <button
                disabled={
                  pages.length === 1 ||
                  query.isFetching ||
                  query.data.refresh_required
                }
                onClick={() => setPages(pages.slice(0, -1))}
              >
                Previous notes
              </button>
              <button
                disabled={
                  !query.data.next_cursor ||
                  query.isFetching ||
                  query.data.refresh_required
                }
                onClick={() => setPages([...pages, query.data.next_cursor])}
              >
                More notes
              </button>
            </div>
          )}
        </>
      )}
      {identity?.permissions.includes("analyze") && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void save();
          }}
        >
          <label>
            Annotation text
            <textarea
              value={body}
              maxLength={4000}
              onChange={(e) => setBody(e.target.value)}
              rows={3}
            />
          </label>
          <div className="workspace-actions">
            <button disabled={busy || !body.trim()}>
              {editing ? "Save note changes" : "Add note"}
            </button>
            {editing && (
              <button
                type="button"
                onClick={() => {
                  setEditing(null);
                  setBody("");
                  setError("");
                }}
              >
                Cancel edit
              </button>
            )}
          </div>
        </form>
      )}
      {error && (
        <div role="alert" className="workspace-conflict">
          {error}
          {deleteConflict && (
            <button
              onClick={async () => {
                try {
                  await workspace.annotation(deleteConflict.id);
                  await query.refetch();
                  setDeleteConflict(null);
                  setError("");
                } catch (e) {
                  setError((e as Error).message);
                }
              }}
            >
              Reload latest note before deleting again
            </button>
          )}
          {conflict && (
            <button onClick={() => void reload()}>Reload note</button>
          )}
        </div>
      )}
    </section>
  );
}
