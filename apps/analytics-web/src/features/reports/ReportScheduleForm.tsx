import { useState, type ReactNode } from "react";
import { useSession } from "../../app/providers";
import type { Report } from "./reportsApi";
export function ReportScheduleForm({
  reports,
  pages,
  onSaved,
}: {
  reports: Report[];
  pages: ReactNode;
  onSaved: () => void;
}) {
  const { api, identity } = useSession(),
    [report, setReport] = useState<Report | null>(null),
    [zone, setZone] = useState(identity?.timezone ?? "UTC"),
    [time, setTime] = useState("09:00"),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  async function save() {
    setError("");
    setBusy(true);
    try {
      new Intl.DateTimeFormat("en", { timeZone: zone });
      const [hour, minute] = time.split(":").map(Number);
      await api.request("/schedules", {
        method: "POST",
        body: JSON.stringify({
          report_id: report?.id,
          timezone: zone,
          hour,
          minute,
        }),
      });
      onSaved();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        void save();
      }}
      className="report-form"
    >
      <h2>Schedule a report</h2>
      <label>
        Report
        <select
          value={report?.id ?? ""}
          onChange={(e) =>
            setReport(
              reports.find((item) => item.id === e.target.value) ?? null,
            )
          }
          required
        >
          <option value="">Choose report</option>
          {report && !reports.some((item) => item.id === report.id) && (
            <option value={report.id}>{report.title}</option>
          )}
          {reports.map((r) => (
            <option key={r.id} value={r.id}>
              {r.title}
            </option>
          ))}
        </select>
      </label>
      {pages}
      <label>
        IANA timezone
        <input
          value={zone}
          required
          onChange={(e) => setZone(e.target.value)}
          placeholder="America/New_York"
        />
      </label>
      <label>
        Daily local time
        <input
          type="time"
          required
          value={time}
          onChange={(e) => setTime(e.target.value)}
        />
      </label>
      <p>
        Skip nonexistent times. Run ambiguous times once at the first
        occurrence. After downtime, run only the latest due occurrence. External
        delivery is disabled.
      </p>
      <button
        disabled={busy || !report || !identity?.permissions.includes("analyze")}
      >
        Save schedule
      </button>
      {error && <p role="alert">{error}</p>}
    </form>
  );
}
