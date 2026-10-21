"""Isolated PostgreSQL schemas and Kafka topics for recovery gates."""
import os
from uuid import uuid4

import pytest
import pytest_asyncio
from confluent_kafka import Producer
from confluent_kafka.admin import AdminClient, NewTopic
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

from test_article_projection import database


@pytest_asyncio.fixture
async def ingestion_db(database):
    url, options = database
    engine = create_async_engine(url, connect_args=options, pool_pre_ping=True)
    yield async_sessionmaker(engine, expire_on_commit=False), engine
    await engine.dispose()


@pytest.fixture
def broker():
    config = {"bootstrap.servers": os.environ["ANALYTICS_KAFKA_BOOTSTRAP_SERVERS"]}
    admin = AdminClient(config)
    topics = {}
    def create(kind="raw", partitions=1):
        topic = "analytics-task04-" + uuid4().hex
        admin.create_topics([NewTopic(topic, num_partitions=partitions, replication_factor=1)])[topic].result(30)
        topics[topic] = kind
        return topic
    def produce(topic, *values, partition=0):
        producer = Producer(config)
        for value in values:
            producer.produce(topic, value=value, partition=partition)
        assert producer.flush(15) == 0
    yield config, topics, create, produce
    if topics:
        for future in admin.delete_topics(list(topics)).values():
            future.result(30)
