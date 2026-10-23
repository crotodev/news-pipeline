import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useSession } from "../../app/providers";
import { ApiProblem, type ArticleQuery } from "../../lib/api";
import { queryKeys } from "../../lib/queryKeys";
import { formatInstant } from "../../lib/filters";
import { DataState } from "../../components/DataState";
export function RevisionList({
  id,
  window,
  timezone,
  onOpen,
}: {
  id: string;
  window: { from?: string | null; to?: string | null };
  timezone: string;
  onOpen: (id: string) => void;
}) {
  const { api } = useSession(),
    [cursor, setCursor] = useState<string | null>(null);
  const filters: ArticleQuery = {
    ...window,
    limit: 25,
    sort: "-scraped_at",
    cursor,
  };
  const query = useQuery({
    queryKey: queryKeys.history(id, "revisions", filters),
    queryFn: ({ signal }) => api.history(id, "revisions", filters, signal),
  });
  if (query.isPending) return <DataState state="loading" observedAt={null} />;
  if (query.isError)
    return (
      <DataState
        state={query.error instanceof ApiProblem ? "error" : "disconnected"}
        observedAt={null}
        detail={query.error.message}
        onRetry={() => void query.refetch()}
      />
    );
  const data = query.data;
  return (
    <>
      <p>
        Content versions for this URL in the selected window. Each version is a
        separate row.
      </p>
      {data.refresh_required && (
        <DataState
          state="stale"
          observedAt={data.observed_at}
          detail="History changed during pagination. Return to the first page."
        />
      )}
      {!data.items.length ? (
        <DataState state="insufficient-history" observedAt={data.observed_at} />
      ) : (
        <ol className="revision-list">
          {data.items.map((row) => (
            <li key={row.id}>
              <button className="article-title" onClick={() => onOpen(row.id)}>
                {row.title || "Untitled version"}
              </button>
              <time>
                {row.scraped_at
                  ? formatInstant(row.scraped_at, timezone)
                  : "Scrape time unknown"}
              </time>
              <code>{row.revision_id}</code>
            </li>
          ))}
        </ol>
      )}
      <div className="history-pagination">
        <button disabled={!cursor} onClick={() => setCursor(null)}>
          First versions
        </button>
        <button
          disabled={!data.next_cursor || query.isFetching}
          onClick={() => setCursor(data.next_cursor)}
        >
          More versions
        </button>
      </div>
    </>
  );
}
