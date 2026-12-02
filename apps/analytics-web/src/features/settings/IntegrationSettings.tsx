import {
  Panel,
  RequestState,
  useRead,
  type S,
} from "../operations/ConsoleShared";
export function IntegrationSettings({ admin }: { admin: boolean }) {
  const query = useRead<S["IntegrationStatus"]>(
    "/settings/integrations",
    admin,
  );
  return (
    <>
      <Panel title="Integration setup">
        <p>
          Administrators configure the service environment and restart the
          affected services to load changes.
        </p>
        <dl>
          <div>
            <dt>Managed crawls</dt>
            <dd>
              Provision a scoped worker in ANALYTICS_CRAWL_WORKERS and configure
              its scraper with the matching credential and registered spiders.
            </dd>
          </div>
          <div>
            <dt>Archive imports</dt>
            <dd>
              Mount read-only archives and assign catalog IDs in
              ANALYTICS_IMPORT_ROOTS and ANALYTICS_IMPORT_CATALOG.
            </dd>
          </div>
          <div>
            <dt>Alert delivery</dt>
            <dd>
              Configure destination IDs in ANALYTICS_ALERT_DESTINATIONS with an
              exact HTTPS endpoint and optional bearer credential.
            </dd>
          </div>
          <div>
            <dt>Storage observations</dt>
            <dd>
              Configure ANALYTICS_PROMETHEUS_URL and collector storage mounts.
              Set ANALYTICS_ARTIFACT_ROOT for owned exports.
            </dd>
          </div>
        </dl>
      </Panel>
      {admin && (
        <Panel title="Configured integrations">
          <RequestState query={query} />
          {query.data && (
            <>
              <p>
                Provisioning status reflects startup configuration. Worker
                liveness requires a recent observation.
              </p>
              <dl>
                {[
                  ["Alert destination IDs", query.data.alert_destinations],
                  ["Crawl worker IDs", query.data.crawl_workers],
                  ["Import catalog IDs", query.data.import_catalog],
                ].map(([label, value]) => (
                  <div key={String(label)}>
                    <dt>{label}</dt>
                    <dd>
                      {(value as string[]).join(", ") || "None configured"}
                    </dd>
                  </div>
                ))}
                <div>
                  <dt>Artifact storage</dt>
                  <dd>
                    {query.data.artifact_storage_configured
                      ? "Configured"
                      : "Unavailable"}
                  </dd>
                </div>
                <div>
                  <dt>Prometheus</dt>
                  <dd>
                    {query.data.prometheus_configured
                      ? "Configured"
                      : "Unavailable"}
                  </dd>
                </div>
              </dl>
            </>
          )}
        </Panel>
      )}
    </>
  );
}
