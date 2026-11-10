"""Schedule and publish rule evaluations through the shared PostgreSQL job fence."""

from datetime import UTC, datetime, timedelta
from hashlib import sha256
from uuid import uuid4

from pydantic import AwareDatetime, Field, ValidationError
from sqlalchemy import func, or_, select, update

from app.alerts import evaluator
from app.alerts.state import CADENCE_SECONDS
from app.alerts.tables import alert_evaluations, alert_rules, incident_events, incidents, silences
from app.api.problems import Problem
from app.auth.audit import record_audit
from app.auth.permissions import Principal
from app.jobs.handlers import JobKind
from app.jobs.store import JobStore, jobs
from app.models.access import users
from app.schemas.alerts import Evaluation, Identity, RuleWrite, StrictModel, Trigger

CADENCE = timedelta(seconds=CADENCE_SECONDS)
MAX_EXECUTION_DELAY = 2 * CADENCE
SCHEDULER_LIMIT = 100
ACTIVE_JOB_STATES = ("queued", "running")


class EvaluationPayload(StrictModel):
    rule_id: Identity
    rule_version: int = Field(ge=1, le=2147483647)
    evaluated_at: AwareDatetime


def slot(now):
    return datetime.fromtimestamp(int(now.timestamp()) // CADENCE_SECONDS * CADENCE_SECONDS, UTC)


async def event(session, incident_id, kind, at, *, actor_id=None, note=None):
    row = dict(id=uuid4().hex, incident_id=incident_id, kind=kind, actor_id=actor_id,
               note=note, created_at=at, updated_at=at)
    await session.execute(incident_events.insert().values(**row))
    return row


async def active_silence_until(session, rule_id, now):
    return await session.scalar(select(func.max(silences.c.ends_at)).where(
        silences.c.rule_id == rule_id, silences.c.created_at <= now,
        silences.c.ends_at > now, or_(silences.c.revoked_at.is_(None), silences.c.revoked_at > now),
    ))


async def schedule_actor(session, owner_id):
    user = (await session.execute(select(users).where(
        users.c.id == owner_id, users.c.disabled.is_(False), users.c.bootstrap_pending.is_(False),
        users.c.role.in_(("operator", "admin")),
    ))).mappings().one_or_none()
    if user is None:
        raise Problem(403, "permission_denied", "Permission denied")
    return Principal(user["id"], user["email"], user["role"])


async def enqueue_due(factory, registry, *, now=None):
    store = JobStore(factory, registry)
    count = 0
    async with factory() as session:
        for _ in range(SCHEDULER_LIMIT):
            async with session.begin():
                if now is None:
                    now = await session.scalar(select(func.clock_timestamp()))
                active = select(jobs.c.id).where(jobs.c.id == alert_rules.c.job_id,
                                                 jobs.c.state.in_(ACTIVE_JOB_STATES)).exists()
                row = (await session.execute(select(alert_rules).where(
                    alert_rules.c.enabled.is_(True), alert_rules.c.schedule_error.is_(None),
                    alert_rules.c.next_evaluation_at <= now, ~active,
                ).order_by(alert_rules.c.next_evaluation_at, alert_rules.c.id)
                    .limit(1).with_for_update(skip_locked=True))).mappings().one_or_none()
                if row is None:
                    break
                request_id = uuid4().hex
                fire = slot(now)
                try:
                    async with session.begin_nested():
                        RuleWrite.model_validate(row["spec"])
                        actor = await schedule_actor(session, row["owner_id"])
                        payload = EvaluationPayload(rule_id=row["id"], rule_version=row["version"], evaluated_at=fire)
                        job = await store.enqueue(actor, JobKind.ALERT_EVALUATION, payload.model_dump(),
                            idempotency_key=f"alert:{row['id']}:{row['version']}:{fire.isoformat()}",
                            request_id=request_id, session=session)
                except ValidationError:
                    error = "invalid_rule"
                except Problem as problem:
                    if problem.code != "permission_denied":
                        raise
                    error = "owner_unavailable"
                else:
                    await session.execute(update(alert_rules).where(alert_rules.c.id == row["id"]).values(
                        next_evaluation_at=fire + CADENCE, job_id=job["id"]))
                    count += 1
                    continue
                await session.execute(update(alert_rules).where(alert_rules.c.id == row["id"]).values(
                    schedule_error=error, updated_at=now))
                await record_audit(session, actor_id=None, action="alert.rule.schedule_error", target=row["id"],
                                   request_id=request_id, reason=error)
    return count


async def rule_snapshot(session, payload, *, lock=False):
    statement = select(alert_rules).where(alert_rules.c.id == payload.rule_id)
    if lock:
        statement = statement.with_for_update()
    rule = (await session.execute(statement)).mappings().one_or_none()
    if (rule is None or not rule["enabled"] or rule["version"] != payload.rule_version
            or rule["schedule_error"] is not None):
        return None
    if await session.scalar(select(func.clock_timestamp())) - payload.evaluated_at > MAX_EXECUTION_DELAY:
        return None
    try:
        await schedule_actor(session, rule["owner_id"])
    except Problem:
        return None
    active = (await session.execute(select(incidents).where(
        incidents.c.rule_id == rule["id"], incidents.c.resolved_at.is_(None),
    ))).mappings().one_or_none()
    latest = (await session.execute(select(alert_evaluations).where(
        alert_evaluations.c.rule_id == rule["id"],
    ).order_by(alert_evaluations.c.evaluated_at.desc()).limit(1))).mappings().one_or_none()
    if latest and latest["evaluated_at"] >= payload.evaluated_at:
        return None
    return rule, active, latest


async def run_evaluation(context, payload, settings, factory, dataset_factory):
    async with factory() as session:
        snapshot = await rule_snapshot(session, payload)
    if snapshot is None:
        return
    rule, active, latest = snapshot
    version = active["rule_version"] if active else rule["version"]
    spec = Trigger.model_validate(active["trigger"]).rule if active else RuleWrite.model_validate(rule["spec"])
    prior = Evaluation.model_validate(latest["evaluation"]) if latest and latest["rule_version"] == version else None
    evidence = await evaluator.observe(settings, dataset_factory, spec, now=payload.evaluated_at)
    result, action = evaluator.evaluate(prior, spec, evidence, payload.evaluated_at, version=version)
    wire = result.model_dump(mode="json", by_alias=True)

    async with factory() as session, session.begin():
        await context.lock_effect(session)
        current = await rule_snapshot(session, payload, lock=True)
        if (current is None or current[2] != latest
                or (current[1] and current[1]["id"]) != (active and active["id"])):
            return  # rule version, active episode or latest occurrence changed
        evidence = result.evidence
        published_at = await session.scalar(select(func.clock_timestamp()))
        await session.execute(alert_evaluations.insert().values(
            rule_id=rule["id"], evaluated_at=result.evaluated_at, rule_version=version,
            observed_at=evidence.observed_at, result=result.state, sample_count=evidence.sample_count,
            coverage=evidence.coverage, evaluation=wire,
        ))
        await session.execute(update(alert_rules).where(alert_rules.c.id == rule["id"]).values(
            updated_at=published_at))
        if active:
            values = {"latest_evaluation": wire, "updated_at": published_at}
            if action == "resolved":
                values.update(state="resolved", resolved_at=published_at)
            await session.execute(update(incidents).where(incidents.c.id == active["id"]).values(**values))
            if action == "resolved":
                await event(session, active["id"], "resolved", published_at)
        elif action == "fired":
            from app.alerts.delivery import queue_notifications
            fingerprint = sha256(f"v1:{rule['id']}:{version}:{result.since.isoformat()}:{result.cause}".encode()).hexdigest()
            incident_id = uuid4().hex
            await session.execute(incidents.insert().values(
                id=incident_id, rule_id=rule["id"], rule_version=version, fingerprint=fingerprint,
                state="firing", cause=result.cause, created_at=published_at, updated_at=published_at,
                trigger=Trigger(rule=spec, evidence=evidence).model_dump(mode="json", by_alias=True),
                latest_evaluation=wire,
            ))
            await event(session, incident_id, "fired", published_at)
            await queue_notifications(session, settings, rule["id"], incident_id, fingerprint, spec, published_at)
        await context.lock_effect(session)
