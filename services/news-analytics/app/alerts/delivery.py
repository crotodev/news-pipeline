"""Transactional in-app notices and optional bounded HTTPS delivery."""

import asyncio
from datetime import timedelta
from hashlib import sha256
from uuid import uuid4

import httpx
from sqlalchemy import func, or_, select, update

from app.alerts.tables import alert_rules, incidents, notification_outbox
from app.api.problems import Problem
from app.jobs.alerts import ACTIVE_JOB_STATES, SCHEDULER_LIMIT, active_silence_until, event, schedule_actor
from app.jobs.handlers import JobKind
from app.jobs.store import JobStore, jobs
from app.schemas.alerts import Identity, StrictModel

MAX_ATTEMPTS = 3
DELIVERY_TIMEOUT = 5
BACKOFF_SECONDS = (30, 60)


class DeliveryPayload(StrictModel):
    delivery_id: Identity


async def queue_notifications(session, settings, rule_id, incident_id, fingerprint, spec, at):
    silenced = await active_silence_until(session, rule_id, at) is not None
    await event(session, incident_id, "notification_suppressed" if silenced else "notification", at)
    for destination in spec.destinations:
        error = ("silenced" if silenced else "destination_unavailable"
                 if destination not in settings.alert_destinations else None)
        await session.execute(notification_outbox.insert().values(
            id=uuid4().hex, incident_id=incident_id, destination=destination,
            idempotency_key=sha256(f"v1:{fingerprint}:{destination}".encode()).hexdigest(),
            state="suppressed" if error else "pending", error_code=error, next_attempt_at=None if error else at,
            created_at=at, updated_at=at,
        ))


async def finish(session, delivery_id, state, error, *, next_attempt_at=None):
    await session.execute(update(notification_outbox).where(notification_outbox.c.id == delivery_id).values(
        state=state, error_code=error, next_attempt_at=next_attempt_at,
        job_id=None, updated_at=func.clock_timestamp(),
    ))


async def enqueue_deliveries(factory, registry, *, now=None):
    store = JobStore(factory, registry)
    count = 0
    outbox = notification_outbox
    async with factory() as session:
        for _ in range(SCHEDULER_LIMIT):
            async with session.begin():
                if now is None:
                    now = await session.scalar(select(func.clock_timestamp()))
                row = (await session.execute(select(outbox, jobs.c.state.label("job_state"), alert_rules.c.owner_id)
                    .join(incidents, incidents.c.id == outbox.c.incident_id)
                    .join(alert_rules, alert_rules.c.id == incidents.c.rule_id)
                    .outerjoin(jobs, jobs.c.id == outbox.c.job_id)
                    .where(outbox.c.state == "pending", outbox.c.next_attempt_at <= now,
                           or_(outbox.c.job_id.is_(None), jobs.c.state.not_in(ACTIVE_JOB_STATES)))
                    .order_by(outbox.c.next_attempt_at, outbox.c.id)
                    .limit(1).with_for_update(of=outbox, skip_locked=True))).mappings().one_or_none()
                if row is None:
                    break
                if row["job_id"] is not None:
                    # An attempt stopped without writing a definitive outcome.
                    # Preserve uncertainty rather than replaying a possible send.
                    await finish(session, row["id"], "failed", "delivery_outcome_unknown")
                    continue
                try:
                    async with session.begin_nested():
                        actor = await schedule_actor(session, row["owner_id"])
                        job = await store.enqueue(actor, JobKind.ALERT_DELIVERY, {"delivery_id": row["id"]},
                            idempotency_key=f"alert-delivery:{row['id']}:{row['attempts'] + 1}",
                            request_id=uuid4().hex, session=session)
                except Problem as problem:
                    if problem.code != "permission_denied":
                        raise
                    await finish(session, row["id"], "suppressed", "owner_unavailable")
                else:
                    await session.execute(update(outbox).where(outbox.c.id == row["id"]).values(job_id=job["id"]))
                    count += 1
    return count


async def send(destination, idempotency_key, incident_id):
    headers = {"Idempotency-Key": idempotency_key}
    if destination.bearer_token is not None:
        headers["Authorization"] = "Bearer " + destination.bearer_token.get_secret_value()
    try:
        async with asyncio.timeout(DELIVERY_TIMEOUT):
            async with httpx.AsyncClient(follow_redirects=False, trust_env=False, timeout=DELIVERY_TIMEOUT) as client:
                async with client.stream("POST", destination.url.get_secret_value(), headers=headers,
                                         json={"type": "incident.fired", "incident_id": incident_id}) as response:
                    status = response.status_code
    except httpx.InvalidURL:
        return "destination_rejected", False
    except (TimeoutError, httpx.RequestError):
        return "delivery_unreachable", True
    if 200 <= status < 300:
        return None, False
    return ("destination_retryable", True) if status in (408, 429) or status >= 500 else ("destination_rejected", False)


async def run_delivery(context, payload, settings, factory):
    outbox = notification_outbox
    async with factory() as session, session.begin():
        await context.lock_effect(session)
        row = (await session.execute(select(outbox, alert_rules.c.enabled, alert_rules.c.owner_id, incidents.c.rule_id)
            .join(incidents, incidents.c.id == outbox.c.incident_id)
            .join(alert_rules, alert_rules.c.id == incidents.c.rule_id)
            .where(outbox.c.id == payload.delivery_id, outbox.c.job_id == context.lease.id, outbox.c.state == "pending")
            .with_for_update(of=outbox))).mappings().one_or_none()
        if row is None:
            return
        destination = settings.alert_destinations.get(row["destination"])
        now = await session.scalar(select(func.clock_timestamp()))
        error = ("destination_unavailable" if destination is None else "rule_disabled" if not row["enabled"]
                 else "silenced" if await active_silence_until(session, row["rule_id"], now) else None)
        if not error:
            try:
                await schedule_actor(session, row["owner_id"])
            except Problem:
                error = "owner_unavailable"
        if error:
            await finish(session, row["id"], "suppressed", error)
            return
        attempts = row["attempts"] + 1
        await session.execute(update(outbox).where(outbox.c.id == row["id"]).values(
            attempts=attempts, updated_at=now,
        ))
    await context.checkpoint()
    error, retryable = await send(destination, row["idempotency_key"], row["incident_id"])
    async with factory() as session, session.begin():
        await context.lock_effect(session)
        if retryable and attempts < MAX_ATTEMPTS:
            next_attempt = func.clock_timestamp() + timedelta(seconds=BACKOFF_SECONDS[attempts - 1])
            await finish(session, row["id"], "pending", error, next_attempt_at=next_attempt)
        else:
            await finish(session, row["id"], "failed" if error else "sent", error)
