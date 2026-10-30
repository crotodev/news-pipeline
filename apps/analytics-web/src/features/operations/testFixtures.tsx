import { vi } from "vitest";
import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { AppProviders } from "../../app/providers";
import { ApiClient } from "../../lib/api";
import type { ReactNode } from "react";
export const event = {
  event_id: "failure1",
  kind: "batch.failed",
  severity: "error",
  service: "news-streamer",
  observed_at: new Date().toISOString(),
  run_id: "run1",
  checkpoint_generation: "gen1",
  batch_id: 7,
  message_preview: "Batch failed",
};
export const batch = {
  id: "batch_v1_WyJnZW4xIiw3XQ",
  checkpoint_generation: "gen1",
  batch_id: 7,
  status: "failed",
  observed_at: new Date().toISOString(),
  counters: { input_rows: 2, progress_input_rows: 3 },
  timing: {},
  source_offsets: [],
  sinks: [
    {
      sink: "kafka",
      status: "completed",
      attempt: 1,
      rows: 2,
      completed_at: null,
      error_code: null,
    },
    {
      sink: "parquet",
      status: "failed",
      attempt: 1,
      rows: null,
      completed_at: null,
      error_code: null,
    },
  ],
};
export const run = {
  run_id: "run1",
  source: "alpha",
  status: "completed",
  state: "idle",
  observed_status: "completed",
  started_at: null,
  finished_at: new Date().toISOString(),
  last_activity_at: new Date().toISOString(),
  last_heartbeat: null,
  heartbeat_expired: false,
  counters: {},
  expectations: { expected_interval_s: 3600 },
  events: [event],
};
export function mountOperations(
  children: ReactNode,
  path = "/overview",
  override?: (
    url: string,
    options?: RequestInit,
  ) => Response | Promise<Response> | undefined,
) {
  const fetcher = vi.fn(
    async (input: RequestInfo | URL, options?: RequestInit) => {
      const url = String(input),
        changed = override?.(url, options);
      if (changed) return changed;
      const envelope = {
        as_of: new Date().toISOString(),
        observed_at: new Date().toISOString(),
        request_id: "test",
        next_cursor: "next",
        refresh_required: false,
        watermark: "fixture-version",
        coverage: {
          status: "unknown",
          scope: "operational_events",
          detail: "Fixture coverage is unknown",
        },
        warnings: ["operational_coverage_unknown"],
      };
      const metrics = {
        state: "stale",
        observed_at: "2026-10-01T00:00:00Z",
        series: [],
        reason: "collector_stale",
      };
      const body = url.endsWith("/me")
        ? {
            request_id: "r",
            csrf_token: "c",
            user: { id: "u", email: "a@example.test", role: "admin" },
            permissions: ["read"],
            timezone: "UTC",
          }
        : url.includes("/overview")
          ? {
              ...envelope,
              incidents_available: false,
              metrics,
              failures: [event],
              stages: [
                {
                  id: "spark",
                  state: "degraded",
                  observed_at: envelope.observed_at,
                },
              ],
              backlog: null,
              analytics_lag: null,
            }
          : url.includes("/batches/")
            ? { ...envelope, item: batch }
            : url.includes("/streaming")
              ? { ...envelope, items: [batch] }
              : url.includes("/runs/")
                ? { ...envelope, item: run }
                : url.includes("/sources")
                  ? { ...envelope, items: [run] }
                  : { ...envelope, items: [event] };
      return new Response(JSON.stringify(body));
    },
  );
  render(
    <MemoryRouter initialEntries={[path]}>
      <AppProviders client={new ApiClient(fetcher)}>{children}</AppProviders>
    </MemoryRouter>,
  );
  return fetcher;
}
