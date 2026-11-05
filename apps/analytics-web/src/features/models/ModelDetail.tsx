import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useSession } from "../../app/providers";
import { DataState } from "../../components/DataState";
import { queryKeys } from "../../lib/queryKeys";
import type {
  ArticleQuery,
  DriftResponse,
  ReviewSelection,
} from "../../lib/api";
function Distribution({
  title,
  distribution,
  labels,
}: {
  title: string;
  distribution: DriftResponse["category"];
  labels: string[];
}) {
  return (
    <section className="model-distribution">
      <h3>{title}</h3>
      <p>
        Current {distribution.sample_counts[0]} / baseline{" "}
        {distribution.sample_counts[1]} eligible samples · minimum{" "}
        {distribution.minimum_samples} each
      </p>
      {distribution.state === "unavailable" ? (
        <DataState
          state={
            distribution.reason === "insufficient_samples"
              ? "insufficient-history"
              : "unavailable"
          }
          observedAt={null}
          detail={distribution.reason?.replaceAll("_", " ")}
        />
      ) : (
        <p className="model-divergence">
          <strong>{distribution.divergence?.toFixed(5)}</strong> Jensen–Shannon
          divergence
        </p>
      )}
      <p>
        Base {distribution.logarithm_base} · additive smoothing α=
        {distribution.smoothing_alpha}
      </p>
      {!!labels.length && (
        <div className="model-table-scroll">
          <table>
            <caption>{title} distributions (raw counts)</caption>
            <thead>
              <tr>
                <th>Label / bin</th>
                <th>Current</th>
                <th>Baseline</th>
              </tr>
            </thead>
            <tbody>
              {labels.map((l, i) => (
                <tr key={l}>
                  <th scope="row">{l}</th>
                  <td>{distribution.current_counts[i] ?? "unavailable"}</td>
                  <td>{distribution.baseline_counts[i] ?? "unavailable"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
export function ModelDetail({
  id,
  filters,
}: {
  id: string;
  filters: ArticleQuery;
}) {
  const { api, identity } = useSession();
  const [selection, setSelection] = useState<ReviewSelection[]>([]);
  const [submitted, setSubmitted] = useState<ReviewSelection[] | null>(null);
  const detail = useQuery({
    queryKey: queryKeys.model(id),
    queryFn: ({ signal }) => api.model(id, signal),
    enabled: !!identity,
  });
  const drift = useQuery({
    queryKey: queryKeys.modelDrift(id, filters),
    queryFn: ({ signal }) => api.modelDrift(id, filters, signal),
    enabled: !!identity,
  });
  const evaluation = useQuery({
    queryKey: queryKeys.modelEvaluation(id, submitted),
    queryFn: ({ signal }) => api.modelEvaluation(id, submitted!, signal),
    enabled: !!submitted && !!identity,
  });
  const data = detail.data;
  return (
    <section className="model-detail" aria-label="Model evidence">
      <h2>Model evidence</h2>
      <code className="model-hash">{id}</code>
      {detail.isPending && <DataState state="loading" observedAt={null} />}
      {detail.error && (
        <DataState
          state="error"
          observedAt={null}
          detail={detail.error.message}
        />
      )}
      {data && !detail.error && (
        <dl className="model-digests">
          {(
            [
              "tokenizer_version",
              "config_version",
              "preprocessing_version",
            ] as const
          ).map((k) => (
            <div key={k}>
              <dt>{k.replaceAll("_", " ")}</dt>
              <dd>
                <code>{data.item[k] || "unknown"}</code>
              </dd>
            </div>
          ))}
        </dl>
      )}
      <h2>Distribution drift</h2>
      <p>
        Same serving model and vocabulary. Previous adjacent equal-duration
        window is the baseline. Confidence describes model scores; it does not
        measure accuracy.
      </p>
      {drift.isPending && <DataState state="loading" observedAt={null} />}
      {drift.error && (
        <DataState
          state="error"
          observedAt={null}
          detail={drift.error.message}
          onRetry={() => void drift.refetch()}
        />
      )}
      {drift.data && !drift.error && (
        <>
          <p>
            Current {drift.data.filters.from} → {drift.data.filters.to}
            <br />
            Baseline {drift.data.baseline_filters.from} →{" "}
            {drift.data.baseline_filters.to}
            <br />
            {drift.data.filters.grain} · {drift.data.filters.time_basis} ·
            half-open UTC windows
          </p>
          <p>
            Model {drift.data.model_version_id} · current{" "}
            {drift.data.current_rows} rows / baseline {drift.data.baseline_rows}{" "}
            rows · coverage {drift.data.coverage.status}
          </p>
          <p>
            Excluded labels {drift.data.excluded_labels.join(" / ")} · excluded
            confidence {drift.data.excluded_confidence.join(" / ")} (current /
            baseline)
          </p>
          {!!drift.data.warnings.length && (
            <p>{drift.data.warnings.join(" · ")}</p>
          )}
          <div className="model-distributions">
            <Distribution
              title={
                drift.data.kind === "topic"
                  ? "Category distribution"
                  : "Sentiment distribution"
              }
              distribution={drift.data.category}
              labels={drift.data.labels}
            />
            <Distribution
              title="Confidence distribution"
              distribution={drift.data.confidence}
              labels={drift.data.bins
                .slice(0, -1)
                .map(
                  (v, i) =>
                    `[${v}, ${drift.data!.bins[i + 1]}${i === 9 ? "]" : ")"}`,
                )}
            />
          </div>
        </>
      )}
      <section className="model-evaluation" aria-label="Reviewed evaluation">
        <h2>Reviewed-label evaluation</h2>
        <p>
          The window above scopes drift. Review choices span retained history;
          original sample filters appear in provenance. Select immutable review
          versions explicitly. This is a hand-selected retained history sample,
          with no probability or representativeness claim. Accuracy covers
          included labeled predictions only. Review-time filters were checked
          then; client watermarks were not snapshot-certified.
        </p>
        {data && !detail.error && (
          <>
            {!data.review_choices.length && (
              <DataState
                state="empty"
                observedAt={data.observed_at}
                detail="No retained reviews match this model context."
              />
            )}
            <fieldset>
              <legend>Selected review evidence</legend>
              {data.review_choices.map((c) => (
                <label
                  key={c.review_id + ":" + c.version}
                  className="review-choice"
                >
                  <input
                    type="checkbox"
                    checked={selection.some(
                      (s) =>
                        s.review_id === c.review_id && s.version === c.version,
                    )}
                    onChange={(e) => {
                      setSubmitted(null);
                      setSelection((old) =>
                        e.target.checked
                          ? [
                              ...old.filter(
                                (s) =>
                                  !data.review_choices.some(
                                    (o) =>
                                      o.result_id === c.result_id &&
                                      s.review_id === o.review_id &&
                                      s.version === o.version,
                                  ),
                              ),
                              { review_id: c.review_id, version: c.version },
                            ]
                          : old.filter(
                              (s) =>
                                s.review_id !== c.review_id ||
                                s.version !== c.version,
                            ),
                      );
                    }}
                  />
                  <span>
                    {c.dimension} · {c.label} · review {c.review_id} v
                    {c.version}
                    <small>
                      Revision {c.revision_id} · prediction{" "}
                      {c.result_id || "unknown"} · {c.reviewed_at}
                    </small>
                  </span>
                </label>
              ))}
            </fieldset>
            {data.reviews_truncated && (
              <p>
                Latest 100 immutable review versions shown; selection is limited
                to displayed evidence.
              </p>
            )}
            <button
              disabled={!selection.length}
              onClick={() => setSubmitted([...selection])}
            >
              Evaluate selected reviews ({selection.length})
            </button>
          </>
        )}
        {submitted && evaluation.isPending && (
          <DataState state="loading" observedAt={null} />
        )}
        {submitted && evaluation.error && (
          <DataState
            state="error"
            observedAt={null}
            detail={evaluation.error.message}
          />
        )}
        {submitted && evaluation.data && !evaluation.error && (
          <div className="selected-evaluation">
            <h3>Selected sample results</h3>
            <p>
              {evaluation.data.sample_count} included labeled predictions ·{" "}
              {evaluation.data.excluded.length} excluded · sample accuracy{" "}
              {evaluation.data.accuracy === null
                ? "unavailable"
                : (100 * evaluation.data.accuracy).toFixed(1) + "%"}
            </p>
            <p>{evaluation.data.warnings.join(" · ")}</p>
            {evaluation.data.sample_count === 0 && (
              <DataState
                state="unavailable"
                observedAt={evaluation.data.observed_at}
                detail="Selected reviews have no matching verified prediction evidence."
              />
            )}
            <div className="model-table-scroll">
              <table>
                <caption>
                  Confusion matrix — explicitly selected reviewed sample
                </caption>
                <thead>
                  <tr>
                    <th>Reviewed actual</th>
                    <th>Model predicted</th>
                    <th>Count</th>
                  </tr>
                </thead>
                <tbody>
                  {evaluation.data.matrix.map((c) => (
                    <tr key={JSON.stringify([c.actual, c.predicted])}>
                      <th scope="row">{c.actual}</th>
                      <td>{c.predicted}</td>
                      <td>{c.count}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <details>
              <summary>Selected sample provenance</summary>
              {evaluation.data.selected.map((s) => (
                <div key={s.review_id + ":" + s.version}>
                  <p>
                    Review {s.review_id} v{s.version} · revision {s.revision_id}{" "}
                    · prediction {s.result_id}
                  </p>
                  <pre>{JSON.stringify(s.sample_provenance, null, 2)}</pre>
                </div>
              ))}
              {evaluation.data.excluded.map((s, i) => (
                <pre key={i}>{JSON.stringify(s)}</pre>
              ))}
            </details>
          </div>
        )}
      </section>
    </section>
  );
}
