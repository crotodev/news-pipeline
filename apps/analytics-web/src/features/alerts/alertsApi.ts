import type { ApiClient } from "../../lib/api";
import type { components } from "../../lib/generated/api";
export type S = components["schemas"];
export type Rule = S["RuleItem"];
export type RuleSpec = S["RuleWrite"];
export function alertApi(api: ApiClient) {
  const page = <T>(
    path: string,
    cursor: string | null,
    signal?: AbortSignal,
    filters: Record<string, string> = {},
  ) => {
    const params = new URLSearchParams(filters);
    if (cursor) params.set("cursor", cursor);
    return api.request<T>(path + (params.size ? "?" + params : ""), { signal });
  };
  return {
    catalog: (signal?: AbortSignal) =>
      api.request<S["AlertCatalog"]>("/alert-rules/catalog", { signal }),
    rules: (cursor: string | null, signal?: AbortSignal) =>
      page<S["AlertPage_RuleItem_"]>("/alert-rules", cursor, signal),
    incidents: (cursor: string | null, signal?: AbortSignal) =>
      page<S["AlertPage_IncidentItem_"]>("/incidents", cursor, signal),
    rule: (id: string, signal?: AbortSignal) =>
      api.request<S["AlertResponse_RuleItem_"]>("/alert-rules/" + id, {
        signal,
      }),
    incident: (id: string, signal?: AbortSignal) =>
      api.request<S["AlertResponse_IncidentItem_"]>("/incidents/" + id, {
        signal,
      }),
    events: (id: string, cursor: string | null, signal?: AbortSignal) =>
      page<S["AlertPage_IncidentEventItem_"]>(
        `/incidents/${id}/events`,
        cursor,
        signal,
      ),
    deliveries: (id: string, cursor: string | null, signal?: AbortSignal) =>
      page<S["AlertPage_DeliveryItem_"]>(
        `/incidents/${id}/deliveries`,
        cursor,
        signal,
      ),
    silences: (id: string, cursor: string | null, signal?: AbortSignal) =>
      page<S["AlertPage_SilenceItem_"]>("/silences", cursor, signal, {
        rule_id: id,
      }),
    preview: (spec: RuleSpec, signal?: AbortSignal) =>
      api.request<S["PreviewResponse"]>("/alert-rules/preview", {
        method: "POST",
        body: JSON.stringify(spec),
        signal,
      }),
    save: (spec: RuleSpec, rule?: Rule) =>
      api.request<S["AlertResponse_RuleItem_"]>(
        "/alert-rules" + (rule ? "/" + rule.id : ""),
        {
          method: rule ? "PUT" : "POST",
          headers: rule ? { "If-Match": '"' + rule.version + '"' } : {},
          body: JSON.stringify(spec),
        },
      ),
    ack: (id: string) =>
      api.request<S["AlertResponse_IncidentItem_"]>(`/incidents/${id}/ack`, {
        method: "POST",
      }),
    note: (id: string, note: string) =>
      api.request<S["AlertResponse_IncidentEventItem_"]>(
        `/incidents/${id}/notes`,
        {
          method: "POST",
          body: JSON.stringify({ note } satisfies S["NoteWrite"]),
        },
      ),
    silence: (spec: S["SilenceWrite"]) =>
      api.request<S["AlertResponse_SilenceItem_"]>("/silences", {
        method: "POST",
        body: JSON.stringify(spec),
      }),
    revoke: (id: string) =>
      api.request<S["AlertResponse_SilenceItem_"]>("/silences/" + id, {
        method: "DELETE",
      }),
  };
}
export const emptyFilters: S["ArticleFilters"] = {
  from: null,
  to: null,
  grain: "latest_article",
  time_basis: "scraped",
  q: null,
  has_error: null,
  category_score_min: null,
  category_score_max: null,
  sentiment_score_min: null,
  sentiment_score_max: null,
};
