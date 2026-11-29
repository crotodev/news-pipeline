"""Local worker/tick/purge entry points. Run with the same operator configuration.

python -m app.jobs.main worker [--once]
python -m app.jobs.main tick
python -m app.jobs.main purge
Run tick every 30 seconds and keep a worker active. Outbound is opt-in.
"""
import argparse
import asyncio
from uuid import uuid4
from sqlalchemy.ext.asyncio import async_sessionmaker
from app.alerts.delivery import enqueue_deliveries
from app.config import Settings
from app.jobs.alerts import enqueue_due
from app.db import create_engine
from app.jobs.runtime import registry
from app.jobs.retention import enqueue_due as retention_due
from app.jobs.store import JobStore
from app.jobs.worker import Worker
from app.jobs.schedules import tick
from app.storage.artifacts import ArtifactStorage

async def run(args):
    settings=Settings();engine=create_engine(settings)
    export_engine=create_engine(settings.model_copy(update={'database_pool_size':settings.export_pool_size,'database_timeout_seconds':settings.export_timeout_ms/1000}))
    factory=async_sessionmaker(engine,expire_on_commit=False)
    dataset=async_sessionmaker(export_engine,expire_on_commit=False)
    storage=ArtifactStorage(settings,factory);handlers=registry(settings,factory,dataset,storage)
    try:
        if args.command=='tick':
            print(await tick(factory,handlers) + await enqueue_due(factory,handlers)
                  + await enqueue_deliveries(factory,handlers) + await retention_due(factory,handlers,settings))
        elif args.command=='purge':print(await storage.purge())
        else:
            worker=Worker(JobStore(factory,handlers),'local-'+uuid4().hex)
            while True:
                worked=await worker.run_once()
                if args.once:break
                if not worked:await asyncio.sleep(1)
    finally:
        await export_engine.dispose();await engine.dispose()

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command',choices=['worker','tick','purge']);parser.add_argument('--once',action='store_true')
    asyncio.run(run(parser.parse_args()))

if __name__=='__main__':main()
