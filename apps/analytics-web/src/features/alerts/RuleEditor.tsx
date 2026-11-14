import { useEffect, useRef, useState } from "react";
import { useSession } from "../../app/providers";
import {
  alertApi,
  emptyFilters,
  type Rule,
  type RuleSpec,
  type S,
} from "./alertsApi";
import { Evidence } from "./AlertShared";
const initial: RuleSpec = {
  title: "",
  severity: "warning",
  signal: { kind: "operational", metric: "model_availability" },
  direction: "below",
  threshold: 0.5,
  recovery_threshold: 1,
  window_seconds: 300,
  persistence_seconds: 60,
  minimum_samples: 1,
  no_data_policy: "hold",
  enabled: true,
  destinations: [],
};
export function RuleEditor({
  catalog,
  rule,
  onSaved,
  onClose,
}: {
  catalog: S["AlertCatalog"];
  rule?: Rule;
  onSaved: () => void;
  onClose: () => void;
}) {
  const { api, identity } = useSession(),
    client = alertApi(api);
  const [draft, setDraft] = useState<RuleSpec>(() =>
      structuredClone(rule?.spec ?? initial),
    ),
    [base, setBase] = useState(rule);
  const [preview, setPreview] = useState<S["Evaluation"] | null>(null),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false),
    [operation, setOperation] = useState<"preview" | "save" | "reload" | null>(
      null,
    );
  const generation = useRef(0),
    abort = useRef<AbortController | null>(null);
  useEffect(
    () => () => {
      generation.current++;
      abort.current?.abort();
    },
    [],
  );
  const allowed =
    !!identity?.permissions.includes("operate") &&
    (!base ||
      base.owner_id === identity.user.id ||
      identity.user.role === "admin");
  const def =
    draft.signal.kind === "operational"
      ? catalog.operational.find((x) => x.id === draft.signal.metric)
      : catalog.analytics.find((x) => x.id === draft.signal.metric);
  const analytical = draft.signal.kind === "analytics" ? draft.signal : null,
    analyticDef = analytical
      ? catalog.analytics.find((x) => x.id === analytical.metric)
      : null;
  const ratio =
    draft.signal.metric === "model_availability" ||
    (analytical && analytical.metric !== "count");
  const invalid = !draft.title.trim()
    ? "A title is required."
    : !def
      ? "Select an available catalog signal."
      : (draft.direction === "above" &&
            draft.recovery_threshold > draft.threshold) ||
          (draft.direction === "below" &&
            draft.recovery_threshold < draft.threshold)
        ? "Recovery threshold must follow the selected direction."
        : ratio && Math.max(draft.threshold, draft.recovery_threshold) > 1
          ? "Ratio thresholds must be between 0 and 1."
          : [draft.threshold, draft.recovery_threshold].some(
                (x) => !Number.isFinite(x) || x < 0,
              )
            ? "Thresholds must be finite and nonnegative."
            : !Number.isInteger(draft.window_seconds) ||
                draft.window_seconds < 30 ||
                draft.window_seconds > (analytical ? 86400 : 21600)
              ? "Choose a valid rolling window."
              : !Number.isInteger(draft.persistence_seconds) ||
                  draft.persistence_seconds < 0 ||
                  draft.persistence_seconds > 86400
                ? "Persistence must be 0–86400 seconds."
                : !Number.isInteger(draft.minimum_samples) ||
                    draft.minimum_samples < 1 ||
                    draft.minimum_samples >
                      (analytical
                        ? 1000000
                        : Math.floor(draft.window_seconds / 30) + 1)
                  ? "Choose a valid minimum sample count."
                  : draft.signal.kind === "operational" &&
                      draft.signal.metric === "source_freshness" &&
                      !draft.signal.source
                    ? "Select a source."
                    : analyticDef?.requires_label && !analytical?.label?.trim()
                      ? "A label is required."
                      : analyticDef?.fields.length && !analytical?.field
                        ? "Select a catalog field."
                        : "";
  function change(next: RuleSpec) {
    generation.current++;
    abort.current?.abort();
    setBusy(false);
    setPreview(null);
    setDraft(next);
  }
  async function run(kind: "preview" | "save" | "reload") {
    const current = ++generation.current;
    abort.current?.abort();
    abort.current = new AbortController();
    setBusy(true);
    setOperation(kind);
    setError("");
    try {
      if (kind === "preview") {
        const result = await client.preview(draft, abort.current.signal);
        if (generation.current === current) setPreview(result.evaluation);
      } else if (kind === "reload" && base) {
        const result = await client.rule(base.id, abort.current.signal);
        if (generation.current === current) {
          setBase(result.item);
          setError(
            "Current version loaded. Your draft is preserved; saving will apply it to this version.",
          );
        }
      } else {
        const result = await client.save(draft, base);
        if (generation.current === current) {
          setBase(result.item);
          onSaved();
          setError(
            "Rule saved. Existing incidents retain their original triggering rule.",
          );
        }
      }
    } catch (e) {
      if (generation.current === current) setError((e as Error).message);
    } finally {
      if (generation.current === current) setBusy(false);
    }
  }
  const number = (
    key:
      | "threshold"
      | "recovery_threshold"
      | "window_seconds"
      | "persistence_seconds"
      | "minimum_samples",
    label: string,
  ) => (
    <label>
      {label}
      <input
        type="number"
        step={key.includes("threshold") ? "any" : 1}
        value={Number.isFinite(draft[key]) ? draft[key] : ""}
        onChange={(e) => change({ ...draft, [key]: e.target.valueAsNumber })}
      />
    </label>
  );
  return (
    <section className="alert-panel" aria-label="Rule editor">
      <div className="alert-section-heading">
        <h2>
          {base
            ? `Edit rule · current version ${base.version}`
            : "New alert rule"}
        </h2>
        <button onClick={onClose} disabled={busy}>
          Close editor
        </button>
      </div>
      <p>
        Rolling evidence every {catalog.cadence_seconds}s. Preview returns the
        effective observed window; scheduled evaluation time may be later.
      </p>
      {!allowed && (
        <p role="status">
          Operator permission and rule ownership or administrator role required
          to edit.
        </p>
      )}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (!invalid && allowed) void run("save");
        }}
      >
        <fieldset
          className="alert-rule-fields"
          disabled={busy && operation !== "preview"}
        >
          <legend>Rule configuration</legend>
          <div className="alert-form-grid">
            <label>
              Rule title
              <input
                required
                maxLength={128}
                value={draft.title}
                onChange={(e) => change({ ...draft, title: e.target.value })}
              />
            </label>
            <label>
              Signal
              <select
                value={draft.signal.kind + ":" + draft.signal.metric}
                onChange={(e) => {
                  const [kind, metric] = e.target.value.split(":");
                  change({
                    ...draft,
                    signal:
                      kind === "operational"
                        ? {
                            kind,
                            metric: metric as S["OperationalSignal"]["metric"],
                            ...(metric === "source_freshness"
                              ? { source: catalog.sources[0] }
                              : {}),
                          }
                        : {
                            kind: "analytics",
                            metric: metric as S["AnalyticsSignal"]["metric"],
                            filters: { ...emptyFilters },
                          },
                  });
                }}
              >
                <optgroup label="Pipeline signals">
                  {catalog.operational.map((x) => (
                    <option key={x.id} value={"operational:" + x.id}>
                      {x.id} · {x.unit}
                    </option>
                  ))}
                </optgroup>
                <optgroup label="Analytical signals">
                  {catalog.analytics.map((x) => (
                    <option key={x.id} value={"analytics:" + x.id}>
                      {x.id} · {x.unit}
                    </option>
                  ))}
                </optgroup>
              </select>
            </label>
            <label>
              Direction
              <select
                value={draft.direction}
                onChange={(e) =>
                  change({
                    ...draft,
                    direction: e.target.value as RuleSpec["direction"],
                  })
                }
              >
                <option value="above">Above</option>
                <option value="below">Below</option>
              </select>
            </label>
            {number(
              "threshold",
              `Firing threshold (${def?.unit ?? "unknown unit"})`,
            )}
            {number(
              "recovery_threshold",
              `Recovery threshold (${def?.unit ?? "unknown unit"})`,
            )}
            {number("window_seconds", "Rolling window (seconds)")}
            {number("persistence_seconds", "Persistence (seconds)")}
            {number("minimum_samples", "Minimum samples")}
            <label>
              No-data policy
              <select
                value={draft.no_data_policy}
                onChange={(e) =>
                  change({
                    ...draft,
                    no_data_policy: e.target
                      .value as RuleSpec["no_data_policy"],
                  })
                }
              >
                <option value="hold">Hold · unknown is not recovery</option>
                <option value="fire">Fire · explicit no-data incident</option>
              </select>
            </label>
            <label>
              Severity
              <select
                value={draft.severity}
                onChange={(e) =>
                  change({
                    ...draft,
                    severity: e.target.value as RuleSpec["severity"],
                  })
                }
              >
                {["info", "warning", "error", "critical"].map((x) => (
                  <option key={x}>{x}</option>
                ))}
              </select>
            </label>
            {draft.signal.kind === "operational" &&
              draft.signal.metric === "source_freshness" && (
                <label>
                  Source
                  <select
                    value={draft.signal.source ?? ""}
                    onChange={(e) =>
                      change({
                        ...draft,
                        signal: {
                          kind: "operational",
                          metric: "source_freshness",
                          source: e.target.value,
                        },
                      })
                    }
                  >
                    <option value="">Choose source</option>
                    {catalog.sources.map((x) => (
                      <option key={x}>{x}</option>
                    ))}
                  </select>
                </label>
              )}
            {analytical && (
              <>
                <label>
                  Grain
                  <select
                    value={analytical.filters?.grain ?? "latest_article"}
                    onChange={(e) =>
                      change({
                        ...draft,
                        signal: {
                          ...analytical,
                          filters: {
                            ...emptyFilters,
                            ...analytical.filters,
                            grain: e.target
                              .value as S["ArticleFilters"]["grain"],
                          },
                        },
                      })
                    }
                  >
                    {["latest_article", "revision", "receipt"].map((x) => (
                      <option key={x}>{x}</option>
                    ))}
                  </select>
                </label>
                <label>
                  Time basis
                  <select
                    value={analytical.filters?.time_basis ?? "scraped"}
                    onChange={(e) =>
                      change({
                        ...draft,
                        signal: {
                          ...analytical,
                          filters: {
                            ...emptyFilters,
                            ...analytical.filters,
                            time_basis: e.target
                              .value as S["ArticleFilters"]["time_basis"],
                          },
                        },
                      })
                    }
                  >
                    {["scraped", "published", "received"].map((x) => (
                      <option key={x}>{x}</option>
                    ))}
                  </select>
                </label>
                <label>
                  Model version IDs (comma separated)
                  <input
                    value={
                      analytical.filters?.model_version_ids?.join(",") ?? ""
                    }
                    onChange={(e) =>
                      change({
                        ...draft,
                        signal: {
                          ...analytical,
                          filters: {
                            ...emptyFilters,
                            ...analytical.filters,
                            model_version_ids: e.target.value
                              .split(",")
                              .map((x) => x.trim())
                              .filter(Boolean),
                          },
                        },
                      })
                    }
                  />
                </label>
                <label>
                  Source filter
                  <select
                    value={analytical.filters?.sources?.[0] ?? ""}
                    onChange={(e) =>
                      change({
                        ...draft,
                        signal: {
                          ...analytical,
                          filters: {
                            ...emptyFilters,
                            ...analytical.filters,
                            sources: e.target.value ? [e.target.value] : [],
                          },
                        },
                      })
                    }
                  >
                    <option value="">All sources</option>
                    {catalog.sources.map((x) => (
                      <option key={x}>{x}</option>
                    ))}
                  </select>
                </label>
                {!!analyticDef?.fields.length && (
                  <label>
                    Field
                    <select
                      value={analytical.field ?? ""}
                      onChange={(e) =>
                        change({
                          ...draft,
                          signal: {
                            ...analytical,
                            field: e.target
                              .value as S["AnalyticsSignal"]["field"],
                          },
                        })
                      }
                    >
                      <option value="">Choose field</option>
                      {analyticDef.fields.map((x) => (
                        <option key={x}>{x}</option>
                      ))}
                    </select>
                  </label>
                )}
                {analyticDef?.requires_label && (
                  <label>
                    Label
                    <input
                      maxLength={128}
                      value={analytical.label ?? ""}
                      onChange={(e) =>
                        change({
                          ...draft,
                          signal: { ...analytical, label: e.target.value },
                        })
                      }
                    />
                  </label>
                )}
              </>
            )}
          </div>
          <p>
            {def && ("definition" in def ? def.definition : def.denominator)}
            {ratio && " · ratios use 0–1"}
          </p>
          {catalog.sources_truncated && (
            <p role="status">
              Source catalog is truncated; only returned sources are selectable.
            </p>
          )}
          <label className="alert-check">
            <input
              type="checkbox"
              checked={draft.enabled}
              onChange={(e) => change({ ...draft, enabled: e.target.checked })}
            />
            Rule enabled
          </label>
          <fieldset>
            <legend>Notification destinations</legend>
            {!catalog.destinations.length && (
              <p>
                No destinations configured. Incidents still record evidence.
              </p>
            )}
            {catalog.destinations.map((x) => (
              <label key={x} className="alert-check">
                <input
                  type="checkbox"
                  checked={draft.destinations?.includes(x) ?? false}
                  onChange={(e) =>
                    change({
                      ...draft,
                      destinations: e.target.checked
                        ? [...(draft.destinations ?? []), x]
                        : draft.destinations?.filter((d) => d !== x),
                    })
                  }
                />
                {x}
              </label>
            ))}
          </fieldset>
        </fieldset>
        {busy && (
          <p role="status">
            {operation === "preview"
              ? "Previewing current evidence…"
              : "Saving or loading current rule version…"}
          </p>
        )}
        {invalid && <p role="status">{invalid}</p>}
        {error && <p role="alert">{error}</p>}
        <div className="alert-actions">
          <button
            type="button"
            disabled={busy || !allowed || !!invalid}
            onClick={() => void run("preview")}
          >
            Preview rule
          </button>
          <button disabled={busy || !allowed || !!invalid}>Save rule</button>
          {base && (
            <button
              type="button"
              disabled={busy}
              onClick={() => void run("reload")}
            >
              Load current version, keep draft
            </button>
          )}
        </div>
      </form>
      {preview && (
        <section aria-label="Rule preview">
          <h3>Preview · {preview.state}</h3>
          <p>Scheduled evaluation: {preview.evaluated_at}</p>
          <Evidence value={preview.evidence} />
        </section>
      )}
    </section>
  );
}
