"""Run the real export worker, then kill this process before its terminal commit."""
import asyncio
import os
import signal
import sys

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.config import Settings
from app.jobs.runtime import registry
from app.jobs.store import JobStore
from app.jobs.worker import Worker
from app.storage.artifacts import ArtifactStorage


async def main():
    schema, root = sys.argv[1:]
    settings = Settings(artifact_root=root, export_max_rows=10)
    engine = create_async_engine(settings.database_url.get_secret_value(),
                                 connect_args={"options": "-c search_path=" + schema})
    factory = async_sessionmaker(engine, expire_on_commit=False)
    handlers = registry(settings, factory, factory, ArtifactStorage(settings, factory))

    class CrashBeforeCompletion(JobStore):
        async def complete(self, lease, *, artifact_id=None):
            assert artifact_id
            print(artifact_id, flush=True)
            os.kill(os.getpid(), signal.SIGKILL)

    await Worker(CrashBeforeCompletion(factory, handlers), "export-crash", lease_seconds=2).run_once()


if __name__ == "__main__":
    asyncio.run(main())
