import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useSession } from "../../app/providers";
import { ReportPagination, useReportPage } from "../reports/ReportPagination";
import { alertApi, type Rule } from "./alertsApi";
import { AlertState } from "./AlertShared";
import { RuleEditor } from "./RuleEditor";
import { IncidentDetail } from "./IncidentDetail";
import "./alerts.css";
export function AlertsPage() {
  const { api, identity } = useSession(),
    client = alertApi(api),
    [params] = useSearchParams();
  const cache = useQueryClient();
  const [editing, setEditing] = useState<Rule | "new" | null>(null);
  const rules = useReportPage("alert-rules", client.rules),
    incidents = useReportPage("alert-incidents", client.incidents);
  const catalog = useQuery({
    queryKey: ["alert-catalog"],
    queryFn: ({ signal }) => client.catalog(signal),
  });
  const selected = params.get("incident"),
    validId = selected && /^[0-9a-f]{32}$/.test(selected);
  const allowed = !!identity?.permissions.includes("operate");
  return (
    <section className="alerts-page">
      <div className="page-heading">
        <div>
          <p className="eyebrow">OPERATE / ALERTS</p>
          <h1 id="page-title" tabIndex={-1}>
            Alerts<span aria-hidden="true">.</span>
          </h1>
          <p>Observe the condition. Keep the evidence.</p>
        </div>
        <button
          disabled={!allowed || !catalog.data || !!editing}
          onClick={() => setEditing("new")}
        >
          New rule
        </button>
      </div>
      <p className="alert-intro">
        Firing, acknowledgement, notification silence and delivery each tell a
        different part of an incident. Unknown evidence remains unknown.
      </p>
      <AlertState pending={catalog.isPending} error={catalog.error} />
      <button
        className="alert-catalog-refresh"
        onClick={() => void catalog.refetch()}
        disabled={catalog.isFetching}
      >
        Refresh alert catalog
      </button>
      {editing && catalog.data && (
        <RuleEditor
          key={editing === "new" ? "new" : editing.id}
          catalog={catalog.data}
          rule={editing === "new" ? undefined : editing}
          onClose={() => setEditing(null)}
          onSaved={() => {
            void cache.invalidateQueries({ queryKey: ["alert-rules"] });
            void cache.invalidateQueries({ queryKey: ["alert-rule"] });
          }}
        />
      )}
      <div className="alert-columns">
        <section className="alert-panel">
          <p className="eyebrow">01 / CONDITION RULES</p>
          <h2>Rules</h2>
          <AlertState pending={rules.isPending} error={rules.error}>
            {rules.data && (
              <>
                <p className="alert-page-stamp">
                  Rules last loaded: {rules.data.as_of} · refresh to update.
                  Global article filters do not constrain this shared register.
                </p>
                {rules.data.warnings?.map((w) => (
                  <p role="status" key={w}>
                    {w}
                  </p>
                ))}
                {!rules.data.items.length && <p>No alert rules yet.</p>}
                <ul className="alert-list">
                  {rules.data.items.map((rule) => (
                    <li key={rule.id}>
                      <strong>{rule.spec.title}</strong>
                      <span>
                        {rule.state} · {rule.spec.severity} · v{rule.version}
                      </span>
                      <span>
                        {rule.spec.signal.metric} · {rule.spec.direction}{" "}
                        {rule.spec.threshold} · {rule.spec.window_seconds}s
                      </span>
                      {rule.schedule_error && (
                        <p role="status">{rule.schedule_error}</p>
                      )}
                      <span>
                        {rule.evaluation
                          ? `Latest evidence: ${rule.evaluation.evidence.coverage} · ${rule.evaluation.evidence.reason ?? rule.evaluation.state} · evaluation v${rule.evaluation.rule_version ?? rule.version}`
                          : "Awaiting first evaluation · unknown evidence"}
                      </span>
                      <button
                        disabled={
                          !!editing ||
                          !allowed ||
                          !(
                            rule.owner_id === identity?.user.id ||
                            identity?.user.role === "admin"
                          )
                        }
                        onClick={() => setEditing(rule)}
                      >
                        Edit {rule.spec.title}
                      </button>
                    </li>
                  ))}
                </ul>
              </>
            )}
          </AlertState>
          <ReportPagination label="rules" navigation={rules.navigation} />
        </section>
        <section className="alert-panel">
          <p className="eyebrow">02 / INCIDENT REGISTER</p>
          <h2>Incidents</h2>
          <AlertState pending={incidents.isPending} error={incidents.error}>
            {incidents.data && (
              <>
                <p className="alert-page-stamp">
                  Incidents last loaded: {incidents.data.as_of} · refresh to
                  update. Trigger windows belong to each incident.
                </p>
                {incidents.data.warnings?.map((w) => (
                  <p role="status" key={w}>
                    {w}
                  </p>
                ))}
                {!incidents.data.items.length && (
                  <p>No incidents in this scope.</p>
                )}
                <ul className="alert-list">
                  {incidents.data.items.map((item) => (
                    <li key={item.id}>
                      <Link to={"/alerts?incident=" + item.id}>
                        {item.trigger.rule.title} · {item.state}
                      </Link>
                      <span>
                        {item.cause === "no_data"
                          ? "No-data condition"
                          : "Threshold condition"}{" "}
                        ·{" "}
                        {item.acknowledged_at
                          ? "Acknowledged"
                          : "Not acknowledged"}
                      </span>
                      <span>
                        {item.trigger.evidence.stage ?? "analytics"} · trigger v
                        {item.rule_version} · {item.trigger.evidence.coverage}{" "}
                        coverage
                      </span>
                    </li>
                  ))}
                </ul>
              </>
            )}
          </AlertState>
          <ReportPagination
            label="incidents"
            navigation={incidents.navigation}
          />
        </section>
      </div>
      {selected && !validId && <p role="alert">Invalid incident reference.</p>}
      {validId && (
        <IncidentDetail
          key={selected}
          id={selected}
          onEdit={(rule) => {
            if (!editing) setEditing(rule);
          }}
        />
      )}
    </section>
  );
}
