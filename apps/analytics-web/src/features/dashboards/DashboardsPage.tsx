import { useMemo, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import { useSession } from "../../app/providers";
import { ApiProblem, type AnalyticsQuery } from "../../lib/api";
import { DataState } from "../../components/DataState";
import { ContentDashboard } from "../insights/ContentDashboard";
import { decodeFilters } from "../articles/filterCodec";
import { workspaceApi, type DashboardItem } from "../workspace/workspaceApi";
import { DashboardEditor } from "./DashboardEditor";
import "./dashboards.css";
export function DashboardsPage() {
  const { api, identity } = useSession(),
    cache = useQueryClient(),
    workspace = workspaceApi(api);
  const [params, setParams] = useSearchParams(),
    search = params.toString(),
    id = params.get("dashboard");
  const savedMode =
    params.get("composer") === "new" ||
    !!id ||
    params.get("workspace") === "saved";
  const [pages, setPages] = useState<(string | null)[]>([null]),
    [dirty, setDirty] = useState(false),
    [busy, setBusy] = useState(false),
    [editorEpoch, setEditorEpoch] = useState(0),
    [pending, setPending] = useState<(() => void) | null>(null);
  const cursor = pages[pages.length - 1];
  const catalog = useQuery({
    queryKey: ["analytics-catalog"],
    queryFn: ({ signal }) => api.analyticsCatalog(signal),
    enabled: savedMode && !!identity,
  });
  const list = useQuery({
    queryKey: ["composer-dashboards", cursor],
    queryFn: ({ signal }) => workspace.dashboards(cursor, signal),
    enabled: savedMode && !!identity,
    staleTime: 0,
  });
  const selected = useQuery({
    queryKey: ["composer-dashboard", id],
    queryFn: ({ signal }) => workspace.dashboard(id!, signal),
    enabled: savedMode && !!identity && !!id,
    staleTime: 0,
  });
  const context = useMemo(() => {
    try {
      const {
        sort: _sort,
        limit: _limit,
        cursor: _cursor,
        ...decoded
      } = decodeFilters(new URLSearchParams(search));
      const global: NonNullable<AnalyticsQuery["filters"]> = {};
      for (const [key, value] of Object.entries(decoded)) {
        if (key === "from" || key === "to") {
          if (
            params.get("range") === "custom" ||
            (!params.has("range") && (params.has("from") || params.has("to")))
          )
            Object.assign(global, { [key]: value });
        } else if (
          params.has(key) ||
          params.has(key + "[]") ||
          (key === "sources" && params.has("source"))
        )
          Object.assign(global, { [key]: value });
      }
      return { global, error: "" };
    } catch (e) {
      return { global: {}, error: (e as Error).message };
    }
  }, [search]);
  function change(action: () => void) {
    if (busy) return;
    if (dirty) setPending(() => action);
    else action();
  }
  function open(item?: DashboardItem) {
    const next = new URLSearchParams(params);
    next.delete("view");
    next.set("workspace", "saved");
    if (item) {
      next.set("dashboard", item.id);
      next.delete("composer");
    } else {
      next.delete("dashboard");
      next.set("composer", "new");
    }
    setParams(next);
  }
  function saved(item: DashboardItem) {
    cache.setQueryData(["composer-dashboard", item.id], {
      request_id: "local-mutation-response",
      item,
    });
    void cache.invalidateQueries({ queryKey: ["composer-dashboards"] });
    if (id !== item.id) open(item);
  }
  return (
    <>
      <nav className="composer-navigation" aria-label="Dashboard workspaces">
        <button
          disabled={busy}
          aria-pressed={!savedMode}
          onClick={() =>
            change(() => {
              const next = new URLSearchParams(params);
              next.delete("dashboard");
              next.delete("composer");
              next.delete("workspace");
              setParams(next);
            })
          }
        >
          Built-in dashboards
        </button>
        <button
          disabled={busy}
          aria-pressed={savedMode}
          onClick={() =>
            change(() => {
              const next = new URLSearchParams(params);
              next.set("workspace", "saved");
              setParams(next);
            })
          }
        >
          Saved dashboards
        </button>
      </nav>
      {!savedMode ? (
        <ContentDashboard />
      ) : (
        <>
          <section
            className="composer-library"
            aria-label="Saved dashboard library"
          >
            <div className="section-heading">
              <h2>Saved dashboards</h2>
              {identity?.permissions.includes("analyze") && (
                <button disabled={busy} onClick={() => change(() => open())}>
                  New dashboard
                </button>
              )}
            </div>
            <p>
              Private drafts belong to their author. Workspace readers see the
              published revision only.
            </p>
            {list.isPending ? (
              <DataState state="loading" observedAt={null} />
            ) : list.isError ? (
              <DataState
                state={
                  list.error instanceof TypeError ? "disconnected" : "error"
                }
                observedAt={null}
                detail={list.error.message}
                onRetry={() => {
                  setPages([null]);
                  void list.refetch();
                }}
              />
            ) : (
              <>
                {list.data.refresh_required && (
                  <div className="refresh-banner" role="status">
                    Dashboards changed while paging. Refresh to start a new
                    traversal.
                  </div>
                )}
                <div className="saved-view-list">
                  {list.data.items.length ? (
                    list.data.items.map((item) => (
                      <button
                        key={item.id}
                        disabled={busy}
                        aria-pressed={item.id === id}
                        onClick={() => change(() => open(item))}
                      >
                        {item.title}
                        <small>
                          {item.visibility} · {item.document_state} · v
                          {item.version}
                        </small>
                      </button>
                    ))
                  ) : (
                    <p>No saved dashboards yet.</p>
                  )}
                </div>
                <div className="workspace-actions">
                  <button
                    onClick={() => {
                      setPages([null]);
                      void cache.invalidateQueries({
                        queryKey: ["composer-dashboards"],
                      });
                    }}
                  >
                    Refresh dashboard list
                  </button>
                  <button
                    disabled={
                      pages.length === 1 ||
                      list.isFetching ||
                      list.data.refresh_required
                    }
                    onClick={() => setPages(pages.slice(0, -1))}
                  >
                    Previous dashboards
                  </button>
                  <button
                    disabled={
                      !list.data.next_cursor ||
                      list.isFetching ||
                      list.data.refresh_required
                    }
                    onClick={() => setPages([...pages, list.data.next_cursor])}
                  >
                    More dashboards
                  </button>
                </div>
              </>
            )}
          </section>
          {context.error ? (
            <DataState state="error" observedAt={null} detail={context.error} />
          ) : catalog.isPending || (id && selected.isPending) ? (
            <DataState state="loading" observedAt={null} />
          ) : catalog.isError || selected.isError ? (
            <DataState
              state={
                (catalog.error || selected.error) instanceof TypeError
                  ? "disconnected"
                  : "error"
              }
              observedAt={null}
              detail={(catalog.error || selected.error)?.message}
              onRetry={() => {
                void catalog.refetch();
                if (id) void selected.refetch();
              }}
            />
          ) : catalog.data &&
            ((id && selected.data) || params.get("composer") === "new") ? (
            <DashboardEditor
              key={`${id || "new"}:${editorEpoch}`}
              item={selected.data?.item || null}
              catalog={catalog.data}
              onSaved={saved}
              onDirtyChange={setDirty}
              onBusyChange={setBusy}
              globalFilters={context.global}
              windowRange={
                params.get("range") ||
                (params.has("from") || params.has("to") ? "custom" : "7d")
              }
              search={"?" + search}
            />
          ) : (
            <p className="composer-empty">
              Select a saved dashboard or start a new perspective.
            </p>
          )}
        </>
      )}
      {pending && (
        <div className="composer-dialog-backdrop">
          <section
            role="dialog"
            aria-modal="true"
            aria-label="Discard unsaved changes?"
            className="composer-dialog"
          >
            <h2>Discard unsaved changes?</h2>
            <p>Save your draft first to keep your edits.</p>
            <button autoFocus onClick={() => setPending(null)}>
              Keep editing
            </button>
            <button
              onClick={() => {
                const action = pending;
                setPending(null);
                setEditorEpoch((epoch) => epoch + 1);
                action();
              }}
            >
              Discard and continue
            </button>
          </section>
        </div>
      )}
    </>
  );
}
