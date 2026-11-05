import { useQuery } from "@tanstack/react-query";
import { useSession } from "../../app/providers";
import { queryKeys } from "../../lib/queryKeys";
import {
  EventsTable,
  Instant,
  OperationsDrawer,
  QueryState,
  Status,
} from "../operations/OperationsShared";
import { Annotations } from "../workspace/Annotations";
export function RunDrawer({
  id,
  zone,
  search,
  onClose,
}: {
  id: string;
  zone: string;
  search: string;
  onClose: () => void;
}) {
  const { api } = useSession(),
    query = useQuery({
      queryKey: queryKeys.run(id),
      queryFn: ({ signal }) => api.run(id, signal),
      staleTime: 0,
    }),
    item = query.data?.item;
  return (
    <OperationsDrawer title={"Source run " + id} onClose={onClose}>
      <QueryState query={query} zone={zone}>
        {item && (
          <>
            <p className="eyebrow">{item.source ?? "UNKNOWN SOURCE"}</p>
            <Status value={item.state} />
            <dl className="ops-facts">
              <div>
                <dt>Observed outcome</dt>
                <dd>{item.observed_status}</dd>
              </div>
              <div>
                <dt>Started</dt>
                <dd>
                  <Instant value={item.started_at} zone={zone} />
                </dd>
              </div>
              <div>
                <dt>Finished</dt>
                <dd>
                  <Instant value={item.finished_at} zone={zone} />
                </dd>
              </div>
              <div>
                <dt>Last activity</dt>
                <dd>
                  <Instant value={item.last_activity_at} zone={zone} />
                </dd>
              </div>
              <div>
                <dt>Expected interval</dt>
                <dd>
                  {item.expectations.expected_interval_s
                    ? item.expectations.expected_interval_s + " seconds"
                    : "Unconfigured"}
                </dd>
              </div>
              <div>
                <dt>Heartbeat timeout</dt>
                <dd>
                  {item.expectations.heartbeat_timeout_s
                    ? item.expectations.heartbeat_timeout_s + " seconds"
                    : "Unconfigured"}
                </dd>
              </div>
              <div>
                <dt>Heartbeat expired</dt>
                <dd>
                  {item.heartbeat_expired === null
                    ? "Unknown"
                    : String(item.heartbeat_expired)}
                </dd>
              </div>
            </dl>
            <h3>Observed counters</h3>
            <dl className="ops-facts">
              {Object.entries(item.counters).map(([key, value]) => (
                <div key={key}>
                  <dt>{key}</dt>
                  <dd>
                    {typeof value === "object" ? JSON.stringify(value) : value}
                  </dd>
                </div>
              ))}
            </dl>
            <Annotations
              key={id}
              target={{ target_type: "run", target_id: id }}
            />
            <h3>Correlated events · latest 50</h3>
            <EventsTable
              items={item.events ?? []}
              zone={zone}
              search={search}
            />
          </>
        )}
      </QueryState>
    </OperationsDrawer>
  );
}
