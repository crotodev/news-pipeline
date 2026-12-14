# Historical imports and retention

Configure an immutable archive mount read-only at the OS/container layer. The analytics service only opens archive files for reading. Configure `ANALYTICS_IMPORT_ROOTS` (named absolute directories) and `ANALYTICS_IMPORT_CATALOG` (at most 200 operator-curated entries). Browser callers and the CLI select a catalog ID; neither accepts arbitrary paths.

```json
{"archive":"/mnt/news-archive"}
```

```json
{
  "legacy-2025":{"root":"archive","path":"legacy/2025.parquet","format":"legacy","kind":"enriched"},
  "batch-12":{"root":"archive","path":"checkpoint_generation=g/batch_id=12/ingest_date=2026-10-17/_COMMITTED.json","format":"committed","kind":"enriched"}
}
```

Use the analytics Python 3.11 environment, apply Alembic migrations through `0007_history_retention`, then run:

```sh
python scripts/analytics_import.py catalog
python scripts/analytics_import.py enqueue legacy-2025 --owner-id existing-operator --idempotency-key import-legacy-2025
# From services/news-analytics, with the same configuration:
python -m app.jobs.main worker --once
```

The CLI queues an owned, audited job and rechecks the owner's current database role. The normal shared worker claims import/retention jobs; crawl work stays on its separate worker path. API equivalents are `GET /api/v1/imports/catalog` and `POST /api/v1/operations/imports` with `{"catalog_id":"legacy-2025"}` and `Idempotency-Key`. Operator permission and session CSRF apply. Job reads, cancellation and retries use the existing owner-scoped jobs routes.

A committed entry must point at an exact `_COMMITTED.json` frame matching its checkpoint generation, integer batch and ISO ingest date. Every relative Parquet entry must have exact bytes and SHA256, the file inventory must match, and footer row counts must sum to the manifest total. Traversal, Windows drive paths, symlinks, extra Parquet files and incomplete batches fail closed. Validation is local to the selected marker. Streamer retry also verifies the selected generation/batch, unique date, exact inventory and SHA256; unrelated historical markers cannot invalidate that retry. Legacy Parquet remains explicitly uncertified and is never retroactively presented as a committed batch. There is no Mongo adapter because the repository has no historical collection contract.

Projection uses canonical article normalization with explicit raw/enriched import kind. Unknown columns survive the receipt payload. Legacy model versions and physical Kafka coordinates remain null. Actual `_pipeline` source observations survive without being relabeled as physical receipt coordinates. Received time means import receipt acceptance time; source scrape/publish clocks remain their observed values. Bad timestamps remain quality flags. Import receipt identity is kind + content SHA256 + file-row index, independent of catalog aliases. Reimporting bytes does not inflate receipts, predictions, revisions or consumer cursors. Different content is different evidence. A changed catalog/configuration receives a different checkpoint; changing content in an already checkpointed catalog fails and requires a new operator catalog entry.

Committed Spark timestamp columns are interpreted in UTC. Parquet maps preserve null values and duplicate map keys fail the chunk. When a live raw receipt and a raw archive receipt identify the same observation, the live receipt supplies authoritative transport and receipt time. Both receipts remain linked.

For imports recorded before migration `0007_history_retention`, the authorized receipt detail exposes `provenance.pre_0007_receipt.recorded_transport`. These values were recorded by the prior import format. The receipt's verified `transport` is null and its archive identity and kind are unknown. Receipt IDs, payload hashes and projection links survive the migration. Installations with import or expiry evidence cannot downgrade through `0007_history_retention`.

Chunks default to 100 rows (`ANALYTICS_IMPORT_CHUNK_ROWS`, maximum 500). PyArrow traverses each file sequentially in bounded batches per attempt; restart skips completed row groups from footer metadata. Full-file SHA256 checks occur on file open and completion, with inode/size/mtime/ctime checks around every chunk and before its fenced commit. Mount archives read-only; mutation or replacement fails the import. The worker checks the active lease after acquiring the catalog lock and immediately before committing projection and row cursor together. A catalog whose archive was unavailable can bind its first usable content identity on retry. Quarantined rows, missing/unreadable files and interrupted chunks remain visible. `GET /api/v1/imports/coverage` provides signed pages with earliest/latest observed scrape time, row cursor, partial/error state and complete-through scoped **only to the selected catalog files**. This does not assert that upstream history is complete. Dataset responses also include import coverage and expiry warnings.

## Explicit retention policy

Defaults perform no automated expiry. Existing `retention_article_days`/event/audit/rollup defaults do not authorize row deletion. Configure the explicit policy, for example:

```json
{"raw_payload_days":90,"artifacts":true,"owner_id":"existing-operator","chunk_rows":100}
```

Set this as `ANALYTICS_RETENTION_POLICY`. The normal `python -m app.jobs.main tick` queues one owned retention job per UTC day when `owner_id` and at least one byte-expiry policy are configured. The shared worker executes it. An administrator can explicitly queue `/api/v1/operations/retention` with an empty `{}` body and an idempotency key; caller-supplied policies are rejected. `/api/v1/settings/retention` explains enabled/disabled policies and blocked detail/event expiry. Settings → Retention edits the effective policy within the deployment capability limits. Manual retention requires current administrator permission on enqueue, retry and each chunk; scheduled delegation is separately bound to the configured owner. Imports likewise recheck current operator permission under the effect fence.

Before clearing eligible receipt `payload_json`, the worker materializes canonical `article_count` snapshots for both receipt and revision grains in the affected UTC received-day buckets. Definition: `canonical-article-count-received-day-snapshot-v1`. Counts cover all rows, dimensions and model cohorts in that bucket, using the same `article_rows` relation as live queries. A repeatable-read transaction verifies direct-query parity, records source watermark, as-of and expiry cutoff, then clears at most the configured chunk under the job epoch fence. Count snapshots use idempotent replacement, never incremental count additions. They remain readable at `/api/v1/retention/snapshots` with signed paging.

These are explicitly **database snapshots**, not live dashboard substitutes or a guarantee of complete upstream coverage. Later observations can move a revision between received-day buckets. Old snapshots retain their as-of/source watermark; a later materialization of that bucket replaces it coherently. Latest-article, other metrics, dimensions, score/model filters and arbitrary time bases are not covered. Existing live dashboards continue querying retained rows. No general one-year analytics guarantee is claimed.

All article bodies, revision/observation/result/receipt rows, source metadata, reviews, incident trigger evidence, event history, reports, replay preview/execution identities and audit remain retained. Their deletion is explicitly blocked until compatible aggregation/explanatory retention exists. Only raw receipt payload copies and expired terminal artifact bytes are removed. `payload_expired_at`, payload hashes and import provenance survive. Reimport does not refill expired payloads. Frozen replay of an expired payload becomes unavailable, without falling back to a current article body. Body copies and quarantine previews remain retained; this is not a data-erasure feature.

Artifact expiry requires an already configured artifact root and selects exact expired terminal-job artifacts in deterministic bounded chunks. Both expiry and retry cleanup verify the owning job's exact output filename and the reservation's exact temporary filename before unlinking either path. Files must resolve inside the artifact root and cannot be symlinks. Artifact checksum, original size, metadata and job association survive as an expired tombstone. Download stays HTTP 410 and purged artifacts stop consuming quota. Job completion checks the prepared artifact's identity, state and database-clock expiry before attachment. If the TTL elapses during checksum validation or before attachment, the job records `artifact_expired` and the prepared evidence remains available for purge. The periodic `purge` CLI and retention worker both lock and check the effective policy before expiry; disabled artifact expiry retains bytes and their quota charge even after download TTL returns 410. TTL is not deletion permission. Fenced cleanup of exact attempt-owned RESERVED temporary files remains lifecycle cleanup, so failed reservations can be reclaimed without enabling retained-byte expiry. Prepared files remain retry evidence. Create a new export or report job for fresh output. Inflight artifacts on queued or running jobs are excluded. If the filesystem unlink succeeds before the database update fails, the next run safely completes the tombstone.

No legal-hold override is implemented; all row/body/evidence deletion is already blocked. Local backup/restore and qualified capacity evidence completed in [release validation](release-validation.md): default 768 MiB database source query p95 4.3602s meets the revised 5s budget but misses the original 2s goal. These isolated observations do not certify production recovery, concurrent-ingestion capacity, universal rollup substitution or general row erasure.
