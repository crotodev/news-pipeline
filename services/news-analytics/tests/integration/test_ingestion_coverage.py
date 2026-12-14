"""Initial/reconnected retention boundaries remain durable and fail closed."""
import asyncio
import os
from uuid import uuid4

import pytest
from confluent_kafka import Consumer, TopicPartition
from confluent_kafka.admin import AdminClient
from sqlalchemy import text

from test_consumer_recovery import until, wire

pytestmark = [pytest.mark.integration, pytest.mark.skipif(
    os.getenv("ANALYTICS_INTEGRATION") != "1", reason="requires isolated Kafka/PostgreSQL")]


@pytest.mark.asyncio
async def test_retention_gap_is_durable_and_never_automatically_skipped(ingestion_db, broker):
    from app.ingestion.consumer import Ingestor, KafkaRunner

    factory, _ = ingestion_db
    config, topics, create, produce = broker
    topic = create()
    produce(topic, wire(), wire(), wire())
    group = "gap-" + uuid4().hex
    ingestor = Ingestor(factory, group=group, generation="test", topic_kinds=topics)
    assignment = await ingestor.assign(topic, 0, 0, 3)
    await ingestor.leases.release(assignment.token)
    admin = AdminClient(config)
    for future in admin.delete_records([TopicPartition(topic, 0, 2)]).values():
        future.result(15)
    runner = KafkaRunner(Ingestor(factory, group=group, generation="test", topic_kinds=topics), config["bootstrap.servers"])
    await runner.start()
    try:
        async def paused():
            return runner.status == "recovery_required"
        await until(runner, paused)
        for _ in range(3):
            await runner.poll_once(.1)
        async with factory() as session:
            before = (await session.execute(text("SELECT * FROM consumer_coverage"))).mappings().one()
            assert before["status"] == "gapped"
            assert before["initial_earliest"] == 0
            assert before["initial_highwater"] == 3
            assert before["observed_earliest"] == 2
            assert before["next_offset"] == 0
            assert before["gaps"] == [{"start": 0, "end": 2, "reason": "retention"}]
            assert await session.scalar(text("SELECT count(*) FROM ingest_receipts")) == 0
    finally:
        await runner.close()
    restarted = KafkaRunner(Ingestor(factory, group=group, generation="test", topic_kinds=topics), config["bootstrap.servers"])
    await restarted.start()
    try:
        await until(restarted, lambda: _is_paused(restarted))
        async with factory() as session:
            after = (await session.execute(text("SELECT * FROM consumer_coverage"))).mappings().one()
            assert after["gaps"] == before["gaps"]
            assert after["next_offset"] == 0
        inspector = Consumer(config | {"group.id": group})
        assert inspector.committed([TopicPartition(topic, 0)], timeout=10)[0].offset < 0
        inspector.close()
    finally:
        await restarted.close()


async def _is_paused(runner):
    return runner.status == "recovery_required"


@pytest.mark.asyncio
async def test_initial_trim_is_explicit_and_generations_have_independent_coverage(ingestion_db, broker):
    from app.ingestion.consumer import Ingestor

    factory, _ = ingestion_db
    config, topics, create, produce = broker
    topic = create()
    produce(topic, wire(), wire())
    admin = AdminClient(config)
    for future in admin.delete_records([TopicPartition(topic, 0, 1)]).values():
        future.result(15)
    first = Ingestor(factory, group="initial", generation="one", topic_kinds=topics)
    result = await first.assign(topic, 0, 1, 2)
    assert not result.recovery_required
    async with factory() as session:
        row = (await session.execute(text("SELECT * FROM consumer_coverage"))).mappings().one()
        assert row["initial_earliest"] == 1
        assert row["gaps"] == [{"start": 0, "end": 1, "reason": "initial_retention"}]
        assert row["complete_through"] is None
    second = Ingestor(factory, group="initial", generation="two", topic_kinds=topics)
    assert await second.assign(topic, 0, 1, 2) is not None
    async with factory() as session:
        assert await session.scalar(text("SELECT count(*) FROM consumer_coverage")) == 2


@pytest.mark.asyncio
async def test_noncontiguous_record_and_offset_regression_require_recovery(ingestion_db, broker):
    from app.ingestion.consumer import Ingestor, Record, RecoveryRequired

    factory, _ = ingestion_db
    _, topics, create, produce = broker
    topic = create()
    produce(topic, wire(), wire(), wire())
    ingestor = Ingestor(factory, group="missing", generation="one", topic_kinds=topics)
    owned = await ingestor.assign(topic, 0, 0, 3)
    with pytest.raises(RecoveryRequired):
        await ingestor.process(Record(topic, 0, 2, wire()), owned.token)
    async with factory() as session:
        assert await session.scalar(text("SELECT next_offset FROM consumer_offsets")) == 0
        assert await session.scalar(text("SELECT gaps FROM consumer_coverage")) == [{"start": 0, "end": 2, "reason": "noncontiguous"}]
    await ingestor.leases.release(owned.token)
    # Kafka high-water below a stored cursor signals reused generation/topic.
    async with factory() as session, session.begin():
        await session.execute(text("UPDATE consumer_offsets SET next_offset=10"))
        await session.execute(text("UPDATE consumer_coverage SET next_offset=10"))
    result = await ingestor.assign(topic, 0, 0, 3)
    assert result.recovery_required
    async with factory() as session:
        assert {"start": 3, "end": 10, "reason": "offset_regression"} in await session.scalar(text("SELECT gaps FROM consumer_coverage"))


@pytest.mark.asyncio
async def test_reassignment_preserves_completed_initial_snapshot_when_topic_grows(ingestion_db, broker, monkeypatch):
    from app.ingestion.consumer import Ingestor, KafkaRunner

    factory, _ = ingestion_db
    config, topics, create, produce = broker
    topic = create()
    produce(topic, wire(), wire())
    group = "complete-reassign-" + uuid4().hex
    first = KafkaRunner(Ingestor(factory, group=group, generation="test", topic_kinds=topics),
                        config["bootstrap.servers"])
    await first.start()
    try:
        async def completed():
            async with factory() as session:
                return await session.scalar(text("SELECT next_offset FROM consumer_offsets")) == 2
        await until(first, completed)
        async with factory() as session:
            assert await session.scalar(text("SELECT status FROM consumer_coverage")) == "complete"
    finally:
        await first.close()

    produce(topic, wire(), wire())
    restarted = KafkaRunner(Ingestor(factory, group=group, generation="test", topic_kinds=topics),
                            config["bootstrap.servers"])
    original_assign = restarted._on_assign
    def pause_after_assignment(consumer, partitions):
        original_assign(consumer, partitions)
        # Observe committed assignment coverage before processing can change it.
        consumer.pause(partitions)
    monkeypatch.setattr(restarted, "_on_assign", pause_after_assignment)
    await restarted.start()
    try:
        async def reassigned():
            return bool(restarted.assignments)
        await until(restarted, reassigned)
        async with factory() as session:
            coverage = (await session.execute(text("SELECT * FROM consumer_coverage"))).mappings().one()
            assert coverage["initial_highwater"] == 2
            assert coverage["observed_highwater"] == 4
            assert coverage["next_offset"] == 2
            assert coverage["complete_through"] == 1
            assert coverage["gaps"] == []
            assert coverage["status"] == "complete"
        await asyncio.to_thread(restarted.consumer.resume, [TopicPartition(topic, 0)])
        async def advanced():
            async with factory() as session:
                return await session.scalar(text("SELECT next_offset FROM consumer_offsets")) > 2
        await until(restarted, advanced)
        async with factory() as session:
            assert await session.scalar(text("SELECT status FROM consumer_coverage")) == "complete"
    finally:
        await restarted.close()


@pytest.mark.asyncio
async def test_trimmed_bootstrap_consumes_retained_and_future_after_reassign(ingestion_db, broker):
    from app.ingestion.consumer import Ingestor, KafkaRunner
    factory, _ = ingestion_db
    config, topics, create, produce = broker
    topic = create()
    produce(topic, wire(), wire(), wire())
    admin = AdminClient(config)
    for future in admin.delete_records([TopicPartition(topic, 0, 2)]).values():
        future.result(15)
    group = "bootstrap-" + uuid4().hex
    # Simulate the old release's parked prefix-only history. Its stored baseline
    # is sufficient to distinguish this from an expired preexisting obligation.
    old = Ingestor(factory, group=group, generation="test", topic_kinds=topics)
    owned = await old.assign(topic, 0, 2, 3)
    await old.leases.release(owned.token)
    for target in (3, 4):
        if target == 4:
            produce(topic, wire())
        runner = KafkaRunner(Ingestor(factory, group=group, generation="test", topic_kinds=topics), config["bootstrap.servers"])
        await runner.start()
        try:
            async def consumed():
                async with factory() as session:
                    return await session.scalar(text("SELECT next_offset FROM consumer_offsets")) == target
            await until(runner, consumed)
            assert runner.status == "running"
            async with factory() as session:
                row = (await session.execute(text("SELECT * FROM consumer_coverage"))).mappings().one()
                assert row["initial_earliest"] == 2 and row["status"] == "gapped"
                assert row["gaps"] == [{"start": 0, "end": 2, "reason": "initial_retention"}]
                assert await session.scalar(text("SELECT count(*) FROM ingest_receipts")) == target - 2
        finally:
            await runner.close()
