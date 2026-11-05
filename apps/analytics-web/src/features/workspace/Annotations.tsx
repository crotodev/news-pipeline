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
    [busy, setBusy] = useState(false),
    [offset, setOffset] = useState(0);
  const query = useQuery({
    queryKey: queryKeys.annotations(target, offset),
    queryFn: ({ signal }) => workspace.annotations(target, offset, signal),
    enabled: !!identity,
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
          {(offset > 0 || query.data.has_more) && (
            <div className="workspace-actions">
              <button
                disabled={!offset}
                onClick={() => setOffset(Math.max(0, offset - 50))}
              >
                Previous notes
              </button>
              <button
                disabled={!query.data.has_more}
                onClick={() => setOffset(offset + 50)}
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
          {conflict && (
            <button onClick={() => void reload()}>Reload note</button>
          )}
        </div>
      )}
    </section>
  );
}
