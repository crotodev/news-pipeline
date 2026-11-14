import { useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useSession } from "../../app/providers";
import { ReportPagination, useReportPage } from "../reports/ReportPagination";
import { alertApi, type Rule } from "./alertsApi";
import { AlertState, Evidence } from "./AlertShared";
import { SilenceDialog } from "./SilenceDialog";
export function IncidentDetail({
  id,
  onEdit,
}: {
  id: string;
  onEdit: (rule: Rule) => void;
}) {
  const { api, identity } = useSession(),
    client = alertApi(api),
    allowed = !!identity?.permissions.includes("operate");
  const cache = useQueryClient();
  const query = useQuery({
    queryKey: ["alert-incident", id],
    queryFn: ({ signal }) => client.incident(id, signal),
    staleTime: 0,
  });
  const item = query.data?.item;
  const rule = useQuery({
    queryKey: ["alert-rule", item?.rule_id],
    enabled: !!item,
    queryFn: ({ signal }) => client.rule(item!.rule_id, signal),
    staleTime: 0,
  });
  const events = useReportPage("alert-events:" + id, (cursor, signal) =>
    client.events(id, cursor, signal),
  );
  const deliveries = useReportPage("alert-deliveries:" + id, (cursor, signal) =>
    client.deliveries(id, cursor, signal),
  );
  const [now, setNow] = useState(Date.now);
  const [note, setNote] = useState(""),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false),
    [silencing, setSilencing] = useState(false);
  const mounted = useRef(true),
    heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    mounted.current = true;
    heading.current?.focus();
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => {
      mounted.current = false;
      clearInterval(timer);
    };
  }, []);
  async function refreshDetails() {
    await Promise.all([
      query.refetch(),
      cache.invalidateQueries({ queryKey: ["alert-incidents"] }),
      cache.invalidateQueries({ queryKey: ["alert-rules"] }),
      rule.refetch(),
    ]);
  }
  async function invalidateAfterMutation() {
    await Promise.all([
      refreshDetails(),
      cache.invalidateQueries({ queryKey: ["alert-events:" + id] }),
      cache.invalidateQueries({ queryKey: ["alert-deliveries:" + id] }),
    ]);
  }
  async function refresh() {
    await Promise.all([
      refreshDetails(),
      events.navigation.refresh(),
      deliveries.navigation.refresh(),
    ]);
  }
  async function action(work: () => Promise<unknown>, clearNote = false) {
    setBusy(true);
    setError("");
    try {
      await work();
      if (mounted.current) {
        if (clearNote) setNote("");
        await invalidateAfterMutation();
      }
    } catch (e) {
      if (mounted.current) setError((e as Error).message);
    } finally {
      if (mounted.current) setBusy(false);
    }
  }
  return (
    <section className="alert-panel" aria-label="Incident detail">
      <div className="alert-section-heading">
        <h2 ref={heading} tabIndex={-1}>
          Incident investigation
        </h2>
        <button onClick={() => void refresh()} disabled={query.isFetching}>
          Refresh incident
        </button>
      </div>
      <AlertState pending={query.isPending} error={query.error}>
        {item && (
          <>
            <p className="eyebrow">
              {item.trigger.rule.severity} /{" "}
              {item.cause === "no_data"
                ? "EXPLICIT NO-DATA"
                : "THRESHOLD BREACH"}
            </p>
            <h3>{item.trigger.rule.title}</h3>
            <div className="alert-status-grid">
              <p>Condition: {item.state}</p>
              <p>
                {item.acknowledged_at
                  ? `Acknowledged at ${item.acknowledged_at} by ${item.acknowledged_by ?? "operator"}`
                  : "Not acknowledged"}
              </p>
              <p>
                {item.active_silence_until &&
                Date.parse(item.active_silence_until) > now
                  ? `Notifications silenced until ${item.active_silence_until}`
                  : "No active silence"}
              </p>
            </div>
            <p>
              Acknowledging records ownership. A silence suppresses
              notifications. Only fresh observed recovery resolves the incident;
              missing data is never zero.
            </p>
            {!allowed && (
              <p role="status">
                Read-only access. Operator permission required for triage.
              </p>
            )}
            <div className="alert-actions">
              <button
                disabled={
                  !allowed ||
                  busy ||
                  !!item.acknowledged_at ||
                  item.state === "resolved"
                }
                onClick={() => void action(() => client.ack(id))}
              >
                Acknowledge incident
              </button>
              <button
                disabled={!allowed || busy}
                onClick={() => setSilencing(true)}
              >
                Silence notifications
              </button>
            </div>
            {error && <p role="alert">{error}</p>}
            <section aria-label="Frozen trigger">
              <h3>Frozen triggering rule · version {item.rule_version}</h3>
              <p>
                {item.trigger.rule.signal.metric} ·{" "}
                {item.trigger.rule.direction} {item.trigger.rule.threshold} ·
                recovery {item.trigger.rule.recovery_threshold} · window{" "}
                {item.trigger.rule.window_seconds}s · persistence{" "}
                {item.trigger.rule.persistence_seconds}s · minimum{" "}
                {item.trigger.rule.minimum_samples} samples · no-data{" "}
                {item.trigger.rule.no_data_policy}
              </p>
              <Evidence value={item.trigger.evidence} />
            </section>
            <section aria-label="Current rule">
              <AlertState pending={rule.isPending} error={rule.error}>
                {rule.data && (
                  <>
                    <h3>
                      Current editable rule · version {rule.data.item.version}
                    </h3>
                    <p>
                      {rule.data.item.spec.title} · {rule.data.item.state}
                      {rule.data.item.schedule_error &&
                        " · " + rule.data.item.schedule_error}
                    </p>
                    <p>
                      {rule.data.item.spec.signal.metric} ·{" "}
                      {rule.data.item.spec.direction}{" "}
                      {rule.data.item.spec.threshold} · recovery{" "}
                      {rule.data.item.spec.recovery_threshold} · window{" "}
                      {rule.data.item.spec.window_seconds}s · minimum{" "}
                      {rule.data.item.spec.minimum_samples} samples · no-data{" "}
                      {rule.data.item.spec.no_data_policy}
                    </p>
                    {rule.data.item.version !== item.rule_version && (
                      <p>
                        Rule changed since this incident fired. The frozen
                        triggering version still governs its recovery.
                      </p>
                    )}
                    <button
                      disabled={
                        !allowed ||
                        !(
                          rule.data.item.owner_id === identity?.user.id ||
                          identity?.user.role === "admin"
                        )
                      }
                      onClick={() => onEdit(rule.data.item)}
                    >
                      Edit current rule
                    </button>
                  </>
                )}
              </AlertState>
            </section>
            <details>
              <summary>
                Latest rolling evaluation · {item.latest_evaluation.state}
              </summary>
              <p>
                Evaluation time: {item.latest_evaluation.evaluated_at} · rule
                version{" "}
                {item.latest_evaluation.rule_version ?? item.rule_version}
              </p>
              <Evidence value={item.latest_evaluation.evidence} />
            </details>
            <section>
              <h3>Incident timeline</h3>
              <AlertState pending={events.isPending} error={events.error}>
                {events.data && (
                  <>
                    {!events.data.items.length && (
                      <p>No timeline events available.</p>
                    )}
                    <ol className="alert-timeline">
                      {events.data.items.map((event) => (
                        <li key={event.id}>
                          <strong>{event.kind}</strong>
                          <time dateTime={event.created_at}>
                            {event.created_at}
                          </time>
                          {event.actor_id && (
                            <span>Actor: {event.actor_id}</span>
                          )}
                          {event.note && (
                            <p className="alert-note">{event.note}</p>
                          )}
                        </li>
                      ))}
                    </ol>
                  </>
                )}
              </AlertState>
              <ReportPagination
                label="timeline"
                navigation={events.navigation}
              />
            </section>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (note.trim() && allowed)
                  void action(() => client.note(id, note), true);
              }}
            >
              <label>
                Incident note
                <textarea
                  maxLength={2000}
                  required
                  value={note}
                  onChange={(e) => setNote(e.target.value)}
                  disabled={busy}
                />
              </label>
              <p>
                Plaintext, audited and credential-redacted by the server. Avoid
                private content.
              </p>
              <button disabled={!allowed || busy || !note.trim()}>
                Add note
              </button>
            </form>
            <Silences
              key={item.rule_id}
              ruleId={item.rule_id}
              allowed={allowed}
              now={now}
              onChanged={invalidateAfterMutation}
            />
            <section>
              <h3>Notification delivery</h3>
              <p>Delivery outcomes are independent of the firing condition.</p>
              <AlertState
                pending={deliveries.isPending}
                error={deliveries.error}
              >
                {deliveries.data && (
                  <>
                    {!deliveries.data.items.length && (
                      <p>No delivery records. No notification is implied.</p>
                    )}
                    <ul>
                      {deliveries.data.items.map((d) => (
                        <li key={d.id}>
                          {d.state} · {d.destination} · {d.attempts} attempts
                          {d.error_code && " · " + d.error_code}
                        </li>
                      ))}
                    </ul>
                  </>
                )}
              </AlertState>
              <ReportPagination
                label="deliveries"
                navigation={deliveries.navigation}
              />
            </section>
            {silencing && (
              <SilenceDialog
                ruleId={item.rule_id}
                onSaved={async () => {
                  await invalidateAfterMutation();
                  await cache.invalidateQueries({
                    queryKey: ["alert-silences:" + item.rule_id],
                  });
                }}
                onClose={() => setSilencing(false)}
              />
            )}
          </>
        )}
      </AlertState>
    </section>
  );
}
function Silences({
  ruleId,
  allowed,
  now,
  onChanged,
}: {
  ruleId: string;
  allowed: boolean;
  now: number;
  onChanged: () => Promise<unknown>;
}) {
  const { api } = useSession(),
    client = alertApi(api),
    silences = useReportPage("alert-silences:" + ruleId, (cursor, signal) =>
      client.silences(ruleId, cursor, signal),
    );
  const cache = useQueryClient();
  const [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  return (
    <section>
      <h3>Silence history</h3>
      <AlertState pending={silences.isPending} error={silences.error}>
        {silences.data && (
          <>
            {!silences.data.items.length && <p>No silence history.</p>}
            <ul>
              {silences.data.items.map((s) => {
                const active = !s.revoked_at && Date.parse(s.ends_at) > now;
                return (
                  <li key={s.id}>
                    <strong>
                      {s.revoked_at
                        ? "Revoked silence"
                        : active
                          ? "Active silence"
                          : "Expired silence"}
                    </strong>
                    <p>
                      {s.reason} · until {s.ends_at}
                    </p>
                    {active && (
                      <button
                        disabled={!allowed || busy}
                        onClick={async () => {
                          setBusy(true);
                          setError("");
                          try {
                            await client.revoke(s.id);
                            await cache.invalidateQueries({
                              queryKey: ["alert-silences:" + ruleId],
                            });
                            await onChanged();
                          } catch (e) {
                            setError((e as Error).message);
                          } finally {
                            setBusy(false);
                          }
                        }}
                      >
                        Revoke silence
                      </button>
                    )}
                  </li>
                );
              })}
            </ul>
          </>
        )}
      </AlertState>
      {error && <p role="alert">{error}</p>}
      <ReportPagination label="silences" navigation={silences.navigation} />
    </section>
  );
}
