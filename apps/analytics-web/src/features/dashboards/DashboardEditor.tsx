import { useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useSession } from "../../app/providers";
import {
  ApiProblem,
  type AnalyticsCatalog,
  type AnalyticsQuery,
} from "../../lib/api";
import type { components } from "../../lib/generated/api";
import { DataState } from "../../components/DataState";
import {
  workspaceApi,
  type DashboardDocument,
  type DashboardItem,
} from "../workspace/workspaceApi";
import {
  WidgetPicker,
  dashboardTemplate,
  nextWidget,
  MAX_WIDGETS,
  type ComposerDocument,
} from "./WidgetPicker";
import { WidgetQueryEditor, validateWidget } from "./WidgetQueryEditor";
import { WidgetGrid } from "./WidgetGrid";
import "../workspace/workspace.css";
import "../insights/insights.css";
import "./dashboards.css";
type Draft = {
  title: string;
  visibility: "private" | "shared";
  document: ComposerDocument;
};
const draftOf = (item: DashboardItem | null): Draft => ({
  title: item?.title || "Untitled dashboard",
  visibility: item?.visibility || "private",
  document: {
    ...structuredClone(item?.document || dashboardTemplate("blank")),
    widgets: structuredClone(item?.document.widgets || []),
  },
});
function revisionDifference(a: DashboardDocument, b: DashboardDocument) {
  const prior = new Map((a.widgets || []).map((w) => [w.id, w])),
    next = new Map((b.widgets || []).map((w) => [w.id, w]));
  return [...new Set([...prior.keys(), ...next.keys()])].map((id) => {
    const left = prior.get(id),
      right = next.get(id);
    return {
      id,
      title: right?.title || left!.title,
      state: !left
        ? "Added"
        : !right
          ? "Removed"
          : JSON.stringify(left) !== JSON.stringify(right)
            ? "Changed"
            : "Unchanged",
      left,
      right,
    };
  });
}
export function DashboardEditor({
  item,
  catalog,
  onSaved,
  onDirtyChange,
  onBusyChange,
  globalFilters = {},
  search = "",
  windowRange = "7d",
}: {
  item: DashboardItem | null;
  catalog: AnalyticsCatalog;
  onSaved: (item: DashboardItem) => void;
  onDirtyChange?: (dirty: boolean) => void;
  onBusyChange?: (busy: boolean) => void;
  globalFilters?: NonNullable<AnalyticsQuery["filters"]>;
  search?: string;
  windowRange?: string;
}) {
  const { api, identity } = useSession(),
    workspace = workspaceApi(api),
    cache = useQueryClient();
  const [current, setCurrent] = useState(item),
    [draft, setDraft] = useState(() => draftOf(item)),
    [baseline, setBaseline] = useState(() => JSON.stringify(draftOf(item)));
  const [editing, setEditing] = useState<string | null>(null),
    [queryDirty, setQueryDirty] = useState(false),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [conflict, setConflict] = useState(false),
    [refresh, setRefresh] = useState(0),
    [compare, setCompare] = useState(false),
    [historyPages, setHistoryPages] = useState<(string | null)[]>([null]),
    [earlier, setEarlier] = useState(""),
    [later, setLater] = useState("");
  const [pending, setPending] = useState<(() => void) | null>(null),
    pendingRef = useRef<(() => void) | null>(null);
  const leaving = useRef(false);
  const dirty = JSON.stringify(draft) !== baseline || queryDirty;
  const editable =
    !!identity?.permissions.includes("analyze") &&
    (!current || current.owner_id === identity.user.id);
  const historyCursor = historyPages[historyPages.length - 1];
  const history = useQuery({
    queryKey: ["composer-history", current?.id, historyCursor],
    queryFn: ({ signal }) =>
      workspace.dashboardHistory(current!.id, historyCursor, signal),
    enabled: !!current && compare,
    staleTime: 0,
  });
  const revisions = history.data?.items || [];
  const a =
      revisions.find((r) => r.id === earlier) ||
      revisions[revisions.length - 1],
    b = revisions.find((r) => r.id === later) || revisions[0];
  function accept(next: DashboardItem) {
    setCurrent(next);
    const value = draftOf(next);
    setDraft(value);
    setBaseline(JSON.stringify(value));
    setError("");
    setConflict(false);
    setEditing(null);
    setQueryDirty(false);
    setHistoryPages([null]);
    setEarlier("");
    setLater("");
    onSaved(next);
  }
  function guarded(action: () => void) {
    if (busy) return;
    if (dirty) {
      pendingRef.current = action;
      setPending(() => action);
    } else action();
  }
  useEffect(() => {
    onBusyChange?.(busy);
    return () => onBusyChange?.(false);
  }, [busy, onBusyChange]);
  useEffect(() => {
    onDirtyChange?.(dirty);
    return () => onDirtyChange?.(false);
  }, [dirty, onDirtyChange]);
  useEffect(() => {
    if (!dirty) return;
    const unload = (event: BeforeUnloadEvent) => {
      if (leaving.current) return;
      event.preventDefault();
      event.returnValue = "";
    };
    const leave = (event: MouseEvent) => {
      const anchor = (event.target as Element).closest?.("a[href]");
      if (
        !anchor ||
        event.defaultPrevented ||
        event.ctrlKey ||
        event.metaKey ||
        event.shiftKey ||
        event.altKey
      )
        return;
      const target = new URL(
        (anchor as HTMLAnchorElement).href,
        window.location.href,
      );
      if (
        target.pathname === window.location.pathname &&
        target.search === window.location.search
      )
        return;
      event.preventDefault();
      event.stopPropagation();
      guarded(() => {
        leaving.current = true;
        window.location.assign(target.href);
      });
    };
    const position = window.history.state?.idx;
    let restoring = false,
      allowed = false;
    const traversal = (event: PopStateEvent) => {
      if (allowed) return;
      if (restoring) {
        restoring = false;
        event.stopImmediatePropagation();
        return;
      }
      const target = event.state?.idx;
      if (
        !Number.isInteger(position) ||
        !Number.isInteger(target) ||
        target === position
      )
        return;
      event.stopImmediatePropagation();
      restoring = true;
      window.history.go(position - target);
      guarded(() => {
        allowed = true;
        window.history.go(target - position);
      });
    };
    window.addEventListener("popstate", traversal, true);
    window.addEventListener("beforeunload", unload);
    document.addEventListener("click", leave, true);
    return () => {
      window.removeEventListener("beforeunload", unload);
      window.removeEventListener("popstate", traversal, true);
      document.removeEventListener("click", leave, true);
    };
  }, [dirty]);
  const errors = draft.document.widgets
    .map((w) => validateWidget(w, catalog))
    .filter(Boolean);
  async function mutate(action: () => Promise<{ item: DashboardItem }>) {
    setBusy(true);
    setError("");
    setConflict(false);
    try {
      accept((await action()).item);
      void cache.invalidateQueries({ queryKey: ["composer-history"] });
    } catch (e) {
      setError(e instanceof Error ? e.message : "Dashboard unavailable");
      setConflict(e instanceof ApiProblem && e.problem.status === 409);
    } finally {
      setBusy(false);
    }
  }
  function changeDocument(document: ComposerDocument) {
    setDraft({ ...draft, document });
  }
  const edited = draft.document.widgets.find((w) => w.id === editing);
  return (
    <fieldset
      role="region"
      disabled={busy}
      className="composer-editor composer-mutation-fields"
      aria-label="Dashboard composer"
      aria-busy={busy}
    >
      <div className="composer-heading">
        <div>
          <p className="eyebrow">
            COMPOSER / PRIVATE DRAFTS · SHARED PUBLICATIONS
          </p>
          <h1 id="page-title" tabIndex={-1}>
            Build your perspective<span className="heading-period">.</span>
          </h1>
          <p>
            Compose exact analytical queries. Publish an immutable revision when
            ready.
          </p>
        </div>
        <output
          role="status"
          aria-label="Save status"
          className="composer-save-status"
        >
          {dirty
            ? "Unsaved changes"
            : current
              ? `Saved · v${current.version}`
              : "New dashboard"}
        </output>
      </div>
      <div className="composer-toolbar">
        <label>
          Dashboard title
          <input
            maxLength={120}
            readOnly={!editable}
            value={draft.title}
            onChange={(e) => setDraft({ ...draft, title: e.target.value })}
          />
        </label>
        <label>
          Dashboard visibility
          <select
            disabled={!editable}
            value={draft.visibility}
            onChange={(e) =>
              setDraft({
                ...draft,
                visibility: e.target.value as Draft["visibility"],
              })
            }
          >
            <option value="private">Private</option>
            <option value="shared">Workspace · sign-in required</option>
          </select>
        </label>
        <div className="workspace-actions">
          {editable && (
            <>
              <button
                disabled={
                  busy ||
                  queryDirty ||
                  !draft.title.trim() ||
                  !!errors.length ||
                  draft.document.widgets.length > MAX_WIDGETS
                }
                onClick={() =>
                  void mutate(() =>
                    workspace.saveDashboard(draft, current || undefined),
                  )
                }
              >
                Save draft
              </button>
              <button
                disabled={busy || !dirty}
                onClick={() =>
                  guarded(() => {
                    setDraft(JSON.parse(baseline) as Draft);
                    setEditing(null);
                    setQueryDirty(false);
                  })
                }
              >
                Discard changes
              </button>
              {current && (
                <button
                  disabled={busy || dirty}
                  onClick={() =>
                    void mutate(() => workspace.publishDashboard(current))
                  }
                >
                  Publish saved revision
                </button>
              )}
            </>
          )}
          {current && identity?.permissions.includes("analyze") && (
            <button
              disabled={busy}
              onClick={() =>
                guarded(
                  () => void mutate(() => workspace.cloneDashboard(current)),
                )
              }
            >
              Clone dashboard
            </button>
          )}
          <button onClick={() => setRefresh((v) => v + 1)}>
            Refresh dashboard data
          </button>
          {current && (
            <button onClick={() => setCompare((v) => !v)}>
              Compare revisions
            </button>
          )}
        </div>
      </div>
      <div className="composer-context">
        <p className="mono">
          {current
            ? `${current.document_state.toUpperCase()} · v${current.version}`
            : "UNSAVED DRAFT"}
          {current &&
            ` · Published revision: ${current.published_revision_id || "none"}`}
        </p>
        <p>
          Fixed UTC intervals; timezone changes labels only. Widgets using the
          shared window resolve together on load, refresh or filter edit.
          Explicit widget bounds take precedence. At most three active requests;
          identical queries share results.
        </p>
        {current && (
          <a href={`/dashboards?dashboard=${encodeURIComponent(current.id)}`}>
            Open dashboard link
          </a>
        )}
      </div>
      {error && (
        <div role="alert" className="workspace-conflict">
          {error}
          {conflict && (
            <button
              disabled={busy}
              onClick={() =>
                guarded(
                  () => void mutate(() => workspace.dashboard(current!.id)),
                )
              }
            >
              Reload latest dashboard
            </button>
          )}
        </div>
      )}
      {errors.length > 0 && (
        <p role="alert">
          Invalid widget: {errors[0]} Edit the configuration before saving.
        </p>
      )}
      {editable && (
        <WidgetPicker
          count={draft.document.widgets.length}
          onAdd={() => {
            if (draft.document.widgets.length < MAX_WIDGETS)
              changeDocument({
                ...draft.document,
                widgets: [
                  ...draft.document.widgets,
                  nextWidget(draft.document.widgets),
                ],
              });
          }}
          onTemplate={(kind) =>
            guarded(() => {
              changeDocument(dashboardTemplate(kind));
              setEditing(null);
            })
          }
        />
      )}
      {edited && editable && (
        <WidgetQueryEditor
          key={edited.id}
          widget={edited}
          catalog={catalog}
          onDirtyChange={setQueryDirty}
          onCancel={() =>
            guarded(() => {
              setEditing(null);
              setQueryDirty(false);
            })
          }
          onApply={(value) => {
            changeDocument({
              ...draft.document,
              widgets: draft.document.widgets.map((w) =>
                w.id === edited.id ? { ...w, ...value } : w,
              ),
            });
            setEditing(null);
            setQueryDirty(false);
          }}
        />
      )}
      {compare && current && (
        <section
          className="composer-revisions"
          aria-label="Revision comparison"
        >
          <h2>Immutable revision comparison</h2>
          <p>Comparing saved documents never changes the current draft.</p>
          {history.isPending ? (
            <DataState state="loading" observedAt={null} />
          ) : history.isError ? (
            <DataState
              state={
                history.error instanceof TypeError ? "disconnected" : "error"
              }
              observedAt={null}
              detail={history.error.message}
              onRetry={() => {
                setHistoryPages([null]);
                void history.refetch();
              }}
            />
          ) : (
            <>
              {history.data.refresh_required && (
                <div role="status">
                  Revision history changed while paging. Refresh to restart.
                </div>
              )}
              <div className="workspace-actions">
                <button
                  onClick={() => {
                    setHistoryPages([null]);
                    setEarlier("");
                    setLater("");
                    void history.refetch();
                  }}
                >
                  Refresh revision history
                </button>
                <button
                  disabled={
                    historyPages.length === 1 ||
                    history.isFetching ||
                    history.data.refresh_required
                  }
                  onClick={() => {
                    setHistoryPages(historyPages.slice(0, -1));
                    setEarlier("");
                    setLater("");
                  }}
                >
                  Previous revisions
                </button>
                <button
                  disabled={
                    !history.data.next_cursor ||
                    history.isFetching ||
                    history.data.refresh_required
                  }
                  onClick={() => {
                    setHistoryPages([
                      ...historyPages,
                      history.data.next_cursor,
                    ]);
                    setEarlier("");
                    setLater("");
                  }}
                >
                  More revisions
                </button>
              </div>
              {revisions.length ? (
                <>
                  <div className="composer-form">
                    <label>
                      Earlier revision
                      <select
                        value={a?.id || ""}
                        onChange={(e) => setEarlier(e.target.value)}
                      >
                        {revisions.map((r) => (
                          <option key={r.id} value={r.id}>
                            v{r.version} · {r.id}
                            {r.is_current_published ? " · published" : ""}
                          </option>
                        ))}
                      </select>
                    </label>
                    <label>
                      Later revision
                      <select
                        value={b?.id || ""}
                        onChange={(e) => setLater(e.target.value)}
                      >
                        {revisions.map((r) => (
                          <option key={r.id} value={r.id}>
                            v{r.version} · {r.id}
                            {r.is_current_published ? " · published" : ""}
                          </option>
                        ))}
                      </select>
                    </label>
                  </div>
                  {a && b && (
                    <ul className="composer-diff">
                      {revisionDifference(a.document, b.document).map(
                        (diff) => (
                          <li key={diff.id}>
                            <strong>
                              {diff.state}: {diff.title}
                            </strong>
                            {diff.state !== "Unchanged" && (
                              <details>
                                <summary>Query and layout differences</summary>
                                <div className="composer-comparison">
                                  <pre>
                                    {JSON.stringify(diff.left, null, 2) ||
                                      "Absent"}
                                  </pre>
                                  <pre>
                                    {JSON.stringify(diff.right, null, 2) ||
                                      "Absent"}
                                  </pre>
                                </div>
                              </details>
                            )}
                          </li>
                        ),
                      )}
                    </ul>
                  )}
                </>
              ) : (
                <p>No revisions are available.</p>
              )}
            </>
          )}
        </section>
      )}
      <WidgetGrid
        widgets={draft.document.widgets}
        editable={editable}
        onEdit={(id) => {
          if (queryDirty)
            guarded(() => {
              setEditing(id);
              setQueryDirty(false);
            });
          else setEditing(id);
        }}
        onChange={(widgets) => changeDocument({ ...draft.document, widgets })}
        globalFilters={globalFilters}
        windowRange={windowRange}
        refresh={refresh}
        search={search}
        onNavigate={guarded}
        catalog={catalog}
        unavailable={Object.fromEntries(
          draft.document.widgets
            .map((w) => [w.id, validateWidget(w, catalog)])
            .filter(([, error]) => error),
        )}
      />
      {pending && (
        <div className="composer-dialog-backdrop">
          <section
            role="dialog"
            aria-modal="true"
            aria-label="Discard unsaved changes?"
            className="composer-dialog"
          >
            <h2>Discard unsaved changes?</h2>
            <p>
              Your edits have not been saved. Continue only if you want to
              discard them.
            </p>
            <button
              autoFocus
              onClick={() => {
                pendingRef.current = null;
                setPending(null);
              }}
            >
              Keep editing
            </button>
            <button
              onClick={() => {
                const action = pendingRef.current;
                pendingRef.current = null;
                setPending(null);
                action?.();
              }}
            >
              Discard and continue
            </button>
          </section>
        </div>
      )}
    </fieldset>
  );
}
export type RevisionItem = components["schemas"]["RevisionItem"];
