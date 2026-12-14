import { SourceDetail } from "../features/sources/SourceDirectory";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { useSession } from "./providers";
import { AppShell, WorkspacePage, sections } from "../components/AppShell";
import { DataState } from "../components/DataState";
import { LoginPage } from "../features/auth/LoginPage";
import { ArticlesPage } from "../features/articles/ArticlesPage";
import { OverviewPage } from "../features/overview/OverviewPage";
import { StreamingPage } from "../features/streaming/StreamingPage";
import { SourcesPage } from "../features/sources/SourcesPage";
import { EventsPage } from "../features/events/EventsPage";
import { DashboardsPage } from "../features/dashboards/DashboardsPage";
import { QualityPage } from "../features/quality/QualityPage";
import { ModelsPage } from "../features/models/ModelsPage";
import { ReportsPage } from "../features/reports/ReportsPage";
import { AlertsPage } from "../features/alerts/AlertsPage";
import { OperationsPage } from "../features/operations/OperationsPage";
import { SettingsPage } from "../features/settings/SettingsPage";
const operationsPages = {
  operations: <OperationsPage />,
  settings: <SettingsPage />,
  alerts: <AlertsPage />,
  reports: <ReportsPage />,
  models: <ModelsPage />,
  quality: <QualityPage />,
  dashboards: <DashboardsPage />,
  overview: <OverviewPage />,
  streaming: <StreamingPage />,
  sources: <SourcesPage />,
  events: <EventsPage />,
};
function Protected() {
  const { identity, loading, error, reload } = useSession();
  const location = useLocation();
  if (loading)
    return (
      <main className="session-loading">
        <DataState state="loading" observedAt={null} />
      </main>
    );
  if (!identity && error)
    return (
      <main className="session-loading">
        <DataState
          state="disconnected"
          observedAt={null}
          detail={error}
          onRetry={() => void reload()}
        />
      </main>
    );
  if (!identity)
    return (
      <Navigate
        to="/login"
        state={{ returnTo: location.pathname + location.search }}
        replace
      />
    );
  return <AppShell />;
}
export function AppRoutes() {
  const location = useLocation();
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route element={<Protected />}>
        <Route
          index
          element={
            <Navigate
              to={{ pathname: "/overview", search: location.search }}
              replace
            />
          }
        />
        <Route path="sources/:sourceId" element={<SourceDetail />} />
        {sections.map((section) => (
          <Route
            key={section.path}
            path={section.path}
            element={
              section.path === "explore" ? (
                <ArticlesPage />
              ) : section.path in operationsPages ? (
                operationsPages[section.path as keyof typeof operationsPages]
              ) : (
                <WorkspacePage section={section} />
              )
            }
          />
        ))}
        <Route
          path="*"
          element={
            <section>
              <h1 id="page-title" tabIndex={-1}>
                Page not found
              </h1>
              <a href="/overview">Return to overview</a>
            </section>
          }
        />
      </Route>
    </Routes>
  );
}
