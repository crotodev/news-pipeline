import type { AnalyticsResponse } from "../../lib/api";
export function exportContext(title: string, data: AnalyticsResponse) {
  return [
    title,
    `Timezone: ${data.spec.timezone} (display labels only)`,
    `As of: ${data.as_of}; observed: ${data.observed_at ?? "unknown"}`,
    `Window: ${data.spec.filters?.from || "unknown"} → ${data.spec.filters?.to || "unknown"}; sources: ${data.spec.filters?.sources?.join(", ") || "all"}`,
    `Filters: ${JSON.stringify(data.spec.filters)}`,
    `Metric: ${data.spec.metric}; field: ${data.spec.field ?? "not applicable"}; grain: ${data.spec.filters?.grain ?? "latest_article"}; coverage: ${data.coverage.status}`,
    `UTC buckets: ${data.time_bucketing?.definition ?? "Bucket definition unavailable"} Half-open boundaries; empty buckets omitted.`,
    `Denominator: ${data.periods.map((p) => `${p.period}: ${p.eligible_count} eligible samples`).join("; ")}; metric definition: ${data.spec.metric === "publication_delay" ? "nonnegative scrape minus publication seconds; valid timestamp pairs" : data.spec.metric}`,
    `Models: ${data.selected_model_versions.join(", ") || "unknown"}`,
  ];
}
