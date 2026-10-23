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

Playwright is an HTTP-fixture shell/accessibility/responsiveness harness, not a real API integration test. All fixtures are confined to e2e/ and unit tests. Actual API integration is a separate Task08 gate. Screenshots live in ignored test-results/.

## Contracts for subsequent screens

Use generated ArticleQuery/List/Detail types and ApiClient methods. Pass TanStack Query's AbortSignal through to every request. Query-key factories include the complete filter object, cursor, opaque ID and history kind. Opaque grain-prefixed IDs are URL-encoded, never parsed. Article arrays serialize as repeated bracketed parameters. Counts may be unavailable; partial coverage, nullable observed_at, database-scoped watermark and refresh_required must remain visible.

Global range, basis, timezone, sources and comparison are URL state; navigation preserves search parameters. API article basis accepts scraped/published/received only; observed belongs to future operational APIs. Resolve relative windows with resolveWindow at report/export/action time, then use explicit [from,to) instants. Source entry accepts a comma-separated list. Custom intervals require timezone-aware ISO8601 instants and use inclusive from/exclusive to.

Use DataState for loading, error, stale, empty, disconnected, insufficient-history and unavailable states. Supply the actual observed_at rather than browser fetch time. Never replace failed live data with examples or zero. The current routes deliberately show unavailable views until their capabilities/screens are implemented.
