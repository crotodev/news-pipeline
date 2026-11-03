import { useId } from "react";
import type { AnalyticsResponse } from "../../lib/api";
export function MetricCard({
  title,
  definition,
  value,
  sampleCount,
  eligibleCount,
  comparison,
}: {
  title: string;
  definition: string;
  value: number | null;
  sampleCount: number;
  eligibleCount: number;
  comparison?: AnalyticsResponse["comparison"];
}) {
  const id = useId();
  return (
    <section className="metric-card">
      <div className="metric-label">
        {title}
        <button
          className="definition-control"
          aria-label={`Definition: ${title}`}
          aria-describedby={id}
        >
          ?
        </button>
        <span className="metric-definition" role="tooltip" id={id}>
          {definition}
        </span>
      </div>
      <strong>
        {value === null ? "Unknown" : Number(value.toFixed(4)).toLocaleString()}
      </strong>
      <small>
        {sampleCount} observed · {eligibleCount} eligible
      </small>
      {comparison && (
        <p className="metric-comparison">
          Previous period ·{" "}
          {comparison.state === "ok"
            ? `absolute ${comparison.absolute_change}; relative ${comparison.relative_change === null ? "unavailable" : (comparison.relative_change! * 100).toFixed(1) + "%"}`
            : comparison.state === "zero_denominator"
              ? `absolute ${comparison.absolute_change ?? "unknown"}; relative change unavailable (prior zero)`
              : comparison.state === "unsupported"
                ? "comparison unavailable for this metric"
                : "insufficient history; change unknown"}
        </p>
      )}
    </section>
  );
}
