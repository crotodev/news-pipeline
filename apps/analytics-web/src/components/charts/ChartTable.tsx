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
// Structural cohort identity is independent of presentation, values and period.
export function pointIdentity(point: AnalyticsPoint) {
  const versions =
    point.model_version_ids == null
      ? null
      : Object.keys(point.model_version_ids)
          .sort()
          .map((kind) => [kind, point.model_version_ids![kind]]);
  return JSON.stringify([
    point.key,
    point.is_other,
    versions,
    point.bucket_start ?? null,
    point.bucket_end ?? null,
    point.bin_lower ?? null,
    point.bin_upper ?? null,
    point.bin_upper_inclusive,
  ]);
}
function cohortDescription(point: AnalyticsPoint) {
  const parts = [
    point.is_other
      ? "remainder cohort"
      : point.key === null
        ? "missing label"
        : `label ${JSON.stringify(point.key)}`,
  ];
  if (point.model_version_ids != null)
    parts.push(
      "models " +
        Object.keys(point.model_version_ids)
          .sort()
          .map(
            (kind) =>
              `${kind}=${point.model_version_ids![kind] === null ? "missing version" : JSON.stringify(point.model_version_ids![kind])}`,
          )
          .join(", "),
    );
  if (point.bucket_start || point.bucket_end)
    parts.push(
      `UTC ${point.bucket_start ?? "unknown"} to ${point.bucket_end ?? "unknown"}`,
    );
  if (point.bin_lower != null || point.bin_upper != null)
    parts.push(
      `bin [${point.bin_lower ?? "unknown"}, ${point.bin_upper ?? "unknown"}${point.bin_upper_inclusive ? "]" : ")"}`,
    );
  return parts.join("; ");
}
// Resolve labels over the complete current/prior cohort set so canvas and table
// agree, even when arbitrary literal labels imitate our generated descriptions.
export function pointLabels(points: AnalyticsPoint[]) {
  const cohorts = new Map(points.map((point) => [pointIdentity(point), point]));
  const counts = new Map<string, number>();
  for (const point of cohorts.values()) {
    const label = pointLabel(point);
    counts.set(label, (counts.get(label) ?? 0) + 1);
  }
  const used = new Set(counts.keys()),
    labels = new Map<string, string>();
  for (const [identity, point] of [...cohorts].sort(([a], [b]) =>
    a < b ? -1 : a > b ? 1 : 0,
  )) {
    const base = pointLabel(point);
    let label = base;
    if (counts.get(base)! > 1) {
      const qualified = `${base} · ${cohortDescription(point)}`;
      label = qualified;
      for (let suffix = 1; used.has(label); suffix++)
        label = `${qualified} [cohort ${suffix}]`;
      used.add(label);
    }
    labels.set(identity, label);
  }
  return labels;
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
  const labels = pointLabels(periods.flatMap((period) => period.points));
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
                  {labels.get(pointIdentity(point))}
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
                      aria-label={`Open articles: ${labels.get(pointIdentity(point))}, ${period.period}`}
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
