"""Shared authenticated alert reads and audited operator actions."""

import re
from datetime import timedelta
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy import func, select, update

from app.alerts import evaluator
from app.alerts.tables import alert_evaluations, alert_rules, incident_events, incidents, notification_outbox, silences
from app.api.problems import Problem, ProblemBody
from app.api.workspace import expected, item_response, repository
from app.auth.audit import record_audit
from app.auth.permissions import require_permission
from app.jobs.alerts import active_silence_until, event
from app.jobs.handlers import canonical_job_payload
from app.models.access import source_settings
from app.schemas.alerts import (
    AlertCatalog, AlertPage, AlertResponse, DeliveryItem, Identity, IncidentEventItem, IncidentItem,
    NoteWrite, OperationalSignal, PreviewResponse, RuleItem, RuleWrite, SilenceItem, SilenceWrite,
)

read = require_permission("read")
operate = require_permission("operate")
router = APIRouter(prefix="/api/v1", dependencies=[Depends(read)],
                   responses={code: {"model": ProblemBody} for code in (401, 403, 404, 409, 422, 503)})

Limit = Annotated[int, Query(ge=1, le=200)]
Cursor = Annotated[str | None, Query(min_length=1, max_length=8192)]
IncidentState = Literal["firing", "resolved"]
MAX_SILENCE = timedelta(days=30)
MAX_CATALOG_SOURCES = 200


async def one(session, table, ident, *, lock=False):
    query = select(table).where(table.c.id == ident)
    if lock:
        query = query.with_for_update()
    row = (await session.execute(query)).mappings().one_or_none()
    if row is None:
        raise Problem(404, "resource_not_found", "Resource not found")
    return row


async def database_now(repo):
    return await repo.session.scalar(select(func.clock_timestamp()))


async def audit(repo, action, target, **after):
    await record_audit(repo.session, actor_id=repo.principal.id, action=action, target=target,
                       request_id=repo.request_id, after=after)


def wrapped(repo, item):
    return {"request_id": repo.request_id, "item": item}


async def page(repo, request, query, table, limit, cursor, *, present=None, filters=(), **scope):
    allowed = {"limit", "cursor", *filters}
    if any(key not in allowed or len(request.query_params.getlist(key)) != 1 for key in request.query_params):
        raise Problem(422, "alert_page", "Unknown or repeated alert page parameter")
    result = await repo.page(query, table, limit, cursor, {"kind": table.name, **scope}, present=present)
    return {"request_id": repo.request_id, **result}


async def validated(repo, spec):
    if any(destination not in repo.settings.alert_destinations for destination in spec.destinations):
        raise Problem(422, "alert_destination", "Select a configured alert destination")
    if isinstance(spec.signal, OperationalSignal) and spec.signal.source is not None:
        await evaluator.validate_source(repo.session, repo.settings, spec.signal.source)
    canonical_job_payload(spec)  # finite and at most 65,536 bytes, including nested filter predicates
    return spec.model_dump(mode="json", by_alias=True)


def latest_rule_evaluation():
    active = select(incidents.c.rule_version).where(
        incidents.c.rule_id == alert_rules.c.id, incidents.c.resolved_at.is_(None),
    ).correlate(alert_rules).scalar_subquery()
    return select(alert_evaluations.c.evaluation).where(
        alert_evaluations.c.rule_id == alert_rules.c.id,
        alert_evaluations.c.rule_version == func.coalesce(active, alert_rules.c.version),
    ).order_by(alert_evaluations.c.evaluated_at.desc()).limit(1).correlate(alert_rules).scalar_subquery()


async def rule_item(row):
    value = row["evaluation"]
    state = "disabled" if not row["enabled"] else value["state"] if value and not row["schedule_error"] else "no_data"
    return RuleItem(**row, state=state)


def rule_query():
    return select(alert_rules, latest_rule_evaluation().label("evaluation"))


async def current_rule(repo, ident):
    row = (await repo.session.execute(rule_query().where(alert_rules.c.id == ident))).mappings().one_or_none()
    if row is None:
        raise Problem(404, "resource_not_found", "Resource not found")
    return await rule_item(row)


def rule_response(request, response, item):
    return item_response(request, response, item.model_dump())


def incident_query(now):
    active = select(func.max(silences.c.ends_at)).where(
        silences.c.rule_id == incidents.c.rule_id, silences.c.created_at <= now,
        silences.c.ends_at > now, silences.c.revoked_at.is_(None),
    ).correlate(incidents).scalar_subquery()
    return select(incidents, active.label("active_silence_until"))


async def incident_item(session, row, now):
    return IncidentItem(**row, active_silence_until=await active_silence_until(session, row["rule_id"], now))


_SECRET = re.compile(
    r"""(?i)\b(bearer\s+|(?:password|passwd|secret|token|authorization|cookie|credential|api[_-]?key)\s*["']?\s*[:=]\s*)"""
    r"""(?:"[^"\r\n]*"|'[^'\r\n]*'|[^\s,;]+)"""
)
_URL_CREDENTIAL = re.compile(r"(?i)(https?://)[^/@\s]+@")


def redact_note(value):
    value = re.sub(r"(?im)\b((?:authorization|cookie)\s*:\s*)[^\r\n]+", r"\1[REDACTED]", value)
    redacted = _SECRET.sub(lambda match: match[1] + "[REDACTED]", value.replace("\x00", "\ufffd"))
    redacted = _URL_CREDENTIAL.sub(r"\1[REDACTED]@", redacted)
    return redacted[:2000]


@router.get("/alert-rules/catalog", response_model=AlertCatalog)
async def alert_catalog(repo=Depends(repository)):
    source_ids = (await repo.session.scalars(select(source_settings.c.source_id)
                   .where(source_settings.c.source_id.op("~")(r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,127}$"))
                   .order_by(source_settings.c.source_id).limit(MAX_CATALOG_SOURCES + 1))).all()
    sources = sorted(set(source_ids).union(repo.settings.collector_sources))
    return {
        "request_id": repo.request_id,
        "analytics": evaluator.analytics_metrics(),
        "operational": [
            {"id": name, "definition": definition, "unit": unit, "stage": stage}
            for name, (definition, unit, stage) in evaluator.OPERATIONAL.items()
        ],
        "sources": sources[:MAX_CATALOG_SOURCES], "sources_truncated": len(sources) > MAX_CATALOG_SOURCES,
        "destinations": sorted(repo.settings.alert_destinations),
    }


@router.get("/alert-rules", response_model=AlertPage[RuleItem])
async def list_alert_rules(request: Request, limit: Limit = 50, cursor: Cursor = None, repo=Depends(repository)):
    return await page(repo, request, rule_query(), alert_rules, limit, cursor, present=rule_item)


@router.post("/alert-rules", response_model=AlertResponse[RuleItem], dependencies=[Depends(operate)])
async def create_alert_rule(spec: RuleWrite, request: Request, response: Response, repo=Depends(repository)):
    wire = await validated(repo, spec)
    now = await database_now(repo)
    ident = uuid4().hex
    row = (await repo.session.execute(alert_rules.insert().values(
        id=ident, owner_id=repo.principal.id, enabled=spec.enabled, spec=wire,
        next_evaluation_at=now, created_at=now, updated_at=now,
    ).returning(alert_rules))).mappings().one()
    await audit(repo, "alert.rule.create", ident, version=row["version"], enabled=spec.enabled)
    await repo.session.commit()
    return rule_response(request, response, await rule_item({**row, "evaluation": None}))


@router.post("/alert-rules/preview", response_model=PreviewResponse, dependencies=[Depends(operate)])
async def preview_alert_rule(spec: RuleWrite, request: Request, repo=Depends(repository)):
    await validated(repo, spec)
    now = await database_now(repo)
    # Release auth/validation's read connection before opening an evidence session.
    await repo.session.rollback()
    factory = getattr(request.app.state, "export_factory", request.app.state.session_factory)
    evidence = await evaluator.observe(repo.settings, factory, spec, now=now)
    result, _ = evaluator.evaluate(None, spec, evidence, now)
    if not spec.enabled:
        result = result.model_copy(update={"state": "disabled", "since": None, "cause": None})
    return {"request_id": repo.request_id, "evaluation": result}


@router.get("/alert-rules/{id}", response_model=AlertResponse[RuleItem])
async def read_alert_rule(id: Identity, request: Request, response: Response, repo=Depends(repository)):
    return rule_response(request, response, await current_rule(repo, id))


@router.put("/alert-rules/{id}", response_model=AlertResponse[RuleItem], dependencies=[Depends(operate)])
async def edit_alert_rule(
    id: Identity, spec: RuleWrite, request: Request, response: Response,
    version=Depends(expected), repo=Depends(repository),
):
    old = await one(repo.session, alert_rules, id, lock=True)
    if old["owner_id"] != repo.principal.id and repo.principal.role != "admin":
        raise Problem(403, "permission_denied", "Only the rule owner or an administrator can edit it")
    if old["version"] != version:
        raise Problem(409, "workspace_conflict", "Rule changed; reload its current version before saving")
    wire = await validated(repo, spec)
    now = await database_now(repo)
    await repo.session.execute(update(alert_rules).where(alert_rules.c.id == id).values(
        spec=wire, enabled=spec.enabled, version=version + 1,
        schedule_error=None, next_evaluation_at=now, updated_at=now,
    ))
    await audit(repo, "alert.rule.update", id, version=version + 1, enabled=spec.enabled)
    item = await current_rule(repo, id)
    await repo.session.commit()
    return rule_response(request, response, item)


@router.get("/incidents", response_model=AlertPage[IncidentItem])
async def list_incidents(
    request: Request, limit: Limit = 50, cursor: Cursor = None, rule_id: Identity | None = None,
    state: IncidentState | None = None, repo=Depends(repository),
):
    query = incident_query(await database_now(repo))
    if rule_id is not None:
        query = query.where(incidents.c.rule_id == rule_id)
    if state is not None:
        query = query.where(incidents.c.state == state)
    return await page(repo, request, query, incidents, limit, cursor, filters=("rule_id", "state"), rule_id=rule_id, state=state)


@router.get("/incidents/{id}", response_model=AlertResponse[IncidentItem])
async def read_incident(id: Identity, repo=Depends(repository)):
    row = await one(repo.session, incidents, id)
    return wrapped(repo, await incident_item(repo.session, row, await database_now(repo)))


@router.get("/incidents/{id}/events", response_model=AlertPage[IncidentEventItem])
async def incident_timeline(id: Identity, request: Request, limit: Limit = 50, cursor: Cursor = None, repo=Depends(repository)):
    await one(repo.session, incidents, id)
    return await page(repo, request, select(incident_events).where(incident_events.c.incident_id == id),
                      incident_events, limit, cursor, incident_id=id)


@router.get("/incidents/{id}/deliveries", response_model=AlertPage[DeliveryItem])
async def incident_deliveries(id: Identity, request: Request, limit: Limit = 50, cursor: Cursor = None, repo=Depends(repository)):
    await one(repo.session, incidents, id)
    return await page(repo, request, select(notification_outbox).where(notification_outbox.c.incident_id == id),
                      notification_outbox, limit, cursor, incident_id=id)


@router.post("/incidents/{id}/ack", response_model=AlertResponse[IncidentItem], dependencies=[Depends(operate)])
async def acknowledge_incident(id: Identity, repo=Depends(repository)):
    row = await one(repo.session, incidents, id, lock=True)
    now = await database_now(repo)
    if row["acknowledged_at"] is None:
        if row["resolved_at"] is not None:
            raise Problem(409, "incident_resolved", "This incident already recovered")
        row = (await repo.session.execute(update(incidents).where(incidents.c.id == id).values(
            acknowledged_at=now, acknowledged_by=repo.principal.id, updated_at=now,
        ).returning(incidents))).mappings().one()
        await event(repo.session, id, "acknowledged", now, actor_id=repo.principal.id)
        await audit(repo, "alert.incident.acknowledge", id, state=row["state"])
    item = await incident_item(repo.session, row, now)
    await repo.session.commit()
    return wrapped(repo, item)


@router.post("/incidents/{id}/notes", response_model=AlertResponse[IncidentEventItem], dependencies=[Depends(operate)])
async def add_incident_note(id: Identity, spec: NoteWrite, repo=Depends(repository)):
    await one(repo.session, incidents, id)
    item = await event(repo.session, id, "note", await database_now(repo), actor_id=repo.principal.id,
                       note=redact_note(spec.note))
    await audit(repo, "alert.incident.note", id, event_id=item["id"])
    await repo.session.commit()
    return wrapped(repo, item)


@router.get("/silences", response_model=AlertPage[SilenceItem])
async def list_silences(
    request: Request, limit: Limit = 50, cursor: Cursor = None, rule_id: Identity | None = None,
    repo=Depends(repository),
):
    query = select(silences)
    if rule_id is not None:
        query = query.where(silences.c.rule_id == rule_id)
    return await page(repo, request, query, silences, limit, cursor, filters=("rule_id",), rule_id=rule_id)


@router.post("/silences", response_model=AlertResponse[SilenceItem], dependencies=[Depends(operate)])
async def create_silence(spec: SilenceWrite, repo=Depends(repository)):
    await one(repo.session, alert_rules, spec.rule_id, lock=True)
    now = await database_now(repo)
    if not now < spec.ends_at <= now + MAX_SILENCE:
        raise Problem(422, "alert_silence_window", "Silence must expire within the next 30 days")
    row = (await repo.session.execute(silences.insert().values(
        id=uuid4().hex, rule_id=spec.rule_id, owner_id=repo.principal.id, ends_at=spec.ends_at,
        reason=redact_note(spec.reason), created_at=now, updated_at=now,
    ).returning(silences))).mappings().one()
    await audit(repo, "alert.silence.create", row["id"], rule_id=spec.rule_id, ends_at=spec.ends_at.isoformat())
    await repo.session.commit()
    return wrapped(repo, row)


@router.delete("/silences/{id}", response_model=AlertResponse[SilenceItem], dependencies=[Depends(operate)])
async def revoke_silence(id: Identity, repo=Depends(repository)):
    current = await one(repo.session, silences, id)
    await one(repo.session, alert_rules, current["rule_id"], lock=True)
    row = await one(repo.session, silences, id, lock=True)
    now = await database_now(repo)
    if row["revoked_at"] is None and row["ends_at"] > now:
        row = (await repo.session.execute(update(silences).where(silences.c.id == id).values(
            revoked_at=now, updated_at=now,
        ).returning(silences))).mappings().one()
        await audit(repo, "alert.silence.revoke", id, rule_id=row["rule_id"])
    await repo.session.commit()
    return wrapped(repo, row)
