import { useId } from "react";
import type { components } from "../../lib/generated/api";
import { formatInstant } from "../../lib/filters";

type Analysis = components["schemas"]["LlmAnalysisDetail"];

const messages = {
  unavailable: "No analysis evidence is available for this selection.",
  disabled: "Ollama analysis was disabled for this record.",
  expired: "The selected analysis receipt's payload has expired.",
  malformed: "The retained analysis is malformed or incomplete.",
  unknown_version: "The retained analysis uses an unsupported schema version.",
  too_large: "The retained analysis exceeds the display size limit.",
  error: "An Ollama analysis failure was recorded.",
} satisfies Record<Exclude<Analysis["status"], "available">, string>;

export function LlmAnalysisPanel({
  analysis,
  timezone,
}: {
  analysis?: Analysis;
  timezone: string;
}) {
  const headingId = useId();
  const content = analysis?.status === "available" ? analysis.analysis : null;
  const status = analysis?.status ?? "unavailable";

  return (
    <section className="llm-analysis" aria-labelledby={headingId}>
      <h3 id={headingId}>Full-article analysis</h3>
      {status !== "available" && <p role="status">{messages[status]}</p>}
      {analysis &&
        (analysis.model ||
          analysis.inferred_at ||
          analysis.schema_version != null) && (
          <dl className="model-output">
            {analysis.model && (
              <>
                <dt>Model</dt>
                <dd>{analysis.model}</dd>
              </>
            )}
            {analysis.inferred_at && (
              <>
                <dt>Analysis time</dt>
                <dd>
                  <time dateTime={analysis.inferred_at}>
                    {formatInstant(analysis.inferred_at, timezone)}
                  </time>
                </dd>
              </>
            )}
            {analysis.schema_version != null && (
              <>
                <dt>Schema version</dt>
                <dd>{analysis.schema_version}</dd>
              </>
            )}
          </dl>
        )}
      {status === "error" && analysis?.error && <p>{analysis.error}</p>}
      {content && (
        <>
          <h4>Summary</h4>
          <p>{content.summary}</p>
          <h4>Sentiment</h4>
          <p>{content.sentiment}</p>
          {(
            [
              ["Key points", content.key_points],
              ["Entities", content.entities],
              ["Caveats", content.caveats],
            ] as const
          ).map(([label, values]) => (
            <div key={label}>
              <h4>{label}</h4>
              {values.length ? (
                <ul>
                  {values.map((value, index) => (
                    <li key={index}>{value}</li>
                  ))}
                </ul>
              ) : (
                <p>None recorded.</p>
              )}
            </div>
          ))}
        </>
      )}
    </section>
  );
}
