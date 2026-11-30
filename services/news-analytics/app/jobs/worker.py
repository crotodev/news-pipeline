"""Execute after claim commits; keep leases alive until active work has joined."""
import asyncio
from contextlib import suppress
from dataclasses import dataclass

from sqlalchemy import select

from app.api.problems import Problem
from app.jobs.handlers import RetryableJobError, RetryPolicy
from app.jobs.store import JobStore, Lease, fence, jobs


class LeaseLost(Exception):
    """The worker must stop; it can no longer publish this attempt's result."""


class JobCancelled(Exception):
    """Handler acknowledgement that its effects are stopped/quiescent.

    Allow checkpoint() to raise this only where unwinding confirms quiescence,
    or raise it after explicitly stopping effects. Task cancellation alone does
    not establish this for unsafe remote effects.
    """


@dataclass(frozen=True)
class JobContext:
    store: JobStore
    lease: Lease
    lease_seconds: float

    async def lock_effect(self, session):
        """Lock the job row, then verify the current clock, epoch and cancellation."""
        await session.execute(select(jobs.c.id).where(jobs.c.id == self.lease.id).with_for_update())
        cancelled = await session.scalar(select(jobs.c.cancel_requested).where(*fence(self.lease)))
        if cancelled is None:
            raise LeaseLost()
        if cancelled:
            raise JobCancelled()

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

    async def _watch(self, context, cancellation):
        while True:
            await asyncio.sleep(self.lease_seconds/3)
            cancelled = await self.store.heartbeat(context.lease,lease_seconds=self.lease_seconds)
            if cancelled is None:
                raise LeaseLost()
            if cancelled:
                # Notify execution, but keep renewing until cleanup is joined.
                cancellation.set()

    async def run_once(self) -> bool:
        lease = await self.store.claim(self.owner,lease_seconds=self.lease_seconds)
        if lease is None:
            return False
        context=JobContext(self.store,lease,self.lease_seconds)
        execution=monitor=cancellation_wait=None
        spec=None
        outcome='failed'
        artifact_id=None
        cancellation_confirmed=False
        try:
            try:
                spec=self.store.registry.require(lease.kind)
            except Problem:
                outcome='unsupported'
            else:
                if not await self.store.prepare_dispatch(lease,spec):
                    return True
                payload=spec.validate_wire(lease.payload)
                await context.checkpoint()
                cancellation=asyncio.Event()
                execution=asyncio.create_task(spec.run(context,payload))
                monitor=asyncio.create_task(self._watch(context,cancellation))
                cancellation_wait=asyncio.create_task(cancellation.wait())
                done,_=await asyncio.wait((execution,monitor,cancellation_wait),return_when=asyncio.FIRST_COMPLETED)
                if monitor in done:
                    await monitor
                if cancellation_wait in done:
                    raise JobCancelled()
                artifact_id=await execution
                outcome='succeeded'
        except JobCancelled:
            outcome='cancelled'
        except LeaseLost:
            outcome='lost'
        except RetryableJobError:
            outcome='retryable'
        except Problem as error:
            outcome = 'artifact_expired' if error.code == 'artifact_expired' else 'failed'
        except Exception:
            outcome='failed'
        finally:
            # Keep renewing throughout cleanup, including cancellation of
            # run_once itself. Do not terminalize active work.
            if execution is not None:
                if not execution.done():
                    execution.cancel()
                try:
                    await execution
                    if outcome=='cancelled':
                        cancellation_confirmed=True
                except JobCancelled:
                    cancellation_confirmed=True
                except (asyncio.CancelledError,Exception):
                    pass
            elif outcome=='cancelled':
                cancellation_confirmed=True
            if monitor is not None:
                if monitor.done():
                    try:
                        monitor.result()
                    except (asyncio.CancelledError,Exception):
                        # Lost/failed renewal during cleanup cannot certify work.
                        outcome='lost'
                else:
                    monitor.cancel()
                with suppress(asyncio.CancelledError,Exception):
                    await monitor
            if cancellation_wait is not None:
                cancellation_wait.cancel()
                with suppress(asyncio.CancelledError,Exception):
                    await cancellation_wait
        # Storage outages propagate; deterministic result validation instead
        # becomes a fenced redacted failure after execution has joined.
        if outcome=='succeeded':
            try:
                await self.store.complete(lease,artifact_id=artifact_id)
            except ValueError:
                await self.store.fail(lease)
        elif outcome!='lost':
            confirmed=cancellation_confirmed or (outcome=='cancelled' and spec is not None
                and lease.retry_policy==RetryPolicy.SAFE_REPEAT and spec.retry_policy==RetryPolicy.SAFE_REPEAT)
            await self.store.fail(lease,retryable=outcome=='retryable',unsupported=outcome=='unsupported',
                cancellation_confirmed=confirmed, artifact_expired=outcome=='artifact_expired')
        return True
