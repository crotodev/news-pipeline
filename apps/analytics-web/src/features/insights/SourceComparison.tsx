import { AnalyticsPanel, type DashboardContext } from "./AnalyticsPanel";
export function SourceComparison({ context }: { context: DashboardContext }) {
  return (
    <div className="insight-grid">
      <AnalyticsPanel
        title="Source volume"
        metric="count"
        dimension="source"
        context={context}
      />
      <AnalyticsPanel
        title="Source errors"
        metric="error_proportion"
        dimension="source"
        context={context}
      />
      <AnalyticsPanel
        title="Source completeness"
        metric="field_completeness"
        field="sentiment_label"
        dimension="source"
        context={context}
      />
      <AnalyticsPanel
        title="Source latency"
        metric="latency_distribution"
        dimension="source"
        context={context}
      />
      <AnalyticsPanel
        title="Publication-to-scrape delay"
        metric="publication_delay"
        dimension="source"
        context={context}
      />
    </div>
  );
}
