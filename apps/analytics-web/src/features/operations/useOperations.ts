import { useEffect, useMemo, useState, useRef } from "react";
import { useSearchParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useSession } from "../../app/providers";
import { queryKeys } from "../../lib/queryKeys";
import type { OperationsPages, OperationsQuery } from "../../lib/api";
import { readFilters, resolveWindow } from "../../lib/filters";
import { patchFilters } from "../articles/filterCodec";
export function useOperations<K extends keyof OperationsPages>(kind: K) {
  const { api, identity } = useSession(),
    client = useQueryClient();
  const [params, setParams] = useSearchParams(),
    search = params.toString();
  const [anchor] = useState(() => new Date()),
    [paused, setPaused] = useState(false),
    [visible, setVisible] = useState(
      () => document.visibilityState !== "hidden",
    );
  const [, tick] = useState(0);
  const decoded = useMemo(() => {
    try {
      const global = readFilters(new URLSearchParams(search), "/events");
      const filters: OperationsQuery = {
        ...resolveWindow(global.range, global.from, global.to, anchor),
        sources: global.sources,
        limit: Number(params.get("limit") || 50),
      };
      if (
        !Number.isInteger(filters.limit) ||
        filters.limit! < 1 ||
        filters.limit! > 200
      )
        throw new Error("Page size must be between 1 and 200.");
      if (
        global.sources.length > 32 ||
        global.sources.some((v) => !v.trim() || v.length > 128)
      )
        throw new Error("Choose up to 32 sources of 1–128 characters.");
      for (const key of [
        "q",
        "service",
        "severity",
        "run_id",
        "checkpoint_generation",
        "cursor",
      ] as const) {
        const value = params.get(key);
        if (value) Object.assign(filters, { [key]: value });
      }
      if (params.has("batch_id")) {
        const batch = Number(params.get("batch_id"));
        if (!Number.isSafeInteger(batch) || batch < 0)
          throw new Error("Choose a non-negative batch ID.");
        filters.batch_id = batch;
      }
      if ((filters.q || "").length > 200)
        throw new Error("Search allows up to 200 characters.");
      if (
        filters.severity &&
        !["debug", "info", "warning", "error", "critical"].includes(
          filters.severity,
        )
      )
        throw new Error("Choose a supported severity.");
      return { filters, error: "" };
    } catch (error) {
      return { filters: null, error: (error as Error).message };
    }
  }, [search, anchor]);
  const filters = decoded.filters || {};
  const completedWindow = useRef<OperationsQuery>(filters);
  // Poll relative windows at the current instant; continuation freezes the last successful bounds.
  const key = queryKeys.operations(kind, filters);
  const activeKey = useRef(key);
  activeKey.current = key;
  useEffect(() => {
    const change = () => setVisible(document.visibilityState !== "hidden");
    document.addEventListener("visibilitychange", change);
    const timer = setInterval(() => tick((n) => n + 1), 5000);
    return () => {
      document.removeEventListener("visibilitychange", change);
      clearInterval(timer);
    };
  }, []);
  useEffect(() => {
    if (paused || !visible)
      void client.cancelQueries({ queryKey: activeKey.current, exact: true });
  }, [paused, visible, client]);
  async function load(spec: OperationsQuery, signal: AbortSignal) {
    const global = readFilters(params, "/events");
    const liveFilters =
      !params.has("from") && !params.has("to") && !spec.cursor
        ? {
            ...spec,
            ...resolveWindow(global.range, global.from, global.to),
          }
        : spec;
    const result = await api.operations(kind, liveFilters, signal);
    completedWindow.current = liveFilters;
    return result;
  }
  const query = useQuery({
    queryKey: key,
    queryFn: ({ signal }) => load(filters, signal),
    enabled: !!identity && !!decoded.filters && visible && !paused,
    refetchInterval: visible && !paused ? 12000 : false,
    refetchIntervalInBackground: false,
    staleTime: 0,
  });
  function update(patch: Record<string, string | string[] | null>) {
    setParams(patchFilters(params, patch));
  }
  function next(cursor: string) {
    setParams(
      patchFilters(
        params,
        {
          from: completedWindow.current.from || null,
          to: completedWindow.current.to || null,
          range: "custom",
          cursor,
        },
        true,
      ),
    );
  }
  function refresh() {
    const first = { ...filters };
    delete first.cursor;
    update({ cursor: null });
    // Explicit one-off refresh also works while live polling is paused.
    void client
      .fetchQuery({
        queryKey: queryKeys.operations(kind, first),
        queryFn: ({ signal }) => load(first, signal),
        staleTime: 0,
      })
      .catch(() => undefined);
  }
  const zone = readFilters(params, "/events", identity?.timezone).timezone;
  return {
    query,
    refresh,
    filters,
    params,
    update,
    next,
    zone,
    paused,
    setPaused,
    visible,
    error: decoded.error,
  };
}
