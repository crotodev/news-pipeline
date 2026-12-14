import { useEffect, useRef, useState } from "react";
import {
  NavLink,
  Outlet,
  useLocation,
  useSearchParams,
} from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { useSession } from "../app/providers";
import { queryKeys } from "../lib/queryKeys";
import {
  readFilters,
  resolveWindow,
  formatInstant,
  navigationSearch,
} from "../lib/filters";
import { DataState } from "./DataState";
export const sections = [
  {
    path: "reports",
    label: "Reports",
    description: "Reproducible exports, stored reports, and daily schedules.",
  },
  {
    path: "overview",
    label: "Overview",
    description: "A clear view of your pipeline, from ingestion to insight.",
  },
  {
    path: "explore",
    label: "Explore",
    description: "Read the articles behind the signal.",
  },
  {
    path: "dashboards",
    label: "Dashboards",
    description: "Shared perspectives, saved for your team.",
  },
  {
    path: "sources",
    label: "Sources",
    description: "Understand the publishers feeding your pipeline.",
  },
  {
    path: "streaming",
    label: "Streaming",
    description: "Follow the movement of events through the pipeline.",
  },
  {
    path: "models",
    label: "Models",
    description: "Inspect model versions and training history.",
  },
  {
    path: "quality",
    label: "Quality",
    description: "Understand the reliability of your observations.",
  },
  {
    path: "events",
    label: "Events",
    description: "Trace operational changes and their context.",
  },
  {
    path: "alerts",
    label: "Alerts",
    description: "Focus attention where it is needed.",
  },
  {
    path: "operations",
    label: "Operations",
    description: "Inspect pipeline operations and recovery.",
  },
  {
    path: "settings",
    label: "Settings",
    description: "Workspace preferences, access, and storage health.",
  },
] as const;
type Section = (typeof sections)[number];
type Theme = "light" | "dark" | "system";
function savedTheme(): Theme {
  try {
    const value = localStorage.getItem("analytics-theme");
    if (value === "dark" || value === "light") return value;
  } catch {}
  return "system";
}
export function AppShell() {
  const { identity, api, signedOut, reload } = useSession(),
    location = useLocation();
  const [params, setParams] = useSearchParams(),
    [theme, setTheme] = useState<Theme>(savedTheme),
    [menu, setMenu] = useState(false),
    [logoutError, setLogoutError] = useState("");
  const [themeError, setThemeError] = useState("");
  useEffect(() => {
    if (
      identity?.theme &&
      ["system", "dark", "light"].includes(identity.theme)
    ) {
      setTheme(identity.theme as Theme);
    }
    document.documentElement.dataset.density =
      identity?.density || "comfortable";
  }, [identity]);
  async function changeTheme(value: Theme) {
    setTheme(value);
    setThemeError("");
    try {
      await api.request("/settings/preferences/theme", {
        method: "PATCH",
        body: JSON.stringify({ theme: value }),
      });
      await reload(true);
    } catch {
      setThemeError(
        "Theme changed locally. Your account preference could not be saved.",
      );
    }
  }
  const previousPath = useRef(location.pathname);
  const filters = readFilters(params, location.pathname, identity?.timezone);
  const sourceValue = filters.sources.join(", ");
  const [sourceDraft, setSourceDraft] = useState(sourceValue);
  useEffect(() => setSourceDraft(sourceValue), [sourceValue]);
  const capabilities = useQuery({
    queryKey: queryKeys.capabilities,
    queryFn: ({ signal }) => api.capabilities(signal),
  });
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try {
      localStorage.setItem("analytics-theme", theme);
    } catch {}
  }, [theme]);
  useEffect(() => {
    if (previousPath.current !== location.pathname) {
      document.getElementById("page-title")?.focus();
      setMenu(false);
      previousPath.current = location.pathname;
    }
  }, [location.pathname]);
  function update(key: string, value: string) {
    const next = new URLSearchParams(params);
    next.delete("cursor");
    if (value) next.set(key, value);
    else next.delete(key);
    if (key === "range" && value !== "custom") {
      next.delete("from");
      next.delete("to");
    }
    setParams(next, { replace: true });
  }
  async function logout() {
    try {
      await api.logout();
      signedOut();
    } catch (reason) {
      setLogoutError(
        reason instanceof Error ? reason.message : "Sign out failed.",
      );
    }
  }
  let filterError = "";
  try {
    resolveWindow(filters.range, filters.from, filters.to);
  } catch (reason) {
    filterError = (reason as Error).message;
  }
  const title =
    sections.find((s) => location.pathname === "/" + s.path)?.label ||
    "Workspace";
  return (
    <div className="app-layout">
      <a
        className="skip-link"
        href="#main-content"
        onClick={() => document.getElementById("main-content")?.focus()}
      >
        Skip to content
      </a>
      <aside
        id="workspace-navigation"
        className={"sidebar " + (menu ? "is-open" : "")}
      >
        <div className="sidebar-brand">
          <span className="brand-mark" aria-hidden="true">
            N/
          </span>
          <div>
            NEWSROOM<small>PIPELINE INTELLIGENCE</small>
          </div>
        </div>
        <p className="nav-caption">
          WORKSPACE <span>01</span>
        </p>
        <nav aria-label="Workspace">
          {sections.map((section, index) => (
            <NavLink
              key={section.path}
              to={{
                pathname: "/" + section.path,
                search: navigationSearch(location.search),
              }}
              className={({ isActive }) =>
                isActive ? "nav-link active" : "nav-link"
              }
            >
              <span className="nav-index" aria-hidden="true">
                {String(index + 1).padStart(2, "0")}
              </span>
              {section.label}
              <span className="nav-arrow" aria-hidden="true">
                ↗
              </span>
            </NavLink>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <p>
            <span className="status-dot" /> Authenticated workspace
          </p>
          <p className="user-email">{identity?.user.email}</p>
          <span className="role-tag">{identity?.user.role}</span>
          <button className="signout" onClick={() => void logout()}>
            Sign out <span aria-hidden="true">↗</span>
          </button>
          {logoutError && <p role="alert">{logoutError}</p>}
        </div>
      </aside>
      <div className="workspace">
        <header className="topbar">
          <button
            className="menu-toggle"
            aria-expanded={menu}
            aria-controls="workspace-navigation"
            onClick={() => setMenu(!menu)}
          >
            {menu ? "Close navigation" : "Open navigation"}
          </button>
          <span id="mobile-nav-description" className="sr-only">
            Workspace navigation
          </span>
          <div className="breadcrumb">
            WORKSPACE <span>/</span> <strong>{title}</strong>
          </div>
          <div className="topbar-tools">
            <span className="live-label">
              <span className="status-dot" /> LIVE WORKSPACE
            </span>
            <label className="theme-control">
              Theme
              <select
                aria-label="Theme"
                value={theme}
                onChange={(e) => void changeTheme(e.target.value as Theme)}
              >
                <option value="system">System</option>
                <option value="light">Light</option>
                <option value="dark">Dark</option>
              </select>
            </label>
            {themeError && <span role="alert">{themeError}</span>}
          </div>
        </header>
        <section className="filterbar" aria-label="Global filters">
          <label>
            Time range
            <select
              value={filters.range}
              onChange={(e) => update("range", e.target.value)}
            >
              <option value="24h">Last 24 hours</option>
              <option value="7d">Last 7 days</option>
              <option value="30d">Last 30 days</option>
              <option value="custom">Custom UTC interval</option>
            </select>
          </label>
          <label>
            Time basis
            <select
              value={filters.timeBasis}
              onChange={(e) => update("time_basis", e.target.value)}
            >
              <option value="scraped">Scraped time</option>
              <option value="published">Published time</option>
              <option value="received">Received time</option>
              <option value="observed">Observed time</option>
            </select>
          </label>
          <label>
            Timezone
            <select
              value={filters.timezone}
              onChange={(e) => update("timezone", e.target.value)}
            >
              {Array.from(
                new Set([
                  "UTC",
                  "America/New_York",
                  "Europe/London",
                  "Asia/Tokyo",
                  filters.timezone,
                ]),
              ).map((zone) => (
                <option key={zone}>{zone}</option>
              ))}
            </select>
          </label>
          <label>
            Source filter
            <input
              aria-label="Source filter"
              placeholder="All sources"
              value={sourceDraft}
              onChange={(e) => setSourceDraft(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") e.currentTarget.blur();
              }}
              onBlur={(e) => {
                const next = new URLSearchParams(params);
                next.delete("source");
                next.delete("sources");
                next.delete("sources[]");
                next.delete("cursor");
                for (const source of e.target.value
                  .split(",")
                  .map((s) => s.trim())
                  .filter(Boolean))
                  next.append("source", source);
                setParams(next, { replace: true });
              }}
            />
          </label>
          <label>
            Compare period
            <select
              value={filters.compare}
              onChange={(e) => update("compare", e.target.value)}
            >
              <option value="none">No comparison</option>
              <option value="previous">Previous period</option>
            </select>
          </label>
          {filters.range === "custom" && (
            <>
              <label>
                From (UTC, inclusive)
                <input
                  value={filters.from}
                  placeholder="2026-10-01T00:00:00Z"
                  onChange={(e) => update("from", e.target.value)}
                />
              </label>
              <label>
                To (UTC, exclusive)
                <input
                  value={filters.to}
                  placeholder="2026-10-08T00:00:00Z"
                  onChange={(e) => update("to", e.target.value)}
                />
              </label>
            </>
          )}
          <div className="refresh-control">
            <button
              title="Refresh capability availability"
              disabled={capabilities.isFetching}
              onClick={() => void capabilities.refetch()}
            >
              <span aria-hidden="true">↻</span>{" "}
              {capabilities.isFetching ? "Checking…" : "Check capabilities"}
            </button>
            <small>
              {capabilities.isError
                ? "Capability check failed"
                : capabilities.dataUpdatedAt
                  ? "Checked " +
                    formatInstant(
                      new Date(capabilities.dataUpdatedAt).toISOString(),
                      filters.timezone,
                    )
                  : "Waiting for service"}
            </small>
          </div>
        </section>
        {filterError && (
          <p role="alert" className="filter-error">
            {filterError}
          </p>
        )}
        <main id="main-content" tabIndex={-1}>
          <Outlet />
        </main>
        <footer className="workspace-footer">
          <span>
            NEWSROOM <span aria-hidden="true">/</span> PIPELINE INTELLIGENCE
          </span>
          <span>Times shown in {filters.timezone}</span>
        </footer>
      </div>
    </div>
  );
}
export function WorkspacePage({ section }: { section: Section }) {
  const { api } = useSession();
  const query = useQuery({
    queryKey: queryKeys.capabilities,
    queryFn: ({ signal }) => api.capabilities(signal),
  });
  const [params] = useSearchParams(),
    location = useLocation(),
    filters = readFilters(params, location.pathname);
  const isOverview = section.path === "overview";
  return (
    <>
      <div className="page-heading">
        <div>
          <p className="eyebrow">
            PIPELINE INTELLIGENCE <span aria-hidden="true">/</span>{" "}
            {String(sections.indexOf(section) + 1).padStart(2, "0")}
          </p>
          <h1 id="page-title" tabIndex={-1}>
            {section.label}
            <span className="heading-period" aria-hidden="true">
              .
            </span>
          </h1>
          <p>{section.description}</p>
        </div>
        <div className="release-note">
          <span className="outline-tag">LIVE SERVICE</span>
          <small>
            Availability is verified per capability.
            <br />
            Missing observations remain unknown.
          </small>
        </div>
      </div>
      {isOverview && (
        <div className="overview-intro">
          <div>
            <p className="eyebrow">YOUR OPERATIONAL PICTURE</p>
            <h2>
              Stay close to
              <br />
              <em>what matters.</em>
            </h2>
          </div>
          <p>
            Start with the health of the pipeline.
            <br />
            Follow the signal back to its source.
          </p>
          <span className="intro-grid" aria-hidden="true">
            ╱<br />╱
          </span>
        </div>
      )}
      <div className="section-heading">
        <h2>
          {isOverview
            ? "Attention & incidents"
            : section.label === "Models"
              ? "Model registry & training history"
              : section.label === "Dashboards"
                ? "Dashboards & reports"
                : section.label === "Settings"
                  ? "Workspace & storage health"
                  : section.label + " workspace"}
        </h2>
        <span className="mono">01 / AVAILABILITY</span>
      </div>
      {query.isPending ? (
        <DataState state="loading" observedAt={null} />
      ) : query.isError ? (
        <DataState
          state={query.error instanceof TypeError ? "disconnected" : "error"}
          observedAt={null}
          detail={query.error.message}
          onRetry={() => void query.refetch()}
        />
      ) : (
        <DataState
          state="unavailable"
          observedAt={null}
          timezone={filters.timezone}
          detail={
            isOverview
              ? "Operational incident observations are not available in this release. Pipeline health is unknown."
              : section.label +
                " is not available in this release. Your selected filters are preserved in this page URL."
          }
        />
      )}
      {isOverview && (
        <>
          <div className="overview-columns">
            <section className="panel">
              <div className="section-heading">
                <h2>Volume & flow</h2>
                <span className="mono">02</span>
              </div>
              <DataState
                state="unavailable"
                observedAt={null}
                detail="Volume trends require an analytics capability that is not available yet."
              />
            </section>
            <section className="panel coverage-panel">
              <div className="section-heading">
                <h2>Evidence, with context</h2>
                <span className="mono">03</span>
              </div>
              <p>
                Every observation needs a clock, a source, and a clear account
                of what is missing.
              </p>
              <dl>
                <div>
                  <dt>Observation age</dt>
                  <dd>Unknown</dd>
                </div>
                <div>
                  <dt>Coverage</dt>
                  <dd>Not yet observed</dd>
                </div>
                <div>
                  <dt>Storage health</dt>
                  <dd>Unavailable</dd>
                </div>
              </dl>
            </section>
          </div>
          <section className="service-note">
            <span className="mono">WORKSPACE ACCESS</span>
            <p>
              Your session is active. Available views reflect the capabilities
              of this workspace.
            </p>
            {query.data && (
              <span className="outline-tag">
                {query.data.auth_mode === "local"
                  ? "LOCAL AUTHENTICATION"
                  : "OIDC MODE"}
              </span>
            )}
          </section>
        </>
      )}
    </>
  );
}
