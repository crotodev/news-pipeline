"""Run the independently deployed consumer: python -m app.ingestion.main."""
import asyncio
import logging
import signal

from sqlalchemy.ext.asyncio import async_sessionmaker

from app.config import Settings
from app.db import create_engine
from app.ingestion.consumer import Ingestor, KafkaRunner


async def serve(settings: Settings):
    engine = create_engine(settings)
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for signum in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(signum, stop.set)
        except NotImplementedError:  # Windows development entry point.
            signal.signal(signum, lambda *_: loop.call_soon_threadsafe(stop.set))
    runner = KafkaRunner(Ingestor(async_sessionmaker(engine, expire_on_commit=False),
        group=settings.consumer_group, generation=settings.cluster_generation,
        topic_kinds={settings.raw_topic: "raw", settings.enriched_topic: "enriched",
                     settings.events_topic: "event"}, lease_seconds=settings.consumer_lease_seconds),
        settings.kafka_bootstrap_servers)
    try:
        await runner.run(stop)
    finally:
        await engine.dispose()


def main():
    logging.basicConfig(level=logging.INFO)
    asyncio.run(serve(Settings()))


if __name__ == "__main__":
    main()
