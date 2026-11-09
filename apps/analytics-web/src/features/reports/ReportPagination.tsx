import { useState } from "react";
import {
  keepPreviousData,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";

type Page = { next_cursor: string | null; refresh_required: boolean };

export function useReportPage<T extends Page>(
  key: string,
  fetchPage: (cursor: string | null, signal: AbortSignal) => Promise<T>,
  poll?: (data: T | undefined) => number | false,
) {
  const cache = useQueryClient();
  const [cursors, setCursors] = useState<(string | null)[]>([null]);
  const query = useQuery({
    queryKey: [key, cursors[cursors.length - 1]],
    queryFn: ({ signal }) => fetchPage(cursors[cursors.length - 1], signal),
    placeholderData: keepPreviousData,
    refetchOnWindowFocus: false,
    refetchInterval: poll ? (entry) => poll(entry.state.data) : undefined,
  });
  const next = query.data?.next_cursor;
  return {
    ...query,
    navigation: {
      page: cursors.length,
      stale: query.data?.refresh_required ?? false,
      fetching: query.isFetching,
      previous:
        cursors.length > 1 ? () => setCursors(cursors.slice(0, -1)) : undefined,
      next: next ? () => setCursors([...cursors, next]) : undefined,
      refresh: () => {
        setCursors([null]);
        return cache.invalidateQueries({
          queryKey: [key, null],
          exact: true,
          refetchType: "all",
        });
      },
    },
  };
}

type Navigation = ReturnType<typeof useReportPage>["navigation"];

export function ReportPagination({
  label,
  navigation,
}: {
  label: string;
  navigation: Navigation;
}) {
  const { page, stale, fetching, previous, next, refresh } = navigation;
  return (
    <nav className="report-pagination" aria-label={label + " pages"}>
      {stale && (
        <p role="status">
          Results changed while paging. Refresh to start again.
        </p>
      )}
      <span>Page {page}</span>
      <button
        type="button"
        disabled={!previous || stale || fetching}
        onClick={previous}
      >
        Previous {label}
      </button>
      <button
        type="button"
        disabled={!next || stale || fetching}
        onClick={next}
      >
        Next {label}
      </button>
      <button type="button" disabled={fetching} onClick={() => void refresh()}>
        Refresh {label}
      </button>
    </nav>
  );
}
