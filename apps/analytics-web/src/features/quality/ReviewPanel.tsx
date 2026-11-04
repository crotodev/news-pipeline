import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useSession } from "../../app/providers";
import { DataState } from "../../components/DataState";
import { ApiProblem, type ReviewSample } from "../../lib/api";
import { queryKeys } from "../../lib/queryKeys";

export function ReviewPanel({
  articleId,
  sample,
  revisionId,
}: {
  articleId: string;
  sample: ReviewSample;
  revisionId?: string;
}) {
  const { api, identity } = useSession();
  const cache = useQueryClient();
  const [dimension, setDimension] = useState<"sentiment" | "category">(
    "sentiment",
  );
  const [label, setLabel] = useState("");
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const detail = useQuery({
    queryKey: queryKeys.article(articleId),
    queryFn: ({ signal }) => api.article(articleId, signal),
    enabled: !!identity,
  });
  const revision = detail.data?.item.revision_id || revisionId;
  const history = useQuery({
    queryKey: queryKeys.reviews(revision || ""),
    queryFn: ({ signal }) => api.reviews(revision!, signal),
    enabled: !!revision && !!identity,
  });
  const modelKind = dimension === "category" ? "topic" : "sentiment";
  const displayed = detail.data?.item;
  const displayedModel = displayed?.model_version_ids?.[modelKind] ?? null;
  const current = displayed
    ? history.data?.items.find((x) => {
        const versions = x.sample_provenance.model_version_ids;
        const legacyModel =
          versions && typeof versions === "object" && !Array.isArray(versions)
            ? (versions as Record<string, unknown>)[modelKind]
            : null;
        const actualModel =
          x.model_version_id ??
          (typeof legacyModel === "string" ? legacyModel : null);
        return x.dimension === dimension && actualModel === displayedModel;
      })
    : undefined;
  const evidenceIdentity = JSON.stringify([
    displayed?.revision_id,
    displayed?.result_id,
    displayed?.model_version_ids,
  ]);
  useEffect(() => {
    setLabel("");
  }, [evidenceIdentity]);
  useEffect(() => {
    setLabel("");
    setMessage("");
    setError("");
  }, [articleId, dimension]);
  const allowed = identity?.permissions.includes("analyze");
  async function save(e: React.FormEvent) {
    e.preventDefault();
    if (!displayed?.revision_id) return;
    setSaving(true);
    setError("");
    setMessage("");
    try {
      const result = await api.saveReview({
        article_id: articleId,
        expected_evidence: {
          revision_id: displayed.revision_id,
          result_id: displayed.result_id,
          model_version_ids: displayed.model_version_ids,
        },
        dimension,
        label,
        model_version_id: current?.model_version_id || null,
        expected_version: current?.version || 0,
        review_id: current?.id || null,
        sample,
      });
      setMessage(`Saved version ${result.item.version}`);
      await cache.invalidateQueries({ queryKey: queryKeys.reviews(revision!) });
    } catch (e) {
      if (
        e instanceof ApiProblem &&
        e.problem.type === "urn:news-analytics:problem:review_evidence_changed"
      ) {
        setLabel("");
        setError(
          "Article evidence changed. Read the reloaded evidence and enter a new label.",
        );
        try {
          const fresh = await detail.refetch({ throwOnError: true });
          const freshRevision = fresh.data?.item.revision_id;
          if (freshRevision)
            await cache.fetchQuery({
              queryKey: queryKeys.reviews(freshRevision),
              queryFn: ({ signal }) => api.reviews(freshRevision, signal),
              staleTime: 0,
            });
        } catch {
          setError(
            "Article evidence changed. Could not reload evidence and history; retry loading before entering a new label.",
          );
        }
      } else {
        setError(
          e instanceof ApiProblem && e.problem.status === 409
            ? "Review changed. Current history has been reloaded; check it before saving again."
            : (e as Error).message,
        );
        await history.refetch();
      }
    } finally {
      setSaving(false);
    }
  }
  return (
    <section className="quality-review">
      <p className="eyebrow">HUMAN REVIEW</p>
      <h2>Reviewed label</h2>
      <p>
        Review the selected record in its exact sample. Model predictions remain
        historical evidence. This is a selected review sample, without a
        probability sampling claim.
      </p>
      {detail.isPending && <DataState state="loading" observedAt={null} />}
      {detail.error && (
        <DataState
          state="error"
          observedAt={null}
          detail={detail.error.message}
          onRetry={() => void detail.refetch()}
        />
      )}
      {detail.data && (
        <section aria-label="Article evidence">
          <h3>{detail.data.item.title || "Article title unavailable"}</h3>
          {detail.data.item.text ? (
            <p className="quality-article-text">{detail.data.item.text}</p>
          ) : (
            <DataState
              state="unavailable"
              observedAt={detail.data.observed_at}
              detail="Article text is unavailable for this retained record."
            />
          )}
        </section>
      )}
      {detail.data && (
        <p className="prediction-context">
          Model prediction ·{" "}
          {dimension === "sentiment"
            ? detail.data.item.sentiment_label || "Unknown"
            : detail.data.item.category_label || "Unknown"}{" "}
          · version{" "}
          {detail.data.item.model_version_ids?.[
            dimension === "category" ? "topic" : "sentiment"
          ] || "unknown"}
        </p>
      )}
      <label>
        Review dimension
        <select
          value={dimension}
          onChange={(e) => setDimension(e.target.value as typeof dimension)}
        >
          <option value="sentiment">Sentiment</option>
          <option value="category">Category</option>
        </select>
      </label>
      {!allowed ? (
        <DataState
          state="unavailable"
          observedAt={null}
          detail="Analyze permission is required to save reviewed labels."
        />
      ) : (
        <form onSubmit={save}>
          <label>
            Reviewed label
            <input
              value={label}
              onChange={(e) => setLabel(e.target.value)}
              maxLength={128}
              required
            />
          </label>
          <button
            className="primary"
            disabled={
              saving ||
              detail.isPending ||
              !!detail.error ||
              !revision ||
              history.isPending ||
              !!history.error ||
              !label.trim()
            }
          >
            {" "}
            {saving ? "Saving review…" : "Save reviewed label"}
          </button>
        </form>
      )}
      {message && <p role="status">{message}</p>}
      {error && <p role="alert">{error}</p>}
      <h3>Review history</h3>
      {history.isPending && <DataState state="loading" observedAt={null} />}
      {history.error && (
        <DataState
          state="error"
          observedAt={null}
          detail={history.error.message}
          onRetry={() => void history.refetch()}
        />
      )}
      {history.data && !history.data.history.length && (
        <p>No reviewed labels for this revision.</p>
      )}
      <ol className="review-history">
        {history.data?.history.map((x) => (
          <li key={x.id + ":" + x.version}>
            <strong>{x.label}</strong> · {x.dimension} · version {x.version}
            <br />
            Reviewer {x.reviewer_id} · model {x.model_version_id || "unknown"}
            <br />
            <time>{x.reviewed_at}</time>
          </li>
        ))}
      </ol>
      {history.data?.history_truncated && (
        <p>
          Showing the latest 100 review snapshots. Earlier retained history is
          outside this bounded response.
        </p>
      )}
    </section>
  );
}
