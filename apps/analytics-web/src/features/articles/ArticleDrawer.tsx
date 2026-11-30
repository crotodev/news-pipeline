import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useSession } from "../../app/providers";
import { ApiProblem } from "../../lib/api";
import { queryKeys } from "../../lib/queryKeys";
import { formatInstant } from "../../lib/filters";
import { DataState } from "../../components/DataState";
import { RevisionList } from "./RevisionList";
import { LineageTimeline } from "./LineageTimeline";
import { LlmAnalysisPanel } from "./LlmAnalysisPanel";
import { Annotations } from "../workspace/Annotations";
const tabs = [
  "Body",
  "Model output",
  "JSON",
  "Versions",
  "Duplicates",
  "Observed lineage",
] as const;
type Tab = (typeof tabs)[number];
export function safeArticleUrl(value: string | null) {
  if (!value) return null;
  try {
    const url = new URL(value);
    return ["http:", "https:"].includes(url.protocol) ? url.href : null;
  } catch {
    return null;
  }
}
export function ArticleDrawer({
  id,
  timezone,
  window,
  onClose,
}: {
  id: string;
  timezone: string;
  window: { from?: string | null; to?: string | null };
  onClose: () => void;
}) {
  const { api } = useSession();
  const dialog = useRef<HTMLDialogElement>(null),
    closeButton = useRef<HTMLButtonElement>(null);
  const [activeId, setActiveId] = useState(id),
    [tab, setTab] = useState<Tab>("Body");
  useEffect(() => {
    const element = dialog.current!;
    if (typeof element.showModal === "function") element.showModal();
    else element.setAttribute("open", "");
    closeButton.current?.focus();
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = previous;
      if (element.open && typeof element.close === "function") element.close();
    };
  }, []);
  const query = useQuery({
    queryKey: queryKeys.article(activeId),
    queryFn: ({ signal }) => api.article(activeId, signal),
    // Receipt payloads can expire even when article metadata still looks fresh.
    staleTime: 0,
    refetchOnMount: "always",
  });
  const item = query.data?.item,
    url = safeArticleUrl(item?.url ?? null);
  const error =
    query.error instanceof ApiProblem
      ? `${query.error.message} (request ${query.error.problem.request_id || "unknown"})`
      : query.error?.message;
  return (
    <dialog
      ref={dialog}
      className="article-drawer"
      aria-label="Article inspector"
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
          const focusable = [
            ...dialog.current!.querySelectorAll<HTMLElement>(
              'button:not([disabled]), a[href], input, select, [tabindex="0"]',
            ),
          ];
          const first = focusable[0],
            last = focusable[focusable.length - 1];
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
      <header className="inspector-heading">
        <div>
          <p className="eyebrow">ARTICLE INSPECTOR</p>
          <h2>{item?.title || "Article details"}</h2>
        </div>
        <button
          ref={closeButton}
          aria-label="Close inspector"
          onClick={onClose}
        >
          Close <span aria-hidden="true">×</span>
        </button>
      </header>
      {query.isPaused ? (
        <DataState state="disconnected" observedAt={null} />
      ) : query.isPending || query.isFetching ? (
        <DataState state="loading" observedAt={null} />
      ) : query.isError ? (
        <DataState
          state={query.error instanceof ApiProblem ? "error" : "disconnected"}
          observedAt={query.data?.observed_at ?? null}
          detail={error}
          onRetry={() => void query.refetch()}
        />
      ) : (
        item && (
          <>
            <div className="inspector-meta">
              <span>
                {item.source || "Source unknown"} · {item.origin}
              </span>
              <span>
                Scraped{" "}
                {item.scraped_at
                  ? formatInstant(item.scraped_at, timezone)
                  : "unknown"}
              </span>
              {url ? (
                <a href={url} target="_blank" rel="noopener noreferrer">
                  Open source ↗
                </a>
              ) : (
                <span>Source link unavailable</span>
              )}
            </div>
            <div
              className="inspector-tabs"
              role="tablist"
              aria-label="Article details"
            >
              {tabs.map((label, index) => (
                <button
                  key={label}
                  id={"article-tab-" + index}
                  role="tab"
                  aria-selected={tab === label}
                  aria-controls="article-panel"
                  tabIndex={tab === label ? 0 : -1}
                  onClick={() => setTab(label)}
                  onKeyDown={(event) => {
                    const delta =
                      event.key === "ArrowRight"
                        ? 1
                        : event.key === "ArrowLeft"
                          ? -1
                          : 0;
                    if (delta || event.key === "Home" || event.key === "End") {
                      event.preventDefault();
                      const next =
                        event.key === "Home"
                          ? 0
                          : event.key === "End"
                            ? tabs.length - 1
                            : (index + delta + tabs.length) % tabs.length;
                      setTab(tabs[next]);
                      document.getElementById("article-tab-" + next)?.focus();
                    }
                  }}
                >
                  {label}
                </button>
              ))}
            </div>
            <section
              className="inspector-content"
              id="article-panel"
              role="tabpanel"
              aria-labelledby={"article-tab-" + tabs.indexOf(tab)}
              tabIndex={0}
            >
              {tab === "Body" &&
                (item.text ? (
                  <div className="article-body">{item.text}</div>
                ) : (
                  <DataState
                    state="unavailable"
                    observedAt={query.data!.observed_at}
                    detail="Article body is unknown for this row. Unresolved and quarantined receipts may have no linked content."
                  />
                ))}
              {tab === "Model output" && (
                <>
                  <p className="eyebrow">
                    {item.result_selection.replaceAll("_", " ")}
                  </p>
                  {!item.result_id ? (
                    <DataState
                      state="unavailable"
                      observedAt={query.data!.observed_at}
                      detail="No linked model result is available."
                    />
                  ) : (
                    <>
                      <dl className="model-output">
                        <dt>Sentiment</dt>
                        <dd>
                          {item.sentiment_label ?? "Unknown"} ·{" "}
                          {item.sentiment_score ?? "Score unknown"}
                        </dd>
                        <dt>Category</dt>
                        <dd>
                          {item.category_label ?? "Unknown"} ·{" "}
                          {item.category_score ?? "Score unknown"}
                        </dd>
                        <dt>Attempt outcome</dt>
                        <dd>{item.attempt_outcome ?? "Unknown"}</dd>
                        <dt>Quality flags</dt>
                        <dd>
                          {item.quality_flags.join(", ") || "None recorded"}
                        </dd>
                      </dl>
                      <h3>Model versions</h3>
                      <pre>
                        {JSON.stringify(item.model_version_ids, null, 2)}
                      </pre>
                      <h3>Inference provenance</h3>
                      <pre>
                        {JSON.stringify(item.inference_provenance, null, 2)}
                      </pre>
                    </>
                  )}
                  <LlmAnalysisPanel
                    analysis={item.llm_analysis}
                    timezone={timezone}
                  />
                </>
              )}
              {tab === "JSON" && (
                <pre className="article-json">
                  {JSON.stringify(query.data, null, 2)}
                </pre>
              )}
              {tab === "Versions" && (
                <RevisionList
                  id={activeId}
                  window={window}
                  timezone={timezone}
                  onOpen={(next) => {
                    if (next === activeId) {
                      void query.refetch();
                    } else {
                      setActiveId(next);
                    }
                    setTab("Body");
                  }}
                />
              )}
              {tab === "Duplicates" && (
                <DataState
                  state="unavailable"
                  observedAt={query.data!.observed_at}
                  detail="Duplicate classification is unavailable. Repeated receipts can be inspected in Observed lineage; they are not proof of duplicate content."
                />
              )}
              {tab === "Observed lineage" && (
                <LineageTimeline
                  id={activeId}
                  window={window}
                  timezone={timezone}
                />
              )}
            </section>
            <Annotations
              key={activeId}
              target={{ target_type: "article", target_id: activeId }}
            />
          </>
        )
      )}
    </dialog>
  );
}
