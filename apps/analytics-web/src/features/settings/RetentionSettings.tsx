import {
  Panel,
  ReasonInput,
  RequestState,
  Result,
  usePaged,
  useRead,
  useWrite,
  type S,
} from "../operations/ConsoleShared";
export function RetentionSettings({ admin }: { admin: boolean }) {
  const query = useRead<S["PolicyResponse"]>("/settings/retention"),
    history = usePaged<S["SnapshotHistory"]>("/retention/snapshots"),
    action = useWrite();
  const view = query.data,
    p = view?.policy;
  return (
    <>
      <Panel title="Byte retention">
        <RequestState query={query} />
        {view && p && (
          <>
            <p>
              Effective policy · {view.source} · version {view.version}
            </p>
            <dl>
              <div>
                <dt>Raw receipt payloads</dt>
                <dd>
                  {p.raw_payload === "enabled"
                    ? "Expire after " + p.raw_payload_days + " days"
                    : "Expiry disabled"}
                </dd>
              </div>
              <div>
                <dt>Artifact byte expiry</dt>
                <dd>{p.artifacts}</dd>
              </div>
              <div>
                <dt>Maximum rows per chunk</dt>
                <dd>{p.chunk_rows}</dd>
              </div>
            </dl>
            <p>{p.retained}</p>
            <p>
              Article detail expiry is blocked until all queries have aggregate
              coverage. Operational events are retained as explanatory evidence.
            </p>
            <form
              key={view.version}
              onSubmit={(event) => {
                event.preventDefault();
                const data = new FormData(event.currentTarget);
                const days = data.get("days");
                action.mutate({
                  path: "/settings/retention",
                  method: "PUT",
                  body: {
                    version: view.version,
                    raw_payload_days: days ? Number(days) : null,
                    artifacts: data.has("artifacts"),
                    reason: data.get("reason"),
                  },
                });
              }}
            >
              <fieldset disabled={!admin || action.isPending}>
                <legend>Edit byte expiry</legend>
                <label>
                  Raw payload age in days (blank disables)
                  <input
                    name="days"
                    type="number"
                    min={view.minimum_raw_payload_days ?? 1}
                    max={3650}
                    disabled={view.minimum_raw_payload_days == null}
                    defaultValue={p.raw_payload_days ?? ""}
                  />
                </label>
                {view.minimum_raw_payload_days == null && (
                  <p>Startup configuration disables raw payload expiry.</p>
                )}
                <label>
                  <input
                    type="checkbox"
                    name="artifacts"
                    disabled={!view.artifact_expiry_permitted}
                    defaultChecked={p.artifacts === "enabled"}
                  />
                  Expire eligible artifact bytes
                </label>
                <ReasonInput />
                <button>Save retention policy</button>
              </fieldset>
            </form>
            <Result action={action} />
          </>
        )}
      </Panel>
      <Panel title="Retained count snapshots">
        <RequestState query={history.query} />
        {history.query.data && (
          <>
            <p>
              Daily receipt and revision counts use received time. Coverage
              applies to the database snapshot.
            </p>
            {history.query.data.items.length ? (
              history.query.data.items.map((s) => (
                <article key={s.time_bucket + s.grain}>
                  <strong>
                    {s.grain} · {s.counts.article_count} articles
                  </strong>
                  <p>
                    {s.time_bucket} – {s.window_end} · Complete through{" "}
                    {s.coverage.complete_through} · Expiry cutoff{" "}
                    {s.coverage.expiry_cutoff}
                  </p>
                  <p>
                    {s.definition_version} · As of {s.coverage.as_of} · Source
                    watermark {s.source_watermark}
                  </p>
                </article>
              ))
            ) : (
              <p>No retained count snapshots.</p>
            )}
            {history.controls}
          </>
        )}
      </Panel>
    </>
  );
}
