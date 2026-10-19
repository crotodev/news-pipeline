"""Opt-in real dependency smoke tests run by compose.analytics-test.yml."""
import os
import time
from uuid import uuid4

import pytest
from confluent_kafka import Consumer, Producer, TopicPartition
from confluent_kafka.admin import AdminClient, NewTopic
from fastapi import Depends
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.db import get_session
from app.main import create_app

pytestmark = [pytest.mark.integration, pytest.mark.skipif(
    os.getenv("ANALYTICS_INTEGRATION") != "1", reason="requires isolated Compose PostgreSQL/Kafka")]


def test_real_database_readiness_and_request_session():
    settings = Settings(prometheus_url="http://unavailable-prometheus:9090")
    app = create_app(settings)

    @app.get("/test-session")
    async def check_session(session: AsyncSession = Depends(get_session)):
        return {"answer": await session.scalar(text("SELECT 42"))}

    with TestClient(app) as client:
        response = client.get("/ready")
        assert response.status_code == 200
        assert response.json() == {"status": "ready", "database": "ok"}
        assert client.get("/test-session").json() == {"answer": 42}
        assert app.state.engine.pool.checkedout() == 0
    assert app.state.engine is None


def test_real_kafka_round_trip():
    settings = Settings()
    topic = f"analytics-test-{uuid4().hex}"
    config = {"bootstrap.servers": settings.kafka_bootstrap_servers}
    admin = AdminClient(config)
    admin.create_topics([NewTopic(topic, num_partitions=1, replication_factor=1)])[topic].result(timeout=30)
    consumer = Consumer(config | {"group.id": f"test-{uuid4().hex}", "enable.auto.commit": False})
    try:
        producer = Producer(config)
        producer.produce(topic, key=b"isolated-test", value=b"analytics-harness-ready")
        assert producer.flush(15) == 0
        consumer.assign([TopicPartition(topic, 0, 0)])
        deadline = time.monotonic() + 15
        message = None
        while time.monotonic() < deadline:
            message = consumer.poll(1)
            if message is not None:
                break
        assert message is not None, "Kafka returned no test event"
        assert message.error() is None, str(message.error())
        assert message.key() == b"isolated-test"
        assert message.value() == b"analytics-harness-ready"
    finally:
        consumer.close()
        admin.delete_topics([topic])[topic].result(timeout=30)
