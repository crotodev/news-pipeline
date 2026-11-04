import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useSession } from "../../app/providers";
import { DataState } from "../../components/DataState";
import { queryKeys } from "../../lib/queryKeys";
import type { ArticleQuery, ReviewSample } from "../../lib/api";
import { ReviewPanel } from "./ReviewPanel";

export function QuarantineTable({
  filters,
  sample,
}: {
  filters: ArticleQuery;
  sample: ReviewSample;
}) {
  const { api } = useSession();
  const [cursor, setCursor] = useState<string | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const query = useQuery({
    queryKey: queryKeys.articles({ ...filters, cursor }),
    queryFn: ({ signal }) => api.articles({ ...filters, cursor }, signal),
  });
  const row = query.data?.items.find((x) => x.id === selected);
  const preview = useQuery({
    queryKey: queryKeys.quarantine(selected || ""),
    queryFn: ({ signal }) => api.quarantine(selected!, signal),
    enabled: row?.receipt_status === "quarantined",
  });
  return (
    <section className="quality-records">
      <h2>Exact matching records</h2>
      <p>
        Selected sample · {filters.grain} · {filters.time_basis} time
      </p>
      {query.isPending && <DataState state="loading" observedAt={null} />}
      {query.error && (
        <DataState
          state="error"
          observedAt={null}
          detail={query.error.message}
          onRetry={() => void query.refetch()}
        />
      )}
      {query.data?.refresh_required && (
        <DataState
          state="stale"
          observedAt={query.data.observed_at}
          detail="The dataset changed. Refresh this sample before continuing."
          onRetry={() => {
            setCursor(null);
            void query.refetch();
          }}
        />
      )}
      {query.data && !query.data.items.length && (
        <DataState state="empty" observedAt={query.data.observed_at} />
      )}
      {query.data && !query.data.refresh_required && (
        <>
          <div className="quality-table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Record</th>
                  <th>Source</th>
                  <th>Status</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {query.data.items.map((r) => (
                  <tr key={r.id}>
                    <td>{r.title || "Quarantined receipt"}</td>
                    <td>{r.source || "Unknown"}</td>
                    <td>
                      {r.receipt_status === "quarantined"
                        ? "Quarantined"
                        : r.quality_flags.join(", ") || "Derived finding"}
                    </td>
                    <td>
                      <button onClick={() => setSelected(r.id)}>
                        {r.receipt_status === "quarantined"
                          ? "Inspect payload"
                          : "Review record"}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="quality-pagination">
            <button
              disabled={!cursor}
              onClick={() => {
                setCursor(null);
                setSelected(null);
              }}
            >
              First page
            </button>
            <button
              disabled={!query.data.next_cursor}
              onClick={() => {
                setCursor(query.data!.next_cursor);
                setSelected(null);
              }}
            >
              Next page
            </button>
          </div>
        </>
      )}
      {row && (
        <div className="quality-selected">
          <button onClick={() => setSelected(null)}>
            Close selected record
          </button>
          {row.receipt_status === "quarantined" ? (
            <>
              <h3>Quarantined payload</h3>
              {preview.isPending && (
                <DataState state="loading" observedAt={null} />
              )}
              {preview.error && (
                <DataState
                  state="error"
                  observedAt={null}
                  detail={preview.error.message}
                />
              )}
              {preview.data && (
                <>
                  <p>
                    {preview.data.item.reason} ·{" "}
                    {preview.data.item.preview_policy}
                  </p>
                  <pre>{preview.data.item.preview}</pre>
                  <p>
                    Payload values are redacted. The immutable payload digest is
                    retained for evidence.
                  </p>
                </>
              )}
            </>
          ) : (
            <ReviewPanel
              key={row.id}
              articleId={row.id}
              revisionId={row.revision_id || undefined}
              sample={sample}
            />
          )}
        </div>
      )}
    </section>
  );
}
