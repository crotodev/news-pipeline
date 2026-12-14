import { useState, type ReactNode } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { useSession } from "../../app/providers";
import { Pages } from "./OperationsShared";
import type { components } from "../../lib/generated/api";
export type S = components["schemas"];
export function useRead<T>(path: string, enabled = true, poll = false) {
  const { api, identity } = useSession();
  return useQuery({
    queryKey: ["console", identity?.user.id, path],
    queryFn: ({ signal }) => api.request<T>(path, { signal }),
    enabled: !!identity && enabled,
    staleTime: 0,
    refetchInterval: poll ? 10000 : false,
    refetchIntervalInBackground: false,
  });
}
export function useWrite() {
  const { api } = useSession(),
    cache = useQueryClient();
  return useMutation({
    mutationFn: ({
      path,
      body,
      method = "POST",
      key,
    }: {
      path: string;
      body: unknown;
      method?: string;
      key?: string;
    }) =>
      api.request<unknown>(path, {
        method,
        body: JSON.stringify(body),
        headers: key ? { "Idempotency-Key": key } : undefined,
      }),
    onSuccess: () => cache.invalidateQueries({ queryKey: ["console"] }),
  });
}
export function RequestState({
  query,
}: {
  query: {
    isPending: boolean;
    error: Error | null;
    data?: unknown;
    restart?: () => void;
  };
}) {
  if (query.error)
    return (
      <p role="alert">
        {query.error.message}
        {query.data ? " · Showing the last successful read." : ""}
        {query.restart && (
          <button type="button" onClick={query.restart}>
            Restart from first page
          </button>
        )}
      </p>
    );
  return query.isPending ? <p role="status">Loading…</p> : null;
}
export function Result({
  action,
}: {
  action: { error: Error | null; isPending: boolean; isSuccess: boolean };
}) {
  return action.error ? (
    <p role="alert">{action.error.message}</p>
  ) : action.isPending ? (
    <p role="status">Saving…</p>
  ) : action.isSuccess ? (
    <p role="status">Saved.</p>
  ) : null;
}
export function usePaged<
  T extends {
    items: unknown[];
    next_cursor?: string | null;
    refresh_required?: boolean;
  },
>(path: string, enabled = true, poll = false) {
  const [cursor, setCursor] = useState<string | null>(null);
  const query = useRead<T>(
    path +
      (cursor
        ? (path.includes("?") ? "&" : "?") + new URLSearchParams({ cursor })
        : ""),
    enabled,
    poll && !cursor,
  );
  const controls = (
    <>
      <button
        type="button"
        onClick={() => {
          setCursor(null);
          if (!cursor) void query.refetch();
        }}
      >
        Refresh
      </button>
      {query.data?.refresh_required && (
        <p role="status">
          Data changed during pagination. Refresh to start again.
        </p>
      )}
      <Pages
        cursor={query.data?.next_cursor}
        hasCursor={!!cursor}
        onNext={setCursor}
        onFirst={() => setCursor(null)}
      />
    </>
  );
  return {
    query: {
      ...query,
      restart: () => {
        setCursor(null);
        if (!cursor) void query.refetch();
      },
    },
    controls,
  };
}
export function Panel({
  title,
  children,
}: {
  title: string;
  children: ReactNode;
}) {
  return (
    <section className="console-panel">
      <h2>{title}</h2>
      {children}
    </section>
  );
}
export function ReasonInput() {
  return (
    <label>
      Reason for change
      <input name="reason" required maxLength={160} />
    </label>
  );
}
