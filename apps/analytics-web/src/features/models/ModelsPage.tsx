import { ServingMetrics } from "./ServingMetrics";
import { IncidentLink } from "../alerts/IncidentLink";
import { useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { useSession } from "../../app/providers";
import { DataState } from "../../components/DataState";
import { ArticleFilters } from "../articles/ArticleFilters";
import { decodeFilters } from "../articles/filterCodec";
import { queryKeys } from "../../lib/queryKeys";
import { ModelDetail } from "./ModelDetail";
import { TrainingRuns } from "./TrainingRuns";
import "./models.css";
export function ModelsPage() {
  const { api, identity } = useSession();
  const [params, setParams] = useSearchParams();
  const [anchor, setAnchor] = useState(() => new Date());
  const [selected, setSelected] = useState<string | null>(null);
  const search = params.toString();
  const decoded = useMemo(() => {
    try {
      const {
        sort: _s,
        limit: _l,
        cursor: _c,
        ...filters
      } = decodeFilters(new URLSearchParams(search), anchor);
      return { filters, error: "" };
    } catch (e) {
      return { filters: null, error: (e as Error).message };
    }
  }, [search, anchor]);
  const query = useQuery({
    queryKey: queryKeys.models,
    queryFn: ({ signal }) => api.models(signal),
    enabled: !!identity,
  });
  const data = query.data;
  return (
    <section className="models-page">
      <IncidentLink context="model" />
      <div className="page-heading">
        <div>
          <p className="eyebrow">EVIDENCE / MODELS</p>
          <h1 id="page-title" tabIndex={-1}>
            Models<span aria-hidden="true">.</span>
          </h1>
          <p>Know the artifact. Inspect the evidence.</p>
        </div>
        <button
          onClick={() => {
            setAnchor(new Date());
            void query.refetch();
          }}
        >
          Refresh catalog
        </button>
      </div>
      <ArticleFilters key={search} params={params} onChange={setParams} />
      {decoded.error && (
        <DataState state="error" observedAt={null} detail={decoded.error} />
      )}
      {query.isPending && <DataState state="loading" observedAt={null} />}
      {query.error && (
        <DataState
          state={query.error instanceof TypeError ? "disconnected" : "error"}
          observedAt={null}
          detail={query.error.message}
          onRetry={() => void query.refetch()}
        />
      )}
      {data && !query.error && (
        <>
          <p className="models-context">
            Catalog of retained serving and training evidence · coverage{" "}
            {data.coverage.status} · observed {data.observed_at || "unknown"}
          </p>
          {!!data.warnings.length && (
            <p role="status">{data.warnings.join(" · ")}</p>
          )}
          {data.observed_at &&
            Date.now() - Date.parse(data.observed_at) > 900000 && (
              <DataState state="stale" observedAt={data.observed_at} />
            )}
          {!data.items.length && (
            <DataState state="empty" observedAt={data.observed_at} />
          )}
          <div className="model-inventory">
            {data.items.map((m) => (
              <article
                key={m.id}
                className={
                  "model-card " + (selected === m.id ? "selected" : "")
                }
              >
                <p className="eyebrow">
                  {m.kind} / {m.role.replaceAll("_", " ")}
                </p>
                <h2>
                  {m.version_state === "legacy_unknown"
                    ? "Legacy unknown version"
                    : m.version_state === "unregistered"
                      ? "Unregistered version"
                      : "Artifact version"}
                </h2>
                <code className="model-hash">{m.id}</code>
                <p>Source: {m.source}</p>
                <div className="model-labels" aria-label="Model vocabulary">
                  {m.labels.map((l) => (
                    <span key={l}>{l}</span>
                  ))}
                </div>
                {!m.labels.length && <p>Label vocabulary unknown</p>}
                <p>
                  {m.training_link_state === "verified_export"
                    ? "Verified export linkage"
                    : "Training link unknown"}
                </p>
                <button
                  aria-label={"Inspect " + m.kind + " " + m.id}
                  onClick={() => setSelected(m.id)}
                >
                  Inspect evidence ↗
                </button>
              </article>
            ))}
          </div>
          {data.truncated && (
            <p>
              Catalog limited to 100 identities; additional retained versions
              are omitted.
            </p>
          )}
          {selected && decoded.filters && (
            <ModelDetail
              key={selected + JSON.stringify(decoded.filters)}
              id={selected}
              filters={decoded.filters}
            />
          )}
        </>
      )}
      <ServingMetrics />
      <TrainingRuns />
    </section>
  );
}
