import type { components } from "../../lib/generated/api";
import type { ApiClient, ArticleQuery } from "../../lib/api";
import { articleParams } from "../../lib/api";
import { decodeFilters } from "../articles/filterCodec";
type Schema = components["schemas"];
export type ColumnPreference = Schema["ColumnPreference"];
export type SavedView = Schema["ViewItem"];
export type ViewWrite = Omit<Schema["ViewWrite"], "filter_spec"> & {
  filter_spec: ArticleQuery;
};
export type DashboardDocument = Schema["DashboardDocument"];
export type DashboardWidget = Schema["DashboardWidget"];
export type DashboardItem = Schema["DashboardItem"];
export type AnnotationItem = Schema["AnnotationItem"];
export type AnnotationTarget = Pick<
  Schema["AnnotationWrite"],
  "target_type" | "target_id" | "time_range"
>;
export type AnnotationWrite = Schema["AnnotationWrite"];
const encode = encodeURIComponent;
export function workspaceApi(api: ApiClient) {
  return {
    views: (cursor: string | null = null, signal?: AbortSignal) =>
      api.request<Schema["ViewList"]>(
        "/views?" + new URLSearchParams(cursor ? { cursor } : {}),
        { signal },
      ),
    view: (id: string, signal?: AbortSignal) =>
      api.request<Schema["ViewResponse"]>("/views/" + encode(id), { signal }),
    saveView: (spec: ViewWrite, item?: SavedView) =>
      api.request<Schema["ViewResponse"]>(
        "/views" + (item ? "/" + encode(item.id) : ""),
        {
          method: item ? "PUT" : "POST",
          headers: item ? { "If-Match": `"${item.version}"` } : {},
          body: JSON.stringify(spec),
        },
      ),
    deleteView: (item: SavedView) =>
      api.request<Schema["DeleteResponse"]>("/views/" + encode(item.id), {
        method: "DELETE",
        headers: { "If-Match": `"${item.version}"` },
      }),
    dashboards: (cursor: string | null = null, signal?: AbortSignal) =>
      api.request<Schema["DashboardList"]>(
        "/dashboards?" + new URLSearchParams(cursor ? { cursor } : {}),
        {
          signal,
        },
      ),
    dashboard: (id: string, signal?: AbortSignal) =>
      api.request<Schema["DashboardResponse"]>("/dashboards/" + encode(id), {
        signal,
      }),
    saveDashboard: (spec: Schema["DashboardWrite"], item?: DashboardItem) =>
      api.request<Schema["DashboardResponse"]>(
        "/dashboards" + (item ? "/" + encode(item.id) : ""),
        {
          method: item ? "PUT" : "POST",
          headers: item ? { "If-Match": `"${item.version}"` } : {},
          body: JSON.stringify(spec),
        },
      ),
    publishDashboard: (item: DashboardItem) =>
      api.request<Schema["DashboardResponse"]>(
        "/dashboards/" + encode(item.id) + "/publish",
        { method: "POST", headers: { "If-Match": `"${item.version}"` } },
      ),
    cloneDashboard: (item: DashboardItem) =>
      api.request<Schema["DashboardResponse"]>(
        "/dashboards/" + encode(item.id) + "/clone",
        { method: "POST", headers: { "If-Match": `"${item.version}"` } },
      ),
    dashboardHistory: (
      id: string,
      cursor: string | null = null,
      signal?: AbortSignal,
    ) =>
      api.request<Schema["RevisionList"]>(
        "/dashboards/" +
          encode(id) +
          "/revisions?" +
          new URLSearchParams(cursor ? { cursor } : {}),
        { signal },
      ),
    annotations: (
      target: AnnotationTarget,
      cursor: string | null = null,
      signal?: AbortSignal,
    ) =>
      api.request<Schema["AnnotationList"]>(
        "/annotations?" +
          new URLSearchParams({
            target_type: target.target_type,
            target_id: target.target_id,
            ...(cursor ? { cursor } : {}),
            ...(target.time_range
              ? {
                  window_from: target.time_range.from,
                  window_to: target.time_range.to,
                }
              : {}),
          }),
        { signal },
      ),
    annotation: (id: string) =>
      api.request<Schema["AnnotationResponse"]>("/annotations/" + encode(id)),
    saveAnnotation: (spec: AnnotationWrite, item?: AnnotationItem) =>
      api.request<Schema["AnnotationResponse"]>(
        "/annotations" + (item ? "/" + encode(item.id) : ""),
        {
          method: item ? "PUT" : "POST",
          headers: item ? { "If-Match": `"${item.version}"` } : {},
          body: JSON.stringify(spec),
        },
      ),
    deleteAnnotation: (item: AnnotationItem) =>
      api.request<Schema["DeleteResponse"]>("/annotations/" + encode(item.id), {
        method: "DELETE",
        headers: { "If-Match": `"${item.version}"` },
      }),
  };
}
export function viewFilters(filters: ArticleQuery): ArticleQuery {
  const { cursor: _cursor, ...saved } = filters;
  return saved;
}
export function restoreViewParams(view: SavedView): URLSearchParams {
  const params = articleParams(view.filter_spec ?? {});
  params.set("range", "custom");
  params.set("view", view.id);
  decodeFilters(params); // use the canonical codec, including exact analytical/quality cohorts
  return params;
}
