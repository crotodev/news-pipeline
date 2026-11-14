"""Daily wall-clock schedules. Skip gaps; first fold; coalesce to latest due fire.

No external delivery. A tick commits the due-key job and next fire atomically.
"""
from datetime import datetime,time,timedelta,timezone
from zoneinfo import ZoneInfo
from uuid import uuid4
from pydantic import BaseModel,ConfigDict,Field,field_validator
from sqlalchemy import Table,Column,Text,Boolean,DateTime,select,func,update
from sqlalchemy.dialects.postgresql import JSONB
from app.api.problems import Problem
from app.models.articles import metadata
from app.models.access import users
from app.auth.permissions import Principal
from app.jobs.handlers import JobKind
from app.jobs.reports import resolve_report
from app.jobs.store import JobStore
from app.auth.audit import record_audit

POLICY = ('Daily local time; nonexistent times skipped; ambiguous times run once at first fold; '
          'downtime coalesces to latest due fire. Invalid schedules pause until resumed. '
          'External delivery is disabled.')
schedules=Table('schedules',metadata,Column('id',Text,primary_key=True),Column('owner_id',Text),Column('report_id',Text),
    Column('job_type',Text),Column('spec',JSONB),Column('timezone',Text),Column('schedule',JSONB),
    Column('next_run_at',DateTime(timezone=True)),Column('paused',Boolean),Column('error_code',Text),Column('created_at',DateTime(timezone=True)),Column('updated_at',DateTime(timezone=True)))

class DailySchedule(BaseModel):
    model_config=ConfigDict(extra='forbid')
    timezone: str=Field(min_length=1,max_length=100)
    hour: int=Field(ge=0,le=23)
    minute: int=Field(ge=0,le=59)
    @field_validator('timezone')
    @classmethod
    def zone(cls,value):
        try:ZoneInfo(value)
        except (ValueError,KeyError):raise ValueError('Valid IANA timezone required') from None
        return value

class ScheduleRequest(DailySchedule):
    report_id: str=Field(min_length=1,max_length=128)

class PauseRequest(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True)
    paused: bool


def _fire(day,zone,hour,minute):
    wall=datetime.combine(day,time(hour,minute))
    local=wall.replace(tzinfo=zone,fold=0)
    utc=local.astimezone(timezone.utc)
    return utc if utc.astimezone(zone).replace(tzinfo=None)==wall else None


def next_fire(after,timezone_name,hour,minute):
    spec=DailySchedule(timezone=timezone_name,hour=hour,minute=minute)
    if after.tzinfo is None:raise ValueError('Aware UTC instant required')
    zone=ZoneInfo(spec.timezone);day=after.astimezone(zone).date()
    for offset in range(8):
        fire=_fire(day+timedelta(days=offset),zone,hour,minute)
        if fire is not None and fire>after:return fire
    raise ValueError('No daily fire within supported horizon')


def latest_fire(now,spec):
    zone=ZoneInfo(spec.timezone);day=now.astimezone(zone).date()
    for offset in range(8):
        fire=_fire(day-timedelta(days=offset),zone,spec.hour,spec.minute)
        if fire is not None and fire<=now:return fire
    raise ValueError('No due fire')



def due_fire(row, now):
    try:
        spec = DailySchedule.model_validate({**row['schedule'], 'timezone': row['timezone']})
        fire = latest_fire(now, spec)
        if fire < row['next_run_at']:
            raise ValueError('Stored next run is inconsistent with daily schedule')
        return fire, next_fire(now, spec.timezone, spec.hour, spec.minute)
    except (TypeError, ValueError):
        raise Problem(422, 'schedule_specification', 'Invalid daily schedule') from None


_SCHEDULE_FAILURES = {
    (403, 'permission_denied'),
    (409, 'job_idempotency_conflict'),
    (422, 'job_payload'),
    (422, 'job_specification'),
    (422, 'report_query'),
    (422, 'schedule_specification'),
    (503, 'job_unsupported'),
}


async def _enqueue_due(session, store, row, now, request_id):
    if row['job_type'] not in (JobKind.REPORT,JobKind.CRAWL):
        raise Problem(422, 'schedule_specification', 'Unsupported scheduled job type')
    user = (await session.execute(select(users).where(users.c.id == row['owner_id']))).mappings().one()
    if user['disabled'] or user['bootstrap_pending']:
        raise Problem(403, 'permission_denied', 'Permission denied')
    fire, following = due_fire(row, now)
    if row['job_type']==JobKind.CRAWL:
        payload=store.registry.require(JobKind.CRAWL).validate_wire(row['spec'])
        kind=JobKind.CRAWL
    else:
        payload=resolve_report(row['spec'],fire).model_copy(update={'accepted_at':now})
        kind=JobKind.REPORT
    await store.enqueue(Principal(user['id'], user['email'], user['role']), kind, payload.model_dump(),
        idempotency_key=f"schedule:{row['id']}:{fire.isoformat()}", request_id=request_id, session=session,
        schedule_id=row['id'], scheduled_for=fire)
    await session.execute(update(schedules).where(schedules.c.id == row['id']).values(
        next_run_at=following, updated_at=now))
    await record_audit(session, actor_id=row['owner_id'], action='schedule.fire', target=row['id'],
                       request_id=request_id, after={'state': 'queued'})


async def tick(factory, registry, *, now=None):
    count = 0
    store = JobStore(factory, registry)
    async with factory() as session:
        for _ in range(100):
            async with session.begin():
                if now is None:
                    now = await session.scalar(select(func.clock_timestamp()))
                row = (await session.execute(select(schedules).where(
                    schedules.c.paused.is_(False), schedules.c.next_run_at <= now)
                    .order_by(schedules.c.next_run_at, schedules.c.id)
                    .limit(1).with_for_update(skip_locked=True))).mappings().one_or_none()
                if row is None:
                    break
                request_id = uuid4().hex
                try:
                    async with session.begin_nested():
                        await _enqueue_due(session, store, row, now, request_id)
                except Problem as error:
                    if (error.status, error.code) not in _SCHEDULE_FAILURES:
                        raise
                    await session.execute(update(schedules).where(schedules.c.id == row['id']).values(
                        paused=True, error_code=error.code, updated_at=now))
                    await record_audit(session, actor_id=row['owner_id'], action='schedule.fail', target=row['id'],
                        request_id=request_id, reason=error.code, after={'state': 'paused', 'error_code': error.code})
                else:
                    count += 1
    return count
