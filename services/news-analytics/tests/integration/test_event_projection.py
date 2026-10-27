"""Actual broker/database operational history, independent of article ingestion."""
import json
import os
from uuid import uuid4

import pytest
from sqlalchemy import text
from test_consumer_recovery import until

pytestmark = [pytest.mark.integration, pytest.mark.skipif(
    os.getenv("ANALYTICS_INTEGRATION") != "1", reason="requires isolated Kafka/PostgreSQL")]


def event(kind, event_id, payload, *, batch=7, observed="2026-10-25T10:00:00Z"):
    return dict(schema_version=1, event_id=event_id, kind=kind, service="news-streamer",
                observed_at=observed, run_id="run1", checkpoint_generation="gen1",
                batch_id=batch, article_event_id=None, severity="info", payload=payload)


@pytest.mark.asyncio
async def test_event_projection_deduplicates_and_keeps_sink_outcomes_distinct(ingestion_db, broker):
    from app.ingestion.consumer import Ingestor, KafkaRunner
    factory, _ = ingestion_db
    config, topics, create, produce = broker
    topic = create("event")
    values = [event("batch.started", "start", {"input_rows": 2, "attempt": 1}),
              event("sink.completed", "kafka1", {"sink": "kafka", "rows": 2, "duration_ms": 3, "attempt": 1}),
              event("sink.failed", "parquet1", {"sink": "parquet", "error_preview": "io", "attempt": 1}),
              event("batch.failed", "failed", {"error_preview": "io", "attempt": 1})]
    produce(topic, *[json.dumps(v).encode() for v in [*values, values[1]]])
    runner = KafkaRunner(Ingestor(factory, group="events-"+uuid4().hex, generation="test", topic_kinds=topics), config["bootstrap.servers"])
    await runner.start()
    try:
        async def consumed():
            async with factory() as session:
                return await session.scalar(text("SELECT next_offset FROM consumer_offsets")) == 5
        await until(runner, consumed)
        async with factory() as session:
            assert await session.scalar(text("SELECT count(*) FROM pipeline_events")) == 4
            assert await session.scalar(text("SELECT count(*) FROM ingest_receipts")) == 5
            assert await session.scalar(text("SELECT status FROM stream_batches")) == "failed"
            sinks = (await session.execute(text("SELECT sink,status,attempt FROM sink_deliveries ORDER BY sink"))).all()
            assert sinks == [("kafka", "completed", 1), ("parquet", "failed", 1)]
            assert await session.scalar(text("SELECT status FROM consumer_coverage")) == "complete"
    finally:
        await runner.close()


@pytest.mark.asyncio
async def test_projection_rolls_back_with_receipt_and_does_not_infer_other_sinks(ingestion_db):
    from datetime import datetime, timezone
    from app.ingestion.projector import Projector
    from app.domain.normalization import Transport
    factory, _ = ingestion_db
    value = event("sink.completed", "only-kafka", {"sink": "kafka", "rows": 1, "duration_ms": 1})
    async with factory() as session:
        with pytest.raises(RuntimeError, match="rollback"):
            async with session.begin():
                await Projector(session).project(json.dumps(value).encode(), Transport("test", "events", 0, 0), kind="event", received_at=datetime.now(timezone.utc))
                raise RuntimeError("rollback")
        assert await session.scalar(text("SELECT count(*) FROM pipeline_events")) == 0
        assert await session.scalar(text("SELECT count(*) FROM ingest_receipts")) == 0
        await session.rollback()
        async with session.begin():
            await Projector(session).project(json.dumps(value).encode(), Transport("test", "events", 0, 0), kind="event", received_at=datetime.now(timezone.utc))
        assert await session.scalar(text("SELECT count(*) FROM stream_batches")) == 0
        assert await session.scalar(text("SELECT count(*) FROM sink_deliveries")) == 1


@pytest.mark.asyncio
async def test_bounded_receipt_recovery_is_idempotent_and_preserves_offsets(ingestion_db):
    from app.ingestion.events import recover_events
    from app.models.articles import ingest_receipts
    from datetime import datetime, timezone
    from sqlalchemy.dialects.postgresql import insert
    factory, _ = ingestion_db
    async with factory() as session, session.begin():
        for offset in range(3):
            value = event("service.heartbeat", f"heartbeat-{offset}", {"status": "idle"}, batch=None)
            await session.execute(insert(ingest_receipts).values(id=f"old-{offset}", cluster_generation="old", topic="events", partition=0,
                offset=offset, received_at=datetime.now(timezone.utc), payload_hash="old-hash", payload_json=value, origin="event"))
    async with factory() as session, session.begin():
        cursor = await recover_events(session, limit=2)
        assert cursor == "old-1"
        assert await session.scalar(text("SELECT count(*) FROM pipeline_events")) == 2
    async with factory() as session, session.begin():
        assert await recover_events(session, after_id=cursor, limit=2) == "old-2"
        assert await session.scalar(text("SELECT count(*) FROM service_observations")) == 3
    async with factory() as session, session.begin():
        await recover_events(session, limit=3)
        assert await session.scalar(text("SELECT count(*) FROM pipeline_events")) == 3
        assert await session.scalar(text("SELECT count(*) FROM consumer_offsets")) == 0
        assert await session.scalar(text("SELECT count(*) FROM ingest_receipts")) == 3


@pytest.mark.asyncio
async def test_retry_history_retains_logical_result_and_out_of_order_evidence(ingestion_db, broker):
    from app.ingestion.consumer import Ingestor, KafkaRunner
    from test_article_projection import article
    factory, _ = ingestion_db
    config, topics, create, produce = broker
    events, enriched = create("event"), create("enriched")
    value = article("enriched-valid.json")
    produce(enriched, json.dumps(value).encode(), json.dumps(value).encode())
    history = [event("batch.started", "start1", {"input_rows": 1, "attempt": 1}),
        event("sink.completed", "kafka1", {"sink": "kafka", "rows": 1, "duration_ms": 1, "attempt": 1}),
        event("sink.failed", "pq1", {"sink": "parquet", "error_preview": "disk", "attempt": 1}),
        event("batch.failed", "fail1", {"error_preview": "disk", "attempt": 1}),
        event("batch.started", "start2", {"input_rows": 1, "attempt": 2}),
        event("sink.completed", "kafka2", {"sink": "kafka", "rows": 1, "duration_ms": 1, "attempt": 2}),
        event("sink.completed", "pq2", {"sink": "parquet", "rows": 1, "duration_ms": 1, "attempt": 2}),
        event("batch.completed", "done2", {"input_rows": 1, "output_rows": 1, "duration_ms": 2, "attempt": 2}),
        event("batch.started", "late-start", {"input_rows": 1, "attempt": 1}, observed="2026-10-25T11:00:00Z")]
    produce(events, *[json.dumps(v).encode() for v in history])
    runner = KafkaRunner(Ingestor(factory, group="retry-"+uuid4().hex, generation="test", topic_kinds=topics), config["bootstrap.servers"])
    await runner.start()
    try:
        async def complete():
            async with factory() as session:
                return await session.scalar(text("SELECT count(*) FROM ingest_receipts")) == 11
        await until(runner, complete)
        async with factory() as session:
            assert await session.scalar(text("SELECT count(*) FROM inference_results")) == 1
            assert await session.scalar(text("SELECT count(*) FROM inference_attempts")) == 2
            assert await session.scalar(text("SELECT status FROM stream_batches")) == "completed"
            assert await session.scalar(text("SELECT count(*) FROM sink_deliveries")) == 4
            assert (await session.execute(text("SELECT attempt,status FROM sink_deliveries WHERE sink='parquet' ORDER BY attempt"))).all() == [(1, "failed"), (2, "completed")]
    finally:
        await runner.close()


@pytest.mark.asyncio
async def test_conflicting_event_identity_is_quarantined_and_progress_is_not_completion(ingestion_db):
    from app.ingestion.projector import Projector
    from app.domain.normalization import Transport
    from datetime import datetime, timezone
    factory, _ = ingestion_db
    values = [event("sink.completed", "same", {"sink": "kafka", "rows": 1, "duration_ms": 1}),
        event("sink.completed", "same", {"sink": "kafka", "rows": 2, "duration_ms": 1}),
        event("stream.progress", "progress", {"sequence": 2, "input_rows": 2, "processed_rows_per_second": 1, "completed_offsets": []})]
    async with factory() as session:
        for offset, value in enumerate(values):
            async with session.begin():
                await Projector(session).project(json.dumps(value).encode(), Transport("test", "events", 0, offset), kind="event", received_at=datetime.now(timezone.utc))
        assert await session.scalar(text("SELECT count(*) FROM pipeline_events")) == 2
        assert await session.scalar(text("SELECT reason FROM quarantine_records")) == "logical_event_conflict"
        assert await session.scalar(text("SELECT status FROM stream_batches")) == "unknown"
        assert await session.scalar(text("SELECT rows FROM sink_deliveries")) == 1


@pytest.mark.asyncio
async def test_crawl_heartbeat_training_and_review_history_schema(ingestion_db):
    from app.ingestion.projector import Projector
    from app.domain.normalization import Transport
    from datetime import datetime, timezone
    from sqlalchemy.exc import IntegrityError
    factory, _ = ingestion_db
    values = [event("crawl.started", "crawl-start", {"source": "fixture", "seed_count": 1}),
        event("crawl.completed", "crawl-done", {"source": "fixture", "pages_crawled": 3, "articles_emitted": 2, "duration_ms": 10}),
        event("service.heartbeat", "heartbeat", {"status": "idle", "latency_ms": 5}),
        event("training.completed", "training", {"model_name": "sentiment", "model_version": "model-v1", "duration_ms": 100, "metrics": {"accuracy": .9}}),
        event("sink.failed", "invalid-attempt", {"sink": "kafka", "error_preview": "failed", "attempt": True})]
    async with factory() as session:
        for offset, value in enumerate(values):
            async with session.begin():
                await Projector(session).project(json.dumps(value).encode(), Transport("test", "events", 0, offset), kind="event", received_at=datetime.now(timezone.utc))
        assert await session.scalar(text("SELECT status FROM crawl_runs")) == "completed"
        assert await session.scalar(text("SELECT started_at IS NOT NULL AND finished_at IS NOT NULL FROM crawl_runs"))
        assert await session.scalar(text("SELECT state FROM service_observations")) == "idle"
        assert await session.scalar(text("SELECT model_version_id FROM training_runs")) == "model-v1"
        assert await session.scalar(text("SELECT metrics FROM training_runs")) == {"accuracy": .9}
        assert await session.scalar(text("SELECT reason FROM quarantine_records")) == "invalid_operational_counter"
        assert await session.scalar(text("SELECT count(*) FROM pipeline_events")) == 4
        await session.rollback()
        async with session.begin():
            await session.execute(text("INSERT INTO article_revisions(id,url_hash,fingerprint,title,text,url,source,origin,provenance) VALUES('r','h','f','title','body','https://example.test','fixture','raw','{}')"))
            await session.execute(text("INSERT INTO users(id,subject,email,role) VALUES('u','fixture','fixture@example.test','analyst')"))
            await session.execute(text("INSERT INTO review_labels(id,revision_id,reviewer_id,dimension,label,reviewed_at) VALUES('label','r','u','sentiment','positive',now())"))
            await session.execute(text("INSERT INTO review_label_history(review_label_id,version,revision_id,reviewer_id,dimension,label,reviewed_at) VALUES('label',1,'r','u','sentiment','positive',now())"))
            for statement in ["UPDATE review_labels SET version=0", "INSERT INTO review_label_history SELECT * FROM review_label_history"]:
                with pytest.raises(IntegrityError):
                    async with session.begin_nested():
                        await session.execute(text(statement))
            assert await session.scalar(text("SELECT sample_provenance FROM review_labels")) == {}


@pytest.mark.asyncio
async def test_recovery_quarantines_conflicting_old_evidence_and_continues(ingestion_db):
    from app.ingestion.events import recover_events
    from app.models.articles import ingest_receipts
    from datetime import datetime, timezone
    from sqlalchemy.dialects.postgresql import insert
    factory, _ = ingestion_db
    async with factory() as session, session.begin():
        for offset, value in enumerate([
            event("sink.completed", "same", {"sink": "kafka", "rows": 1, "duration_ms": 1}),
            event("sink.completed", "same", {"sink": "kafka", "rows": 2, "duration_ms": 1}),
            event("service.heartbeat", "later", {"status": "idle"})]):
            await session.execute(insert(ingest_receipts).values(id=f"old-{offset}", cluster_generation="old", topic="events", partition=0,
                offset=offset, received_at=datetime.now(timezone.utc), payload_hash="old-hash", payload_json=value, origin="event"))
    async with factory() as session, session.begin():
        assert await recover_events(session, limit=3) == "old-2"
        assert await session.scalar(text("SELECT count(*) FROM pipeline_events")) == 2
        assert await session.scalar(text("SELECT reason FROM quarantine_records")) == "logical_event_conflict"
        assert await session.scalar(text("SELECT state FROM service_observations")) == "idle"


@pytest.mark.asyncio
@pytest.mark.parametrize("progress_first", [False, True])
async def test_batch_and_progress_preserve_independent_counters(ingestion_db, progress_first):
    from app.ingestion.projector import Projector
    from app.domain.normalization import Transport
    from datetime import datetime, timezone

    factory, _ = ingestion_db
    completed = event("batch.completed", "completed", {
        "input_rows": 10, "output_rows": 8, "duration_ms": 20, "attempt": 1})
    progress = event("stream.progress", "progress", {
        "sequence": 2, "input_rows": 12, "processed_rows_per_second": 2,
        "completed_offsets": []})
    values = [progress, completed] if progress_first else [completed, progress]
    async with factory() as session:
        for offset, value in enumerate(values):
            async with session.begin():
                await Projector(session).project(json.dumps(value).encode(),
                    Transport("test", "events", 0, offset), kind="event",
                    received_at=datetime.now(timezone.utc))
        row = (await session.execute(text("SELECT status,counters FROM stream_batches"))).one()
        assert row.status == "completed"
        assert row.counters == {"input_rows": 10, "output_rows": 8,
                                "progress_input_rows": 12, "processed_rows_per_second": 2}
        await session.rollback()
        # Each event family still rejects stale snapshots after merging fields.
        stale = [event("batch.started", "old-start", {"input_rows": 99, "attempt": 0}),
                 event("stream.progress", "old-progress", {
                     "sequence": 1, "input_rows": 99, "processed_rows_per_second": 99,
                     "completed_offsets": []})]
        for offset, value in enumerate(stale, start=2):
            async with session.begin():
                await Projector(session).project(json.dumps(value).encode(),
                    Transport("test", "events", 0, offset), kind="event",
                    received_at=datetime.now(timezone.utc))
        assert (await session.execute(text("SELECT status,counters FROM stream_batches"))).one() == row


@pytest.mark.asyncio
@pytest.mark.parametrize("completed_first", [False, True])
async def test_crawl_preserves_source_and_backfills_start_evidence(ingestion_db, completed_first):
    from app.ingestion.projector import Projector
    from app.domain.normalization import Transport
    from datetime import datetime, timezone

    factory, _ = ingestion_db
    started = event("crawl.started", "crawl-start", {"source": "fixture", "seed_count": 1},
                    observed="2026-10-25T10:00:00Z")
    completed = event("crawl.completed", "crawl-complete", {
        "pages_crawled": 3, "articles_emitted": 2, "duration_ms": 100},
        observed="2026-10-25T10:01:00Z")
    values = [completed, started] if completed_first else [started, completed]
    async with factory() as session:
        for offset, value in enumerate(values):
            async with session.begin():
                await Projector(session).project(json.dumps(value).encode(),
                    Transport("test", "events", 0, offset), kind="event",
                    received_at=datetime.now(timezone.utc))
        row = (await session.execute(text(
            "SELECT status,source,started_at,finished_at FROM crawl_runs"))).one()
        assert row.status == "completed"
        assert row.source == "fixture"
        assert row.started_at == datetime(2026, 10, 25, 10, tzinfo=timezone.utc)
        assert row.finished_at == datetime(2026, 10, 25, 10, 1, tzinfo=timezone.utc)

@pytest.mark.asyncio
async def test_crawl_delivery_counters_and_heartbeat_expiry_are_read_side_only(ingestion_db):
    from datetime import datetime, timezone
    from app.ingestion.projector import Projector
    from app.domain.normalization import Transport
    from app.repositories.operations import OperationsRepository
    factory, _ = ingestion_db
    values = [
        event("crawl.progress", "expired", {"source": "example.com", "sequence": 1,
            "pages_crawled": 4, "articles_emitted": 1, "articles_extracted": 3,
            "delivery_submitted": 3, "delivery_acknowledged": 1, "delivery_failed": 1,
            "delivery_unknown": 1, "delivery_pending": 0,
            "request_status_families": {"2xx": 4}, "rejection_reasons": {"dropped": 2}}, batch=None),
        event("crawl.progress", "fresh", {"source": "idle.example", "sequence": 1,
            "pages_crawled": 0, "articles_emitted": 0}, batch=None, observed="2026-10-25T10:01:30Z"),
        event("crawl.completed", "completed-idle", {"source": "completed.example",
            "pages_crawled": 0, "articles_emitted": 0, "duration_ms": 0}, batch=None),
        event("crawl.failed", "failed-run", {"error_preview": "delivery unavailable"}, batch=None),
    ]
    for value, run in zip(values, ["expired-run", "fresh-run", "idle-run", "failed-run"]):
        value["run_id"] = run
    async with factory() as session, session.begin():
        for offset, value in enumerate(values):
            await Projector(session).project(json.dumps(value).encode(),
                Transport("test", "events", 0, offset), kind="event",
                received_at=datetime.now(timezone.utc))
    async with factory() as session:
        assert await session.scalar(text("SELECT counters->>'articles_extracted' FROM crawl_runs WHERE run_id='expired-run'")) == "3"
        repository = OperationsRepository(session)
        now = datetime(2026, 10, 25, 10, 2, tzinfo=timezone.utc)
        expired = await repository.crawl_state("expired-run", now=now, heartbeat_timeout_s=60)
        assert expired["status"] == "interrupted"
        assert expired["observed_status"] == "running"
        assert expired["finished_at"] is None
        assert expired["counters"]["articles_extracted"] == 3
        assert expired["counters"]["delivery_acknowledged"] == 1
        assert expired["counters"]["delivery_failed"] == 1
        assert expired["counters"]["delivery_unknown"] == 1
        assert expired["counters"]["request_status_families"] == {"2xx": 4}
        assert (await repository.crawl_state("fresh-run", now=now, heartbeat_timeout_s=60))["status"] == "running"
        assert (await repository.crawl_state("idle-run", now=now, heartbeat_timeout_s=60))["status"] == "completed"
        assert (await repository.crawl_state("failed-run", now=now, heartbeat_timeout_s=60))["status"] == "failed"
        assert await repository.crawl_state("unseen", now=now, heartbeat_timeout_s=60) is None
        with pytest.raises(ValueError):
            await repository.crawl_state("expired-run", now=now, heartbeat_timeout_s=0)
        assert await session.scalar(text("SELECT status FROM crawl_runs WHERE run_id='expired-run'")) == "running"
        assert await session.scalar(text("SELECT count(*) FROM pipeline_events")) == 4


@pytest.mark.asyncio
@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("legacy", [False, True])
async def test_crawl_snapshot_orders_variable_precision_timestamps_chronologically(ingestion_db, reverse, legacy):
    from datetime import datetime, timezone
    from app.ingestion.projector import Projector
    from app.domain.normalization import Transport
    factory, _ = ingestion_db
    values = [event("crawl.progress", "earlier", {"sequence": 1, "pages_crawled": 1,
                    "articles_emitted": 0}, batch=None, observed="2026-10-25T10:00:00.1Z"),
              event("crawl.progress", "later", {"sequence": 1, "pages_crawled": 2,
                    "articles_emitted": 0}, batch=None, observed="2026-10-25T10:00:00.100001Z")]
    if reverse: values.reverse()
    async with factory() as session, session.begin():
        for offset, value in enumerate(values):
            await Projector(session).project(json.dumps(value).encode(), Transport("test", "events", 0, offset),
                kind="event", received_at=datetime.now(timezone.utc))
            if legacy and offset == 0:
                # Existing Task10 projection arrays used the raw timestamp string.
                await session.execute(text("UPDATE crawl_runs SET projection_order = "
                    "jsonb_set(projection_order, '{2}', to_jsonb(CAST(:stamp AS text)))"),
                    {"stamp": value["observed_at"]})
        assert await session.scalar(text("SELECT counters->>'pages_crawled' FROM crawl_runs")) == "2"
