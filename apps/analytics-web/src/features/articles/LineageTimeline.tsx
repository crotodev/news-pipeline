import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useSession } from "../../app/providers";
import { ApiProblem, type ArticleQuery } from "../../lib/api";
import { queryKeys } from "../../lib/queryKeys";
import { formatInstant } from "../../lib/filters";
import { DataState } from "../../components/DataState";
export function LineageTimeline({
  id,
  window,
  timezone,
}: {
  id: string;
  window: { from?: string | null; to?: string | null };
  timezone: string;
}) {
  const { api } = useSession(),
    [cursor, setCursor] = useState<string | null>(null);
  const filters: ArticleQuery = {
    ...window,
    limit: 25,
    time_basis: "received",
    sort: "-received_at",
    cursor,
  };
  const query = useQuery({
    queryKey: queryKeys.history(id, "lineage", filters),
    queryFn: ({ signal }) => api.history(id, "lineage", filters, signal),
  });
  return (
    <>
      <div className="coverage-note">
        <strong>Incomplete provenance</strong>
        <span>
          Only observed transport receipts are available. Legacy imports may
          lack receipt links. Operational event traces are unavailable; no
          stages or joins are inferred.
        </span>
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
            <DataState
              state="stale"
              observedAt={query.data.observed_at}
              detail="Receipt history changed during pagination. Return to the first page."
            />
          )}
          {!query.data.items.length ? (
            <DataState
              state="insufficient-history"
              observedAt={query.data.observed_at}
              detail="No linked receipts were observed in this window. Missing evidence does not establish a processing path."
            />
          ) : (
            <ol className="lineage-list">
              {query.data.items.map((row) => (
                <li key={row.id}>
                  <strong>
                    {row.origin} receipt · {row.receipt_status}
                  </strong>
                  <time>
                    {row.received_at
                      ? formatInstant(row.received_at, timezone)
                      : "Receipt time unknown"}
                  </time>
                  <p>
                    Scraped{" "}
                    {row.scraped_at
                      ? formatInstant(row.scraped_at, timezone)
                      : "unknown"}{" "}
                    · Attempt {row.attempt_outcome ?? "unknown"}
                  </p>
                  <pre>{JSON.stringify(row.transport, null, 2)}</pre>
                </li>
              ))}
            </ol>
          )}
          <div className="history-pagination">
            <button disabled={!cursor} onClick={() => setCursor(null)}>
              First receipts
            </button>
            <button
              disabled={!query.data.next_cursor || query.isFetching}
              onClick={() => setCursor(query.data.next_cursor)}
            >
              More receipts
            </button>
          </div>
        </>
      )}
    </>
  );
}
