# Analytics recovery runbook

Record the Compose project, cluster generation, affected time range, topic IDs, partition bounds, request/job IDs and latest successful observation before intervention. Use deployment-specific Compose arguments and retain the first failure and all later attempts.

| Symptom | Check | Recovery and confirmation |
| --- | --- | --- |
| Lag rises | Compare independently observed broker high water, database next offset and Spark progress per partition. Check observation age and generation. | Restore the failed dependency, then check that database positions advance, required sinks acknowledge and fresh stage clocks cover the affected interval. Missing offsets are unknown. |
| A required sink fails | Inspect every attempt for the same batch and processing identity. A different sink may already have committed. | Preserve the checkpoint and sink manifests. Retry the same input and validate checksums, attempt history and logical counts. Keep listener progress unknown when its completion observation is absent. |
| Monitoring disappears | Check Prometheus, collector health, scrape targets and each observation clock. | Restore monitoring, await a fresh successful scrape and inspect coverage. During the outage retain the last observation time and unknown/stale state. |
| Ingestion stops on a history gap | Compare the saved generation, topic UUID, partition, next offset and current retained range. A recreated topic can reuse its name and offsets. | Keep the affected partition paused. Identify the missing range and archive coverage. Choose a documented source for backfill or a newly identified ingestion history that explicitly records accepted loss. Preserve the original gap and its evidence. |
| Import completes with incomplete coverage | Check catalog kind, archive content hash, row counts, quarantine and the source's available provenance. | Repeat the identical verified archive to check idempotency. Register changed bytes separately. Historical imports do not advance Kafka consumption. |
| Artifact is expired | Inspect job state, manifest, checksum, retention and artifact root. | An expired download requires a new authorized export if retained inputs suffice. Keep the previous manifest as historical evidence. Raw payload expiry can also make a frozen replay unavailable. |
| Worker disappears | Read attempt history, lease epoch, heartbeat and retry policy. Check whether a child or external write could have outlived its reporter. | Retry a safely repeatable job according to its policy. For an interrupted crawl, verify the previous child has stopped and inspect partial effects before the owner explicitly acknowledges side effects and retries. |

## Back up PostgreSQL

Use PowerShell 7.4 or newer from the repository root. Supply the actual project, database and database user and an absolute archive path under an existing directory. The command displays its resolved destination, writes a PostgreSQL custom archive and prints the SHA-256 digest. It refuses an existing destination.

```powershell
./infra/analytics/backup.ps1 -Project news-analytics -Database analytics -DatabaseUser analytics -Archive 'D:\backups\analytics-20261207.dump'
```

Protect the archive as sensitive data. It includes user, session and application records. The database archive covers database metadata for artifacts and checkpoints. Preserve artifact files, Parquet, checkpoint contents, secrets and broker configuration separately according to the deployment's recovery plan.

## Restore and resume

1. Start PostgreSQL in a separate, explicitly named `analytics-restore-*` Compose project, with application services stopped. Verify the archive digest against the backup record. Choose a new database name.
2. Run the restore command below. The restore creates a database from template0 and replays the archive in a single transaction. An unsuccessful restore leaves the new database isolated for investigation.
3. Compare counts of revisions and receipts, saved views, dashboard publications and their revisions, model identities, coverage and partition positions with the source backup. Check compatible schema and application versions.
4. Leave the old consumer stopped during handover. Reconcile every saved consumer group/generation/topic UUID/partition against the intended broker. The saved next offset must fall between the broker's low and high offsets inclusive. A mismatch requires an explicit history recovery decision before ingestion.
5. Configure the ingester for the verified target database and broker. Start a single ingester, observe a known retained or controlled new record, then check that the durable database position advances before the group acknowledgement. Confirm one logical revision with the expected physical receipts.

```powershell
./infra/analytics/restore.ps1 -Project analytics-restore-exercise -Database restored_history -DatabaseUser analytics -Archive 'D:\backups\analytics-20261207.dump'
```

To exercise the procedure locally, build the test image with `docker compose -p news-analytics-test -f compose.analytics-test.yml build analytics-test`, set `ANALYTICS_LIVE_RESTORE=1` and run `python -m pytest -qs tests/analytics/test_backup_restore.py` in the root Python test environment. The test creates two unique disposable Compose projects, uses real Kafka and PostgreSQL, stops PostgreSQL during delivery, restores and reconciles before restarting ingestion, then removes its own projects.
