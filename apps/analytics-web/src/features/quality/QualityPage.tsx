import { useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { useSession } from "../../app/providers";
import { DataState } from "../../components/DataState";
import { queryKeys } from "../../lib/queryKeys";
import { decodeFilters, cohortIdentity } from "../articles/filterCodec";
import { ArticleFilters } from "../articles/ArticleFilters";
import type { QualityResponse } from "../../lib/api";
import { QuarantineTable } from "./QuarantineTable";
import "./quality.css";
export function QualityPage() {
  const { api, identity } = useSession();
  const [params, setParams] = useSearchParams();
  const [anchor, setAnchor] = useState(() => new Date());
  const [selected, setSelected] = useState<{
    finding: QualityResponse["findings"][number];
    parent: string;
    watermark: string;
  } | null>(null);
  const search = params.toString();
  const decoded = useMemo(() => {
    try {
      return {
        filters: decodeFilters(new URLSearchParams(search), anchor),
        error: "",
      };
    } catch (e) {
      return { filters: null, error: (e as Error).message };
    }
  }, [search, anchor]);
  const query = useQuery({
    queryKey: queryKeys.quality(decoded.filters || {}),
    queryFn: ({ signal }) => api.quality(decoded.filters!, signal),
    enabled: !!decoded.filters && !!identity,
  });
  const data = query.data;
  return (
    <section className="quality-page">
      <div className="page-heading">
        <div>
          <p className="eyebrow">EVIDENCE / QUALITY</p>
          <h1 id="page-title" tabIndex={-1}>
            Quality<span aria-hidden="true">.</span>
          </h1>
          <p>Diagnose the records. Preserve the evidence.</p>
        </div>
        <button
          onClick={() => {
            setSelected(null);
            setAnchor(new Date());
            void query.refetch();
          }}
        >
          Refresh observations
        </button>
      </div>
      <ArticleFilters
        key={search}
        params={params}
        onChange={(next) => {
          setSelected(null);
          setParams(next);
        }}
      />
      {decoded.error && (
        <DataState state="error" observedAt={null} detail={decoded.error} />
      )}
      {query.isPending && !decoded.error && (
        <DataState state="loading" observedAt={null} />
      )}
      {query.error && (
        <DataState
          state="error"
          observedAt={null}
          detail={query.error.message}
          onRetry={() => void query.refetch()}
        />
      )}
      {data && !query.error && (
        <>
          <div className="quality-summary">
            <strong>{data.sample_count.toLocaleString()}</strong>
            <div>
              <span>records in the selected sample</span>
              <p>
                Rule version {data.rule_version} · {data.filters.grain} ·{" "}
                {data.filters.time_basis} time · coverage {data.coverage.status}
              </p>
              <p>
                Window {data.filters.from} → {data.filters.to}
              </p>
            </div>
          </div>
          {data.warnings.length > 0 && (
            <p className="quality-warning">{data.warnings.join(" · ")}</p>
          )}
          {!data.sample_count && (
            <DataState state="empty" observedAt={data.observed_at} />
          )}
          <div className="quality-findings">
            {data.findings.map((f) => (
              <article key={f.rule} className="quality-finding">
                <p className="eyebrow">
                  {f.evidence_scope === "retained_history"
                    ? "RETAINED HISTORY"
                    : "SELECTED ROW"}
                </p>
                <h2>{f.title}</h2>
                {f.state === "unavailable" ? (
                  <DataState
                    state="unavailable"
                    observedAt={data.observed_at}
                    detail={f.reason || "Unavailable for this grain"}
                  />
                ) : (
                  <>
                    <p className="quality-fraction">
                      <strong>{f.sample_count}</strong>
                      <span> / {f.eligible_count} eligible</span>
                    </p>
                    <p>
                      {f.eligible_scope?.replaceAll("_", " ")} · v{f.version}
                    </p>
                    <button
                      aria-label={"Inspect " + f.title}
                      disabled={!f.drilldown}
                      onClick={() =>
                        setSelected({
                          finding: f,
                          parent: cohortIdentity(data.filters),
                          watermark: data.watermark,
                        })
                      }
                    >
                      Inspect records <span aria-hidden="true">↗</span>
                    </button>
                    {f.reason && <p>{f.reason}</p>}
                  </>
                )}
              </article>
            ))}
          </div>
          <p className="quality-note">
            Retained history checks compare selected records with evidence still
            held by the service. They do not describe deleted or unseen history.
            Missing publication dates remain usable articles.
          </p>
          <section className="quality-sources">
            <h2>Source breakdown</h2>
            <div className="quality-table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Source</th>
                    <th>Sample records</th>
                    <th>Flagged records</th>
                  </tr>
                </thead>
                <tbody>
                  {data.sources.map((s) => (
                    <tr key={s.source || "unknown"}>
                      <td>{s.source || "Unknown"}</td>
                      <td>{s.sample_count}</td>
                      <td>{s.flagged_count}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {data.sources_truncated && <p>Showing the top 100 sources.</p>}
          </section>
          {selected?.finding.drilldown &&
            selected.parent === cohortIdentity(data.filters) &&
            selected.watermark === data.watermark && (
              <QuarantineTable
                key={cohortIdentity(selected.finding.drilldown)}
                filters={selected.finding.drilldown}
                sample={{
                  filters: selected.finding.drilldown,
                  watermark: data.watermark,
                  rule_version: data.rule_version,
                }}
              />
            )}
        </>
      )}
    </section>
  );
}
