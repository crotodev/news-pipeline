import { useState } from "react";
import { DataState } from "../../components/DataState";
import { useOperations } from "../operations/useOperations";
import {
  EventsTable,
  LiveHeader,
  Pages,
  QueryState,
} from "../operations/OperationsShared";
export function EventsPage() {
  const ops = useOperations("events"),
    data = ops.query.data,
    [draft, setDraft] = useState(ops.filters.q || "");
  return (
    <section className="ops-page">
      <LiveHeader
        title="Events"
        paused={ops.paused}
        onPause={() => ops.setPaused(!ops.paused)}
        visible={ops.visible}
        asOf={data?.as_of}
        zone={ops.zone}
      />
      <form
        className="ops-filters"
        onSubmit={(event) => {
          event.preventDefault();
          ops.update({ q: draft });
        }}
      >
        <label>
          Search structured events
          <input
            value={draft}
            maxLength={200}
            onChange={(event) => setDraft(event.target.value)}
            placeholder="Event kind, service, event or run ID"
          />
        </label>
        <label>
          Severity
          <select
            value={ops.filters.severity || ""}
            onChange={(event) => ops.update({ severity: event.target.value })}
          >
            <option value="">All severities</option>
            {["debug", "info", "warning", "error", "critical"].map((value) => (
              <option key={value}>{value}</option>
            ))}
          </select>
        </label>
        <button type="submit">Apply search</button>
      </form>
      {(ops.filters.run_id ||
        ops.filters.checkpoint_generation ||
        ops.filters.batch_id != null) && (
        <div className="ops-correlation">
          <span>
            Correlation: {ops.filters.run_id || "all runs"} /{" "}
            {ops.filters.checkpoint_generation || "all generations"} / batch{" "}
            {ops.filters.batch_id ?? "any"}
          </span>
          <button
            onClick={() =>
              ops.update({
                run_id: null,
                checkpoint_generation: null,
                batch_id: null,
              })
            }
          >
            Clear correlation
          </button>
        </div>
      )}
      <p className="ops-intro">
        Bounded structured previews. Raw article bodies and exception messages
        are excluded from routine event views.
      </p>
      <QueryState query={ops.query} error={ops.error} zone={ops.zone}>
        {data && (
          <>
            {data.items.length ? (
              <EventsTable
                items={data.items}
                zone={ops.zone}
                search={ops.params.toString()}
              />
            ) : (
              <DataState state="empty" observedAt={data.observed_at} />
            )}
            <Pages
              cursor={data.next_cursor}
              hasCursor={!!ops.filters.cursor}
              onNext={ops.next}
              onFirst={() => ops.update({ cursor: null })}
            />
          </>
        )}
      </QueryState>
    </section>
  );
}
