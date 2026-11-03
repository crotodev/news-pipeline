import type { AnalyticsPeriod, AnalyticsPoint } from "../../lib/api";
export function pointLabel(point: AnalyticsPoint) {
  const label = point.key ?? "Unknown / missing label";
  const version = point.model_version_ids
    ? " · " +
      Object.entries(point.model_version_ids)
        .map(([kind, id]) => `${kind}: ${id ?? "unknown version"}`)
        .join(", ")
    : "";
  return label + (point.is_other ? " (remainder)" : "") + version;
}
export function ChartTable({
  title,
  periods,
  onSelect,
}: {
  title: string;
  periods: AnalyticsPeriod[];
  onSelect: (point: AnalyticsPoint) => void;
}) {
  return (
    <div
      className="chart-table-scroll"
      tabIndex={0}
      aria-label={`${title} scrollable data`}
    >
      <table className="chart-table" aria-label={`${title} data`}>
        <thead>
          <tr>
            <th scope="col">Cohort</th>
            <th scope="col">Period</th>
            <th scope="col">Value</th>
            <th scope="col">Observed / eligible</th>
            <th scope="col">Articles</th>
          </tr>
        </thead>
        <tbody>
          {periods.flatMap((period) =>
            period.points.map((point, index) => (
              <tr key={`${period.period}-${index}`}>
                <th scope="row">
                  {pointLabel(point)}
                  {point.bucket_start && (
                    <small>
                      {point.bucket_start} → {point.bucket_end} (UTC, end
                      exclusive)
                    </small>
                  )}
                  {point.distribution && (
                    <small>
                      min {point.distribution.min ?? "unknown"} · p50{" "}
                      {point.distribution.p50 ?? "unknown"} · p95{" "}
                      {point.distribution.p95 ?? "unknown"} · max{" "}
                      {point.distribution.max ?? "unknown"} seconds
                    </small>
                  )}
                </th>
                <td>{period.period}</td>
                <td>
                  {point.value === null
                    ? "Unknown"
                    : Number(point.value.toFixed(4)).toLocaleString()}
                </td>
                <td>{`${point.sample_count} / ${point.eligible_count}`}</td>
                <td>
                  {point.drilldown_supported && point.drilldown ? (
                    <button
                      onClick={() => onSelect(point)}
                      aria-label={`Open articles: ${pointLabel(point)}, ${period.period}`}
                    >
                      Open articles ↗
                    </button>
                  ) : (
                    <span>Drilldown unavailable</span>
                  )}
                </td>
              </tr>
            )),
          )}
        </tbody>
      </table>
    </div>
  );
}
