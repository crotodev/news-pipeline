# News Pipeline Analytics Console — Product and Architecture Design

Date: 2026-10-17. Status: proposed design; implementation has not started.

The user requested a fully featured analytics UI for the entire pipeline, including tabular data and advanced dashboards, and delegated the remaining product choices with “choose for me.” The scope and technology choices below are recommendations made under that delegation.

## 1. Product outcome

Build one console that answers five questions:

1. Is the pipeline working, and where is it falling behind?
2. What articles have we collected, and what happened to each one?
3. What patterns are appearing across sources, classifications, and sentiment?
4. Can we trust the data and the model output?
5. What action should an operator take, and did that action work?

The complete release includes every feature marked “core” below. Delivery phases are checkpoints toward that release, not a redefinition of it as a small dashboard demo.

## 2. Verified repository facts

| Existing component | Evidence | Consequence for the console |
|---|---|---|
| Root orchestration and five Git submodules | `.gitmodules`, `docker-compose.yml` | Service edits belong to their individual repositories; root references must be updated after service commits. |
| Scrapy → `raw_news` → Spark → model API → `enriched_news` and Parquet | `README.md`, `services/news-streamer/stream.py` | Observe the full chain, including delivery into each sink. |
| MongoDB exists, but the Compose scraper selects its Kafka sink | `docker-compose.yml` | Do not assume MongoDB contains the article history. |
| Enriched records include original article fields and `sentiment_*`/`category_*` | `services/news-streamer/sinks.py` | The initial article explorer can use these real fields. |
| Kafka retention is configured for 168 hours | `docker-compose.yml` | Older Kafka history may be unavailable. Expose coverage and support Parquet imports. |
| Spark drops Kafka coordinates during parsing | `services/news-streamer/stream.py::parse_raw_news` | Exact record lineage requires additive instrumentation. |
| Spark deduplicates by URL and fingerprint but joins model results by URL alone | `prepare_base_dataframe`, `call_sentiment_api`, `call_classification_api` | Two versions of one URL can produce incorrect joins. Fix correlation before promising exact lineage or replay. |
| Sink exceptions are logged and suppressed | `make_foreach_batch_writer` | A finished batch is not evidence that all sinks persisted its data. Surface per-sink outcomes and make required sink failures fail the batch. |
| Scraper send errors are swallowed and Kafka sends are asynchronous | `news_scraper/pipelines.py`, `news_scraper/sinks/kafka.py` | “Extracted,” “sent,” and “acknowledged by Kafka” must be different counters. |
| API `/metrics` is a JSON object held in process memory; production runs two workers | `services/news-model-api/app/main.py`, `Dockerfile` | Current totals cannot provide reliable cross-worker history or latency percentiles. |
| Topic labels are 14 DBpedia classes | `models/topic_model/model_metadata.json` | Call them “model categories”; do not invent a politics/sports/business taxonomy. |
| Sentiment is SST-2 positive/negative | `models/sentiment_model/model_metadata.json` | Confidence is not accuracy or a calibrated positivity score. |
| Ollama is described in a separate plan, absent from current streamer code | `docs/plans/2026-10-17-ollama-full-article-analysis.md` | Show an unavailable/disabled capability until implemented; accept its optional fields later. |
| Scraper is a one-shot Compose profile; training uses offline scripts | Compose and training repositories | Idle is a normal scraper state. Training monitoring requires run manifests rather than an invented live training service. |

This document reflects inspected files, not a live service-health audit. No services were started and no runtime throughput was measured during planning.

## 3. Complete product scope

| Area | Core capabilities | Useful drill-down |
|---|---|---|
| Overview | Pipeline topology; live/paused refresh; throughput; backlog; last successful delivery; freshness; errors; active incidents; “what changed” versus prior period | Click a failing stage to its diagnostics, or a metric to the matching filtered records. |
| Article explorer | Raw/enriched/version views; full-text search; server-side filtering/sorting; cursor pagination; virtualized rows; column chooser/order/width/pinning; saved views; selection; CSV/JSONL/Parquet export | Article drawer with full body, source link, model results, errors, raw JSON, revisions, duplicates, and observed lineage. |
| Content analytics | Volume trends; category mix; positive/negative proportions; confidence distributions; source comparisons; publication-to-scrape delay; time heatmaps; top terms; cross-filtering; period comparisons | Every supported chart selection becomes a reproducible filter. Display metric definitions and denominators. |
| Dashboard builder | Curated templates; add/remove/reorder/resize widgets; KPI/line/bar/stacked bar/heatmap/table widgets; saved filters; draft/publish revisions; clone; private/workspace visibility | Each widget stores a validated query specification and links to its underlying rows. |
| Sources and crawl runs | Source directory; run history; active/idle/failed status; request codes; extraction yield; delivery failures; freshness expectations; per-source health and data quality | Run timeline, error examples, source articles, configured crawl windows. |
| Streaming and Kafka | Topic/partition metadata; retained offsets; analytics-consumer lag; Spark backlog; input/processed rates; microbatch durations; retries; sink outcomes; checkpoint generation | Batch detail, partition progress, failed records, output-delivery status. |
| Model intelligence | Loaded models; artifact fingerprints; dataset/label descriptions; batch and item failures; p50/p95/p99 latency; confidence drift; label drift; reviewed examples | Compare model versions only where provenance exists; inspect human-reviewed samples and confusion matrices with sample counts. |
| Training history | Import registered run manifests and existing model metadata; dataset, hyperparameters, evaluation scores, artifact hashes, available learning curves | Link a serving artifact to its training run; explicitly mark missing history. |
| Data quality | Missing/invalid fields; parsing failures; duplicate fingerprints; missing publication time; invalid scores; timestamp anomalies; unprocessed receipts; quality trends | Quarantine table, reason codes, source breakdown, safe replay preview. |
| Events and diagnostics | Search structured application events by time, service, severity, run, batch, and article; bounded payload previews; correlation links | Errors lead to article, crawl, model, or sink detail. Broker internals use metric diagnostics and documented external log commands. |
| Alerts and incidents | Thresholds; persistence windows; minimum sample sizes; schedule-aware freshness; pending/firing/resolved/no-data; acknowledge; snooze; silences; incident notes; in-app history | Open the exact time window/query that caused the alert; distinguish acknowledgement from recovery. |
| Operations | Start allowlisted crawls; schedule/pause schedules; cancel managed crawl jobs; replay a bounded frozen set; import history; monitor/cancel exports; audit actions | Dry-run counts and examples before replay, job state/progress, actor/reason, result summary. |
| Reporting and collaboration | Saved views/dashboards; authenticated share links; annotations; scheduled in-app reports; downloadable data and chart images; optional configured webhook delivery | Reproduce a report's time window, filters, coverage, and data watermark. |
| Administration | Local bootstrap login; optional OIDC; viewer/analyst/operator/admin roles; preferences/timezone; retention; source settings; integration status; health and backup information | Audit changes and show effective non-secret configuration. |

### Explicit boundaries

- This is a single pipeline environment per deployment. Multi-environment configuration can be added without building SaaS tenancy now.
- Live operational actions are a narrow, audited job interface. Do not expose arbitrary shell commands, SQL, URLs to fetch, Kafka-offset resets, container restarts, model downloads, or training launches.
- Semantic search, LLM chat over the corpus, entity graphs, automatic story clustering, geolocation, and arbitrary custom SQL are extension opportunities. They depend on new data/model capabilities and are not represented as already available.
- Ollama analysis display is in scope as a capability-aware adapter; implementing the separate Ollama inference plan is a separate dependency.
- Kubernetes, a generic infrastructure log platform, and automatic model retraining are outside this release. The console still covers the pipeline's existing runtime services, stored data, and registered training artifacts.

## 4. Experience and navigation

Use a compact left navigation: Overview, Explore, Dashboards, Sources, Streaming, Models, Quality, Events, Alerts, Operations, Settings. Training history is a Models tab. Reports are a Dashboards tab. Storage health appears in Overview and Settings.

Every analytics page has a consistent time range, time basis, timezone, source filter, compare-period control, refresh indicator, and shareable URL. Default time basis is scraped time for article analysis and observed time for operations. Date ranges are half-open `[from, to)`; resolve relative time ranges to explicit instants for reports, exports, and action previews.

The overview has an action-oriented first screen: incidents and degraded stages above volume trends. The article explorer prioritizes readable tables, dense optional row mode, keyboard controls, and an inspector drawer that preserves table context. Charts use restrained color, with status encoded in text and icons as well as color. Offer light/dark/system themes. Desktop is the primary workspace; tablet remains usable and mobile supports overview, alerts, and article reading.

All panels have deliberate loading, empty, error, stale, disconnected, insufficient-history, and unavailable-capability states. Demo mode is isolated and visibly labeled with deterministic synthetic data. Never replace a failed live query with sample data or a zero.

Accessibility targets WCAG 2.2 AA interaction patterns: visible focus, keyboard alternatives for drag/resize, semantic table fallback, reduced motion, screen-reader descriptions, and a tabular alternative to charts. Chart descriptions require explicit configuration; see [ECharts accessibility](https://echarts.apache.org/handbook/en/best-practices/aria/).

## 5. Architecture decision

Recommended: a purpose-built React console with a small analytics backend and standard metric collection.

| Option | Strength | Limitation for this request | Decision |
|---|---|---|---|
| Grafana plus a BI product | Fast standard metric dashboards and SQL charts | Article lineage, curation, shared filtering, crawl controls, and replay span different products | Useful optional external integrations, not the primary UI. |
| React + FastAPI + PostgreSQL + Prometheus | One workflow for operations and article analytics; fits the Python services | Requires building ingestion, query APIs, and interaction design | Selected. |
| ClickHouse/OpenSearch-centered platform | Higher analytical/search scale | Additional infrastructure before workload evidence exists | Reconsider if measured PostgreSQL limits require it. |

```mermaid
flowchart LR
    S[Scrapy] --> R[(Kafka raw_news)]
    R --> SP[Spark streamer]
    SP --> M[ONNX model API]
    SP --> E[(Kafka enriched_news)]
    SP --> P[(Parquet archive)]
    R --> I[Analytics ingester]
    E --> I
    T[(Kafka pipeline_events)] --> I
    S -. telemetry .-> T
    SP -. telemetry .-> T
    I --> DB[(PostgreSQL)]
    P --> B[Bounded history importer]
    B --> DB
    C[Health and offset collector] --> PR[(Prometheus)]
    M -. metrics .-> PR
    API[Analytics API] --> DB
    API --> PR
    UI[React console] --> API
    W[Jobs, alerts, reports worker] --> DB
    CW[Scraper control worker] --> API
    CW --> S
```

The diagram's metric arrows mean data flow; Prometheus actually scrapes exporters. PostgreSQL receives article projections, events, saved objects, jobs, and audit records. Prometheus holds operational time series. The API provides named, bounded metric queries; the browser receives no database credentials and cannot issue arbitrary PromQL.

### Components and ownership

- `apps/analytics-web/`: React + TypeScript + Vite, React Router, TanStack Query, TanStack Table/Virtual, Apache ECharts, accessible Radix primitives, CSS variables/design tokens. Use community features; do not silently require paid grid licenses.
- `services/news-analytics/`: Python 3.11, FastAPI, Pydantic, SQLAlchemy 2, psycopg, Alembic, kafka-python. Separate API, ingestion, collector, and worker process entry points from the same image.
- PostgreSQL: durable article/query and application-state store, with GIN full-text indexing and ordinary indexed dimensions. [PostgreSQL's text-search documentation](https://www.postgresql.org/docs/current/textsearch-indexes.html) supports GIN for this use. Do not assume it guarantees performance for an unmeasured corpus.
- Prometheus: scrape operational metrics every 15 seconds, initially retain 30 days. No article IDs, URLs, fingerprints, exception messages, or per-job IDs as metric labels. See [Prometheus instrumentation guidance](https://prometheus.io/docs/practices/instrumentation/).
- No Redis/Celery requirement initially. PostgreSQL jobs use leases, fencing tokens, and transactional claims. Kafka handles the existing streaming path.
- New application directories are ordinary root-tracked directories for this release. Existing five submodules remain separate. This deliberately avoids creating remote repositories merely to begin the console; an extraction can happen later.
- Compose overlay `compose.analytics.yml` adds the new components. The existing pipeline remains independently runnable. Only the web entrypoint is published, bound to `127.0.0.1:8080` by default; the web server proxies `/api` to the internal analytics service.

Pin actual package versions and image digests during implementation after compatibility checks. Match Spark's existing 4.1.1 integration rather than following “latest” documentation blindly.

## 6. Data correctness and history

### Identity and delivery

- `article_id = url_hash`: identity of a URL, without pretending that URL canonicalization already exists.
- `revision_id`: SHA-256 of a canonical encoding of the identity version, URL hash, and content fingerprint. The implementation plan defines the exact serialization and shared test vectors. Validate or derive a fingerprint from the stored body for legacy data and record that provenance.
- `event_id`: raw transport identity derived from configured cluster generation, topic, partition, and offset. Include cluster generation because topics and offsets can be recreated.
- `processing_id`: stable identity of an input event and the actual model/pipeline versions used. Retries have the same logical identity; explicit replay creates a new input event and retains `replay_of`.
- Store immutable transport receipts separately from content revisions and inference results. A unique transport constraint makes re-delivery safe. A logical result key prevents Kafka/Spark retry duplicates from inflating article counts.
- Persist each consumer batch and its next offsets in one PostgreSQL transaction. Commit Kafka offsets only afterward. On restart seek to database offsets; on rebalance fence the owner and finish or abort in-flight work before releasing its partitions.
- Keep raw and enriched arrivals independent. Enriched-first arrivals create incomplete projections that raw arrivals can fill. Raw arrivals must never erase enrichment. “Latest” is determined by source-event order and an explicit tie-breaker, not whichever consumer wins a race.
- Preserve all selected original fields in JSONB and keep frequently queried fields typed. Unsupported/invalid records enter a durable quarantine record with bounded preview, digest, reason, and transport coordinates. Do not block a partition forever on one malformed message.

### Existing data and coverage

New analytics groups begin at the earliest retained Kafka offset, snapshot the initial high-water marks, and expose backfill progress. That is a coverage window, not “all historical news.”

An explicit read-only Parquet importer reads an allowlisted mounted archive path, maintains file checksum/row checkpoints, and uses the same revision/result normalization. Imported records get `origin=parquet_import` and limited lineage; they do not pretend to have exact Kafka offsets, model provenance, or sink confirmations. Reimporting the same file is idempotent. Mongo import is enabled only after an operator verifies that an actual collection has useful data.

Raw receipt history, latest article views, and historical revision views have different meanings. The API returns the selected grain and coverage metadata. An export freezes the selected dataset into an immutable artifact under a repeatable-read snapshot; filtering through several live pages is not a snapshot.

### Metric definitions

| Metric | Definition |
|---|---|
| Raw throughput | Distinct newly observed raw transport events per unit time. |
| Unique articles | Distinct URL hashes within the selected event-time cohort. |
| Content revisions | Distinct `(url_hash, fingerprint)` versions; separate from retry count. |
| Enrichment completion | Linked input events with required model outcomes divided by eligible input events in the same cohort; report unknown legacy lineage separately. |
| Model success | Per-item valid model outcomes / model-attempted items; request success is a separate metric. |
| Pipeline delivery latency | Required sink confirmation time minus raw receipt time for correlated events; do not use published time. Unavailable without that evidence. |
| Publication delay | Scraped time minus published time for records with valid timestamps; negative/skewed observations reported separately. |
| Sentiment balance | Positive-labeled eligible results / all eligible binary sentiment results. Confidence distributions shown separately. |
| Spark backlog | Broker end offset minus last successfully completed Spark source end offset, per partition. Freshness and retention gaps qualify the value. |
| Analytics lag | Broker end offset minus the analytics ingester's durable next offset. Distinct from Spark backlog. |
| Source freshness | Time since last successful acknowledged delivery during configured expected crawl windows. An unscheduled idle source is not automatically failed. |
| Accuracy | Only computed from explicitly reviewed labels, for a stated sample/dataset/model version. Confidence and drift are not accuracy. |

Spark does not commit Kafka source offsets to consumer groups. Use query progress and checkpoint identity, as documented in the [Spark 4.1.1 Kafka integration guide](https://spark.apache.org/docs/4.1.1/streaming/structured-streaming-kafka-integration.html). Never display a consumer-group exporter value as the streamer's backlog.

## 7. Storage model

Migration groups:

1. `ingest_receipts`, `consumer_offsets`, `consumer_leases`, `article_revisions`, `article_observations`, `inference_results`, `article_latest`, `quarantine_records`, `import_manifests`.
2. `pipeline_events`, `crawl_runs`, `stream_batches`, `sink_deliveries`, `service_observations`, `model_versions`, `training_runs`, `review_labels`.
3. `users`, `sessions`, `user_preferences`, `source_settings`, `integration_settings`, `notification_destinations`, `saved_views`, `dashboards`, `dashboard_revisions`, `annotations`, `jobs`, `job_items`, `job_attempts`, `artifacts`, `report_definitions`, `schedules`, `audit_events`.
4. `alert_rules`, `alert_evaluations`, `incidents`, `incident_events`, `silences`, `notification_outbox`, `analytics_rollups`.

Index article time/id, source/time/id, label/time/id, fingerprint, transport coordinates, and the search vector. Keep large full-text columns out of list-query projections. Keyset pagination always ends in a unique immutable ID; do not load a million rows into the browser.

Recommended initial retention: article bodies/versions 90 days; detailed application events 7 days; Prometheus 30 days; operational/audit/job history 180 days; exported artifacts 7 days; daily aggregate statistics 1 year. These are configurable proposals. Explain which drill-down disappears when details expire. Rollups retain their grain and cutoff; never splice incompatible latest-version and historical-event counts.

## 8. Monitoring, operational controls, and access

Introduce a versioned `pipeline_events` topic for structured run, batch, and sink events. Bound publisher queues and timeouts so analytics downtime does not stop news processing. Track telemetry loss and mark affected windows incomplete. Required article delivery has its own failure policy and must not be silently downgraded to optional telemetry.

Keep the current JSON `/metrics` route for compatibility; add `/metrics/prometheus`. Implement the Python client's multiprocess configuration for the existing two Gunicorn workers, including directory lifecycle and dead-worker cleanup. See [Prometheus Python multiprocess documentation](https://prometheus.github.io/client_python/multiprocess/). Add a versioned model inventory endpoint with sanitized artifact and dataset metadata.

Health collection probes Kafka, MongoDB, PostgreSQL, model readiness, analytics workers, Prometheus, and storage reachability; streamer and crawler health combine heartbeats with progress. No Docker socket is mounted into the API or web container. CPU/memory diagnostics initially cover owned processes; label unavailable host/container-wide telemetry explicitly.

Authentication is present from the first usable release. A bootstrap command creates the first local admin with a generated one-time setup secret. Password hashes, server-side sessions, CSRF protection, rate-limited login, and ownership checks are baseline requirements. OIDC is an optional adapter for shared deployments. Operator/admin controls are enforced by the API; hiding a button is insufficient.

Durable jobs cover exports, reports, backfills, alert evaluation, and replay. A scraper control worker polls authenticated internal claim endpoints and launches allowlisted crawler subprocesses inside its own container. It uses no arbitrary commands and mounts no Docker socket. Cancellation is cooperative with a documented grace period. Crashed or expired running crawl leases become `interrupted`, not automatically relaunched: external side effects may already have happened.

Replay requires a frozen set of at most 1,000 selected receipts per initial job, a preview/count, an explicit confirmation, and an audit reason. Publish with a stable per-job-item replay ID and retain that ID across retries. Kafka delivery is at least once; the downstream projection deduplicates that logical ID, and the audit record distinguishes acknowledged from uncertain sends.

Alerts evaluate every 30 seconds, use persistence windows/hysteresis/minimum sample sizes, and have explicit no-data behavior. PostgreSQL is the authority for application alert state; Prometheus supplies operational measurements. Avoid a second competing custom-rule state machine in Alertmanager. Future Alertmanager integration should consume or own clearly identified rules, not duplicate them.

In-app notifications and reports are baseline. Webhook sending is disabled until a destination is explicitly configured; credentials stay server-side, destinations are allowlisted, requests time out, retries use idempotency keys, and delivery failure remains visible. Creating this plan does not send any messages or configure a destination.

## 9. Performance and resilience acceptance targets

These are proposed targets to validate, not observed capabilities:

- Reference test dataset: 1,000,000 article revisions with realistic full-text lengths, skewed sources, nulls, duplicates, and out-of-order arrivals. Record its exact byte size.
- Reference machine: 8 available CPU cores, 32 GB RAM, SSD storage with at least 100 GB free; record actual Docker limits. Provide a smaller demo dataset for less capable hosts.
- Analytics ingestion: sustain 10 records/second with 100/second short bursts independently of model inference throughput; no receipt loss in restart/rebalance tests.
- Filtered article page p95 under 1 second; common 30-day dashboard queries p95 under 2 seconds at five concurrent readers on the reference setup. Optimize only after measuring query plans.
- Healthy live panels reflect new observations within 30 seconds. All panels display observation age and degrade to stale/unknown when collection stops.
- Every bounded endpoint has time/range/row limits. Export work runs off the request path with a consistent snapshot and disk quota.
- Analytics outage must not stop raw/enriched production. Database failure stops analytics offset advancement; recovery catches up without logical duplicates.
- Restore drills validate PostgreSQL, saved objects, model catalog, and ingester checkpoints; document the Kafka-retention constraint on replaying missing history.

## 10. Delivery sequence

1. Foundations: contracts, PostgreSQL schema, auth, ingestion, query API, and basic article explorer.
2. Trustworthy telemetry: raw lineage, model correlation, sink outcomes, scraper runs, Spark progress, model metrics, and health collection.
3. Analyst workflow: full explorer, article detail, built-in dashboards, source/model/quality pages, saved filters and annotations.
4. Customization: dashboard builder, reproducible exports, scheduled reports, sharing, preferences.
5. Operations: alert lifecycle, crawl scheduling/control, replay, historical imports, audit.
6. Release: capacity tests, failure drills, accessibility, security checks, backup/restore, real-pipeline smoke test and operator documentation.

The detailed task plan is `docs/plans/2026-10-17-pipeline-analytics-console.md`.
