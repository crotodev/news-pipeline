"""Real broker/DB collector: independent cursors, identity and liveness."""
import asyncio
import json
import os
from datetime import datetime, timedelta, timezone
from uuid import uuid4
import pytest
from sqlalchemy import select, insert, text

pytestmark = [pytest.mark.integration, pytest.mark.skipif(os.getenv("ANALYTICS_INTEGRATION") != "1", reason="isolated dependencies")]


async def operational(factory, kind, payload, *, generation="checkpoint", batch=0, at=None):
    from app.ingestion.projector import Projector
    from app.domain.normalization import Transport
    now = at or datetime.now(timezone.utc)
    event = dict(schema_version=1, event_id=uuid4().hex, kind=kind, service="news-streamer",
                 observed_at=now.isoformat().replace("+00:00", "Z"), run_id="run", checkpoint_generation=generation,
                 batch_id=batch, article_event_id=None, severity="info", payload=payload)
    async with factory() as session, session.begin():
        await Projector(session).project(json.dumps(event).encode(), Transport("events", uuid4().hex, 0, 0),
                                        kind="event", received_at=now)


@pytest.mark.asyncio
async def test_paused_spark_and_advancing_analytics_have_independent_lag_and_idle_source(ingestion_db, broker):
    from app.collector.kafka import KafkaOffsets
    from app.collector.main import Collector
    from app.ingestion.consumer import Ingestor, KafkaRunner
    from app.models.operations import crawl_runs
    from app.models.articles import consumer_offsets
    from test_consumer_recovery import until
    factory, _ = ingestion_db
    config, kinds, create, produce = broker
    topic = create(); produce(topic, *[b'{}']*5)
    offsets = KafkaOffsets(config["bootstrap.servers"], "cluster", timeout_s=3)
    initial = await asyncio.to_thread(offsets.snapshot, [topic])
    identity = initial[0].topic_id
    assert identity and initial[0].latest == 5
    await operational(factory, "stream.progress", {"sequence": 1, "input_rows": 2, "processed_rows_per_second": 2,
        "completed_offsets": [{"cluster_generation": "cluster", "topic": topic, "partition": 0, "end_offset": 2}],
        "topic_ids": {topic: identity}})
    await operational(factory, "batch.started", {"input_rows": 5}, batch=1)
    async with factory() as session, session.begin():
        await session.execute(insert(crawl_runs).values(run_id="oneshot", source="configured", status="completed",
            finished_at=datetime.now(timezone.utc)-timedelta(days=1), last_heartbeat=datetime.now(timezone.utc)-timedelta(days=1)))
    collector = Collector(factory, offsets, group="collector-test", generation="cluster", checkpoint_generation="checkpoint",
                          topics=[topic], sources=["configured", "unseen"], freshness_s=30, timeout_s=3)
    before = await collector.collect()
    assert before.spark[topic].value == 3
    assert before.analytics[topic].value is None
    assert before.states["source:configured"] == "idle" and before.states["source:unseen"] == "unknown"
    runner = KafkaRunner(Ingestor(factory, group="collector-test", generation="cluster", topic_kinds=kinds), config["bootstrap.servers"])
    await runner.start()
    try:
        async def caught_up():
            async with factory() as session:
                return await session.scalar(select(consumer_offsets.c.next_offset).where(consumer_offsets.c.topic==topic)) == 5
        await until(runner, caught_up)
        after = await collector.collect()
        assert after.spark[topic].value == 3
        assert after.analytics[topic].value == 0
        async with factory() as session:
            assert await session.scalar(select(consumer_offsets.c.topic_id).where(consumer_offsets.c.topic==topic)) == identity
        stale = await collector.collect(now=datetime.now(timezone.utc)+timedelta(seconds=31))
        assert stale.spark[topic].value is None
        assert stale.analytics[topic].value is None  # Fresh DB cannot refresh an older broker observation.
        assert stale.analytics[topic].reason == "progress_unavailable"
        assert stale.evidence_times["kafka"] < stale.observed_at - timedelta(seconds=30)
    finally:
        await runner.close()


@pytest.mark.asyncio
async def test_retention_and_same_name_topic_recreation_survive_collector_restart(ingestion_db, broker):
    from confluent_kafka import TopicPartition
    from confluent_kafka.admin import AdminClient, NewTopic
    from app.collector.kafka import KafkaOffsets
    from app.collector.main import Collector
    from app.ingestion.consumer import Ingestor, Record, RecoveryRequired
    from app.models.articles import consumer_offsets, consumer_coverage
    factory, _ = ingestion_db
    config, kinds, create, produce = broker
    topic=create(); produce(topic, *[b'{}']*5)
    offsets=KafkaOffsets(config["bootstrap.servers"], "cluster", timeout_s=3)
    first=(await asyncio.to_thread(offsets.snapshot,[topic]))[0]
    ingest=Ingestor(factory,group="identity",generation="cluster",topic_kinds=kinds)
    assigned=await ingest.assign(topic,0,0,5,topic_id=first.topic_id)
    assert await ingest.process(Record(topic,0,0,b'{}'), assigned.token)==1
    await ingest.leases.release(assigned.token)
    await operational(factory,"stream.progress",{"sequence":1,"input_rows":1,"processed_rows_per_second":1,
        "completed_offsets":[{"cluster_generation":"cluster","topic":topic,"partition":0,"end_offset":1}],
        "topic_ids":{topic:first.topic_id}})
    admin=AdminClient(config)
    admin.delete_records([TopicPartition(topic,0,3)])[TopicPartition(topic,0)].result(10)
    collector=lambda: Collector(factory,offsets,group="identity",generation="cluster",checkpoint_generation="checkpoint",topics=[topic],timeout_s=3)
    assert (await collector().collect()).spark[topic].reason=="retention_gap"
    admin.delete_topics([topic])[topic].result(10)
    admin.create_topics([NewTopic(topic,num_partitions=1,replication_factor=1)])[topic].result(10)
    produce(topic,*[b'{}']*5)
    second=(await asyncio.to_thread(offsets.snapshot,[topic]))[0]
    assert second.topic_id!=first.topic_id and second.latest==5
    result=await collector().collect()
    assert result.spark[topic].reason=="offset_generation_mismatch"
    assert result.analytics[topic].reason=="offset_generation_mismatch"
    reassign=await ingest.assign(topic,0,0,5,topic_id=second.topic_id)
    assert reassign.recovery_required
    with pytest.raises(RecoveryRequired): await ingest.process(Record(topic,0,1,b'{}'),reassign.token)
    async with factory() as session:
        row=(await session.execute(select(consumer_offsets))).mappings().one()
        assert row["next_offset"]==1 and row["topic_id"]==first.topic_id
        coverage=(await session.execute(select(consumer_coverage))).mappings().one()
        assert coverage["initial_highwater"]==5 and coverage["topic_id"]==first.topic_id
    await ingest.leases.release(reassign.token)


@pytest.mark.asyncio
async def test_legacy_cursor_is_never_rebound_and_unknown_identity_never_claims_zero(ingestion_db, broker):
    from app.collector.kafka import KafkaOffsets
    from app.collector.main import Collector
    from app.ingestion.consumer import Ingestor
    from app.models.articles import consumer_offsets, consumer_coverage
    factory,_=ingestion_db
    config,kinds,create,produce=broker
    topic=create()
    ingest=Ingestor(factory,group="legacy",generation="cluster",topic_kinds=kinds)
    legacy=await ingest.assign(topic,0,0,0)
    await ingest.leases.release(legacy.token)
    fresh=await ingest.assign(topic,0,0,0,topic_id="current")
    await ingest.leases.release(fresh.token)
    async with factory() as session:
        assert await session.scalar(select(consumer_offsets.c.topic_id)) is None
        assert await session.scalar(select(consumer_coverage.c.topic_id)) is None
    result=await Collector(factory,KafkaOffsets(config["bootstrap.servers"],"cluster",timeout_s=2),group="legacy",
        generation="cluster",checkpoint_generation="checkpoint",topics=[topic],timeout_s=2).collect()
    assert result.analytics[topic].reason=="topic_identity_unavailable"


@pytest.mark.asyncio
async def test_collector_database_timeout_discards_values_and_retains_other_observations(ingestion_db, broker):
    from app.collector.kafka import KafkaOffsets
    from app.collector.main import Collector
    factory,_=ingestion_db
    config,_,create,_=broker
    topic=create()
    collector=Collector(factory,KafkaOffsets(config["bootstrap.servers"],"cluster",timeout_s=2),group="group",
        generation="cluster",checkpoint_generation="checkpoint",topics=[topic],timeout_s=.03)
    async def blocked(*args): await asyncio.sleep(5)
    collector.read_database=blocked
    result=await collector.collect()
    assert result.analytics[topic].value is None and result.spark[topic].value is None
    assert result.states["database"]=="unknown" and result.states["kafka"]=="healthy"

@pytest.mark.asyncio
async def test_heartbeats_expire_without_rewriting_completed_evidence(ingestion_db, broker):
    from app.collector.kafka import KafkaOffsets
    from app.collector.main import Collector
    factory,_=ingestion_db
    config,_,create,produce=broker
    topic=create(); produce(topic,b'{}')
    kafka=KafkaOffsets(config["bootstrap.servers"],"cluster",timeout_s=2)
    identity=(await asyncio.to_thread(kafka.snapshot,[topic]))[0].topic_id
    now=datetime.now(timezone.utc)
    await operational(factory,"stream.progress",{"sequence":1,"input_rows":1,"processed_rows_per_second":1,
        "completed_offsets":[{"cluster_generation":"cluster","topic":topic,"partition":0,"end_offset":1}],
        "topic_ids":{topic:identity}},at=now)
    await operational(factory,"service.heartbeat",{"status":"idle"},batch=None,at=now-timedelta(seconds=31))
    collector=Collector(factory,kafka,group="g",generation="cluster",checkpoint_generation="checkpoint",topics=[topic],timeout_s=2)
    snapshot=await collector.collect(now=now)
    assert snapshot.states["streamer"]=="stale" and snapshot.spark[topic].value is None
    await operational(factory,"service.heartbeat",{"status":"idle"},batch=None,at=now)
    snapshot=await collector.collect(now=now)
    assert snapshot.states["streamer"]=="idle" and snapshot.spark[topic].value==0
    async with factory() as session:
        assert await session.scalar(text("SELECT count(*) FROM stream_batches"))==1
        assert await session.scalar(text("SELECT status FROM stream_batches"))=="unknown"


@pytest.mark.asyncio
async def test_topic_binding_rolls_back_with_assignment_transaction(ingestion_db, broker, monkeypatch):
    from app.ingestion.consumer import Ingestor
    from app.models.articles import consumer_offsets,consumer_coverage
    factory,_=ingestion_db
    _,kinds,create,_=broker
    topic=create()
    ingest=Ingestor(factory,group="rollback",generation="cluster",topic_kinds=kinds)
    original=ingest.leases.lock
    async def fail_before_commit(session,token,*,renew=True):
        await original(session,token,renew=renew)
        if not renew: raise RuntimeError("abort")
    monkeypatch.setattr(ingest.leases,"lock",fail_before_commit)
    with pytest.raises(RuntimeError,match="abort"):
        await ingest.assign(topic,0,0,0,topic_id="old")
    async with factory() as session:
        assert (await session.execute(select(consumer_offsets))).all()==[]
        assert (await session.execute(select(consumer_coverage))).all()==[]
    monkeypatch.setattr(ingest.leases,"lock",original)
    owned=await ingest.assign(topic,0,0,0,topic_id="new")
    async with factory() as session:
        assert await session.scalar(select(consumer_offsets.c.topic_id))=="new"
        assert await session.scalar(select(consumer_coverage.c.topic_id))=="new"
    await ingest.leases.release(owned.token)


@pytest.mark.asyncio
async def test_untrusted_topic_identity_extension_is_unknown_without_crashing_collection(ingestion_db, broker):
    from app.collector.kafka import KafkaOffsets
    from app.collector.main import Collector
    factory,_=ingestion_db
    config,_,create,produce=broker
    topic=create(); produce(topic,b'{}')
    await operational(factory,"stream.progress",{"sequence":1,"input_rows":1,"processed_rows_per_second":1,
        "completed_offsets":[{"cluster_generation":"cluster","topic":topic,"partition":0,"end_offset":1}],"topic_ids":[]})
    collector=Collector(factory,KafkaOffsets(config["bootstrap.servers"],"cluster",timeout_s=2),group="g",
        generation="cluster",checkpoint_generation="checkpoint",topics=[topic],timeout_s=2)
    snapshot=await collector.collect()
    assert snapshot.spark[topic].reason=="topic_identity_unavailable"


@pytest.mark.asyncio
@pytest.mark.parametrize("failure,reason", [
    ("missing_partition", "topic_identity_unavailable"),
    ("generation", "offset_generation_mismatch"),
    ("topic_identity", "offset_generation_mismatch"),
    ("retention", "retention_gap"), ("lag", None),
])
async def test_current_analytics_coverage_validates_every_broker_partition(ingestion_db, broker, failure, reason):
    from app.collector.kafka import KafkaOffsets
    from app.collector.main import Collector
    from app.collector.exporter import render
    from app.ingestion.consumer import Ingestor
    from app.models.articles import consumer_offsets
    factory, _ = ingestion_db
    config, kinds, create, produce = broker
    topic = create(partitions=2)
    produce(topic, b'{}', partition=0)
    produce(topic, b'{}', partition=1)
    offsets = KafkaOffsets(config["bootstrap.servers"], "current", timeout_s=3)
    parts = await asyncio.to_thread(offsets.snapshot, [topic])
    ingest = Ingestor(factory, group="bound-group", generation="current", topic_kinds=kinds)
    for part in parts:
        if failure == "missing_partition" and part.partition == 1:
            continue
        owned = await ingest.assign(topic, part.partition, 0, 0, topic_id=part.topic_id)
        await ingest.leases.release(owned.token)
    async with factory() as session, session.begin():
        await session.execute(consumer_offsets.update().values(next_offset=1))
        if failure == "topic_identity":
            await session.execute(consumer_offsets.update().where(consumer_offsets.c.partition == 1).values(topic_id="old"))
        elif failure == "retention":
            await session.execute(consumer_offsets.update().where(consumer_offsets.c.partition == 1).values(next_offset=0))
        elif failure == "lag":
            await session.execute(consumer_offsets.update().where(consumer_offsets.c.partition == 1).values(next_offset=0))
    if failure == "retention":
        from confluent_kafka import TopicPartition
        from confluent_kafka.admin import AdminClient
        admin = AdminClient(config)
        admin.delete_records([TopicPartition(topic, 1, 1)])[TopicPartition(topic, 1)].result(10)
    if failure == "generation":
        # Real offsets are from the current group generation, but the broker
        # observation belongs to another generation and must not bind to them.
        from dataclasses import replace
        original = offsets.snapshot
        offsets.snapshot = lambda topics: [replace(part, generation="other") for part in original(topics)]
    result = await Collector(factory, offsets, group="bound-group", generation="current",
        checkpoint_generation="checkpoint", topics=[topic], timeout_s=3).collect()
    assert result.analytics[topic].reason == reason
    assert result.analytics[topic].value == (1 if failure == "lag" else None)
    output = render(result, now=result.observed_at)
    assert 'pipeline_analytics_binding{group_name="bound-group",cluster_generation="current"} 1' in output


@pytest.mark.asyncio
async def test_collector_preserves_actual_broker_time_instead_of_refreshing_cached_probe(ingestion_db):
    from app.collector.kafka import BrokerPartition
    from app.collector.main import Collector
    from app.ingestion.consumer import Ingestor
    factory, _ = ingestion_db
    now = datetime.now(timezone.utc)
    observed = now - timedelta(seconds=60)
    class CachedBroker:
        timeout_s = .1
        def snapshot(self, topics):
            return [BrokerPartition("raw", 0, "current", "identity", 0, 0, observed)]
    ingest = Ingestor(factory, group="g", generation="current", topic_kinds={"raw": "raw"})
    owned = await ingest.assign("raw", 0, 0, 0, topic_id="identity")
    await ingest.leases.release(owned.token)
    result = await Collector(factory, CachedBroker(), group="g", generation="current",
        checkpoint_generation="checkpoint", topics=["raw"]).collect(now=now)
    assert result.evidence_times["analytics"] == now
    assert result.evidence_times["kafka"] == observed
    assert result.analytics["raw"].value is None
