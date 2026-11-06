import { useCallback, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { useSession } from "../../app/providers";
import { articleParams, type AnalyticsPoint } from "../../lib/api";
import { DataState } from "../../components/DataState";
import { Chart, exportContext } from "../../components/charts/Chart";
import { ChartTable } from "../../components/charts/ChartTable";
import { MetricCard } from "../../components/charts/MetricCard";
import { workspaceApi } from "../workspace/workspaceApi";
import { reportApi } from "./reportsApi";
import { ReportScheduleForm } from "./ReportScheduleForm";
import "./reports.css";
export function ReportsPage() {
  const { api, identity } = useSession(),
    client = reportApi(api),
    navigate = useNavigate();
  const [revision, setRevision] = useState(""),
    [title, setTitle] = useState(""),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false),
    [selected, setSelected] = useState<string | null>(null);
  const reports = useQuery({
    queryKey: ["reports"],
    queryFn: ({ signal }) => client.list(signal),
    refetchInterval: (q) =>
      q.state.data?.jobs.some((j) => ["queued", "running"].includes(j.state))
        ? 1000
        : false,
  });
  const schedules = useQuery({
    queryKey: ["report-schedules"],
    queryFn: ({ signal }) => client.schedules(signal),
  });
  const dashboards = useQuery({
    queryKey: ["report-dashboards"],
    queryFn: ({ signal }) => workspaceApi(api).dashboards(null, signal),
  });
  const snapshot = useQuery({
    queryKey: ["report-snapshot", selected],
    enabled: !!selected,
    queryFn: ({ signal }) => client.snapshot(selected!, signal),
  });
  const onSelect = useCallback(
    (point: AnalyticsPoint) => {
      if (point.drilldown)
        navigate("/explore?" + articleParams(point.drilldown));
    },
    [navigate],
  );
  async function action(work: () => Promise<unknown>) {
    setError("");
    setBusy(true);
    try {
      await work();
      await reports.refetch();
      await schedules.refetch();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className="reports-page">
      <div className="page-heading">
        <div>
          <p className="eyebrow">SAVED OUTPUT</p>
          <h1 id="page-title" tabIndex={-1}>
            Reports.
          </h1>
          <p>Keep a consistent view of the data behind a decision.</p>
        </div>
        <span className="outline-tag">PRIVATE · STORED SNAPSHOTS</span>
      </div>
      <p>
        Reports capture charts, tables, filters, definitions, model versions,
        sample counts, and coverage. Published dashboard revisions are pinned.
        Download availability follows artifact retention.
      </p>
      {(reports.isError || schedules.isError || error) && (
        <div role="alert">
          {error || reports.error?.message || schedules.error?.message}
          <button
            onClick={() => {
              void reports.refetch();
              void schedules.refetch();
            }}
          >
            Retry reports
          </button>
        </div>
      )}
      {reports.isPending ? (
        <DataState state="loading" observedAt={null} />
      ) : (
        reports.data && (
          <>
            {!reports.data.items.length && <p>No reports yet.</p>}
            <div className="report-columns">
              <form
                className="report-form"
                onSubmit={(e) => {
                  e.preventDefault();
                  void action(() =>
                    api.request("/reports", {
                      method: "POST",
                      body: JSON.stringify({
                        title,
                        dashboard_revision_id: revision,
                      }),
                    }),
                  );
                }}
              >
                <h2>Create from a published dashboard</h2>
                <label>
                  Report title
                  <input
                    value={title}
                    onChange={(e) => setTitle(e.target.value)}
                    maxLength={120}
                    required
                  />
                </label>
                <label>
                  Published dashboard
                  <select
                    required
                    value={revision}
                    onChange={(e) => setRevision(e.target.value)}
                  >
                    <option value="">Choose published revision</option>
                    {dashboards.data?.items
                      .filter((d) => d.published_revision_id)
                      .map((d) => (
                        <option key={d.id} value={d.published_revision_id!}>
                          {d.title} · revision{" "}
                          {d.published_revision_id?.slice(0, 8)}
                        </option>
                      ))}
                  </select>
                </label>
                {dashboards.isError && (
                  <p role="alert">
                    Published dashboards unavailable.{" "}
                    <button
                      type="button"
                      onClick={() => void dashboards.refetch()}
                    >
                      Retry dashboards
                    </button>
                  </p>
                )}
                {dashboards.data?.has_more && (
                  <p>
                    Showing the first dashboard page. Open Dashboards to find
                    and publish a recent revision.
                  </p>
                )}
                <button
                  disabled={
                    busy ||
                    !revision ||
                    !title.trim() ||
                    !identity?.permissions.includes("analyze")
                  }
                >
                  Save report definition
                </button>
              </form>
              <ReportScheduleForm
                reports={reports.data.items}
                onSaved={() => void schedules.refetch()}
              />
            </div>
            <h2>Report definitions</h2>
            <ul className="report-list">
              {reports.data.items.map((r) => (
                <li key={r.id}>
                  <strong>{r.title}</strong>
                  <span>
                    Definition {r.version} ·{" "}
                    {r.dashboard_revision_id
                      ? "pinned dashboard revision " +
                        r.dashboard_revision_id.slice(0, 8)
                      : "persisted query snapshot"}
                  </span>
                  <button
                    disabled={
                      busy || !identity?.permissions.includes("analyze")
                    }
                    onClick={() => void action(() => client.run(r.id))}
                  >
                    Capture {r.title}
                  </button>
                </li>
              ))}
            </ul>
            {reports.data.has_more && (
              <p>Showing the latest 100 report definitions.</p>
            )}
            <h2>Recent exports and report jobs</h2>
            {!reports.data.jobs.length && (
              <p>
                No captured output yet. Export rows from Explore or capture a
                report above.
              </p>
            )}
            <ul className="report-list">
              {reports.data.jobs.map((j) => (
                <li key={j.id}>
                  <strong>
                    {j.kind} · {j.state}
                  </strong>
                  <span>{j.created_at}</span>
                  {j.state === "succeeded" && j.artifact_id && (
                    <>
                      <a
                        href={
                          "/api/v1/artifacts/" + j.artifact_id + "/download"
                        }
                      >
                        Download {j.kind}
                      </a>
                      {j.kind === "report" && (
                        <button onClick={() => setSelected(j.artifact_id)}>
                          View snapshot
                        </button>
                      )}
                    </>
                  )}
                  {["queued", "running"].includes(j.state) && (
                    <button
                      disabled={
                        busy || !identity?.permissions.includes("analyze")
                      }
                      onClick={() => void action(() => client.cancel(j.id))}
                    >
                      Cancel {j.kind}
                    </button>
                  )}
                  {["failed", "interrupted", "cancelled"].includes(j.state) && (
                    <span>
                      No downloadable result.{" "}
                      {j.error_code?.replaceAll("_", " ")}.
                    </span>
                  )}
                </li>
              ))}
            </ul>
            <p>
              Showing the latest 100 jobs. Expired downloads report their
              expiry; stored files are never regenerated by a download.
            </p>
          </>
        )
      )}
      <h2>Schedules</h2>
      {schedules.isPending ? (
        <DataState state="loading" observedAt={null} />
      ) : (
        schedules.data && (
          <>
            <p>{schedules.data.policy}</p>
            {!schedules.data.items.length && <p>No schedules yet.</p>}
            <ul className="report-list">
              {schedules.data.items.map((s) => (
                <li key={s.id}>
                  <strong>
                    {reports.data?.items.find((r) => r.id === s.report_id)
                      ?.title ?? "Report"}{" "}
                    · {s.paused ? "paused" : "active"}
                  </strong>
                  <span>
                    {String(s.schedule.hour).padStart(2, "0")}:
                    {String(s.schedule.minute).padStart(2, "0")} {s.timezone}{" "}
                    daily · next {s.next_run_at}
                  </span>
                  <button
                    disabled={
                      busy || !identity?.permissions.includes("analyze")
                    }
                    onClick={() =>
                      void action(() =>
                        api.request("/schedules/" + s.id, {
                          method: "PATCH",
                          body: JSON.stringify({ paused: !s.paused }),
                        }),
                      )
                    }
                  >
                    {s.paused ? "Resume schedule" : "Pause schedule"}
                  </button>
                </li>
              ))}
            </ul>
            {schedules.data.has_more && (
              <p>Showing the latest 100 schedules.</p>
            )}
          </>
        )
      )}
      {selected && (
        <section
          aria-label="Stored report snapshot"
          className="report-snapshot"
        >
          <button onClick={() => setSelected(null)}>Close snapshot</button>
          {snapshot.isPending ? (
            <DataState state="loading" observedAt={null} />
          ) : snapshot.isError ? (
            <div role="alert">
              {snapshot.error.message}
              <button onClick={() => void snapshot.refetch()}>
                Retry snapshot
              </button>
            </div>
          ) : (
            snapshot.data && (
              <>
                <h2>{snapshot.data.item.title}</h2>
                <p>
                  Immutable capture as of {snapshot.data.item.as_of}. Definition{" "}
                  {snapshot.data.item.definition_version}; revision{" "}
                  {snapshot.data.item.dashboard_revision_id ??
                    "explicit query snapshot"}
                  . Opening articles runs a live query with the captured
                  filters.
                </p>
                {snapshot.data.item.widgets.map(
                  ({ widget, data, definition }) => (
                    <article key={widget.id} className="report-widget">
                      <h3>{widget.title}</h3>
                      <details>
                        <summary>Captured context</summary>
                        {exportContext(widget.title, data).map((line, i) => (
                          <p key={i}>{line}</p>
                        ))}
                        <p>Warnings: {data.warnings.join(", ") || "none"}</p>
                      </details>
                      {data.periods[0]?.state === "insufficient_data" && (
                        <DataState
                          state="empty"
                          observedAt={data.observed_at}
                          detail="The captured query had no eligible observations. Create a new capture with different filters to change this result."
                        />
                      )}
                      {data.periods.some(
                        (period) => period.state === "insufficient_history",
                      ) && (
                        <DataState
                          state="insufficient-history"
                          observedAt={data.observed_at}
                        />
                      )}
                      {widget.config?.chart === "metric" ? (
                        <>
                          <MetricCard
                            title={widget.title}
                            definition={definition.denominator}
                            value={data.periods[0]?.points[0]?.value ?? null}
                            sampleCount={data.periods[0]?.sample_count ?? 0}
                            eligibleCount={data.periods[0]?.eligible_count ?? 0}
                            comparison={data.comparison}
                          />
                          <ChartTable
                            title={widget.title}
                            periods={data.periods}
                            onSelect={onSelect}
                          />
                        </>
                      ) : widget.config?.chart === "table" ? (
                        <ChartTable
                          title={widget.title}
                          periods={data.periods}
                          onSelect={onSelect}
                        />
                      ) : (
                        <Chart
                          title={widget.title}
                          definition={definition.denominator}
                          data={data}
                          onSelect={onSelect}
                          presentation={
                            widget.config?.chart === "line" ? "line" : "bar"
                          }
                          showTable
                        />
                      )}
                    </article>
                  ),
                )}
              </>
            )
          )}
        </section>
      )}
    </section>
  );
}
