"""Crash, fencing, rebalance, and failure recovery against Kafka/PostgreSQL."""
import asyncio
import json
import os
import subprocess
import sys
import time
from uuid import uuid4

import pytest
from confluent_kafka import Consumer, TopicPartition
from sqlalchemy import text

from test_article_projection import article

pytestmark = [pytest.mark.integration, pytest.mark.skipif(
    os.getenv("ANALYTICS_INTEGRATION") != "1", reason="requires isolated Kafka/PostgreSQL")]


def wire(name="raw-valid.json"):
    return json.dumps(article(name)).encode()


async def until(runner, predicate, seconds=25):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        await runner.poll_once(0.1)
        if await predicate():
            return
    raise AssertionError("consumer did not reach expected durable state")


async def count(factory, table):
    async with factory() as session:
        return await session.scalar(text(f"SELECT count(*) FROM {table}"))


@pytest.mark.asyncio
@pytest.mark.parametrize("phase", ["before_commit", "after_commit"], ids=["pre", "post"])
async def test_process_death_replays_from_database_without_loss_or_duplicate(ingestion_db, database, broker, phase):
    from app.ingestion.consumer import Ingestor, KafkaRunner

    factory, _ = ingestion_db
    config, topics, create, produce = broker
    topic = create()
    produce(topic, wire())
    group = "crash-" + uuid4().hex
    url, options = database
    # A real subprocess dies at the transaction boundary; no Python cleanup runs.
    source = '''
import asyncio, os
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from app.ingestion.consumer import Ingestor, KafkaRunner
async def run():
    engine = create_async_engine(os.environ["CRASH_DB"], connect_args={"options": os.environ["CRASH_OPTIONS"]})
    async def crash(phase):
        if phase == os.environ["CRASH_PHASE"]:
            os._exit(79)
    runner = KafkaRunner(Ingestor(async_sessionmaker(engine), group=os.environ["CRASH_GROUP"], generation="test", topic_kinds={os.environ["CRASH_TOPIC"]: "raw"}, lease_seconds=2), os.environ["ANALYTICS_KAFKA_BOOTSTRAP_SERVERS"], hook=crash)
    await runner.start()
    while True:
        await runner.poll_once(.1)
asyncio.run(run())
'''
    env = os.environ | {"CRASH_DB": url, "CRASH_OPTIONS": options["options"],
                        "CRASH_PHASE": phase, "CRASH_GROUP": group, "CRASH_TOPIC": topic}
    child = await asyncio.create_subprocess_exec(sys.executable, "-c", source, env=env,
                                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        assert await asyncio.wait_for(child.wait(), 35) == 79
    finally:
        if child.returncode is None:
            child.kill()
            await child.wait()
    assert await count(factory, "ingest_receipts") == (phase == "after_commit")
    # Kafka must not have acknowledged either side of the injected crash.
    inspector = Consumer(config | {"group.id": group, "enable.auto.commit": False})
    assert inspector.committed([TopicPartition(topic, 0)], timeout=10)[0].offset < 0
    inspector.close()
    runner = KafkaRunner(Ingestor(factory, group=group, generation="test", topic_kinds=topics,
                                 lease_seconds=2), config["bootstrap.servers"])
    await runner.start()
    try:
        async def recovered():
            async with factory() as session:
                return bool(runner.assignments) and await session.scalar(text("SELECT next_offset FROM consumer_offsets WHERE group_name=:g"), {"g": group}) == 1
        await until(runner, recovered, seconds=40)
        assert await count(factory, "ingest_receipts") == 1
        assert await count(factory, "article_revisions") == 1
        # Reassignment seeks from DB even if the previous Kafka commit was absent.
        assert runner.status == "running"
        produce(topic, wire())
        async def second_record():
            return await count(factory, "ingest_receipts") == 2
        await until(runner, second_record)
        inspector = Consumer(config | {"group.id": group, "enable.auto.commit": False})
        try:
            assert inspector.committed([TopicPartition(topic, 0)], timeout=10)[0].offset == 2
        finally:
            inspector.close()
        assert await count(factory, "article_observations") == 1
    finally:
        await runner.close()


@pytest.mark.asyncio
async def test_poison_events_and_enriched_first_make_durable_forward_progress(ingestion_db, broker):
    from app.ingestion.consumer import Ingestor, KafkaRunner

    factory, _ = ingestion_db
    config, topics, create, produce = broker
    enriched, raw, event = create("enriched"), create("raw"), create("event")
    event_payload = article("crawl-idle.json")
    unknown = event_payload | {"schema_version": 999}
    produce(enriched, wire("enriched-valid.json"))
    ingestor = Ingestor(factory, group="poison-" + uuid4().hex, generation="test", topic_kinds=topics)
    runner = KafkaRunner(ingestor, config["bootstrap.servers"])
    await runner.start()
    try:
        async def enriched_ready():
            return await count(factory, "inference_results") == 1
        await until(runner, enriched_ready)
        produce(raw, b"\xffbad-json", wire())
        nul_event = event_payload | {"run_id": "bad\x00id"}
        produce(event, b"{bad", json.dumps(unknown).encode(), json.dumps(event_payload).encode(),
                b" " * 65537, b"[" * 33 + b"0" + b"]" * 33, json.dumps(nul_event).encode())
        async def ready():
            return await count(factory, "ingest_receipts") == 9
        await until(runner, ready)
        assert await count(factory, "quarantine_records") == 6
        assert await count(factory, "article_revisions") == 1
        async with factory() as session:
            assert await session.scalar(text("SELECT raw_receipt_id IS NOT NULL FROM article_observations"))
            assert await session.scalar(text('SELECT payload_json IS NOT NULL FROM ingest_receipts WHERE topic=:t AND "offset"=2'), {"t": event})
            assert await session.scalar(text("SELECT max(octet_length(preview)) FROM quarantine_records")) <= 4096
        assert ingestor.capabilities()["operational_history"] == "unavailable"
    finally:
        await runner.close()


@pytest.mark.asyncio
async def test_expired_and_released_owners_are_fenced_including_mid_transaction(ingestion_db, broker):
    from app.ingestion.consumer import Ingestor, Record
    from app.ingestion.leases import StaleOwner

    factory, _ = ingestion_db
    _, topics, create, produce = broker
    topic = create()
    produce(topic, wire())
    first = Ingestor(factory, group="fence", generation="test", topic_kinds=topics, lease_seconds=.3)
    second = Ingestor(factory, group="fence", generation="test", topic_kinds=topics, lease_seconds=3)
    owned = await first.assign(topic, 0, 0, 1)
    assert await second.assign(topic, 0, 0, 1) is None
    async def slow(phase):
        if phase == "before_commit":
            await asyncio.sleep(.4)
    with pytest.raises(StaleOwner):
        await first.process(Record(topic, 0, 0, wire()), owned.token, hook=slow)
    assert await count(factory, "ingest_receipts") == 0
    await asyncio.sleep(.35)
    replacement = await second.assign(topic, 0, 0, 1)
    assert replacement.token.epoch > owned.token.epoch
    with pytest.raises(StaleOwner):
        await first.process(Record(topic, 0, 0, wire()), owned.token)
    await first.leases.release(owned.token)  # stale revoke cannot release replacement
    await second.process(Record(topic, 0, 0, wire()), replacement.token)
    assert await count(factory, "ingest_receipts") == 1


@pytest.mark.asyncio
async def test_database_outage_does_not_ack_and_runtime_retries_same_record(ingestion_db, broker):
    from app.ingestion.consumer import Ingestor, KafkaRunner
    from sqlalchemy.exc import DBAPIError

    factory, engine = ingestion_db
    config, topics, create, produce = broker
    topic = create()
    ingestor = Ingestor(factory, group="outage-" + uuid4().hex, generation="test", topic_kinds=topics)
    runner = KafkaRunner(ingestor, config["bootstrap.servers"])
    await runner.start()
    try:
        async def assigned():
            return bool(runner.assignments)
        await until(runner, assigned)
        # Real PostgreSQL cancels the ingestion transaction while its receipt write waits.
        async with engine.connect() as blocker:
            tx = await blocker.begin()
            await blocker.execute(text("LOCK ingest_receipts IN ACCESS EXCLUSIVE MODE"))
            produce(topic, wire())
            polling = asyncio.create_task(runner.poll_once(3))
            async with factory() as killer:
                for _ in range(100):
                    pid = await killer.scalar(text("SELECT pid FROM pg_stat_activity WHERE wait_event_type='Lock' AND query LIKE 'INSERT INTO ingest_receipts%' LIMIT 1"))
                    await killer.rollback()
                    if pid:
                        break
                    await asyncio.sleep(.03)
                assert pid, "ingestion did not reach PostgreSQL write"
                await killer.execute(text("SELECT pg_terminate_backend(:pid)"), {"pid": pid})
                await killer.commit()
            with pytest.raises(DBAPIError):
                await polling
            await tx.rollback()
        assert runner.status == "database_unavailable"
        assert await count(factory, "ingest_receipts") == 0
        async with factory() as session:
            assert await session.scalar(text("SELECT next_offset FROM consumer_offsets")) == 0
        async def recovered():
            return await count(factory, "ingest_receipts") == 1
        await until(runner, recovered)
        assert runner.status == "running"
    finally:
        await runner.close()


@pytest.mark.asyncio
async def test_real_group_rebalance_retains_one_projection_and_fences_revoked_token(ingestion_db, broker):
    from app.ingestion.consumer import Ingestor, KafkaRunner, Record
    from app.ingestion.leases import StaleOwner

    factory, _ = ingestion_db
    config, topics, create, produce = broker
    topic = create(partitions=2)
    group = "rebalance-" + uuid4().hex
    first = KafkaRunner(Ingestor(factory, group=group, generation="test", topic_kinds=topics), config["bootstrap.servers"])
    second = KafkaRunner(Ingestor(factory, group=group, generation="test", topic_kinds=topics), config["bootstrap.servers"])
    await first.start()
    try:
        async def assigned():
            return len(first.assignments) == 2
        await until(first, assigned)
        stale = dict(first.assignments)
        entered, proceed = asyncio.Event(), asyncio.Event()
        async def writing_hook(phase):
            if phase == "before_commit":
                entered.set()
                await proceed.wait()
        first.hook = writing_hook
        produce(topic, wire(), partition=0)
        async def write_one():
            while not entered.is_set():
                await first.poll_once(.1)
        writing = asyncio.create_task(write_one())
        await asyncio.wait_for(entered.wait(), 15)
        # Joining the real group while a DB transaction is open starts rebalance.
        # Kafka waits for the writer's callback; DB lease remains the final fence.
        await second.start()
        joining = asyncio.create_task(second.poll_once(.5))
        await asyncio.sleep(.2)
        proceed.set()
        await writing
        await joining
        first.hook = None
        async def poll_both():
            deadline = time.monotonic() + 40
            while time.monotonic() < deadline:
                await asyncio.gather(first.poll_once(.1), second.poll_once(.1))
                if len(first.assignments) == len(second.assignments) == 1:
                    return
            raise AssertionError("Kafka group did not rebalance")
        await poll_both()
        moved = next(key for key in stale if key not in first.assignments)
        with pytest.raises(StaleOwner):
            await first.ingestor.process(Record(*moved, 0, wire()), stale[moved].token)
        produce(topic, wire(), partition=1)
        for _ in range(100):
            await asyncio.gather(first.poll_once(.1), second.poll_once(.1))
            if await count(factory, "ingest_receipts") == 2:
                break
        assert await count(factory, "ingest_receipts") == 2
        assert await count(factory, "article_observations") == 1
        assert first.revocations >= 1
    finally:
        await asyncio.gather(first.close(), second.close())

@pytest.mark.asyncio
async def test_database_failure_during_assignment_recovers_without_a_rebalance(ingestion_db, broker):
    from app.ingestion.consumer import Ingestor, KafkaRunner
    from sqlalchemy.exc import DBAPIError

    factory, engine = ingestion_db
    config, topics, create, produce = broker
    topic = create()
    produce(topic, wire())
    runner = KafkaRunner(Ingestor(factory, group="assign-outage-" + uuid4().hex,
                         generation="test", topic_kinds=topics), config["bootstrap.servers"])
    await runner.start()
    try:
        async with engine.connect() as blocker:
            tx = await blocker.begin()
            await blocker.execute(text("LOCK consumer_leases IN ACCESS EXCLUSIVE MODE"))
            async def poll():
                while True:
                    await runner.poll_once(.1)
            polling = asyncio.create_task(poll())
            async with factory() as killer:
                for _ in range(300):
                    pid = await killer.scalar(text("SELECT pid FROM pg_stat_activity WHERE wait_event_type='Lock' AND query LIKE 'INSERT INTO consumer_leases%' LIMIT 1"))
                    await killer.rollback()
                    if pid:
                        break
                    await asyncio.sleep(.03)
                assert pid, "assignment did not reach PostgreSQL lease acquisition"
                await killer.execute(text("SELECT pg_terminate_backend(:pid)"), {"pid": pid})
                await killer.commit()
            with pytest.raises(DBAPIError):
                await polling
            await tx.rollback()
        assert runner.status == "database_unavailable"
        assert runner.pending == {(topic, 0)}
        async def recovered():
            return await count(factory, "ingest_receipts") == 1
        await until(runner, recovered)
        assert runner.status == "running"
    finally:
        await runner.close()


@pytest.mark.asyncio
async def test_takeover_waits_for_old_transaction_then_discards_expired_write(ingestion_db, broker):
    from app.ingestion.consumer import Ingestor, Record
    from app.ingestion.leases import StaleOwner

    factory, _ = ingestion_db
    _, topics, create, produce = broker
    topic = create()
    produce(topic, wire())
    old = Ingestor(factory, group="locked-fence", generation="test", topic_kinds=topics, lease_seconds=.3)
    new = Ingestor(factory, group="locked-fence", generation="test", topic_kinds=topics)
    token = (await old.assign(topic, 0, 0, 1)).token
    entered, proceed = asyncio.Event(), asyncio.Event()
    async def slow(phase):
        if phase == "before_commit":
            entered.set()
            await proceed.wait()
    writing = asyncio.create_task(old.process(Record(topic, 0, 0, wire()), token, hook=slow))
    await entered.wait()
    await asyncio.sleep(.35)
    takeover = asyncio.create_task(new.assign(topic, 0, 0, 1))
    await asyncio.sleep(.1)
    assert not takeover.done(), "lease takeover bypassed the write transaction lock"
    proceed.set()
    with pytest.raises(StaleOwner):
        await writing
    replacement = await takeover
    assert replacement.token.epoch > token.epoch
    assert await count(factory, "ingest_receipts") == 0
    await new.process(Record(topic, 0, 0, wire()), replacement.token)
    assert await count(factory, "ingest_receipts") == 1


@pytest.mark.asyncio
async def test_offset_error_release_failure_retains_pending_recovery(ingestion_db, broker):
    from app.ingestion.consumer import Ingestor, KafkaRunner
    from confluent_kafka.admin import AdminClient
    from sqlalchemy.exc import DBAPIError

    factory, engine = ingestion_db
    config, topics, create, produce = broker
    topic = create()
    group = "offset-outage-" + uuid4().hex
    runner = KafkaRunner(Ingestor(factory, group=group, generation="test", topic_kinds=topics),
                         config["bootstrap.servers"])
    await runner.start()
    try:
        async def assigned():
            return bool(runner.assignments)
        await until(runner, assigned)
        # Force a real broker offset error after assignment captured cursor zero.
        await asyncio.to_thread(runner.consumer.pause, [TopicPartition(topic, 0)])
        produce(topic, wire(), wire(), wire())
        admin = AdminClient(config)
        for future in admin.delete_records([TopicPartition(topic, 0, 2)]).values():
            future.result(15)
        await asyncio.to_thread(runner.consumer.seek, TopicPartition(topic, 0, 0))
        await asyncio.to_thread(runner.consumer.resume, [TopicPartition(topic, 0)])
        # Isolate release from idle lease renewal; kill the actual blocked release.
        runner._renew_at = runner.loop.time() + 60
        async with engine.connect() as blocker:
            tx = await blocker.begin()
            await blocker.execute(text("LOCK consumer_leases IN ACCESS EXCLUSIVE MODE"))
            async def poll():
                while True:
                    await runner.poll_once(.1)
            polling = asyncio.create_task(poll())
            try:
                async with factory() as killer:
                    pid = None
                    for _ in range(300):
                        pid = await killer.scalar(text("SELECT pid FROM pg_stat_activity WHERE wait_event_type='Lock' AND query LIKE 'UPDATE consumer_leases%' LIMIT 1"))
                        await killer.rollback()
                        if pid:
                            break
                        await asyncio.sleep(.03)
                    assert pid, "offset error did not reach PostgreSQL lease release"
                    await killer.execute(text("SELECT pg_terminate_backend(:pid)"), {"pid": pid})
                    await killer.commit()
                with pytest.raises(DBAPIError):
                    await polling
            finally:
                if not polling.done():
                    polling.cancel()
                    await asyncio.gather(polling, return_exceptions=True)
                await tx.rollback()
        assert runner.status == "database_unavailable"
        assert runner.assignments == {}
        assert runner.pending == {(topic, 0)}
        async def recovered():
            return runner.status == "recovery_required"
        await until(runner, recovered)
        for _ in range(3):
            await runner.poll_once(.1)
            assert runner.status == "recovery_required"
        async with factory() as session:
            coverage = (await session.execute(text("SELECT * FROM consumer_coverage"))).mappings().one()
            assert coverage["status"] == "gapped"
            assert coverage["next_offset"] == 0
            assert coverage["observed_earliest"] == 2
            assert coverage["gaps"] == [{"start": 0, "end": 2, "reason": "retention"}]
            assert await session.scalar(text("SELECT next_offset FROM consumer_offsets")) == 0
        assert await count(factory, "ingest_receipts") == 0
        inspector = Consumer(config | {"group.id": group, "enable.auto.commit": False})
        try:
            assert inspector.committed([TopicPartition(topic, 0)], timeout=10)[0].offset < 0
        finally:
            inspector.close()
    finally:
        await runner.close()
