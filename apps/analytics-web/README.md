# Analytics web

Authenticated React/TypeScript console. All browser requests use same-origin /api/v1; the service remains authoritative for authorization and capability availability.

## Local development

Use Node.js 22.12+ (verified on 26.12). Run `npm ci`, then `npm run dev`; open http://localhost:3000. Vite proxies /api to the analytics service at http://127.0.0.1:8000. Run that service separately with its documented database/session configuration and migrations. Its exact trusted Origin list must include the frontend origin (default http://localhost:3000 already does). If opening http://127.0.0.1:3000 instead, explicitly add that Origin to ANALYTICS_TRUSTED_ORIGINS. Production hosting must serve this build and /api from the same origin, with history fallback to index.html for client routes; do not expose Vite publicly.

Bootstrap the first administrator through the service CLI. In the UI choose first administrator sign-in, enter the CLI secret as the password, and choose a distinct new password. A typed bootstrap_password_required response also opens this flow. Credentials and CSRF tokens are never stored in browser storage; the HttpOnly service cookie carries the session. Only theme preference is stored locally. OIDC login is unavailable until the service implements it.

## Checks and API generation

- `npm run test -- --run`
- `npm run typecheck`
- `npm run build`
- `npm run api:check`
- `npx playwright install chromium`, then `npm run test:e2e`

`npm run api:generate` exports openapi/analytics-v1.json directly from the service application and creates src/lib/generated/api.ts. It never starts the application lifespan or connects to a database. It uses the repository .venv Python (3.11) with services/news-analytics/requirements.lock installed. Set ANALYTICS_PYTHON to another matching Python executable if needed. `api:check` regenerates in memory and fails for either service/snapshot drift or generated-type drift. Wire that command into the final CI task. Manual query DTOs and typed exception problems are exported from their authoritative Pydantic definitions because FastAPI inference omits them. Capabilities has no service response model, so the client validates its advertised fields at runtime.

`npm run test:e2e` runs the HTTP-fixture shell/accessibility/responsiveness harness. `npm run test:e2e:articles` runs actual UI login and article requests against the migrated PostgreSQL-backed analytics API, without HTTP route mocks. The latter requires Docker Desktop, Chromium and free loopback ports 3000/8000. It combines the root compose.analytics-test.yml and compose.analytics-web-test.yml under the dedicated analytics-test-task08 project, seeds only that disposable database, then removes its containers, volumes and networks through Playwright global teardown. No Kafka process or public crawl is needed. It intentionally resets only that named test project; do not use that project name for other work. Test credentials/data exist only under tests/e2e and never enter the product bundle. Screenshots live in ignored test-results/.

The explorer uses bounded server pages (1–200 rows), server sorting and virtualized rows. Column controls and density affect only presentation; selection is limited to the loaded page and resets when the result specification or database watermark changes. All-matches selection and frozen export jobs are unavailable. Pagination adds explicit aware window bounds to the URL so continuation cursors can survive reloads; the underlying dataset remains live. A database watermark change displays a refresh banner preserving the current cohort.

The inspector loads body text only from the detail endpoint and renders it as text. Source links permit HTTP(S) only. Versions and observed receipt lineage use bounded history endpoints within the selected window; missing provenance and operational events remain explicit. Duplicate classification is unavailable. Escape closes the dialog and returns keyboard focus to its article row (or the heading if that virtual row has disappeared).

## Contracts for subsequent screens

Use generated ArticleQuery/List/Detail types and ApiClient methods. Pass TanStack Query's AbortSignal through to every request. Query-key factories include the complete filter object, cursor, opaque ID and history kind. Opaque grain-prefixed IDs are URL-encoded, never parsed. Article arrays serialize as repeated bracketed parameters. Counts may be unavailable; partial coverage, nullable observed_at, database-scoped watermark and refresh_required must remain visible.

Global range, basis, timezone, sources and comparison are URL state; navigation preserves search parameters. API article basis accepts scraped/published/received only; observed belongs to future operational APIs. Resolve relative windows with resolveWindow at report/export/action time, then use explicit [from,to) instants. Source entry accepts a comma-separated list. Custom intervals require timezone-aware ISO8601 instants and use inclusive from/exclusive to.

Use DataState for loading, error, stale, empty, disconnected, insufficient-history and unavailable states. Supply the actual observed_at rather than browser fetch time. Never replace failed live data with examples or zero. The current routes deliberately show unavailable views until their capabilities/screens are implemented.


## Operational views

Overview reserves unavailable incident evaluation while retaining stored failures above live readiness. Streaming shows independent batch counters and sink attempts; Sources shows observed run outcomes separately from explicitly configured expectations; Events searches structured metadata with signed bounded pagination. Article bodies and raw exception previews are excluded. Global window/timezone/source filters remain shareable, operational windows use observed time, and endpoint-bound cursors clear when switching workspaces.

Live lists poll every 12 seconds while visible. Pausing or hiding the document cancels pending polls and retains the visible as-of instant. Failed polls preserve stored evidence; absent or stale metrics never become zero. Prometheus is accessed only by authenticated analytics read routes through a fixed named catalog; no browser-to-model/collector/Prometheus request is used.

`npm run test:e2e:operations` runs the actual authenticated API and browser with an isolated Compose project, actual model API, Task13 collector, Prometheus and Kafka/PostgreSQL. It requires the local `analytics-test-task10-tests` and `analytics-task12-model-test` dependency images and existing ONNX assets under `services/news-model-api/models`; it mounts current application sources read-only. All model loading is offline. Only three empty test topics are created; batch/run telemetry comes from a deterministic local test producer through the real projector. The model process is actually stopped and probed before its correlated failure is recorded. This is not the combined broker-to-Spark integration gate (Tasks31/32). Teardown removes only project `analytics-test-task14-browser` containers, volumes and networks.


Canonical operational reads are `/api/v1/overview`, `/sources`, `/streaming`, `/events`, `/runs/{id}`, and `/batches/{id}` under the same API prefix. Streaming items return the batch `id`: `batch_v1_` followed by unpadded URL-safe base64 of compact UTF-8 JSON `[checkpoint_generation,batch_id]`. For example `["gen1",7]` becomes `batch_v1_WyJnZW4xIiw3XQ`. The generation is part of this opaque ID; a numeric batch ID alone is ambiguous. Clients use the returned ID directly. The authenticated named Prometheus catalog remains `/api/v1/operations/metrics/{name}`.

Dataset and metric envelopes include request correlation, as-of/observation clocks, typed coverage and warnings. Operational event coverage is unknown; selected live collector samples are partial at best. Mutable batch/run pagination anchors a conservative PostgreSQL transaction-visibility version. Later commits, including unrelated database writes, can trigger `refresh_required` and the refresh banner; the action restarts at the first page while preserving filters, and works as a one-off refresh when polling is paused. Immutable event paging remains independent.

## Analyst dashboards

`/dashboards` includes content volume/categories/sentiment/lexical title terms, source volume/error proportion/completeness/latency, and confidence by selected model kind/version. All use authenticated `GET /api/v1/analytics/catalog` and CSRF-protected `POST /api/v1/analytics/query`. Visible panels refresh every 12 seconds; pause or hide cancels pending queries and retains observations. Each chart has a keyboard-equivalent data table, metric definition, counts, coverage and explicit unknown values. Confidence is model output, never accuracy.

Chart and table selections use the API-returned exact ArticleFilters, including typed cohort predicates, through the existing explorer codec. Other includes the returned explicit null membership and complement; time buckets use returned exact UTC bounds. Unsupported lexical drilldown is unavailable. Clear chart filters preserves the global time/timezone context; Undo restores the exact prior URL filters. Time buckets are fixed UTC hours/days; timezone changes display labels only. PNG image exports include title, timezone, as-of/observation clocks, exact filters, grain, model versions, coverage and the UTC bucket definition.

`npm run test:e2e:insights` requires Docker Desktop, Chromium and free loopback ports 3000/8000. It uses only the disposable `analytics-test-task16-browser` Compose project, a viewer session, real PostgreSQL and the actual analytics API with deterministic local repository fixtures. It compares chart/table drilldown row IDs with explorer rows, exercises actual canvas and keyboard selection, captures light/dark/mobile screenshots and a real context-bearing PNG, and checks narrow document width. Teardown removes only that project's resources. There is no public crawl, model download, training or Kafka process. On Windows PowerShell, use `npm.cmd run test -- --run` if the npm.ps1 shim consumes the forwarding separator.
