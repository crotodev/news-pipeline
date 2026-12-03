"""Session preferences and administrative mutations with transactional audit."""
from uuid import uuid4
from fastapi import APIRouter, Depends, Request
from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from starlette.concurrency import run_in_threadpool
from app.api.exports import released_actor
from app.api.problems import Problem
from app.api.reports import PageCursor, PageLimit
from app.auth.audit import record_audit
from app.auth.local import hash_password
from app.auth.permissions import ROLE_PERMISSIONS, require_permission
from app.auth.sessions import oidc_subject_prefix
from app.db import get_session
from app.jobs.crawls import SOURCES
from app.jobs.retention import effective_policy, policy_state, RETENTION_ID
from app.jobs.store import JobStore
from app.models.access import integration_settings, sessions, source_settings, user_preferences, users
from app.repositories.workspace import WorkspaceRepository
from app.schemas.administration import (IntegrationStatus, PolicyResponse, Preferences, RetentionWrite, ThemeChange,
    SourceSetting, SourceSettings, SourceWrite, UserChange, UserCreate, UserList, UserSetting)
from app.schemas.alerts import SourceSchedule

router = APIRouter(prefix="/api/v1/settings")
PUBLIC_USER = tuple(users.c[key] for key in UserSetting.model_fields)


async def audit(session, request, actor, action, target, reason, before=None, after=None):
    await record_audit(session, actor_id=actor.id, action="settings." + action, target=target,
                       request_id=request.state.request_id, reason=reason, before=before, after=after)


def conflict():
    raise Problem(409, "settings_conflict", "Settings changed. Reload before saving.")


@router.get("/preferences", response_model=Preferences)
async def preferences(actor=Depends(require_permission("read")), session=Depends(get_session)):
    row = (await session.execute(select(user_preferences).where(user_preferences.c.user_id == actor.id))).mappings().one_or_none()
    return Preferences(timezone=row["timezone"], theme=row["theme"],
                       density=row["preferences"].get("density", "comfortable")) if row else Preferences()


@router.put("/preferences", response_model=Preferences)
async def save_preferences(spec: Preferences, request: Request, actor=Depends(require_permission("read")),
                           session=Depends(get_session)):
    values = dict(timezone=spec.timezone, theme=spec.theme, preferences={"density": spec.density})
    await session.execute(insert(user_preferences).values(user_id=actor.id, **values).on_conflict_do_update(
        index_elements=["user_id"], set_={**values, "preferences": user_preferences.c.preferences.op("||")(values["preferences"]),
                                         "updated_at": func.now()}))
    await audit(session, request, actor, "preferences", actor.id, "user_preference", after=spec.model_dump())
    await session.commit()
    return spec


@router.patch("/preferences/theme", response_model=ThemeChange)
async def save_theme(spec: ThemeChange, request: Request, actor=Depends(require_permission("read")), session=Depends(get_session)):
    await session.execute(insert(user_preferences).values(user_id=actor.id, theme=spec.theme).on_conflict_do_update(
        index_elements=["user_id"], set_={"theme": spec.theme, "updated_at": func.now()}))
    await audit(session, request, actor, "preferences", actor.id, "user_preference", after=spec.model_dump())
    await session.commit()
    return spec


def describe_policy(request, policy, version):
    startup = request.app.state.settings.retention_policy
    return PolicyResponse(request_id=request.state.request_id, policy=policy_state(request.app.state.settings, policy),
        version=version, source="administrator" if version else "startup",
        minimum_raw_payload_days=startup.raw_payload_days, artifact_expiry_permitted=startup.artifacts)


@router.get("/retention", response_model=PolicyResponse)
async def retention(request: Request, actor=Depends(require_permission("read")), session=Depends(get_session)):
    return describe_policy(request, *await effective_policy(session, request.app.state.settings))


@router.put("/retention", response_model=PolicyResponse)
async def save_retention(spec: RetentionWrite, request: Request, actor=Depends(require_permission("admin")), session=Depends(get_session)):
    await lock_admin(session, request, actor)
    settings = request.app.state.settings
    policy, version = await effective_policy(session, settings, lock=True)
    if spec.version != version:
        conflict()
    ceiling = settings.retention_policy
    if ((spec.raw_payload_days is not None and (ceiling.raw_payload_days is None or spec.raw_payload_days < ceiling.raw_payload_days))
            or (spec.artifacts and not ceiling.artifacts)):
        raise Problem(422, "retention_ceiling", "Expiry exceeds startup permissions")
    config = spec.model_dump(include={"raw_payload_days", "artifacts"})
    await session.execute(update(integration_settings).where(integration_settings.c.id == RETENTION_ID).values(
        enabled=True, public_config=config, version=version+1, updated_at=func.now()))
    await audit(session, request, actor, "retention", RETENTION_ID, spec.reason,
                before={"version": version, "artifacts": policy.artifacts, "raw_payload_days": policy.raw_payload_days},
                after={"version": version+1, **config})
    result = describe_policy(request, *await effective_policy(session, settings))
    await session.commit()
    return result


@router.get("/integrations", response_model=IntegrationStatus)
async def integrations(request: Request, actor=Depends(require_permission("admin"))):
    settings = request.app.state.settings
    return IntegrationStatus(request_id=request.state.request_id, alert_destinations=sorted(settings.alert_destinations),
        crawl_workers=sorted(settings.crawl_workers), import_catalog=sorted(settings.import_catalog),
        artifact_storage_configured=bool(settings.artifact_root), prometheus_configured=bool(settings.prometheus_url))


def source_item(row):
    try:
        schedule = SourceSchedule.model_validate(row["expected_schedule"])
    except ValueError:
        schedule = None
    return SourceSetting(source_id=row["source_id"], version=row["version"],
                         freshness_threshold=row["freshness_threshold"], expected_schedule=schedule)


def registered_sources(request):
    return set(request.app.state.settings.collector_sources) | set(SOURCES.values())


@router.get("/sources", response_model=SourceSettings)
async def sources(request: Request, actor=Depends(require_permission("read")), session=Depends(get_session)):
    saved = {row["source_id"]: source_item(row) for row in (await session.execute(select(source_settings))).mappings()}
    for name in registered_sources(request) - saved.keys():
        saved[name] = SourceSetting(source_id=name, version=0, expected_schedule=None, freshness_threshold=None)
    return SourceSettings(request_id=request.state.request_id, items=[saved[name] for name in sorted(saved)])


@router.put("/sources/{source_id}", response_model=SourceSetting)
async def save_source(source_id: str, spec: SourceWrite, request: Request, actor=Depends(require_permission("admin")), session=Depends(get_session)):
    await lock_admin(session, request, actor)
    values = dict(expected_schedule=spec.expected_schedule.model_dump(), freshness_threshold=spec.freshness_threshold)
    if spec.version == 0:
        if source_id not in registered_sources(request):
            raise Problem(422, "unknown_source", "Choose a configured source")
        statement = insert(source_settings).values(source_id=source_id, **values).on_conflict_do_nothing()
    else:
        statement = update(source_settings).where(source_settings.c.source_id == source_id,
            source_settings.c.version == spec.version).values(**values, version=spec.version+1, updated_at=func.now())
    row = (await session.execute(statement.returning(source_settings))).mappings().one_or_none()
    if row is None:
        conflict()
    await audit(session, request, actor, "source", source_id, spec.reason,
                before={"version": spec.version}, after={"version": row["version"], **values})
    await session.commit()
    return source_item(row)


@router.get("/users", response_model=UserList)
async def list_users(request: Request, limit: PageLimit=50, cursor: PageCursor=None,
                     actor=Depends(require_permission("admin")), session=Depends(get_session)):
    repo = WorkspaceRepository(session, actor, request.state.request_id, request.app.state.settings)
    page = await repo.page(select(*PUBLIC_USER, users.c.created_at, users.c.updated_at), users, limit, cursor, {"kind": "users"})
    return {"request_id": request.state.request_id, **page}


async def lock_admin(session, request, actor):
    # Serialize access changes and recheck the caller after acquiring the lock.
    await session.execute(select(func.pg_advisory_xact_lock(703209005)))
    await JobStore(request.app.state.session_factory, request.app.state.job_registry)._actor(session, actor, "admin")


@router.post("/users", response_model=UserSetting)
async def create_user(spec: UserCreate, request: Request, actor=Depends(require_permission("admin")), session=Depends(get_session)):
    if request.app.state.settings.auth_mode != "local":
        raise Problem(409, "local_login_unavailable", "Local accounts require local authentication")
    digest = await run_in_threadpool(hash_password, spec.initial_password.get_secret_value())
    await lock_admin(session, request, actor)
    ident = uuid4().hex
    row = (await session.execute(insert(users).values(id=ident, subject="local:" + ident, email=spec.email.lower(),
        password_hash=digest, role=spec.role, bootstrap_pending=True).on_conflict_do_nothing().returning(*PUBLIC_USER))).mappings().one_or_none()
    if row is None:
        raise Problem(409, "user_conflict", "An account already uses this email")
    await audit(session, request, actor, "user.create", ident, spec.reason, after={"role": spec.role, "bootstrap_pending": True})
    await session.commit()
    return row


@router.patch("/users/{ident}", response_model=UserSetting)
async def change_user(ident: str, spec: UserChange, request: Request, actor=Depends(require_permission("admin")), session=Depends(get_session)):
    await lock_admin(session, request, actor)
    row = (await session.execute(select(*PUBLIC_USER, users.c.subject, users.c.oidc_role_cap, users.c.oidc_mapped_role).where(users.c.id == ident).with_for_update())).mappings().one_or_none()
    if not row:
        raise Problem(404, "user_missing", "Account unavailable")
    if row["role"] != spec.observed.role or row["disabled"] != spec.observed.disabled:
        conflict()
    if row["role"] == "admin" and not row["disabled"] and (spec.role != "admin" or spec.disabled):
        settings = request.app.state.settings
        eligible = users.c.subject.startswith("local:")
        if settings.auth_mode == "oidc":
            eligible = users.c.subject.startswith(oidc_subject_prefix(settings)) | (
                eligible & (users.c.id == settings.oidc_emergency_user_id))
        other = await session.scalar(select(users.c.id).where(eligible, users.c.id != ident, users.c.role == "admin",
            users.c.disabled.is_(False), users.c.bootstrap_pending.is_(False)).limit(1))
        if other is None:
            raise Problem(409, "last_admin", "Keep at least one active administrator")
    change = spec.model_dump(include={"role", "disabled"})
    if row["subject"].startswith("oidc:") and spec.role != row["role"]:
        if tuple(ROLE_PERMISSIONS).index(spec.role) > tuple(ROLE_PERMISSIONS).index(row["oidc_mapped_role"] or "viewer"):
            raise Problem(409, "oidc_role_limit", "Role exceeds the last verified provider group mapping")
        change["oidc_role_cap"] = spec.role
    result = (await session.execute(update(users).where(users.c.id == ident).values(**change, updated_at=func.now())
                                    .returning(*PUBLIC_USER))).mappings().one()
    if row["role"] != spec.role or row["disabled"] != spec.disabled:
        await session.execute(delete(sessions).where(sessions.c.user_id == ident))
    await audit(session, request, actor, "user.update", ident, spec.reason,
                before={k: row[k] for k in change}, after=change)
    await session.commit()
    return result
