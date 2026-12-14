import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useSession } from "../../app/providers";
import {
  Panel,
  RequestState,
  Result,
  useRead,
  usePaged,
  useWrite,
  type S,
} from "../operations/ConsoleShared";
import { AuditPage } from "./AuditPage";
import { IntegrationSettings } from "./IntegrationSettings";
import { RetentionSettings } from "./RetentionSettings";
import { SourceSettings } from "./SourceSettings";
import { UserSettings } from "./UserSettings";
import "../operations/console.css";
function Preferences() {
  const query = useRead<S["Preferences"]>("/settings/preferences"),
    action = useWrite(),
    { reload, identity } = useSession();
  const [theme, setTheme] = useState("system");
  useEffect(() => {
    setTheme(identity?.theme || query.data?.theme || "system");
  }, [identity?.theme, query.data?.theme]);
  return (
    <Panel title="Display preferences">
      <RequestState query={query} />
      {query.data && (
        <form
          onSubmit={(event) => {
            event.preventDefault();
            const d = new FormData(event.currentTarget);
            action.mutate(
              {
                method: "PUT",
                path: "/settings/preferences",
                body: Object.fromEntries(d),
              },
              { onSuccess: () => void reload() },
            );
          }}
        >
          <label>
            Display timezone
            <input
              name="timezone"
              defaultValue={query.data.timezone}
              maxLength={100}
              required
            />
          </label>
          <label>
            Preferred theme
            <select
              name="theme"
              value={theme}
              onChange={(event) => setTheme(event.target.value)}
            >
              {["system", "light", "dark"].map((v) => (
                <option key={v}>{v}</option>
              ))}
            </select>
          </label>
          <label>
            Table density
            <select name="density" defaultValue={query.data.density}>
              <option>comfortable</option>
              <option>compact</option>
            </select>
          </label>
          <button disabled={action.isPending}>Save preferences</button>
        </form>
      )}
      <Result action={action} />
    </Panel>
  );
}
export function StorageSettings() {
  const { query, controls } = usePaged<S["StoragePage"]>(
    "/storage",
    true,
    true,
  );
  return (
    <Panel title="Storage and diagnostics">
      <RequestState query={query} />
      {query.data && (
        <>
          <p>Refreshed {query.data.as_of}</p>
          <div className="ops-table-wrap">
            <table className="ops-table">
              <thead>
                <tr>
                  <th>Resource</th>
                  <th>Measurement</th>
                  <th>Reachability</th>
                  <th>Observation</th>
                </tr>
              </thead>
              <tbody>
                {query.data.items.map((i) => (
                  <tr key={i.id}>
                    <td>{i.name}</td>
                    <td>
                      {i.value == null
                        ? i.state
                        : i.value.toLocaleString() + " " + i.unit}
                      {i.detail && <p>{i.detail}</p>}
                    </td>
                    <td>{i.reachability || "Unknown"}</td>
                    <td>{i.observed_at || "No observation"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {controls}
        </>
      )}
    </Panel>
  );
}
export function SettingsPage() {
  const [params] = useSearchParams(),
    tab = params.get("tab") || "preferences",
    { identity } = useSession(),
    admin = !!identity?.permissions.includes("admin");
  const panels: Record<string, React.ReactNode> = {
    preferences: <Preferences />,
    sources: <SourceSettings admin={admin} />,
    retention: <RetentionSettings admin={admin} />,
    storage: <StorageSettings />,
    integrations: <IntegrationSettings admin={admin} />,
    ...(admin ? { users: <UserSettings />, audit: <AuditPage /> } : {}),
  };
  return (
    <section className="ops-console">
      <header className="page-heading">
        <h1 id="page-title" tabIndex={-1}>
          Settings
        </h1>
      </header>
      <nav aria-label="Settings sections" className="console-tabs">
        {Object.keys(panels).map((key) => (
          <Link
            key={key}
            aria-current={key === tab ? "page" : undefined}
            to={"/settings?tab=" + key}
          >
            {key[0].toUpperCase() + key.slice(1)}
          </Link>
        ))}
      </nav>
      {panels[tab] || <p>This section is unavailable for your account.</p>}
    </section>
  );
}
