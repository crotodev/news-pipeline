import { useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import { useSession } from "../../app/providers";
import { ApiProblem, type ArticleQuery } from "../../lib/api";
import { queryKeys } from "../../lib/queryKeys";
import { DataState } from "../../components/DataState";
import {
  workspaceApi,
  viewFilters,
  type SavedView,
  type ColumnPreference,
} from "./workspaceApi";
import "./workspace.css";
export function SavedViews({
  filters,
  columns,
  onRestore,
}: {
  filters: ArticleQuery;
  columns: ColumnPreference[];
  onRestore: (view: SavedView) => void;
}) {
  const { api, identity } = useSession();
  const workspace = workspaceApi(api);
  const cache = useQueryClient();
  const [params] = useSearchParams();
  const linked = params.get("view");
  const restored = useRef("");
  const [name, setName] = useState(""),
    [visibility, setVisibility] = useState<"private" | "shared">("private"),
    [selected, setSelected] = useState<SavedView | null>(null),
    [error, setError] = useState(""),
    [conflict, setConflict] = useState(false),
    [busy, setBusy] = useState(false),
    [pages, setPages] = useState<(string | null)[]>([null]);
  const cursor = pages[pages.length - 1];
  const writable = identity?.permissions.includes("analyze");
  const query = useQuery({
    queryKey: queryKeys.savedViews(cursor),
    queryFn: ({ signal }) => workspace.views(cursor, signal),
    enabled: !!identity,
    staleTime: 0,
  });
  const shared = useQuery({
    queryKey: queryKeys.savedView(linked || ""),
    queryFn: ({ signal }) => workspace.view(linked!, signal),
    enabled: !!identity && !!linked,
  });
  function restore(view: SavedView) {
    setSelected(view);
    setName(view.title);
    setVisibility(view.visibility || "private");
    setError("");
    setConflict(false);
    onRestore(view);
  }
  useEffect(() => {
    if (shared.data && restored.current !== linked) {
      restored.current = linked || "";
      restore(shared.data.item);
    }
  }, [shared.data, linked]);
  async function save(update = false) {
    setBusy(true);
    setError("");
    setConflict(false);
    try {
      const result = await workspace.saveView(
        {
          title: name,
          visibility,
          filter_spec: viewFilters(filters),
          column_spec: columns,
        },
        update && selected ? selected : undefined,
      );
      setSelected(result.item);
      await cache.invalidateQueries({ queryKey: ["workspace-views"] });
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not save view");
      setConflict(e instanceof ApiProblem && e.problem.status === 409);
    } finally {
      setBusy(false);
    }
  }
  async function reload() {
    if (!selected) return;
    setBusy(true);
    try {
      restore((await workspace.view(selected.id)).item);
      await cache.invalidateQueries({ queryKey: ["workspace-views"] });
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  async function remove() {
    if (!selected) return;
    setBusy(true);
    try {
      await workspace.deleteView(selected);
      setSelected(null);
      setName("");
      await cache.invalidateQueries({ queryKey: ["workspace-views"] });
    } catch (e) {
      setError((e as Error).message);
      setConflict(e instanceof ApiProblem && e.problem.status === 409);
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className="workspace-panel" aria-label="Saved views">
      <div className="workspace-heading">
        <div>
          <p className="eyebrow">YOUR WORKSPACE</p>
          <h2>Saved perspectives</h2>
        </div>
        <p>
          Keep exact filters and table columns. Shared links require sign-in.
        </p>
      </div>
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
                Saved views changed while paging. These results are live;
                refresh to start again.
              </p>
              <button
                disabled={query.isFetching}
                onClick={() => {
                  setPages([null]);
                  void cache.invalidateQueries({
                    queryKey: ["workspace-views"],
                  });
                }}
              >
                Refresh saved views
              </button>
            </div>
          )}
          <div className="saved-view-list">
            {query.data.items.length ? (
              query.data.items.map((view) => (
                <button
                  key={view.id}
                  aria-pressed={selected?.id === view.id}
                  onClick={() => restore(view)}
                  aria-label={"Restore " + view.title}
                >
                  {view.title}
                  <small>
                    {view.visibility} · v{view.version}
                  </small>
                </button>
              ))
            ) : (
              <p>No saved views yet.</p>
            )}
          </div>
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
                Previous views
              </button>
              <button
                disabled={
                  !query.data.next_cursor ||
                  query.isFetching ||
                  query.data.refresh_required
                }
                onClick={() => setPages([...pages, query.data.next_cursor])}
              >
                More views
              </button>
            </div>
          )}
        </>
      )}
      {query.isError && (
        <button
          onClick={() => {
            setPages([null]);
            if (!cursor) void query.refetch();
          }}
        >
          Restart from first page
        </button>
      )}
      {shared.isError && (
        <DataState
          state="error"
          observedAt={null}
          detail={shared.error.message}
          onRetry={() => void shared.refetch()}
        />
      )}
      {writable && (
        <form
          className="workspace-actions"
          onSubmit={(e) => {
            e.preventDefault();
            void save();
          }}
        >
          <label>
            View name
            <input
              value={name}
              maxLength={120}
              onChange={(e) => setName(e.target.value)}
            />
          </label>
          <label>
            Visibility
            <select
              value={visibility}
              onChange={(e) =>
                setVisibility(e.target.value as "private" | "shared")
              }
            >
              <option value="private">Private</option>
              <option value="shared">Workspace</option>
            </select>
          </label>
          <button disabled={busy || !name.trim()}>Save new view</button>
          {selected?.owner_id === identity?.user.id && (
            <>
              <button
                type="button"
                disabled={busy || !name.trim()}
                onClick={() => void save(true)}
              >
                Update selected view
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={() => void remove()}
              >
                Delete selected view
              </button>
            </>
          )}
        </form>
      )}
      {selected && (
        <div className="workspace-selection">
          <span>
            Selected: {selected.title} · v{selected.version}
          </span>
          <a href={"/explore?view=" + encodeURIComponent(selected.id)}>
            Open saved view link
          </a>
        </div>
      )}
      {error && (
        <div role="alert" className="workspace-conflict">
          {error}
          {conflict && (
            <button disabled={busy} onClick={() => void reload()}>
              Reload selected view
            </button>
          )}
        </div>
      )}
    </section>
  );
}
