# Pipeline Analytics Console Implementation Plan

> **For Codex:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Deliver a complete, authenticated analytics and operations console for the news pipeline, with trustworthy monitoring, searchable article tables, configurable dashboards, model/data-quality analysis, alerts, reports, and audited operational jobs.

**Architecture:** Add a React application and a separate FastAPI analytics service backed by PostgreSQL. Independent Kafka consumers build durable article/event projections, while service instrumentation and a collector supply Prometheus metrics; the existing pipeline continues to run independently of analytics. A PostgreSQL-backed worker handles reports, imports, alerts, and bounded operational jobs, with a dedicated crawler worker for managed crawls.

**Tech Stack:** Python 3.11, FastAPI, Pydantic, SQLAlchemy 2, psycopg, Alembic, kafka-python, PostgreSQL, Prometheus, React, TypeScript, Vite, React Router, TanStack Query/Table/Virtual, Apache ECharts, Radix primitives, pytest, Vitest, Testing Library, Playwright, Docker Compose.

---

## Product specification and execution boundary

Read `docs/plans/2026-10-17-pipeline-analytics-console-design.md` first. It defines the complete release, metric meanings, UI behavior, architecture decisions, and exclusions. The user delegated unspecified product choices with “choose for me.” All deployment capacity, retention, stack, and interface defaults in these documents are proposed engineering choices, not measured properties of the current system.

This is a plan-only delivery. Do not interpret the examples below as changes already applied or tests already passed. Future execution should use @superpowers:executing-plans, @superpowers:test-driven-development, @frontend-design for the actual interface, and @superpowers:verification-before-completion before reporting success. Use @superpowers:systematic-debugging if a check fails. The planning request does not authorize publishing, configuring outbound notifications, or changing production services.

### Workspace and repository rules

- Repository root: `C:\Users\chris\Documents\GitHub\news-pipeline`.
- Existing code repositories: `services/news-streamer`, `services/news-scraper`, `services/news-model-api`, `model-training/news-classifier`, `model-training/news-sentiment-analysis` are Git submodules.
- New `apps/analytics-web`, `services/news-analytics`, `contracts`, `infra/analytics`, and `tests/analytics` are root-tracked directories. This is an explicit architecture decision; do not invent remote repositories.
- Planning leaves the current checkout untouched except for these two documents. Before implementation, use @superpowers:using-git-worktrees to establish an isolated `codex/pipeline-analytics-console` branch and initialize submodules there. Preserve existing untracked plans and `.serena` files.
- During discovery, root status worked with `git -c core.fsmonitor=false status --short --branch --ignore-submodules=all`, but recursive submodule status hit a permissions error. Resolve access before editing/committing in submodules; never infer that they are clean from root's `--ignore-submodules` result.
- Commit service changes inside each submodule, then explicitly stage its pointer in the root after the corresponding integration gate. Never use blanket `git add .` across this working tree.
- Spark tests run in Docker with Java 17. Do not assume the Windows host has a compatible Java installation. Use Python 3.11 for host Python work.
- Root paths in this document are repository-relative; commands state their working directory. Symbols identify existing edit locations because line numbers will move.

## Acceptance contract

The complete release must let an authenticated operator trace a synthetic article from raw receipt to required sink delivery, inspect its actual model results in the grid, filter a chart to the same article cohort, save that view in a dashboard, export a reproducible dataset, observe an induced failure as an incident, and submit an audited, bounded recovery job.

Acceptance includes stale/no-data behavior, retention/coverage gaps, duplicate delivery, out-of-order arrival, malformed records, multi-worker model metrics, access control, accessible keyboard interactions, and restart recovery. Screens backed only by fixtures do not satisfy live integration acceptance.

## Contract A — identities, event envelope, and fixtures

Create a versioned JSON Schema plus committed fixtures under `contracts/analytics/v1/`. Existing article payload keys remain valid. Additive metadata uses `_pipeline`; unknown fields are preserved in storage but excluded from unbounded grouping/query capabilities.

Use these complete reference functions in `services/news-analytics/app/domain/identity.py` and mirror their vectors in other services' contract tests:

```python
import hashlib
import json


def stable_id(kind: str, *parts: object) -> str:
    encoded = json.dumps(
        [kind, *parts], ensure_ascii=False, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def transport_id(cluster_generation: str, topic: str, partition: int, offset: int) -> str:
    if not cluster_generation or not topic or partition < 0 or offset < 0:
        raise ValueError("invalid transport coordinates")
    return stable_id("transport-v1", cluster_generation, topic, partition, offset)


def revision_id(url_hash: str, fingerprint: str) -> str:
    if not url_hash or not fingerprint:
        raise ValueError("revision requires URL hash and content fingerprint")
    return stable_id("revision-v1", url_hash, fingerprint)
```

The design's concatenation expression describes the identity inputs; this canonical JSON encoding is the normative serialization, preventing delimiter ambiguity. Do not independently implement subtly different hash formats.

Event envelope:

```json
{
  "schema_version": 1,
  "event_id": "stable-logical-event-id",
  "kind": "sink.completed",
  "service": "news-streamer",
  "observed_at": "2026-10-17T12:00:00Z",
  "run_id": "run-identifier",
  "checkpoint_generation": "persisted-generation-identifier",
  "batch_id": 12,
  "article_event_id": null,
  "severity": "info",
  "payload": {"sink": "kafka", "rows": 10, "duration_ms": 125}
}
```

Supported initial kinds: `crawl.started`, `crawl.progress`, `crawl.completed`, `crawl.failed`, `delivery.failed`, `stream.progress`, `batch.started`, `batch.completed`, `batch.failed`, `sink.completed`, `sink.failed`, `record.rejected`, `service.heartbeat`, `training.completed`. Enforce type-specific payloads, UTC timestamps, maximum event size 64 KiB, maximum error preview 4 KiB, and finite numbers. Repeated immutable events deduplicate by event ID. For repeated progress snapshots, include a monotonically increasing sequence in the event ID.

`_pipeline` carries `schema_version`, raw `event_id`, `cluster_generation`, source `topic/partition/offset`, `revision_id`, `processing_id`, actual model version IDs, `checkpoint_generation`, `batch_id`, and optional `replay_of/replay_id`. Event metadata describes observed evidence; null is valid for legacy provenance.

Required committed fixtures: `raw-valid.json`, `enriched-valid.json`, `enriched-legacy.json`, `enriched-first.json`, `duplicate-delivery.json`, `same-url-two-versions.json`, `invalid-json.bin`, `invalid-timestamp.json`, `sink-failed.json`, `spark-progress.json`, `crawl-idle.json`, `llm-enabled.json`, `llm-disabled.json`.

## Contract B — database shape

Use Alembic migrations; no startup `create_all()` in production. Every table includes UTC creation/update times where relevant. Tenant fields are unnecessary for the chosen single-environment deployment. Ownership and roles still apply to saved objects, exports, and jobs.

| Migration | Tables and essential fields/constraints |
|---|---|
| `0001_article_projection.py` | `ingest_receipts(id, cluster_generation, topic, partition, offset, kafka_timestamp, received_at, payload_hash, payload_json, origin)` unique transport coordinates; `consumer_offsets(group_name, cluster_generation, topic, partition, next_offset, owner_epoch)` primary key on group/coordinates; `consumer_leases(partition_key, owner, epoch, expires_at)`; `article_revisions(id, url_hash, fingerprint, title, author, text, summary, url, source, published_at, scraped_at, search_vector, origin, provenance)` unique URL/fingerprint; `article_observations(event_id, revision_id, received_at, scraped_at, transport_order, replay_id)`; `inference_results(id, input_event_id, revision_id, model_version_ids, sentiment_label, sentiment_score, category_label, category_score, inferred_at, errors, llm_json, provenance, result_order)` unique logical processing ID; `article_latest(url_hash, observation_id, revision_id, result_id, ordering_key)`; `quarantine_records(receipt_id, reason, preview, payload_hash, retry_status)`; `import_manifests(id, path_id, file_hash, row_cursor, status, coverage)`. |
| `0002_access_and_workspace.py` | `users(id, subject, email, password_hash, role, disabled)`; `sessions(token_hash, user_id, csrf_hash, expires_at)`; `user_preferences(user_id, timezone, theme, preferences)`; `source_settings(source_id, expected_schedule, freshness_threshold, crawl_limits, version)`; `integration_settings(id, kind, enabled, public_config, secret_reference, version)`; `notification_destinations(id, integration_id, allowlisted_endpoint, enabled)`; `saved_views(id, owner_id, visibility, title, filter_spec, column_spec, version)`; `dashboards(id, owner_id, visibility, title, published_revision_id, version)`; `dashboard_revisions(id, dashboard_id, spec, created_by)`; `annotations(id, owner_id, target_type, target_id, time_range, body)`; `audit_events(id, actor_id, action, target, reason, request_id, before_redacted, after_redacted, created_at)`. |
| `0003_operational_history.py` | `pipeline_events(event_id, kind, service, observed_at, run_id, batch_id, article_event_id, severity, payload)`; `crawl_runs(run_id, source, started_at, finished_at, status, counters, last_heartbeat)`; `stream_batches(checkpoint_generation, batch_id, status, source_offsets, timing, counters)` composite unique key; `sink_deliveries(checkpoint_generation, batch_id, sink, attempt, status, rows, completed_at, error_code)`; `service_observations(service, observed_at, state, latency_ms, details)`; `model_versions(id, kind, artifact_hash, labels, dataset, metadata)`; `training_runs(id, model_version_id, dataset, parameters, metrics, series, provenance)`; `review_labels(id, revision_id, model_version_id, reviewer_id, dimension, label, reviewed_at)`. |
| `0004_jobs_and_reports.py` | `jobs(id, type, state, owner_id, idempotency_key, spec, lease_owner, lease_epoch, lease_until, progress, cancel_requested, result, error)` unique owner/idempotency key; `job_items(job_id, item_id, input_ref, state, outcome)` composite key; `job_attempts(job_id, attempt, worker, timestamps, outcome)`; `artifacts(id, job_id, owner_id, path_key, checksum, byte_count, expires_at, metadata)`; `report_definitions(id, owner_id, visibility, title, dashboard_revision_id, query_spec, version)`; `schedules(id, owner_id, job_type, spec, timezone, schedule, next_run_at, paused)` unique schedule/due-time execution key in jobs. |
| `0005_alerts_and_rollups.py` | `alert_rules(id, version, name, enabled, query_spec, comparator, threshold, recovery_threshold, duration_s, min_samples, no_data_policy, severity)`; `alert_evaluations(rule_id, evaluated_at, observed_at, result, sample_count, coverage)`; `incidents(id, rule_id, fingerprint, state, started_at, resolved_at, acknowledged_by, acknowledged_at)`; `incident_events(id, incident_id, action, actor_id, details)`; `silences(id, scope, starts_at, ends_at, reason, actor_id)`; `notification_outbox(id, incident_id, destination_id, idempotency_key, state, attempt, next_attempt_at)`; `analytics_rollups(grain, time_bucket, dimension_key, model_version_id, counts, sums, source_watermark)` composite unique key. |

Store raw payloads once where practical; reference them from detail views. JSONB must not duplicate full article bodies into every event and job. Enforce database checks for confidence `[0,1]`, finite values, positive limits, and allowed states. Invalid source values go to quarantine/quality flags instead of being silently coerced to valid data.

Indexes: `(scraped_at DESC, id DESC)`, `(source, scraped_at DESC, id DESC)`, category/time, sentiment/time, fingerprint, input-event/result, and GIN on `search_vector`. Build an explicitly configured search vector (`simple` baseline; English stemming optional by dataset setting). Preserve Unicode. Use `websearch_to_tsquery` or equivalent parameterized functions, never string concatenation for SQL.

## Contract C — query and API behavior

All browser routes live below `/api/v1`; internal worker routes live below `/internal/v1` with separate worker credentials. Responses include `request_id`; dataset/metric responses also include `as_of`, `observed_at`, `coverage`, and `warnings`.

Canonical filters: `from`, `to`, `time_basis` (`scraped`, `published`, `received`), `grain` (`latest_article`, `revision`, `receipt`), `sources[]`, `category_labels[]`, `sentiment_labels[]`, score intervals, `has_error`, `quality_flags[]`, `model_version_ids[]`, and `q`. Default windows are bounded; require explicit confirmation for large async exports. Validate field/operator combinations. Text search uses indexed fields; article bodies are returned only by the detail route.

Pagination: limit 50 by default, 200 maximum. Only whitelisted sort tuples; always append an immutable ID tie-breaker. Signed cursor includes filter hash, sort tuple, expiry, and dataset version/watermark. A live view may change when new observations replace a latest row; show a refresh banner rather than pretending multiple page requests are one snapshot. Exports use a real repeatable-read snapshot and persisted artifacts.

| Routes | Behavior |
|---|---|
| `GET /capabilities`, `GET /me` | Available integrations, supported fields, logged-in permissions, effective timezone. |
| `POST /auth/login`, `POST /auth/logout`, `GET /auth/oidc/start`, `GET /auth/oidc/callback` | Local sessions or optional OIDC; never accept arbitrary return URLs. |
| `GET /articles`, `GET /articles/{id}`, `GET /articles/{id}/lineage`, `GET /articles/{id}/revisions` | Typed paginated table and bounded detail/history. |
| `POST /analytics/query`, `GET /analytics/catalog` | Allowlisted metrics/dimensions/chart-compatible operations; no arbitrary SQL or PromQL. |
| `GET /overview`, `/sources`, `/sources/{id}`, `/runs/{id}`, `/streaming`, `/batches/{id}`, `/models`, `/models/{id}`, `/training-runs`, `/quality`, `/events`, `/storage` | Operational and analyst read models. |
| `POST /reviews`, `GET /models/{id}/evaluation` | Human labels and explicitly scoped evaluation summaries. |
| `/views`, `/dashboards`, `/dashboards/{id}/revisions`, `/annotations` | Authorized CRUD; optimistic concurrency; publish/clone for dashboards. |
| `POST /exports`, `GET /jobs/{id}`, `POST /jobs/{id}/cancel`, `GET /artifacts/{id}/download` | Async owned jobs/artifacts, expiry and quota enforcement. |
| `/reports`, `/schedules` | Saved report/job specifications and scheduled execution. |
| `/alert-rules`, `/incidents`, `/incidents/{id}/ack`, `/incidents/{id}/notes`, `/silences` | Validated rules and audited incident management. |
| `POST /operations/crawls`, `POST /operations/replay-preview`, `POST /operations/replays`, `POST /operations/imports` | Explicitly typed operations with preview/idempotency limits. |
| `/settings/sources`, `/settings/retention`, `/settings/integrations`, `GET /audit` | Administrator configuration, secret references, redacted audit. |
| `POST /internal/v1/crawl-jobs/claim`, `/{id}/heartbeat`, `/{id}/complete` | Worker-authenticated leased execution with fencing tokens. |

Return RFC-style problem bodies for errors: `type`, `title`, `status`, `detail`, `request_id`, and validation fields; omit secrets and internal traces. Use 409 for optimistic-lock conflicts, 422 for invalid query specifications, 429 for limits, and 503 with explicit stale metadata for unavailable dependencies.

## Contract D — metric and freshness reference code

Implement in `services/news-analytics/app/domain/metrics.py`:

```python
from dataclasses import dataclass


@dataclass(frozen=True)
class Backlog:
    value: int | None
    reason: str | None


def spark_backlog(
    earliest: int, latest: int, completed_end: int | None, fresh: bool
) -> Backlog:
    if not fresh or completed_end is None:
        return Backlog(None, "progress_unavailable")
    if completed_end < earliest:
        return Backlog(None, "retention_gap")
    if completed_end > latest:
        return Backlog(None, "offset_generation_mismatch")
    return Backlog(latest - completed_end, None)


def ratio(numerator: int, denominator: int) -> float | None:
    if numerator < 0 or denominator < 0 or numerator > denominator:
        raise ValueError("invalid cohort counts")
    return numerator / denominator if denominator else None
```

Test anchor:

```python
from app.domain.metrics import spark_backlog, ratio


def test_missing_progress_is_unknown_not_zero():
    assert spark_backlog(0, 100, None, True).value is None
    assert spark_backlog(0, 100, 70, True).value == 30
    assert spark_backlog(50, 100, 40, True).reason == "retention_gap"
    assert ratio(0, 0) is None
```

Metrics use bounded labels (service, stage, configured source, sink, endpoint template, status class, model kind/version under a retention budget). HTTP labels must use route templates, not actual article URLs. Full model fingerprints belong in inventory/events; expose a controlled active-version label only if it stays bounded.

## Verification commands and TDD loop

Each numbered task below has five actions: write the named behavioral tests, run them red, implement the described behavior in the listed files, run them green, and commit the listed files. Large tasks list smaller implementation slices; execute the red/green loop once per slice rather than building all slices before testing. Treat each test/implementation slice as a short work unit and stop expanding it when it needs a separate decision.

Commands referenced by tasks:

```powershell
# Root: create the host analytics environment once.
py -3.11 -m venv services/news-analytics/.venv
services/news-analytics/.venv/Scripts/python -m pip install -e "services/news-analytics[dev]"

# Analytics working directory: services/news-analytics.
.venv/Scripts/python -m pytest tests/unit/test_identity.py -q

# Root: isolated integration dependencies (created in Task 02).
docker compose -p news-analytics-test -f compose.analytics-test.yml up -d --wait postgres kafka
docker compose -p news-analytics-test -f compose.analytics-test.yml run --rm analytics-test pytest tests/integration -q

# Root: streamer checks after each streamer change.
docker build --target test -t news-streamer-test services/news-streamer
docker run --rm news-streamer-test

# Root: scraper checks after each scraper change.
docker build --target test -t news-scraper-test services/news-scraper
docker run --rm news-scraper-test

# Frontend working directory: apps/analytics-web.
npm ci
npm run test -- --run
npm run typecheck
npm run build
```

For a new behavioral test, red means the intended assertion fails because the behavior is missing. Import errors are acceptable only for a new module's first scaffold; dependency or environment errors are not evidence of a meaningful failing test. Green means the focused tests pass and existing affected tests remain green. Include actual counts in execution notes.

For root-tracked tasks, commit with `git add <the exact files listed for that task>` then `git commit -m "<task message>"`. For submodule tasks, use `git -C <submodule> add <paths relative to it>` and `git -C <submodule> commit -m "<task message>"`. Explicit file lists are mandatory; task directory lists below denote only newly created/modified files for that task, not all unrelated content under the directory.

## Phase 1 — working article explorer backed by durable data

### Task 01: Freeze event contracts and executable identity vectors

**Files:** Create `contracts/analytics/v1/event.schema.json`, `contracts/analytics/v1/article-metadata.schema.json`, the fixture files listed in Contract A, `services/news-analytics/app/domain/identity.py`, `services/news-analytics/tests/unit/test_identity.py`, `docs/analytics/data-dictionary.md`.

1. Write tests for stable identity, topic recreation changing transport identity, same URL/different content changing revision identity, invalid coordinates, legacy records, and both enriched-before-raw fixtures.
2. Run `python -m pytest services/news-analytics/tests/unit/test_identity.py -q` using Python 3.11 with pytest installed; expect the missing identity implementation to fail. If pytest is unavailable, first perform Task 02's environment-only slice, then return here.
3. Implement Contract A's complete identity functions. Create schemas with required version/type fields and explicit size/type constraints; document allowable additional article fields. Commit shared test vectors rather than importing Python code across Git submodule boundaries.
4. Run the identity test module; validate every JSON fixture against its intended schema, including expected validation failures. Expected: all tests pass and invalid fixtures are explicitly classified.
5. Commit: `docs: define analytics identity and event contracts`.

### Task 02: Bootstrap the analytics API and isolated test infrastructure

**Files:** Create `services/news-analytics/pyproject.toml`, `requirements.lock`, `Dockerfile`, `.dockerignore`, `app/__init__.py`, `app/main.py`, `app/config.py`, `app/db.py`, `tests/conftest.py`, `tests/unit/test_health.py`, `tests/unit/test_config.py`, `compose.analytics-test.yml`, `infra/analytics/test.env.example`.

1. Write tests: `/health` is process liveness; `/ready` fails when PostgreSQL is unavailable; credentials never appear in readiness output; invalid bounds fail startup configuration.
2. Run from analytics directory: `.venv/Scripts/python -m pytest tests/unit/test_health.py tests/unit/test_config.py -q`; expect missing app/config behavior.
3. Slice A: package and app factory with dependency overrides. Slice B: validated settings for database/Kafka, generation, retention, query limits, secrets, and auth mode. Slice C: production/test image targets and isolated Compose PostgreSQL/Kafka; tests use a distinct project and volumes, with no production volume mounts. Use FastAPI lifespan for resource pools; keep readiness independent of optional Prometheus availability.
4. Run focused tests and build the analytics test image. Expected: liveness 200, database-down readiness 503, configuration errors explicit, health payloads redacted.
5. Commit: `build: scaffold analytics service and integration harness`.

### Task 03: Create the article schema and deterministic projection repository

**Files:** Create `services/news-analytics/alembic.ini`, `migrations/env.py`, `migrations/versions/0001_article_projection.py`, `app/models/articles.py`, `app/repositories/articles.py`, `app/domain/normalization.py`, `tests/integration/test_article_projection.py`, `tests/integration/test_migrations.py`.

1. Write tests for duplicate receipt insertion, same URL/two revisions, enriched-first arrival, raw updates preserving results, late events not overwriting newer latest state, invalid confidence, and null publication timestamps.
2. Run in test container: `pytest tests/integration/test_article_projection.py tests/integration/test_migrations.py -q`; expect missing schema/projection failures.
3. Slice A: migration and indexes from Contract B. Slice B: normalization with timestamp/score/size limits and bounded quarantine. Slice C: transactional upserts; latest ordering uses validated scraped time with explicit received-time fallback, then source transport order, then immutable event ID. Model result order uses actual processing outcome metadata; ingestion time alone cannot select “newest.” Preserve ambiguous legacy ordering as a warning.
4. Repeat focused tests on real PostgreSQL, not SQLite. Apply migrations to an empty database and a fixture database with existing rows; assert index presence and data preservation.
5. Commit: `feat: persist article receipts revisions and latest projections`.

### Task 04: Implement replay-safe Kafka ingestion

**Files:** Create `services/news-analytics/app/ingestion/consumer.py`, `app/ingestion/projector.py`, `app/ingestion/leases.py`, `app/ingestion/main.py`, `tests/integration/test_consumer_recovery.py`, `tests/integration/test_ingestion_coverage.py`.

1. Write failure-injection tests: crash before DB commit; crash after DB commit/before Kafka commit; rebalance while writing; PostgreSQL outage; enriched-first delivery; poison record; retained-offset gap; two owners competing for one partition.
2. Run `pytest tests/integration/test_consumer_recovery.py tests/integration/test_ingestion_coverage.py -q` in the analytics test container; expect absent consumer/recovery behavior.
3. Slice A: independent `raw_news` and `enriched_news` handlers plus a receipt-only `pipeline_events` handler. Task 10 adds operational projections and reprojects already retained event receipts; until then, capabilities report operational history unavailable. Slice B: transactionally persist receipts/projections/next-offset; acknowledge afterward. Slice C: fenced leases and rebalance callbacks; discard stale-owner writes. Slice D: initial earliest-retained/high-water capture and coverage status. Unknown schemas are quarantined with their receipt, allowing durable forward progress; database failures must not advance offsets.
4. Run failure tests against Kafka/PostgreSQL. Expected: one logical projection per event, no acknowledged-but-unpersisted data, explicit retention-gap state, no crash loop on malformed JSON.
5. Commit: `feat: ingest Kafka history with durable offsets and recovery`.

### Task 05: Add login, sessions, authorization, and ownership

**Files:** Create `services/news-analytics/migrations/versions/0002_access_and_workspace.py`, `services/news-analytics/app/auth/local.py`, `services/news-analytics/app/auth/sessions.py`, `services/news-analytics/app/auth/permissions.py`, `services/news-analytics/app/api/auth.py`, `services/news-analytics/app/cli/bootstrap_admin.py`, `services/news-analytics/tests/integration/test_auth.py`, `services/news-analytics/tests/integration/test_permissions.py`.

1. Write tests for login/logout/expiry, hashed session storage, CSRF rejection, disabled users, role matrix, and repository-level ownership policy. Artifact/job route-level ID-guessing tests are added with those routes in Tasks 21–22; this task tests the shared permission policy with fixtures.
2. Run `pytest tests/integration/test_auth.py tests/integration/test_permissions.py -q`; expect missing authentication and authorization.
3. Slice A: Argon2 password verification and generated bootstrap secret consumed once. Slice B: server-side sessions, HttpOnly/SameSite cookies, HTTPS secure-cookie mode, trusted origins and CSRF validation. Slice C: permissions `read`, `analyze`, `operate`, `admin`; enforce on the server. Viewer reads shared data; analyst saves views/exports/reviews; operator runs crawl/replay; admin changes users/integrations/retention. Ownership is an additional check, not a role substitute. Rate-limit login by bounded keys.
4. Run tests and verify errors never expose whether a forbidden object belongs to another user. Expected: unauthorized 401, forbidden 403/404, valid authorized access 200.
5. Commit: `feat: secure analytics access with sessions roles and ownership`.

**Migration ordering:** `0001_article_projection` → `0002_access_and_workspace` → `0003_operational_history` → `0004_jobs_and_reports` → `0005_alerts_and_rollups`. Each commit must have a valid chain. Foreign keys to later groups are added only when those groups exist; unknown legacy model provenance remains nullable.

### Task 06: Build article search, filters, cursors, and details

**Files:** Create `services/news-analytics/app/api/articles.py`, `app/api/capabilities.py`, `app/schemas/queries.py`, `app/queries/articles.py`, `app/queries/cursors.py`, `tests/integration/test_article_queries.py`, `tests/unit/test_cursor.py`.

1. Write tests for full-text search, all supported filters, stable tie sorting, invalid fields/operators, cursor tampering/filter mismatch/expiry, null timestamps, query limits, and article-body omission from list responses.
2. Run `pytest tests/integration/test_article_queries.py tests/unit/test_cursor.py -q`; expect missing routes/query behavior.
3. Slice A: typed query parsing from Contract C. Slice B: parameterized SQL with an allowlist mapping sort keys to SQLAlchemy columns; signed cursors encode filter hash and unique tie-breaker. Slice C: bounded detail/revision/lineage queries plus capability/coverage envelopes. Return exact/estimated/unavailable count type explicitly; do not run an expensive exact total on every keystroke. Give full-text and export queries independent statement timeouts.
4. Run tests and use `EXPLAIN (ANALYZE, BUFFERS)` on realistic indexed fixtures. Expected: all query semantics pass and no unbounded query path reaches the database.
5. Commit: `feat: expose bounded article search and lineage APIs`.

### Task 07: Establish the accessible UI shell and API client

**Files:** Create `apps/analytics-web/package.json`, `package-lock.json`, `tsconfig.json`, `vite.config.ts`, `index.html`, `src/main.tsx`, `src/app/router.tsx`, `src/app/providers.tsx`, `src/lib/api.ts`, `src/lib/queryKeys.ts`, `src/styles/tokens.css`, `src/components/AppShell.tsx`, `src/components/DataState.tsx`, `src/features/auth/LoginPage.tsx`, `src/components/AppShell.test.tsx`, `src/lib/api.test.ts`.

1. Write tests for protected navigation, login expiry, keyboard focus, global filters in URLs, theme persistence, UTC/display-time conversion, and loading/error/stale/empty state distinctions.
2. Run `npm run test -- --run src/components/AppShell.test.tsx src/lib/api.test.ts`; expect missing shell/client behavior after test tooling is bootstrapped.
3. Slice A: pin dependencies and configure Vitest/Testing Library. Slice B: routes/navigation and responsive shell from the design. Slice C: typed fetch client, problem responses, credentials/CSRF, request cancellation, query-key factories containing every filter. Slice D: reusable `DataState` with explicit observation age; no demo fallback in live mode. Generate API types from versioned OpenAPI and fail CI when stale.
4. Run focused tests, `npm run typecheck`, and `npm run build`. Expected: keyboard-operable shell and successful production build with no embedded credentials.
5. Commit: `feat: add analytics console shell and authenticated client`.

### Task 08: Deliver the article table and inspector

**Files:** Create `apps/analytics-web/src/features/articles/ArticlesPage.tsx`, `ArticleTable.tsx`, `ArticleFilters.tsx`, `ArticleDrawer.tsx`, `RevisionList.tsx`, `LineageTimeline.tsx`, `columns.tsx`, `filterCodec.ts`, `ArticlesPage.test.tsx`, `ArticleDrawer.test.tsx`, `tests/e2e/articles.spec.ts`.

1. Write tests for search/filter URL round-trip, server-side pagination/sorting, selection surviving column changes, new-data refresh banner, missing provenance, body rendering as text, and keyboard open/close returning focus to the row.
2. Run `npm run test -- --run src/features/articles`; expect missing table interactions.
3. Slice A: TanStack Table server-side mode with page-size limits and virtualization. Slice B: column visibility/order/width/pinning, density, row selection scoped to a known result set. Slice C: inspector tabs for body, model output, JSON, versions, duplicates, and observed lineage. Slice D: clear latest/revision/receipt grain switching and coverage banners. Selection across all matches is a frozen server job specification, not a browser array of millions of IDs. External links allow only HTTP(S) and use safe link attributes.
4. Run component tests and `npx playwright test tests/e2e/articles.spec.ts` against the test API. Expected: a chart-compatible filter URL retrieves the same cohort and legacy lineage is visibly incomplete.
5. Commit: `feat: add article explorer with version and lineage inspection`.

## Phase 2 — trustworthy operational evidence

### Task 09: Preserve source identity and correct inference correlation

**Files:** Modify `services/news-streamer/stream.py` at `news_item_schema`, `parse_raw_news`, `prepare_base_dataframe`, model-call adapters, and `make_foreach_batch_writer`; modify `api_client.py`, `sinks.py::ENRICHED_KAFKA_COLUMNS`; create `identity.py`, `tests/test_lineage.py`; modify `tests/test_parsing.py`, `tests/test_api_client.py`, `tests/test_kafka_sink.py`.

1. Add regression tests with two fingerprints for the same URL in one batch; assert exactly two corresponding outcomes, no join multiplication, unchanged actual URL hash, and preserved raw transport coordinates. Add duplicate-input and replay-ID tests.
2. Run streamer Docker test image; expect the two-version and coordinate tests to fail under current behavior.
3. Slice A: preserve Kafka topic/partition/offset/timestamp and derive event/revision identities. Slice B: infer once per unique revision within a batch and use an opaque revision correlation key in the API's existing echoed `url_hash` field; map responses back by that key and retain the real article URL hash in outputs. Join results to each input event explicitly. Slice C: attach versioned `_pipeline` metadata and stable logical processing IDs; require actual model-version provenance from Task 12 or mark it unknown for legacy API responses. Keep schema additions backward compatible.
4. Run streamer tests. Expected: one output per distinct input event, correct revision results, no collision between two revisions of one URL, and old fields still present. Existing Parquet schema readers must tolerate additive metadata.
5. Commit inside streamer: `fix: preserve article lineage and correlate inference by revision`.

### Task 10: Persist operational events and expose delivery truth

**Files:** Create `services/news-analytics/migrations/versions/0003_operational_history.py`, `services/news-analytics/app/ingestion/events.py`, `services/news-analytics/app/repositories/operations.py`, `services/news-analytics/tests/integration/test_event_projection.py`; create `services/news-streamer/telemetry.py`, `services/news-streamer/tests/test_telemetry.py`; modify `services/news-streamer/stream.py` and `services/news-streamer/sinks.py`; extend `services/news-streamer/tests/test_batch_writer.py`.

1. Write tests for idempotent event projection, optional telemetry publisher failure, a required Kafka sink failure propagating to Spark, Parquet retry behavior, and sink completion remaining distinct from batch processing completion.
2. Run analytics event tests and streamer Docker tests; expect missing events and required-sink failure behavior to fail.
3. Slice A: operational schema and projections from Contract B. Slice B: bounded nonblocking telemetry publisher with dropped-event counters and shutdown flush limits. Slice C: raise required-sink failures; default Kafka and Parquet are required when enabled, configurable explicitly. Slice D: make Parquet batch output retry-safe using a persisted checkpoint-generation ID and deterministic batch destination with staging/commit marker on the local mounted filesystem. Include `ingest_date` in the hierarchy; expose a committed-manifest inventory to importers. Never overwrite a different generation. Kafka may replay after a partial sink failure; logical output IDs make projection idempotent. Do not promise an atomic transaction across Kafka and Parquet.
4. Run tests including failure after Kafka success but before Parquet success, then retry. Expected: batch fails when a required sink fails; retry yields one logical result in analytics, one committed Parquet batch, and accurate attempt history. Unknown sink outcomes remain unknown.
5. Commit each repository's files separately: `feat: record operational events and required sink outcomes`.

### Task 11: Instrument crawler runs and acknowledged delivery

**Files:** Create `services/news-scraper/news_scraper/extensions/telemetry.py`, `news_scraper/telemetry.py`, `tests/test_telemetry.py`, `tests/test_kafka_delivery.py`; modify `crawl.py`, `news_scraper/settings.py`, `news_scraper/pipelines.py`, `news_scraper/sinks/kafka.py`, `requirements.txt` as needed.

1. Write tests distinguishing extracted items from acknowledged sends, asynchronous producer failure from success, idle source from failed run, crash/heartbeat expiry, and telemetry outage from delivery outage.
2. Run scraper Docker tests; expect missing telemetry and acknowledgement accounting.
3. Slice A: assign run/source identifiers and attach Scrapy lifecycle/stat signals. Slice B: instrument Kafka futures with bounded callbacks; record acknowledgements/failures and report unresolved sends on close. Repair the sink `close` argument contract so normal shutdown actually flushes. Slice C: emit run start/progress/end with request status families, extraction counts, rejection reasons and delivery counts. Slice D: configure source expectations separately from last observed activity. Ensure failures previously swallowed by `SinkPipeline` produce failed/degraded run outcomes; telemetry publication itself remains optional.
4. Run tests with fake producer futures and a real Kafka smoke case. Expected: no reported successful delivery before acknowledgement, failure details preserved, and missing completion marks a run interrupted after heartbeat expiry.
5. Commit inside scraper: `feat: track crawl lifecycle and acknowledged article delivery`.

### Task 12: Add multi-worker model metrics and actual version provenance

**Files:** Create `services/news-model-api/app/metrics.py`, `app/model_metadata.py`, `gunicorn.conf.py`, `docker-entrypoint.sh`, `tests/test_metrics.py`, `tests/test_model_metadata.py`; modify `app/main.py`, `app/schemas.py`, `app/model_registry.py`, `Dockerfile`, `requirements.txt`; update streamer adapter/tests from Task 09.

1. Write tests for request versus item counters, error histograms, non-inference routes excluded from inference latency, bounded label values, model inventory redaction, and version IDs attached to each result from the actual loaded model.
2. Run model API pytest through its development/test environment; expect absent Prometheus and version fields. Add a two-Gunicorn-worker integration test rather than relying solely on monkeypatched single-process counters.
3. Slice A: artifact digest computed once on load, sanitized model metadata, additive optional result fields for model version and preprocessing version. Slice B: `/metrics/prometheus` with counters/histograms and a separate model inventory route; retain JSON `/metrics`. Slice C: multiprocess directory set before worker imports, cleared only by the owning container entrypoint before workers start, and dead-worker cleanup hook. Version changes during a batch must use the result's actual registry object, not a later inventory lookup.
4. Run unit tests plus two-worker scrape test; kill/restart one worker and verify totals remain meaningful, histogram samples aggregate, no per-request labels explode, and API response compatibility holds.
5. Commit model API and streamer changes separately: `feat: expose model telemetry and artifact provenance`.

### Task 13: Collect Spark progress, Kafka offsets, and dependency health

**Files:** Create `services/news-streamer/progress.py`, `tests/test_progress.py`; modify `stream.py::start_news_stream`; create `services/news-analytics/app/collector/main.py`, `app/collector/kafka.py`, `app/collector/health.py`, `app/collector/exporter.py`, `app/domain/metrics.py`, `tests/unit/test_metrics.py`, `tests/integration/test_collector.py`; create `infra/analytics/prometheus.yml`.

1. Write Contract D tests plus stale progress, topic recreation, retention gap, collector timeout, one-shot scraper idle, completed-versus-started batches, and active-model label budget tests.
2. Run analytics focused tests and streamer Docker tests; expect missing progress and collector behavior.
3. Slice A: attach StreamingQueryListener and periodic heartbeat without moving Spark processing into the UI. Persist checkpoint generation beside the checkpoint location; query-run IDs may change after restart. Slice B: Kafka admin offset snapshots and analytics durable-offset measurements. Slice C: calculate Spark backlog only from completed source offsets, with observed timestamps and generation checks. Slice D: probe health/storage using bounded timeouts and expose collector/process metrics. Export zeros only when genuinely observed, never when probes failed.
4. Run tests with a paused streamer and progressing analytics consumer. Expected: independent lag values, healthy but idle source, stale/unknown values after stopped heartbeats, and no reliance on Spark consumer-group commits.
5. Commit service changes separately: `feat: collect pipeline progress backlog and dependency health`.

### Task 14: Build overview, streaming, source-run, and event screens

**Files:** Create `services/news-analytics/app/api/operations_read.py`, `app/queries/operations.py`, `app/queries/prometheus.py`, `tests/integration/test_operations_queries.py`; create `apps/analytics-web/src/features/overview/OverviewPage.tsx`, `features/streaming/StreamingPage.tsx`, `features/streaming/BatchDrawer.tsx`, `features/sources/SourcesPage.tsx`, `features/sources/RunDrawer.tsx`, `features/events/EventsPage.tsx`, and adjacent `*.test.tsx` files.

1. Write tests for incident-first overview, pipeline stage drill-down, stale metrics with last-observed time, sink partial failure, expected-idle sources, event pagination, and no leaked article body in routine logs.
2. Run analytics operations tests and `npm run test -- --run src/features/overview src/features/streaming src/features/sources src/features/events`; expect missing views/queries.
3. Slice A: named Prometheus query catalog with time bounds, step limits and whitelisted selectors. Slice B: topology and state cards. Slice C: Spark batch/partition and source-run tables. Slice D: searchable structured events with correlation links and bounded message previews. Poll live status at 10–15 seconds with visibility-aware cancellation; pause retains visible as-of time. Missing metrics do not remove incident evidence already stored.
4. Run tests and an end-to-end case that stops the model API. Expected: readiness degradation is visible, the affected stage and batches are linked, and the explorer remains readable.
5. Commit: `feat: add live pipeline operations dashboards`.

## Phase 3 — advanced analysis and customization

### Task 15: Implement the bounded analytics query engine

**Files:** Create `services/news-analytics/app/schemas/analytics.py`, `app/queries/catalog.py`, `app/queries/aggregates.py`, `app/api/analytics.py`, `tests/integration/test_aggregates.py`, `tests/unit/test_analytics_spec.py`.

1. Write tests for shared filter parity with the table, UTC half-open ranges, DST display grouping, current/prior periods, zero denominator, top-N plus “Other,” confidence bins, distinct article versus receipt grain, and late-result correction.
2. Run `pytest tests/integration/test_aggregates.py tests/unit/test_analytics_spec.py -q`; expect missing query catalog and computations.
3. Slice A: metric/dimension/operator allowlists. Slice B: counts, eligible proportions, latency distributions, field completeness, source/category/sentiment groups and confidence histograms. Slice C: time buckets and comparison periods with sample counts and coverage. Slice D: bounded text-term frequency from an explicit tokenization/stopword policy, labeled as lexical terms rather than semantic topics. Add rollups only for compatible grains; retain direct-query fallback and record their watermark. Do not average confidence across unrelated model versions as accuracy.
4. Run query fixture tests against hand-calculated expected results and database query plans. Expected: exact grain/denominator parity, no SQL injection path, and insufficient data represented explicitly.
5. Commit: `feat: add consistent article analytics and comparison queries`.

### Task 16: Add built-in analyst dashboards and cross-filtering

**Files:** Create `apps/analytics-web/src/components/charts/Chart.tsx`, `ChartTable.tsx`, `MetricCard.tsx`, `src/features/insights/ContentDashboard.tsx`, `SourceComparison.tsx`, `ConfidenceDashboard.tsx`, `chartFilters.ts`, `ContentDashboard.test.tsx`, `tests/e2e/cross-filter.spec.ts`.

1. Write tests for chart selection translating to the canonical filter codec, clear-filter undo, comparison legend, zero/unknown difference, chart table accessibility, and metric-definition tooltips.
2. Run `npm run test -- --run src/features/insights src/components/charts`; expect missing chart interactions.
3. Slice A: common ECharts adapter with resize/dispose, reduced-motion setting, accessible descriptions and table alternative. Slice B: content/source/model overview templates using Contract C queries. Slice C: cross-filter events to article explorer; unsupported click semantics must not silently approximate a cohort. Slice D: image export with title, timezone, as-of and filter context.
4. Run tests and `npx playwright test tests/e2e/cross-filter.spec.ts`. Expected: clicked source/category/time bucket opens exactly matching article filters; keyboard users can perform the same action.
5. Commit: `feat: add interactive content and source analytics dashboards`.

### Task 17: Add quality diagnostics and review workflows

**Files:** Create `services/news-analytics/app/domain/quality.py`, `app/api/quality.py`, `app/api/reviews.py`, `app/queries/quality.py`, `tests/integration/test_quality.py`, `tests/integration/test_reviews.py`; create `apps/analytics-web/src/features/quality/QualityPage.tsx`, `QuarantineTable.tsx`, `ReviewPanel.tsx`, `QualityPage.test.tsx`.

1. Write tests for missing text, malformed timestamps, repeated fingerprints across URLs, same URL revisions, partial enrichment, impossible confidence values, truncated payload previews, and review permissions.
2. Run analytics quality/review tests and the frontend quality module; expect absent quality rules and workflow.
3. Slice A: versioned deterministic quality flags and denominators. Slice B: data quality/source breakdowns and quarantine explorer. Slice C: human review labels with reviewer/version/sample provenance, optimistic concurrency, and audit. Missing publication time is a completeness issue, not a reason to erase otherwise usable news. Reviewed labels never overwrite historical model predictions.
4. Run tests. Expected: bad records remain inspectable within retention limits, quality findings drill down to exact records, and review history preserves actor/model/sample context.
5. Commit: `feat: add data quality diagnostics and reviewed labels`.

### Task 18: Add model catalog, training manifests, and drift views

**Files:** Create `contracts/analytics/v1/training-run.schema.json`, `services/news-analytics/app/cli/import_training.py`, `app/api/models.py`, `app/queries/models.py`, `app/domain/drift.py`, `tests/integration/test_models.py`, `tests/unit/test_drift.py`; create `apps/analytics-web/src/features/models/ModelsPage.tsx`, `TrainingRuns.tsx`, `ModelDetail.tsx`, `ModelsPage.test.tsx`; modify `model-training/news-classifier/train_topic_model.py` and `model-training/news-sentiment-analysis/train_sentiment.py` only at artifact-save completion; add `tests/test_run_manifest.py` in each training repository.

1. Write tests for DBpedia labels displayed verbatim, legacy unknown model versions, bounded manifest imports, artifact hash linkage, drift minimum samples, distribution smoothing, and reviewed confusion matrices with explicit sample selection.
2. Run analytics model/drift tests, frontend model tests, and training manifest tests with mocked artifacts; expect missing catalog/import behavior. No model training is required for these tests.
3. Slice A: register serving metadata and import existing manifests with source attribution. Slice B: save a JSON manifest after successful future training, without importing/executing an arbitrary artifact. Slice C: category-distribution Jensen–Shannon divergence and confidence-distribution comparison with fixed bins and matched baselines; expose sample sizes and model versions. Slice D: training history, evaluation metrics, optional learning curves, and reviewed-label analysis. Accuracy is never inferred from unlabeled production data.
4. Run tests including identical distributions giving zero divergence, insufficient samples yielding unavailable, and different label vocabularies refusing an invalid comparison.
5. Commit each affected repository separately: `feat: track model provenance training runs and drift`.

### Task 19: Persist views, dashboard revisions, and annotations

**Files:** Create `services/news-analytics/app/schemas/dashboard.py`, `app/api/workspace.py`, `app/repositories/workspace.py`, `tests/integration/test_workspace.py`; create `apps/analytics-web/src/features/workspace/SavedViews.tsx`, `Annotations.tsx`, `workspaceApi.ts`, `SavedViews.test.tsx`.

1. Write tests for private/workspace visibility, cross-user access, saved-filter round-trip, optimistic-lock conflict, dashboard publish/clone/revision history, deleted owners, and annotations rendered as plain text.
2. Run analytics workspace tests and frontend saved-view tests; expect missing persistence and authorization behavior.
3. Slice A: saved view and column preferences. Slice B: validated dashboard documents with widget/query schema versions and immutable published revisions. Slice C: annotations attached to a defined article/run/incident/time window. Use version/ETag checks; return 409 on competing edits instead of silently overwriting. Share links require authentication and access to the referenced object.
4. Run tests with two sessions editing the same object. Expected: one succeeds, the stale edit gets a clear conflict, and another user's private objects remain inaccessible.
5. Commit: `feat: persist analyst views dashboards and annotations`.

### Task 20: Build the dashboard composer

**Files:** Create `apps/analytics-web/src/features/dashboards/DashboardsPage.tsx`, `DashboardEditor.tsx`, `WidgetPicker.tsx`, `WidgetQueryEditor.tsx`, `WidgetGrid.tsx`, `DashboardEditor.test.tsx`, `tests/e2e/dashboard-builder.spec.ts`.

1. Write tests for add/remove/reorder/resize, keyboard layout controls, invalid metric/dimension combinations, bounded widget counts, unsaved changes, reload persistence, clone, and publish revision.
2. Run `npm run test -- --run src/features/dashboards`; expect missing composer behavior.
3. Slice A: template chooser and maximum 24 widgets per dashboard. Slice B: allowlisted widget/query configuration backed by `/analytics/catalog`; no SQL editor. Slice C: grid layout plus accessible move/size controls. Slice D: draft/published flow and revision comparison. Deduplicate identical queries and cap active dashboard requests; cancel stale queries after filter edits.
4. Run component tests and `npx playwright test tests/e2e/dashboard-builder.spec.ts`. Expected: a user-created dashboard survives reload, uses real saved queries, and is fully operable without drag gestures.
5. Commit: `feat: add customizable saved dashboard builder`.

## Phase 4 — durable reports, alerts, and operator actions

### Task 21: Implement durable jobs, leases, cancellation, and audit

**Files:** Create `services/news-analytics/migrations/versions/0004_jobs_and_reports.py`, `services/news-analytics/app/jobs/store.py`, `services/news-analytics/app/jobs/worker.py`, `services/news-analytics/app/jobs/handlers.py`, `services/news-analytics/app/api/jobs.py`, `services/news-analytics/app/domain/audit.py`, `services/news-analytics/tests/integration/test_job_leases.py`, `services/news-analytics/tests/integration/test_job_api.py`.

1. Write tests for competing workers, lease expiry, stale-worker completion rejected by epoch, retryable versus irreversible jobs, cancellation, idempotency-key reuse with different payload rejected, owner permissions, and redacted audit.
2. Run `pytest tests/integration/test_job_leases.py tests/integration/test_job_api.py -q`; expect missing lease/state machine behavior.
3. Slice A: transactionally claim with `FOR UPDATE SKIP LOCKED`, increment fencing epoch, commit before doing work. Slice B: heartbeats and conditional completion matching owner/epoch; transitions `queued → running → succeeded|failed|cancelled|interrupted`. Slice C: cooperative cancellation and per-handler retry policy. Slice D: actor/reason/idempotency/audit records. Automatically retry only handlers designed for safe repetition; interrupted external crawl side effects require explicit operator retry.
4. Run tests killing one worker mid-job. Expected: no stale owner can mark a replacement attempt complete, completed exports are not regenerated unintentionally, and uncertain crawl outcomes remain interrupted.
5. Commit: `feat: add durable audited background jobs`.

### Task 22: Implement reproducible exports and scheduled reports

**Files:** Create `services/news-analytics/app/jobs/exports.py`, `app/jobs/reports.py`, `app/jobs/schedules.py`, `app/api/exports.py`, `app/api/reports.py`, `app/storage/artifacts.py`, `tests/integration/test_exports.py`, `tests/integration/test_schedules.py`; create `apps/analytics-web/src/features/reports/ReportsPage.tsx`, `ExportDialog.tsx`, `ReportScheduleForm.tsx`, `ReportsPage.test.tsx`.

1. Write tests for snapshot consistency under concurrent ingestion, CSV formula cells, selected-columns scope, expired/unauthorized downloads, path traversal, disk quota, cancellation cleanup, duplicate schedule ticks, and DST transitions.
2. Run analytics export/schedule tests and frontend report tests; expect absent export/report behavior.
3. Slice A: job captures resolved time range/filter/grain; bounded repeatable-read transaction streams rows into an artifact, committing/closing on completion or cancellation. Cap rows, bytes, and execution time; use a dedicated connection pool so long exports cannot exhaust API capacity. Slice B: CSV, JSONL, Parquet serializers and manifest with filter/version/coverage/checksum. Neutralize spreadsheet formulas, including leading whitespace/control characters before `=`, `+`, `-`, or `@`. Slice C: stored report snapshots with charts/tables and in-app availability. Slice D: schedules in explicit IANA timezone, unique schedule/fire-time key, documented skip/coalesce policy for downtime. External delivery remains disabled until configured.
4. Run tests while inserting new records. Expected: one internally consistent exported artifact, owner-only downloads, deterministic schedule behavior, and cancellation leaves no downloadable partial file.
5. Commit: `feat: add reproducible data exports and scheduled reports`.

### Task 23: Implement alert evaluation and incident history

**Files:** Create `services/news-analytics/migrations/versions/0005_alerts_and_rollups.py`, `services/news-analytics/app/alerts/evaluator.py`, `services/news-analytics/app/alerts/state.py`, `services/news-analytics/app/alerts/delivery.py`, `services/news-analytics/app/api/alerts.py`, `services/news-analytics/app/jobs/alerts.py`, `services/news-analytics/tests/unit/test_alert_state.py`, `services/news-analytics/tests/integration/test_alerts.py`.

1. Write tests for persistence windows, hysteresis, minimum samples, explicit no-data policy, expected-idle source schedules, acknowledgement without recovery, expiring silences, rule edits during an incident, and one incident per stable fingerprint.
2. Run `pytest tests/unit/test_alert_state.py tests/integration/test_alerts.py -q`; expect missing state machine and persistence.
3. Slice A: allowlisted rule specification backed by analytics/metric catalog. Slice B: transition normal/pending/firing/no-data and record resolved incident events; absence of samples cannot prove recovery. Slice C: incident deduplication and transactional in-app notification. Slice D: optional notification outbox with configured destination allowlist, redacted secrets, timeouts, bounded retries, delivery status and idempotency key. Use PostgreSQL as the single application-alert authority.
4. Run time-controlled tests. Expected: short spikes do not page, missing data has a visible policy-driven result, acknowledged incidents still fire until the condition recovers, and schedule pauses prevent false source-freshness incidents.
5. Commit: `feat: evaluate pipeline alerts and retain incident history`.

### Task 24: Build alert management and incident triage

**Files:** Create `apps/analytics-web/src/features/alerts/AlertsPage.tsx`, `RuleEditor.tsx`, `IncidentDetail.tsx`, `SilenceDialog.tsx`, `AlertsPage.test.tsx`, `tests/e2e/incident-triage.spec.ts`.

1. Write tests for rule preview, validation, time-window context, acknowledge/snooze permissions, incident notes, firing versus acknowledged state, and expired silence indicators.
2. Run `npm run test -- --run src/features/alerts`; expect missing triage interactions.
3. Slice A: rule list/editor using catalog-backed fields and thresholds with units. Slice B: incident timeline including state changes, affected stages and exact triggering queries. Slice C: acknowledge/note/silence actions with reason and audit. Slice D: connect incident links from Overview and source/model views. Display notification delivery status separately from incident status.
4. Run component tests and `npx playwright test tests/e2e/incident-triage.spec.ts`; induce a test model outage and recovery. Expected: one incident lifecycle and working drill-down to the affected window.
5. Commit: `feat: add alert rules and incident triage interface`.

### Task 25: Add managed crawl execution and schedules

**Files:** Create `services/news-scraper/control_worker.py`, `tests/test_control_worker.py`; modify `crawl.py` to accept validated `--spider`, `--run-id`, and bounded execution settings; create `services/news-analytics/app/api/crawl_jobs.py`, `app/jobs/crawls.py`, `tests/integration/test_crawl_jobs.py`; extend telemetry from Task 11.

1. Write tests rejecting unregistered spiders/arbitrary shell arguments, job claim authentication, duplicate claim, stale fencing epoch, cancellation, runtime limit, heartbeat loss, scheduled-run deduplication, and interrupted-job handling.
2. Run scraper Docker tests and analytics crawl-job tests; expect absent managed worker and validation behavior.
3. Slice A: expose a fixed spider registry without importing code that triggers `nltk.download` as a side effect; move any required tokenizer provisioning to image/runtime preparation. Slice B: worker claims a job with scoped credentials, launches an argument-list subprocess in its own container, reports heartbeats/progress/outcome. Slice C: graceful terminate then bounded kill of its own child only. Slice D: schedule/pause/resume managed jobs and enforce per-source concurrency. A worker lease expiry marks work interrupted; it does not automatically start another crawler against the same source.
4. Run fake-spider tests plus a controlled local HTTP fixture site. Expected: no real public crawl is needed for acceptance, no Docker socket is mounted, and no arbitrary command executes from a job payload.
5. Commit scraper and analytics changes separately: `feat: add managed crawl jobs and source schedules`.

### Task 26: Add bounded replay previews and execution

**Files:** Create `services/news-analytics/app/api/replay.py`, `app/jobs/replay.py`, `app/domain/action_preview.py`, `tests/integration/test_replay.py`; update `services/news-streamer` replay metadata handling/tests from Task 09.

1. Write tests for maximum selection size, expired previews, query changes invalidating preview, unauthorized replay, partially expired source data, duplicate job submissions, Kafka acknowledgement uncertainty, and replay preserving original lineage.
2. Run replay integration tests and streamer replay tests; expect missing preview/publication behavior.
3. Slice A: materialize selected receipt IDs and payload checksums into `job_items`; return count/examples/limits/expiry and a signed preview token. Slice B: require confirmation matching that frozen selection plus reason; no broad query is re-evaluated at send time. Slice C: publish only allowlisted article payloads to `raw_news` with stable per-item `replay_id` and `replay_of`, track acknowledged/uncertain outcomes, apply rate limit. Slice D: preserve logical replay identity across retries; downstream deduplication must distinguish explicit new replay jobs from repeated sends of one item.
4. Run a producer crash after send/before outcome update. Expected: at-least-once messages may occur, but one logical replay result appears and audit uncertainty is retained. Never reset production Kafka offsets or Spark checkpoints.
5. Commit: `feat: support previewed audited article replay`.

### Task 27: Add historical imports, coverage, and retention workers

**Files:** Create `services/news-analytics/app/jobs/imports.py`, `app/jobs/retention.py`, `app/api/imports.py`, `tests/integration/test_history_import.py`, `tests/integration/test_retention.py`; create `scripts/analytics_import.py`, `docs/analytics/history-and-retention.md`.

1. Write tests for importing legacy Parquet and new committed-batch manifests, reimporting the same file, resuming mid-file, evolving columns, partial/missing files, root-path escape, raw/enriched reconciliation, and retained aggregates after detail expiry.
2. Run `pytest tests/integration/test_history_import.py tests/integration/test_retention.py -q`; expect absent import and retention logic.
3. Slice A: read-only allowlisted mount, content checksums, row checkpoints and bounded chunk reads; no caller-supplied arbitrary filesystem path. Slice B: provenance-aware import via shared normalization; legacy rows never fabricate offsets/model versions. Slice C: expose per-dataset earliest/latest/complete-through coverage. Slice D: chunked deletion with foreign-key-safe ordering, artifact cleanup, audit, and configurable legal-hold-like retention override only if required later. Preserve the metadata needed to explain expired history. Mongo import is an explicit adapter only if a real collection is present.
4. Run import/restart/retention tests. Expected: repeat imports do not inflate counts, unreadable files produce visible partial coverage, and dashboards say when detail data has expired.
5. Commit: `feat: import historical articles and manage retention`.

### Task 28: Add optional Ollama analysis display and capability handling

**Files:** Create `services/news-analytics/app/domain/llm_analysis.py`, `tests/unit/test_llm_analysis.py`; modify article normalization/capabilities; create `apps/analytics-web/src/features/articles/LlmAnalysisPanel.tsx`, `LlmAnalysisPanel.test.tsx`.

1. Write tests for all fields absent, disabled/null fields, valid structured analysis, malformed JSON, incomplete schema, error result, unknown schema version, and very large output.
2. Run analytics LLM adapter tests and frontend panel tests; expect missing display/normalization adapter.
3. Slice A: optional parsing of `llm_analysis`, `llm_model`, `llm_inferred_at`, `llm_error` from the existing Ollama plan, bounded in size and rendered as untrusted text. Slice B: optional panel for summary/key points/entities/sentiment/caveats with model and timestamp. Slice C: clear unavailable/disabled/error states, preserving original raw JSON for authorized inspection. Do not start Ollama, download a model, or implement inference implicitly in this task.
4. Run tests against fixtures with and without the separate Ollama feature. Expected: console works fully without Ollama and shows real optional data when available.
5. Commit: `feat: display optional full-article model analysis`.

### Task 29: Build operations, audit, storage, and administration screens

**Files:** Create `services/news-analytics/app/api/settings.py`, `app/api/audit.py`, `tests/integration/test_settings.py`; create `apps/analytics-web/src/features/operations/OperationsPage.tsx`, `JobDetail.tsx`, `ReplayPreview.tsx`, `CrawlDialog.tsx`, `features/settings/SettingsPage.tsx`, `RetentionSettings.tsx`, `IntegrationSettings.tsx`, `AuditPage.tsx`, adjacent test files, `tests/e2e/operations.spec.ts`.

1. Write tests for typed crawl forms, frozen replay preview, disabled controls by role plus server denial, job progress/cancel/interrupted states, storage stale state, retention edits, secret redaction, and audit filtering.
2. Run settings API tests and frontend operations/settings modules; expect missing forms and read models.
3. Slice A: jobs list/detail with outcome versus delivery certainty. Slice B: crawl, schedule, import and replay dialogs with exact preview/confirmation. Slice C: retention/source/integration settings and timezone preferences. Slice D: storage capacity/reachability, owned-process telemetry availability, backup status, and audit explorer. Secrets use write-only inputs and never appear in get responses; link to setup instructions when a capability needs an administrator-managed prerequisite.
4. Run tests and `npx playwright test tests/e2e/operations.spec.ts`. Expected: viewer cannot invoke actions through either UI or direct API, operator can perform bounded authorized jobs, and every mutation has actor/reason/result history.
5. Commit: `feat: add pipeline operations and administration console`.

### Task 30: Add optional OIDC and shared-deployment controls

**Files:** Create `services/news-analytics/app/auth/oidc.py`, `tests/integration/test_oidc.py`; modify `app/api/auth.py`, config and role mapping; create `docs/analytics/authentication.md`, `infra/analytics/shared.env.example`.

1. Write tests for state/nonce/PKCE, issuer/audience/signature validation, expired tokens, callback redirect allowlist, logout/session invalidation, unrecognized groups, and local login under OIDC-only policy.
2. Run `pytest tests/integration/test_oidc.py -q` with a local test identity-provider fixture; expect missing provider flow.
3. Slice A: use a maintained OIDC library with pinned version and discovery URL configured by admin, not by untrusted login input. Slice B: explicit group-to-role mapping defaulting to least privilege; never grant admin based on arbitrary email domain. Slice C: TLS/trusted-proxy/cookie configuration and clear setup documentation. Preserve local emergency access only when explicitly enabled and audited.
4. Run tests; validate local-only startup remains functional without OIDC credentials. Expected: bad tokens/callbacks rejected, shared mode requires secure deployment settings, and provider outages do not grant anonymous access.
5. Commit: `feat: support OIDC for shared analytics deployments`.

## Phase 5 — deployment and release verification

### Task 31: Package Compose deployment, demo mode, and smoke tests

**Files:** Create `compose.analytics.yml`, `infra/analytics/nginx.conf`, `infra/analytics/analytics.env.example`, `apps/analytics-web/Dockerfile`, `.dockerignore`, `services/news-analytics/app/cli/seed_demo.py`, `scripts/analytics_smoke.py`, `tests/analytics/test_smoke_contract.py`; modify `README.md` and existing Kafka topic initialization only as needed for `pipeline_events`.

1. Write tests for same-origin proxy routes, published-port policy, migration readiness, deterministic demo seed, duplicate seed safety, and the real raw-to-UI smoke contract.
2. Run smoke contract tests and `docker compose -f docker-compose.yml -f compose.analytics.yml config -q`; expect missing overlay/entrypoints until implemented.
3. Slice A: overlay services `analytics-db`, `analytics-migrate`, `analytics-api`, `analytics-ingester`, `analytics-collector`, `analytics-worker`, `analytics-web`, `prometheus`, and optional `scraper-control`. Startup waits for migrations; optional monitoring failure does not prevent article reading. Slice B: localhost-only web port, internal database/Prometheus/API, named volumes, resource limits, secrets and health checks. Slice C: isolated demo mode with conspicuous banner and its own database/project; no live/demo data mixing. Slice D: smoke script publishes a uniquely marked synthetic article, waits for enrichment and analytics indexing, checks authenticated table/detail/coverage, then creates and verifies an owned export.
4. Run the Compose configuration check, build images, start an isolated test stack, and run `python scripts/analytics_smoke.py --base-url http://localhost:8080 --bootstrap-servers localhost:9092` with test credentials from the environment. Expected: explicit PASS only after all assertions succeed, no real web crawl or notification required.
5. Commit root files and verified submodule pointers: `feat: package the complete analytics console deployment`.

### Task 32: Verify recovery, capacity, accessibility, and release documentation

**Files:** Create `tests/analytics/test_failure_drills.py`, `tests/analytics/test_backup_restore.py`, `scripts/analytics_benchmark.py`, `apps/analytics-web/tests/e2e/accessibility.spec.ts`, `docs/analytics/operator-guide.md`, `docs/analytics/runbook.md`, `docs/analytics/release-validation.md`, `infra/analytics/backup.ps1`, `infra/analytics/restore.ps1`; modify `README.md`.

1. Write acceptance tests for every failure drill and user journey listed below. Seed bounded fixtures in isolated test volumes, never the user's live history. Use actual database/Kafka/browser integration for cross-component guarantees.
2. Run each new acceptance test before the supporting implementation slice; record the specific failed guarantee. Missing dependencies are setup failures, not product regression evidence.
3. Slice A: fix only verified gaps from drills. Slice B: benchmark the reference corpus and index/query paths; log hardware, actual bytes, concurrency, p50/p95/p99 and timeouts. Slice C: keyboard/screen-reader/reduced-motion/contrast checks plus responsive layouts and chart alternatives. Slice D: backup/restore scripts with explicit resolved target paths, no destructive defaults, and runbooks for lag, sink failure, no-data, import gaps, expired artifacts and interrupted jobs.
4. Run focused fixes, then the full release gate below. Expected: all core journeys work against the live isolated stack, all required tests pass, capacity targets are met or explicitly revised with evidence, and backup restore reproduces record counts/saved dashboards/consumer position.
5. Commit: `test: validate analytics recovery capacity and operator workflows`.

## Release gate and evidence to record

### Required user journeys

1. Sign in → Overview → degraded stage → batch/run evidence → matching article/error.
2. Explore → full-text search + source/time filter → stable pagination → article body/revisions/lineage → save view.
3. Dashboard chart → cross-filter → exact article cohort → export → inspect manifest and download authorization.
4. Build dashboard → edit layout/filters → publish → clone/share → second authorized user sees the published revision.
5. Review labeled samples → model evaluation with sample count → drift comparison separated from accuracy.
6. Induce model unready → pending/firing incident → acknowledge → recover → resolved history.
7. Preview bounded replay → confirm → worker completes → logical deduplication and audited lineage.
8. Schedule controlled fixture crawl → worker reports progress → cancel → explicit terminal result.
9. Import history twice → stable counts and accurate coverage → retention removes detail with visible limits.
10. Optional integrations absent → honest unavailable states; existing core features remain usable.

### Required failure drills

- Kill analytics ingester before/after PostgreSQL commit and before Kafka offset acknowledgement.
- Rebalance partitions during processing; stale lease owner cannot commit.
- Stop PostgreSQL and restore it; no offset advancement during failure.
- Stop Prometheus/collector; show stale/unknown rather than healthy/zero.
- Expire Kafka-retained offsets; show a history gap and require an explicit recovery policy.
- Fail a required sink after another sink succeeds; batch retry preserves logical counts and sink attempt history.
- Send two versions of one URL in one microbatch; no model cross-assignment or join explosion.
- Restart a model worker; scrape correct multiprocess metrics and retain actual inference version metadata.
- Crash job worker during export and crawler during execution; distinguish safely retryable from interrupted work.
- Export while data changes; exported artifact has one consistent snapshot and manifest.
- Attempt direct unauthorized job/artifact/dashboard access, CSV formula injection, cursor tampering, XSS in article/event text, and malicious file paths.
- Restore backup into an isolated project and resume ingestion from persisted positions; reconcile retained Kafka history before enabling writes.

### Final commands

```powershell
# Root, after implementation and isolated test configuration exist.
docker compose -f docker-compose.yml -f compose.analytics.yml config -q
docker compose -p news-analytics-test -f compose.analytics-test.yml run --rm analytics-test pytest -q
docker build --target test -t news-streamer-test services/news-streamer
docker run --rm news-streamer-test
docker build --target test -t news-scraper-test services/news-scraper
docker run --rm news-scraper-test

# Model API: use its existing Python 3.11 test environment or test container.
services/news-model-api/.venv/Scripts/python -m pytest services/news-model-api/tests -q

# Frontend directory.
npm run test -- --run
npm run typecheck
npm run build
npx playwright test
```

Run model API tests from its service directory if import configuration requires it; preserve its existing fixtures/environment initialization. Run formatting/type checks configured by each touched service. Add root analytics CI only after these exact commands work locally or in containers. Record failures honestly; a passing frontend build alone is not end-to-end completion.

## Dependency order and integration checkpoints

- Tasks 01–08 establish durable, authenticated exploration. Task 02's packaging slice may precede Task 01's first test run.
- Tasks 09–13 add trustworthy operational evidence. Task 09 must remain compatible while Task 12's provenance fields are unavailable; mark them unknown until implemented.
- Task 14 depends on 10–13; Tasks 15–20 depend on the article query/auth/UI foundations.
- Task 21 precedes exports, alerts scheduling, crawl control, replay, and imports.
- Task 25 relies on crawler telemetry; Task 26 relies on identity/correlation and logical deduplication; Task 27 relies on schema/normalization and sink manifests.
- Task 28 is a display adapter, not a dependency on building Ollama inference.
- Tasks 31–32 integrate and verify all core features. A phase is not “fully featured” until the whole release gate passes.

Task 15 initially uses indexed direct aggregation. Add optional rollup computation only after Task 23 creates its schema, with direct-query parity tests for late events, retention boundaries, and each supported grain. Early article-lineage endpoints similarly return observed transport/projection evidence until Task 10 provides batch/sink evidence; they must not depend on nonexistent tables or imply complete lineage.

At each checkpoint summarize changed behavior, exact checks/results, open defects, and any scope decision that materially changes the design. Keep every phase runnable with its implemented capabilities clearly represented.

## Primary implementation references

- [Spark 4.1.1 Kafka integration](https://spark.apache.org/docs/4.1.1/streaming/structured-streaming-kafka-integration.html): source coordinates, offset ownership, restart behavior.
- [PostgreSQL text-search indexes](https://www.postgresql.org/docs/current/textsearch-indexes.html): GIN indexing for the proposed explorer.
- [Prometheus instrumentation](https://prometheus.io/docs/practices/instrumentation/): bounded labels and metric design.
- [Prometheus Python multiprocess mode](https://prometheus.github.io/client_python/multiprocess/): existing Gunicorn deployment integration.
- [TanStack Table pagination](https://tanstack.com/table/v8/docs/guide/pagination): server-controlled table state.
- [ECharts accessibility](https://echarts.apache.org/handbook/en/best-practices/aria/): explicit chart accessibility configuration.
- [Scrapy signals](https://docs.scrapy.org/en/latest/topics/signals.html): crawler lifecycle integration; verify against the pinned installed Scrapy version before implementing.

Use these as implementation references, not instructions to upgrade existing dependencies. Revalidate versions and library APIs at execution time.
