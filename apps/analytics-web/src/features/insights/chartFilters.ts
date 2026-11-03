import type { AnalyticsPoint } from "../../lib/api";
import { articleParams } from "../../lib/api";
import { patchFilters } from "../articles/filterCodec";
// The server owns cohort semantics. Never infer complements, bins or time edges.
export function drilldownSearch(point: AnalyticsPoint, currentSearch: string) {
  if (!point.drilldown_supported || !point.drilldown) return null;
  const context = new URLSearchParams(currentSearch);
  const next = articleParams(point.drilldown);
  next.set("range", "custom");
  if (context.has("timezone")) next.set("timezone", context.get("timezone")!);
  return "?" + next.toString();
}
export function clearChartFilters(params: URLSearchParams) {
  return patchFilters(params, {
    sources: null,
    category_labels: null,
    sentiment_labels: null,
    quality_flags: null,
    model_version_ids: null,
    sentiment_score_min: null,
    sentiment_score_max: null,
    category_score_min: null,
    category_score_max: null,
    has_error: null,
    q: null,
    cohort: null,
  });
}
