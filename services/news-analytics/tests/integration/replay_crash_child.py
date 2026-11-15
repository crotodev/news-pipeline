"""Owned local crash fixture: terminate only this child after a real Kafka ack."""
import asyncio
import os
import signal
import sys
from sqlalchemy.ext.asyncio import create_async_engine,async_sessionmaker
from app.config import Settings
from app.jobs.handlers import HandlerRegistry
from app.jobs.replay import KafkaPublisher,ReplayPayload,replay_handler,run_replay
from app.jobs.store import JobStore
from app.jobs.worker import JobContext


async def main():
    schema,topic=sys.argv[1:]
    settings=Settings(raw_topic=topic)
    engine=create_async_engine(settings.database_url.get_secret_value(),connect_args={'options':'-c search_path='+schema})
    factory=async_sessionmaker(engine,expire_on_commit=False)
    store=JobStore(factory,HandlerRegistry([replay_handler(settings,factory)]))
    lease=await store.claim('owned-crash-child',lease_seconds=2)
    assert lease
    class CrashPublisher(KafkaPublisher):
        async def send(self,value,key):
            assert await super().send(value,key)=='acknowledged'
            print('ACKED_BEFORE_OUTCOME',flush=True)
            os.kill(os.getpid(),signal.SIGKILL)
    await run_replay(JobContext(store,lease,2),ReplayPayload.model_validate(lease.payload),settings,CrashPublisher(settings))


asyncio.run(main())
