"""Execute after claim commits; join active work before publishing any finish."""
import asyncio
from contextlib import suppress
from dataclasses import dataclass

from app.api.problems import Problem
from app.jobs.handlers import RetryableJobError, RetryPolicy
from app.jobs.store import JobStore, Lease


class LeaseLost(Exception):
    """The worker must stop; it can no longer publish this attempt's result."""


class JobCancelled(Exception):
    """A handler acknowledgement that its effects are stopped/quiescent.

    A handler may let checkpoint() raise this only when it can unwind without
    leaving unconfirmed effects, or raise it after explicitly stopping them.
    Cancelling an asyncio task alone does not establish this for unsafe effects.
    """


@dataclass(frozen=True)
class JobContext:
    store: JobStore
    lease: Lease
    lease_seconds: float

    async def checkpoint(self):
        """Handler checkpoint: JobCancelled acknowledges cooperative quiescence."""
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
        execution=monitor=None
        spec=None
        outcome='failed'
        artifact_id=None
        cancellation_confirmed=False
        try:
            try:
                # Capture the actual handler we will call after this transaction.
                spec=self.store.registry.require(lease.kind)
            except Problem:
                outcome='unsupported'
            else:
                if not await self.store.prepare_dispatch(lease,spec):
                    return True
                payload=spec.validate_wire(lease.payload)
                await context.checkpoint()
                execution=asyncio.create_task(spec.run(context,payload))
                monitor=asyncio.create_task(self._watch(context))
                done,_=await asyncio.wait((execution,monitor),return_when=asyncio.FIRST_COMPLETED)
                if monitor in done:
                    await monitor
                artifact_id=await execution
                outcome='succeeded'
        except JobCancelled:
            outcome='cancelled'
        except LeaseLost:
            outcome='lost'
        except RetryableJobError:
            outcome='retryable'
        except Exception:
            # No arbitrary exception message crosses the persistence boundary.
            outcome='failed'
        finally:
            # Do not publish a terminal state while handler cleanup still runs.
            if monitor is not None:
                monitor.cancel()
                with suppress(asyncio.CancelledError,Exception):
                    await monitor
            if execution is not None:
                if not execution.done():
                    execution.cancel()
                try:
                    await execution
                except JobCancelled:
                    cancellation_confirmed=True
                except (asyncio.CancelledError,Exception):
                    pass
            elif outcome=='cancelled':
                # The cancellation was observed before any handler was started.
                cancellation_confirmed=True
        # Abrupt Worker cancellation propagates through finally without finish;
        # killed/expired unsafe attempts remain uncertain for explicit recovery.
        if outcome=='succeeded':
            await self.store.complete(lease,artifact_id=artifact_id)
        elif outcome!='lost':
            # A joined SAFE_REPEAT handler is safe to abandon. For unsafe work,
            # require an explicit handler JobCancelled acknowledgement instead.
            confirmed=cancellation_confirmed or (outcome=='cancelled' and spec is not None
                and lease.retry_policy==RetryPolicy.SAFE_REPEAT and spec.retry_policy==RetryPolicy.SAFE_REPEAT)
            await self.store.fail(lease,retryable=outcome=='retryable',unsupported=outcome=='unsupported',
                cancellation_confirmed=confirmed)
        return True
