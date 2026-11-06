"""Execution happens only after claim commits; heartbeat uses separate transactions."""
import asyncio
from contextlib import suppress
from dataclasses import dataclass

from app.api.problems import Problem
from app.jobs.handlers import RetryableJobError
from app.jobs.store import JobStore, Lease


class LeaseLost(Exception):
    """The worker must stop; it can no longer publish this attempt's result."""


class JobCancelled(Exception):
    """Cooperative cancellation checkpoint."""


@dataclass(frozen=True)
class JobContext:
    store: JobStore
    lease: Lease
    lease_seconds: float

    async def checkpoint(self):
        cancelled = await self.store.heartbeat(self.lease,lease_seconds=self.lease_seconds)
        if cancelled is None:
            raise LeaseLost()
        if cancelled:
            raise JobCancelled()


class Worker:
    def __init__(self, store: JobStore, owner: str, *, lease_seconds: float=30):
        store._validate_lease(owner,lease_seconds)
        self.store,self.owner,self.lease_seconds = store,owner,lease_seconds

    async def _watch(self, context):
        while True:
            await asyncio.sleep(self.lease_seconds/3)
            await context.checkpoint()

    async def run_once(self) -> bool:
        lease = await self.store.claim(self.owner,lease_seconds=self.lease_seconds)
        if lease is None:
            return False
        context=JobContext(self.store,lease,self.lease_seconds)
        tasks=[]
        try:
            try:
                spec=self.store.registry.require(lease.kind)
            except Problem:
                await self.store.fail(lease,unsupported=True)
                return True
            payload=spec.validate(lease.payload)
            await context.checkpoint()
            execution=asyncio.create_task(spec.run(context,payload))
            monitor=asyncio.create_task(self._watch(context))
            tasks=[execution,monitor]
            done,_=await asyncio.wait(tasks,return_when=asyncio.FIRST_COMPLETED)
            # Check the monitor first if execution and cancellation finish together.
            if monitor in done:
                await monitor
            artifact_id=await execution
            await self.store.complete(lease,artifact_id=artifact_id)
        except JobCancelled:
            # Store's locked cancellation flag wins over any attempted success.
            await self.store.fail(lease)
        except LeaseLost:
            pass
        except RetryableJobError:
            await self.store.fail(lease,retryable=True)
        except Exception:
            # Never persist an arbitrary handler/validation/connection exception.
            await self.store.fail(lease)
        finally:
            for task in tasks:
                task.cancel()
            for task in tasks:
                with suppress(asyncio.CancelledError,Exception):
                    await task
        # CancelledError deliberately propagates. Abrupt shutdown leaves the lease
        # for recovery; an uncertain external effect is never called successful.
        return True
