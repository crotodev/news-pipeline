"""Small helpers executed inside the analytics test image on the isolated drill network."""
import json
import os
import sys
from pathlib import Path
from confluent_kafka import Consumer, KafkaError, KafkaException, Producer, TopicPartition
from confluent_kafka.admin import AdminClient, NewTopic
import psycopg
from app.collector.kafka import observed_topic_ids
from app.config import Settings

settings = Settings()
topics = [settings.raw_topic, settings.enriched_topic, settings.events_topic]
broker = {"bootstrap.servers": settings.kafka_bootstrap_servers}
admin = AdminClient(broker)
action = sys.argv[1]
if action == "topics":
    for future in admin.create_topics([NewTopic(t, 1, 1) for t in topics]).values():
        future.result(15)
elif action == "publish":
    n = int(sys.argv[2])
    data = json.loads(Path("/workspace/contracts/analytics/v1/raw-valid.json").read_text())
    for field in ("_pipeline", "fingerprint", "url_hash"):
        data.pop(field, None)
    data.update(url=f"https://archive-fixture.invalid/article/{n}", title=f"Recovery {n}", text=f"Controlled fixture body {n}.",
                fingerprint="recovery-"+str(n))
    producer = Producer(broker)
    deliveries = []
    producer.produce(topics[0], json.dumps(data), partition=0, on_delivery=lambda err, msg: deliveries.append((err, msg.offset())))
    assert not producer.flush(10) and deliveries == [(None, n-1)], deliveries
    print(json.dumps(dict(topic=topics[0], published_offset=n-1)))
elif action == "seed":
    with psycopg.connect(settings.database_url.get_secret_value().replace("+psycopg", "")) as db:
        db.execute("INSERT INTO users(id,subject,email,role) VALUES ('restore-owner','local:restore-owner','restore@fixture.invalid','analyst')")
        db.execute("INSERT INTO dashboards(id,owner_id,title) VALUES ('dashboard','restore-owner','Local resilience')")
        db.execute("INSERT INTO dashboard_revisions(id,dashboard_id,created_by,spec) VALUES ('published','dashboard','restore-owner','{\"title\":\"Local resilience\"}')")
        db.execute("UPDATE dashboards SET published_revision_id='published' WHERE id='dashboard'")
        db.execute("INSERT INTO saved_views(id,owner_id,title,filter_spec) VALUES ('view','restore-owner','Science','{\"q\":\"science\"}')")
        db.execute("INSERT INTO model_versions(id,kind,artifact_hash) VALUES ('version','sentiment','fixture-hash')")
elif action in {"position","reconcile"}:
    consumer = Consumer({**broker,"group.id":settings.consumer_group,"enable.auto.commit":False})
    try:
        if action == "position":
            try:
                print(consumer.committed([TopicPartition(topics[0],0)],timeout=10)[0].offset)
            except KafkaException as exc:
                if exc.args[0].code() not in (KafkaError.NOT_COORDINATOR, KafkaError.COORDINATOR_NOT_AVAILABLE):
                    raise
                print("coordinator starting")
        else:
            identities = observed_topic_ids(admin, topics)
            with psycopg.connect(settings.database_url.get_secret_value().replace("+psycopg","")) as db:
                rows = db.execute("SELECT group_name,cluster_generation,topic,partition,topic_id,next_offset FROM consumer_offsets ORDER BY topic,partition").fetchall()
            assert {r[2] for r in rows} == set(topics)
            for group,generation,topic,part,topic_id,offset in rows:
                lo,hi=consumer.get_watermark_offsets(TopicPartition(topic,part), timeout=5)
                assert (group,generation)==(settings.consumer_group,settings.cluster_generation)
                assert topic_id and identities[topic]==topic_id and lo<=offset<=hi
                print(json.dumps(dict(topic=topic,partition=part,topic_id=topic_id,next=offset,low=lo,high=hi)))
    finally:
        consumer.close()
