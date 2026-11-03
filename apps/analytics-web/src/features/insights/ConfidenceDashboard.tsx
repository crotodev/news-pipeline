import { useState } from "react";
import { AnalyticsPanel, type DashboardContext } from "./AnalyticsPanel";
export function ConfidenceDashboard({
  context,
}: {
  context: DashboardContext;
}) {
  const [field, setField] = useState<"sentiment_score" | "category_score">(
    "sentiment_score",
  );
  return (
    <>
      <section className="confidence-note">
        <p className="eyebrow">MODEL OUTPUT / NEVER ACCURACY</p>
        <h2>Confidence needs a cohort.</h2>
        <p>
          {context.catalog.confidence_semantics} Missing scores and unknown
          versions remain explicit. Bins include their lower bound; only the
          final bin includes 1.
        </p>
        <label>
          Model score
          <select
            value={field}
            onChange={(event) => setField(event.target.value as typeof field)}
          >
            <option value="sentiment_score">Sentiment confidence</option>
            <option value="category_score">Topic confidence</option>
          </select>
        </label>
      </section>
      <AnalyticsPanel
        title="Confidence by model version"
        metric="confidence_histogram"
        field={field}
        context={context}
      />
    </>
  );
}
