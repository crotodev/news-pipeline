import { useCallback, useMemo, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { useSession } from "../../app/providers";
import { ApiProblem } from "../../lib/api";
import { queryKeys } from "../../lib/queryKeys";
import { readFilters, formatInstant } from "../../lib/filters";
import { DataState } from "../../components/DataState";
import { ArticleFilters } from "./ArticleFilters";
import { ArticleTable } from "./ArticleTable";
import { ArticleDrawer } from "./ArticleDrawer";
import { decodeFilters, patchFilters } from "./filterCodec";
import type { ArticleRow } from "./columns";
import "./articles.css";
export function ArticlesPage() {
  const { api, identity } = useSession();
  const [params, setParams] = useSearchParams();
  const [anchor, setAnchor] = useState(() => new Date()),
    [selected, setSelected] = useState<string | null>(null),
    [previous, setPrevious] = useState<string[]>([]);
  const returnFocus = useRef<HTMLElement | null>(null),
    search = params.toString();
  const decoded = useMemo(() => {
    try {
      return {
        filters: decodeFilters(new URLSearchParams(search), anchor),
        error: "",
      };
    } catch (error) {
      return { filters: null, error: (error as Error).message };
    }
  }, [search, anchor]);
  const filters = decoded.filters || {};
  const zone = readFilters(params, "/explore", identity?.timezone).timezone;
  const query = useQuery({
    queryKey: queryKeys.articles(filters),
    queryFn: ({ signal }) => api.articles(filters, signal),
    enabled: !!decoded.filters && !!identity,
  });
  const open = useCallback((row: ArticleRow, element: HTMLElement) => {
    returnFocus.current = element;
    setSelected(row.id);
  }, []);
  function update(next: URLSearchParams) {
    setPrevious([]);
    setParams(next);
  }
  const data = query.data;
  const error =
    query.error instanceof ApiProblem
      ? `${query.error.message} (request ${query.error.problem.request_id || "unknown"})`
      : query.error?.message;
  return (
    <section className="articles-page">
      <div className="page-heading">
        <div>
          <p className="eyebrow">ARTICLE WORKSPACE</p>
          <h1 id="page-title" tabIndex={-1}>
            Explore<span aria-hidden="true">.</span>
          </h1>
          <p>Read the articles behind the signal.</p>
        </div>
        <span className="outline-tag">
          LIVE RESULTS · {filters.grain?.replaceAll("_", " ").toUpperCase()}
        </span>
      </div>
      <ArticleFilters key={search} params={params} onChange={update} />
      <div className="grain-bar">
        <label>
          Row grain
          <select
            value={filters.grain || "latest_article"}
            onChange={(e) =>
              update(
                patchFilters(params, {
                  grain: e.target.value,
                  ...(!params.has("time_basis")
                    ? {
                        time_basis:
                          e.target.value === "receipt" ? "received" : "scraped",
                      }
                    : {}),
                }),
              )
            }
          >
            <option value="latest_article">Latest article · one per URL</option>
            <option value="revision">Revision · one per content version</option>
            <option value="receipt">
              Receipt · one per transport delivery
            </option>
          </select>
        </label>
        <p>
          {filters.grain === "receipt"
            ? "Includes unresolved and quarantined deliveries. Unknown timestamps remain unknown."
            : filters.grain === "revision"
              ? "Each content version is a separate row."
              : "Each URL shows its latest canonical content version."}
        </p>
      </div>
      {decoded.error ? (
        <DataState state="error" observedAt={null} detail={decoded.error} />
      ) : query.isPending ? (
        <DataState state="loading" observedAt={null} />
      ) : query.isError ? (
        <DataState
          state={
            error && query.error instanceof ApiProblem
              ? "error"
              : "disconnected"
          }
          observedAt={data?.observed_at ?? null}
          detail={error}
          onRetry={() => void query.refetch()}
        />
      ) : (
        data && (
          <>
            <div className="coverage-note" role="status">
              <strong>Incomplete provenance</strong>
              <span>
                Coverage: {data.coverage.status}. Receipt links:{" "}
                {data.coverage.receipt_links.replaceAll("_", " ")}. Operational
                event traces are unavailable.
              </span>
              {data.warnings.map((w) => (
                <span key={w}>{w.replaceAll("_", " ")}</span>
              ))}
            </div>
            {data.refresh_required && (
              <div className="refresh-banner" role="status">
                <div>
                  <strong>New data may be available.</strong>
                  <p>
                    Results are live. The database watermark changed; these
                    pages are not frozen.
                  </p>
                </div>
                <button
                  onClick={() => {
                    setAnchor(new Date());
                    update(patchFilters(params, { cursor: null }));
                    void query.refetch();
                  }}
                >
                  Refresh results
                </button>
              </div>
            )}
            <div className="result-meta">
              <span>
                {data.items.length} rows on this page ·{" "}
                {data.count.type === "unavailable"
                  ? "Total count unavailable"
                  : `${data.count.value} ${data.count.type} total`}
              </span>
              <span>
                {data.observed_at
                  ? `Observed ${formatInstant(data.observed_at, zone)}`
                  : "Observation time unknown"}
              </span>
            </div>
            {data.items.length ? (
              <ArticleTable
                key={JSON.stringify(filters) + data.watermark}
                rows={data.items}
                sort={filters.sort || "-scraped_at"}
                onSort={(sort) => update(patchFilters(params, { sort }))}
                open={open}
                timezone={zone}
              />
            ) : (
              <DataState
                state="empty"
                observedAt={data.observed_at}
                timezone={zone}
              />
            )}
            <div className="pagination">
              <label>
                Rows per page
                <select
                  value={filters.limit}
                  onChange={(e) =>
                    update(patchFilters(params, { limit: e.target.value }))
                  }
                >
                  {[...new Set([25, 50, 100, 200, filters.limit ?? 50])]
                    .sort((a, b) => a - b)
                    .map((n) => (
                      <option key={n} value={n}>
                        {n}
                      </option>
                    ))}
                </select>
              </label>
              <div>
                <button
                  disabled={!previous.length}
                  onClick={() => {
                    const stack = [...previous],
                      cursor = stack.pop()!;
                    setPrevious(stack);
                    setParams(
                      patchFilters(params, { cursor: cursor || null }, true),
                    );
                  }}
                >
                  Previous page
                </button>
                <button
                  disabled={!data.next_cursor || query.isFetching}
                  onClick={() => {
                    setPrevious([...previous, params.get("cursor") || ""]);
                    setParams(
                      patchFilters(
                        params,
                        {
                          cursor: data.next_cursor,
                          range: "custom",
                          from: filters.from ?? null,
                          to: filters.to ?? null,
                        },
                        true,
                      ),
                    );
                  }}
                >
                  Next page
                </button>
              </div>
            </div>
          </>
        )
      )}
      {selected && (
        <ArticleDrawer
          id={selected}
          timezone={zone}
          window={{ from: filters.from, to: filters.to }}
          onClose={() => {
            setSelected(null);
            requestAnimationFrame(() =>
              returnFocus.current?.isConnected
                ? returnFocus.current.focus()
                : document.getElementById("page-title")?.focus(),
            );
          }}
        />
      )}
    </section>
  );
}
