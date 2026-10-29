"""Actual authenticated API seeded only in Task14's isolated test database.

Local telemetry producer supplies deterministic batch/run evidence. This is NOT
an actual Spark execution or combined Kafka->Spark integration gate (Tasks31/32).
"""
import asyncio
import json
from datetime import datetime, timedelta, timezone
from alembic import command
from alembic.config import Config
from sqlalchemy.ext.asyncio import async_sessionmaker
from app.config import Settings
from app.db import create_engine
from app.ingestion.projector import Projector
from app.domain.normalization import Transport
from serve_article_api import seed as seed_articles
from confluent_kafka.admin import AdminClient, NewTopic

async def seed_operations():
    settings=Settings()
    assert '@postgres:5432/analytics_test' in settings.database_url.get_secret_value()
    # Only these empty, isolated topics are provisioned. No cursor/progress is fabricated.
    admin=AdminClient({"bootstrap.servers":settings.kafka_bootstrap_servers})
    for future in admin.create_topics([NewTopic(name,1,1) for name in (settings.raw_topic,settings.enriched_topic,settings.events_topic)]).values():
        future.result(15)
    engine=create_engine(settings)
    now=datetime.now(timezone.utc)
    async with async_sessionmaker(engine,expire_on_commit=False)() as session,session.begin():
        values=[("batch.started",{"input_rows":2,"attempt":1},7),
                ("sink.completed",{"sink":"kafka","rows":2,"duration_ms":3,"attempt":1},7),
                ("sink.failed",{"sink":"parquet","error_preview":"private body must not leak","attempt":1},7),
                ("stream.progress",{"sequence":1,"input_rows":3,"processed_rows_per_second":2,"completed_offsets":[]},7),
                ("crawl.started",{"source":"alpha","seed_count":1,"expectations":{"heartbeat_timeout_s":30}},None),
                ("crawl.completed",{"source":"alpha","pages_crawled":1,"articles_emitted":2,"duration_ms":10,"articles_extracted":2,"delivery_acknowledged":2},None)]
        values += [("service.heartbeat",{"status":"idle"},None) for _ in range(54)]
        for index,(kind,payload,batch) in enumerate(values):
            value=dict(schema_version=1,event_id=f"browser-ops-{index:03}",kind=kind,service="news-streamer",observed_at=(now-timedelta(seconds=120-index)).isoformat().replace("+00:00","Z"),run_id="browser-run",checkpoint_generation="browser-gen",batch_id=batch,article_event_id=None,severity="error" if kind.endswith("failed") else "info",payload=payload)
            result=await Projector(session).project(json.dumps(value).encode(),Transport("browser-operations","events",0,index),kind="event",received_at=now)
            assert not result.quarantined
    await engine.dispose()

if __name__ == "__main__":
    command.upgrade(Config("alembic.ini"),"head")
    asyncio.run(seed_articles())
    asyncio.run(seed_operations())
    import uvicorn
    uvicorn.run("app.main:create_app",factory=True,host="0.0.0.0",port=8000,access_log=False)
