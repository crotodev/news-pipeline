import type { ApiClient, ArticleQuery } from "../../lib/api";
import type { components } from "../../lib/generated/api";
export type Job = {
  id: string;
  kind: "export" | "report";
  state: string;
  artifact_id: string | null;
  created_at?: string;
  error_code?: string | null;
};
export type Report = {
  id: string;
  title: string;
  dashboard_revision_id: string | null;
  version: number;
};
type Schemas = components["schemas"];
export type Snapshot = Schemas["ReportSnapshot"];

export function reportApi(api: ApiClient) {
  function page<T>(path: string, cursor: string | null, signal?: AbortSignal) {
    const search = cursor ? "?" + new URLSearchParams({ cursor }) : "";
    return api.request<T>(path + search, { signal });
  }

  return {
    list: (cursor: string | null, signal?: AbortSignal) =>
      page<Schemas["ReportList"]>("/reports", cursor, signal),
    jobs: (cursor: string | null, signal?: AbortSignal) =>
      page<Schemas["ReportJobsList"]>("/reports/jobs", cursor, signal),
    schedules: (cursor: string | null, signal?: AbortSignal) =>
      page<Schemas["ScheduleList"]>("/schedules", cursor, signal),
    snapshot: (id: string, signal?: AbortSignal) =>
      api.request<{ item: Snapshot }>(
        "/reports/snapshots/" + encodeURIComponent(id),
        { signal },
      ),
    run: (id: string) =>
      api.request<{ item: Job }>(
        "/reports/" + encodeURIComponent(id) + "/run",
        { method: "POST", headers: { "Idempotency-Key": crypto.randomUUID() } },
      ),
    export: (
      filters: ArticleQuery,
      columns: string[],
      rowIds: string[],
      format: string,
      scope: string,
      sort: string,
    ) => {
      const { cursor: _, limit: __, sort: ___, ...canonical } = filters;
      return api.request<{ item: Job }>("/exports", {
        method: "POST",
        headers: { "Idempotency-Key": crypto.randomUUID() },
        body: JSON.stringify({
          filters: canonical,
          columns,
          row_ids: scope === "selected" ? rowIds : [],
          format,
          scope,
          sort,
          confirm_large: true,
        }),
      });
    },
    job: (id: string, signal?: AbortSignal) =>
      api.request<{ item: Job }>("/jobs/" + encodeURIComponent(id), { signal }),
    cancel: (id: string) =>
      api.request<{ item: Job }>(
        "/jobs/" + encodeURIComponent(id) + "/cancel",
        { method: "POST", body: "{}" },
      ),
  };
}
