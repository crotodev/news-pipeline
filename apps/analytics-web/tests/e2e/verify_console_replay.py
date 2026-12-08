"""Finish the browser's confirmed replay against its own Kafka and PostgreSQL."""
import json
import subprocess
import sys
import time

from confluent_kafka.admin import AdminClient, NewTopic
import psycopg

from app.config import Settings
from app.domain.normalization import Transport


def main():
    settings = Settings()
    database = settings.database_url.get_secret_value().replace("+psycopg", "")
    assert "@postgres:5432/analytics_test" in database and settings.kafka_bootstrap_servers == "kafka:9092"
    broker = AdminClient({"bootstrap.servers": settings.kafka_bootstrap_servers})
    topics = [settings.raw_topic, settings.enriched_topic, settings.events_topic]
    for result in broker.create_topics([NewTopic(t, 1, 1) for t in topics]).values():
        result.result(15)
    original = Transport("fixture", "raw_news", 0, 1).receipt_id
    with psycopg.connect(database, autocommit=True) as db:
        [(job,)] = db.execute("SELECT id FROM jobs WHERE type='replay' AND state='queued'").fetchall()
        # The browser also queued a local import. The regular dispatcher picks eligible work in order.
        for _ in range(4):
            subprocess.run([sys.executable, "-m", "app.jobs.main", "worker", "--once"], check=True, timeout=30)
            if db.execute("SELECT state FROM jobs WHERE id=%s", (job,)).fetchone() == ("succeeded",):
                break
        else:
            raise AssertionError("Confirmed replay did not succeed")
        consumer = subprocess.Popen([sys.executable, "-m", "app.ingestion.main"])
        try:
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline:
                assert consumer.poll() is None
                copied = db.execute("""SELECT r.revision_id, r.payload_json->'_pipeline'->>'replay_id'
                    FROM ingest_receipts r WHERE r.payload_json->'_pipeline'->>'replay_of'=%s""", (original,)).fetchall()
                if copied:
                    break
                time.sleep(.25)
            source, = db.execute("SELECT revision_id FROM ingest_receipts WHERE id=%s", (original,)).fetchone()
            assert len(copied) == 1 and copied[0][0] == source and copied[0][1]
            assert db.execute("SELECT count(*) FROM article_revisions").fetchone() == (1,)
            actions = dict(db.execute("SELECT action,actor_id FROM audit_events WHERE target=%s", (job,)).fetchall())
            assert actions["replay.preview"] == actions["replay.confirm"] == "operator"
            assert {"replay.send_intent", "replay.delivery"} <= actions.keys()
            print(json.dumps({"job":job,"lineage_receipt":original,"replay_id":copied[0][1],
                              "logical_revisions":1,"state":"succeeded","actions":sorted(actions)}))
        finally:
            consumer.terminate()
            try:
                consumer.wait(timeout=10)
            except subprocess.TimeoutExpired:
                consumer.kill()
                consumer.wait(timeout=5)


if __name__ == "__main__":
    main()
