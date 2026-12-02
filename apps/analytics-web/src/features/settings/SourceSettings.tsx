import { useState } from "react";
import {
  Panel,
  ReasonInput,
  RequestState,
  Result,
  useRead,
  useWrite,
  type S,
} from "../operations/ConsoleShared";
const days = [
  "Monday",
  "Tuesday",
  "Wednesday",
  "Thursday",
  "Friday",
  "Saturday",
  "Sunday",
];
function SourceEditor({
  source,
  admin,
}: {
  source: S["SourceSetting"];
  admin: boolean;
}) {
  const action = useWrite(),
    schedule = source.expected_schedule;
  const [intervals, setIntervals] = useState<S["SourceInterval"][]>(
    schedule?.intervals || [],
  );
  function edit(i: number, key: keyof S["SourceInterval"], v: number) {
    setIntervals((items) =>
      items.map((item, n) => (i === n ? { ...item, [key]: v } : item)),
    );
  }
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        const d = new FormData(event.currentTarget);
        action.mutate({
          method: "PUT",
          path: "/settings/sources/" + encodeURIComponent(source.source_id),
          body: {
            version: source.version,
            expected_schedule: {
              timezone: d.get("timezone"),
              paused: d.has("paused"),
              intervals,
            },
            freshness_threshold: Number(d.get("threshold")),
            reason: d.get("reason"),
          },
        });
      }}
    >
      <p>
        {source.version
          ? schedule
            ? "Configured expectation"
            : "Stored expectation is invalid"
          : "No saved expectation"}{" "}
        · version {source.version}
      </p>
      <fieldset disabled={!admin || action.isPending}>
        <legend>Expected activity</legend>
        <label>
          Expectation timezone
          <input
            name="timezone"
            required
            defaultValue={schedule?.timezone || "UTC"}
          />
        </label>
        <label>
          Freshness threshold (seconds)
          <input
            type="number"
            name="threshold"
            required
            min={1}
            max={31536000}
            defaultValue={source.freshness_threshold ?? ""}
          />
        </label>
        <label>
          <input
            type="checkbox"
            name="paused"
            defaultChecked={schedule?.paused}
          />
          Pause expected activity
        </label>
        <p>
          With no intervals, an active source is always expected. Split
          overnight windows across two days.
        </p>
        {intervals.map((v, i) => (
          <div className="console-row" key={i}>
            <label>
              Day
              <select
                value={v.weekday}
                onChange={(e) => edit(i, "weekday", Number(e.target.value))}
              >
                {days.map((day, n) => (
                  <option key={day} value={n}>
                    {day}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Start minute
              <input
                type="number"
                min={0}
                max={1439}
                required
                value={v.start_minute}
                onChange={(e) =>
                  edit(i, "start_minute", Number(e.target.value))
                }
              />
            </label>
            <label>
              End minute
              <input
                type="number"
                min={v.start_minute + 1}
                max={1440}
                required
                value={v.end_minute}
                onChange={(e) => edit(i, "end_minute", Number(e.target.value))}
              />
            </label>
            <button
              type="button"
              onClick={() => setIntervals(intervals.filter((_, n) => n !== i))}
            >
              Remove interval
            </button>
          </div>
        ))}
        <button
          type="button"
          disabled={intervals.length >= 28}
          onClick={() =>
            setIntervals([
              ...intervals,
              { weekday: 0, start_minute: 540, end_minute: 1020 },
            ])
          }
        >
          Add interval
        </button>
        <ReasonInput />
        <button>Save source expectation</button>
      </fieldset>
      <Result action={action} />
    </form>
  );
}
export function SourceSettings({ admin }: { admin: boolean }) {
  const query = useRead<S["SourceSettings"]>("/settings/sources"),
    [id, setId] = useState("");
  const current =
    query.data?.items.find((i) => i.source_id === id) || query.data?.items[0];
  return (
    <Panel title="Source expectations">
      <p>
        Freshness monitoring uses these windows. Daily crawl launches have their
        own schedules in Operations.
      </p>
      <RequestState query={query} />
      {current ? (
        <>
          <label>
            Source
            <select
              value={current.source_id}
              onChange={(e) => setId(e.target.value)}
            >
              {query.data?.items.map((i) => (
                <option key={i.source_id}>{i.source_id}</option>
              ))}
            </select>
          </label>
          <SourceEditor
            key={current.source_id + current.version}
            source={current}
            admin={admin}
          />
        </>
      ) : (
        query.data && <p>No configured sources.</p>
      )}
    </Panel>
  );
}
