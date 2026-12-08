"""Measure paced synthetic raw records through Kafka and the normal analytics ingester.

Run only inside a fresh compose.analytics-test.yml project. See release-validation.md.
"""

from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import time

from confluent_kafka import Consumer, Producer, TopicPartition
from confluent_kafka.admin import AdminClient, NewTopic
import psycopg

from app.collector.kafka import observed_topic_ids
from app.config import Settings


PHASES = (("sustained", 10, 120, 2), ("burst", 100, 10, 30))
SAMPLE_SECONDS = 0.1
BOOT_TIMEOUT = 30


def emit(event, **fields):
    print(json.dumps({"event": event, **fields}), flush=True)


def wait_for(probe, limit, description, worker):
    deadline = time.monotonic() + limit
    while time.monotonic() < deadline:
        assert worker.poll() is None, f"Ingester exited during {description}"
        result = probe()
        if result is not None:
            return result
        time.sleep(SAMPLE_SECONDS)
    raise AssertionError(f"Timed out waiting for {description}")


def raw_payloads(total):
    template = json.loads(Path("/workspace/contracts/analytics/v1/raw-valid.json").read_text())
    for field in ("_pipeline", "url_hash", "fingerprint"):
        template.pop(field)
    return [
        json.dumps({
            **template,
            "url": f"https://capacity-fixture.invalid/raw/{index}",
            "title": f"Capacity fixture {index}",
            "text": f"Record {index}. " + ("An isolated synthetic article body. " * 50),
        }, separators=(",", ":")).encode()
        for index in range(total)
    ]


def offer(producer, topic, first, payloads, rate, state):
    deliveries = []
    started = time.monotonic()
    for count, payload in enumerate(payloads, 1):
        scheduled = started + count / rate
        time.sleep(max(0, scheduled - time.monotonic()))
        producer.produce(topic, payload, partition=0,
                         on_delivery=lambda error, message: deliveries.append((error, message.offset())))
        state["offered"] = first + count
        producer.poll(0)
    ended = time.monotonic()
    assert producer.flush(5) == 0, "Kafka still had queued records after the delivery deadline"
    assert deliveries == [(None, offset) for offset in range(first, first + len(payloads))], (
        "Kafka delivery errors or noncontiguous offsets"
    )
    return started, ended


def durable_position(db, settings):
    return db.execute(
        """SELECT topic_id, next_offset FROM consumer_offsets
           WHERE group_name=%s AND cluster_generation=%s AND topic=%s AND partition=0""",
        (settings.consumer_group, settings.cluster_generation, settings.raw_topic),
    ).fetchone()


def verify_receipts(db, settings, payloads):
    actual = db.execute(
        """SELECT "offset", payload_hash, revision_id FROM ingest_receipts
           WHERE cluster_generation=%s AND topic=%s AND partition=0 ORDER BY "offset" """,
        (settings.cluster_generation, settings.raw_topic),
    ).fetchall()
    assert [(offset, digest) for offset, digest, _ in actual] == [
        (offset, sha256(payload).hexdigest()) for offset, payload in enumerate(payloads)
    ], "Durable receipt coordinates or bytes diverged from Kafka delivery"
    expected = len(payloads)
    assert len({revision for _, _, revision in actual if revision}) == expected
    counts = db.execute(
        """SELECT (SELECT count(*) FROM ingest_receipts),
                  (SELECT count(*) FROM article_revisions),
                  (SELECT count(*) FROM article_latest),
                  (SELECT count(*) FROM quarantine_records)"""
    ).fetchone()
    assert counts == (expected, expected, expected, 0), counts
    return counts


def phase(name, rate, duration, limit, all_payloads, first, db, settings, producer, consumer, worker):
    end_offset = first + rate * duration
    payloads = all_payloads[first:end_offset]
    state = {"offered": first}
    samples = []
    with ThreadPoolExecutor(max_workers=1) as executor:
        load = executor.submit(offer, producer, settings.raw_topic, first, payloads, rate, state)
        while not load.done():
            offered = state["offered"]
            _, durable = durable_position(db, settings)
            samples.append((time.monotonic(), offered, durable))
            time.sleep(SAMPLE_SECONDS)
        started, ended = load.result()

    topic_partition = TopicPartition(settings.raw_topic, 0)

    def caught_up():
        _, durable = durable_position(db, settings)
        if durable != end_offset:
            return None
        broker = consumer.committed([topic_partition], timeout=3)[0].offset
        if broker == end_offset:
            return time.monotonic(), broker
        return None

    ack_time, broker_offset = wait_for(caught_up, limit, name + " catch-up", worker)
    recovery_time = max(0, ack_time - ended)
    last_sample, _, at_offer_end = max((sample for sample in samples if sample[0] <= ended), key=lambda sample: sample[0])
    phase_rate = len(payloads) / (ended - started)
    durable_rate = (at_offer_end - first) / (last_sample - started)
    counts = verify_receipts(db, settings, all_payloads[:end_offset])
    watermarks = consumer.get_watermark_offsets(topic_partition, timeout=5, cached=False)
    assert watermarks == (0, end_offset), watermarks
    emit("phase", name=name, target_per_second=rate, offer_seconds=round(ended - started, 3),
         offered=len(payloads), offered_per_second=round(phase_rate, 3),
         durable_at_last_in_phase_sample=at_offer_end - first,
         durable_per_second_at_last_in_phase_sample=round(durable_rate, 3),
         sample_seconds_before_end=round(ended - last_sample, 3),
         peak_sampled_backlog=max(max(0, offered - durable) for _, offered, durable in samples),
         catchup_seconds=round(recovery_time, 3), catchup_limit_seconds=limit,
         payload_bytes=sum(map(len, payloads)), payload_receipts=counts[0], revisions=counts[1],
         latest_articles=counts[2], quarantine=counts[3], pg_next_offset=end_offset,
         kafka_next_offset=broker_offset, kafka_low=watermarks[0], kafka_high=watermarks[1])
    assert phase_rate >= rate * 0.99, "Producer missed the scheduled offer rate"
    assert recovery_time <= limit, f"{name} exceeded its catch-up limit"
    if name == "sustained":
        assert durable_rate >= rate * 0.99, "Durable sustained rate missed the target"
    return end_offset


def main():
    settings = Settings()
    dsn = settings.database_url.get_secret_value()
    assert dsn == "postgresql+psycopg://analytics_test:analytics_test_only@postgres:5432/analytics_test"
    assert settings.kafka_bootstrap_servers == "kafka:9092" and settings.cluster_generation == "integration-1"
    broker = {"bootstrap.servers": settings.kafka_bootstrap_servers}
    admin = AdminClient(broker)
    topics = [settings.raw_topic, settings.enriched_topic, settings.events_topic]
    assert not set(topics).intersection(admin.list_topics(timeout=5).topics), "Fixture Kafka is not empty"
    for future in admin.create_topics([NewTopic(topic, 1, 1) for topic in topics]).values():
        future.result(15)
    topic_id = observed_topic_ids(admin, [settings.raw_topic])[settings.raw_topic]
    consumer = Consumer({**broker, "group.id": settings.consumer_group, "enable.auto.commit": False})
    producer = Producer({**broker, "acks": "all", "enable.idempotence": True})
    payloads = raw_payloads(sum(rate * duration for _, rate, duration, _ in PHASES))
    try:
        subprocess.run(["alembic", "upgrade", "head"], check=True, timeout=60)
        with psycopg.connect(dsn.replace("+psycopg", ""), autocommit=True) as db:
            assert db.execute("SELECT count(*) FROM ingest_receipts").fetchone() == (0,)
            worker = subprocess.Popen([sys.executable, "-m", "app.ingestion.main"])
            try:
                assert wait_for(lambda: durable_position(db, settings), BOOT_TIMEOUT,
                                "raw group assignment", worker) == (topic_id, 0)
                start = 0
                emit("start", topic=settings.raw_topic, partition=0, topic_id=topic_id,
                     generation=settings.cluster_generation, group=settings.consumer_group)
                for name, rate, duration, limit in PHASES:
                    start = phase(name, rate, duration, limit, payloads, start, db, settings, producer, consumer, worker)
            finally:
                worker.terminate()
                try:
                    worker.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    worker.kill()
                    worker.wait(timeout=5)
    finally:
        consumer.close()


if __name__ == "__main__":
    main()
