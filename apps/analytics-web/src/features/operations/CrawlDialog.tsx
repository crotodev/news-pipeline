import { useState } from "react";
import { OperationsDrawer } from "./OperationsShared";
import { Result, useWrite, type S } from "./ConsoleShared";
const bounds = [
  ["max_runtime_seconds", "Maximum runtime (seconds)", 300, 3600],
  ["max_requests", "Maximum requests", 1000, 10000],
  ["concurrency", "Concurrency", 4, 16],
  ["depth_limit", "Depth limit", 3, 10],
  ["download_timeout_seconds", "Download timeout (seconds)", 15, 60],
] as const;
export function CrawlDialog({
  capability,
  schedule,
  onClose,
}: {
  capability: S["CrawlCapability"];
  schedule: boolean;
  onClose: () => void;
}) {
  const action = useWrite(),
    [draft, setDraft] = useState<S["CrawlPayload"] | S["CrawlSchedule"] | null>(
      null,
    );
  const [key, setKey] = useState("");
  return (
    <OperationsDrawer
      title={schedule ? "Schedule crawl" : "Launch crawl"}
      onClose={onClose}
    >
      {draft ? (
        <>
          <h3>Confirm {schedule ? "daily schedule" : "crawl limits"}</h3>
          <dl>
            {Object.entries(draft).map(([k, v]) => (
              <div key={k}>
                <dt>{k.replaceAll("_", " ")}</dt>
                <dd>{String(v)}</dd>
              </div>
            ))}
          </dl>
          <button disabled={action.isPending} onClick={() => setDraft(null)}>
            Edit
          </button>
          <button
            disabled={action.isPending}
            onClick={() =>
              action.mutate(
                {
                  path: "/operations/crawls" + (schedule ? "/schedules" : ""),
                  body: draft,
                  key,
                },
                { onSuccess: onClose },
              )
            }
          >
            Confirm {schedule ? "schedule" : "crawl"}
          </button>
        </>
      ) : (
        <form
          onSubmit={(event) => {
            event.preventDefault();
            const data = new FormData(event.currentTarget);
            const payload: S["CrawlPayload"] = {
              spider: String(data.get("spider")) as S["CrawlPayload"]["spider"],
              max_runtime_seconds: Number(data.get("max_runtime_seconds")),
              max_requests: Number(data.get("max_requests")),
              concurrency: Number(data.get("concurrency")),
              depth_limit: Number(data.get("depth_limit")),
              download_timeout_seconds: Number(
                data.get("download_timeout_seconds"),
              ),
            };
            setDraft(
              schedule
                ? {
                    ...payload,
                    timezone: String(data.get("timezone")),
                    hour: Number(data.get("hour")),
                    minute: Number(data.get("minute")),
                  }
                : payload,
            );
            setKey(crypto.randomUUID());
          }}
        >
          <label>
            Registered spider
            <select name="spider">
              {capability.available_spiders.map((s) => (
                <option key={s}>{s}</option>
              ))}
            </select>
          </label>
          {bounds.map(([key, label, initial, max]) => (
            <label key={key}>
              {label}
              <input
                type="number"
                name={key}
                min={1}
                max={max}
                defaultValue={initial}
                required
              />
            </label>
          ))}
          {schedule && (
            <>
              <label>
                Launch timezone
                <input
                  name="timezone"
                  defaultValue="UTC"
                  required
                  maxLength={100}
                />
              </label>
              <label>
                Hour
                <input
                  name="hour"
                  type="number"
                  min={0}
                  max={23}
                  defaultValue={9}
                  required
                />
              </label>
              <label>
                Minute
                <input
                  name="minute"
                  type="number"
                  min={0}
                  max={59}
                  defaultValue={0}
                  required
                />
              </label>
            </>
          )}
          <button disabled={!capability.available_spiders.length}>
            Review {schedule ? "schedule" : "crawl"}
          </button>
        </form>
      )}
      <Result action={action} />
    </OperationsDrawer>
  );
}
