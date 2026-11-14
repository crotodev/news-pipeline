"""Owner-only immutable report definitions, snapshots, and daily schedules."""
import json
from datetime import datetime,timezone
from uuid import uuid4
from typing import Annotated, Literal
from fastapi import APIRouter,Depends,Request,Header,Query
from pydantic import BaseModel
from sqlalchemy import select,update,or_
from app.auth.permissions import enforce_permission
from app.auth.audit import record_audit
from app.models.access import dashboards,dashboard_revisions
from app.api.exports import released_actor
from app.api.jobs import JobItem,JobResponse,store
from app.api.problems import Problem,ProblemBody
from app.jobs.handlers import JobKind,canonical_job_payload
from app.jobs.store import jobs as job_table,PUBLIC_FIELDS
from app.jobs.reports import reports,ReportRequest,ReportPayload,resolve_report
from app.jobs.schedules import schedules,ScheduleRequest,PauseRequest,next_fire,due_fire,POLICY
from app.queries.articles import set_query_timeout
from app.repositories.workspace import WorkspaceRepository
from app.schemas.dashboard import DashboardDocument,DashboardWidget,WorkspaceItem,WorkspacePage
from app.schemas.analytics import AnalyticsResponse,MetricDefinition

router=APIRouter(prefix='/api/v1',responses={422:{'model':ProblemBody},503:{'model':ProblemBody}})
actor_dependency=released_actor('read')
PageLimit = Annotated[int, Query(ge=1, le=200)]
PageCursor = Annotated[str | None, Query(min_length=1, max_length=8192)]


class ReportItem(WorkspaceItem):
    title: str
    visibility: str
    dashboard_revision_id: str | None
    query_spec: dict


class ReportList(WorkspacePage):
    items: list[ReportItem]


class ReportJobsList(WorkspacePage):
    items: list[JobItem]


class ScheduleItem(BaseModel):
    id: str
    owner_id: str
    report_id: str | None
    report_title: str | None
    job_type: JobKind
    timezone: str
    schedule: dict
    next_run_at: datetime | None
    paused: bool
    error_code: str | None
    created_at: datetime
    updated_at: datetime


class ScheduleList(WorkspacePage):
    items: list[ScheduleItem]
    policy: str


async def owned_page(request, actor, statement, table, scope, limit, cursor):
    if any(key not in {'limit', 'cursor'} or len(request.query_params.getlist(key)) != 1
           for key in request.query_params):
        raise Problem(422, 'report_page', 'Unknown or repeated page parameter')
    settings = request.app.state.settings
    async with request.app.state.session_factory() as session:
        await set_query_timeout(session, settings.analytics_timeout_ms)
        repo = WorkspaceRepository(session, actor, request.state.request_id, settings)
        page = await repo.page(statement.where(table.c.owner_id == actor.id), table, limit, cursor,
                               scope, sort='-created_at,-id')
    return {'request_id': request.state.request_id, **page}


def validate_report(row, *, fire, accepted_at):
    payload = resolve_report(row, fire).model_copy(update={'accepted_at': accepted_at})
    canonical_job_payload(payload)


class ReportWidgetSnapshot(BaseModel):
    widget: DashboardWidget
    definition: MetricDefinition
    data: AnalyticsResponse

class ReportSnapshot(BaseModel):
    schema_version: Literal[1]
    report_id: str
    title: str
    dashboard_revision_id: str | None
    definition_version: int
    document: DashboardDocument
    accepted_at: datetime
    as_of: datetime
    widgets: list[ReportWidgetSnapshot]

class ReportSnapshotResponse(BaseModel):
    request_id: str
    item: ReportSnapshot

async def owned_report(session,actor,id):
    row=(await session.execute(select(reports).where(reports.c.id==id,reports.c.owner_id==actor.id))).mappings().one_or_none()
    if row is None:raise Problem(404,'resource_not_found','Resource not found')
    return row

@router.post('/reports')
async def create_report(spec:ReportRequest,request:Request,actor=Depends(actor_dependency)):
    enforce_permission(actor,'analyze')
    async with request.app.state.session_factory() as session,session.begin():
        if spec.document is not None:
            query_spec = spec.document.model_dump(mode='json', by_alias=True)
        else:
            revision=(await session.execute(select(dashboard_revisions).join(dashboards,dashboards.c.id==dashboard_revisions.c.dashboard_id)
                .where(dashboard_revisions.c.id==spec.dashboard_revision_id,dashboards.c.published_revision_id==dashboard_revisions.c.id,
                    or_(dashboards.c.owner_id==actor.id,dashboards.c.visibility=='shared')))).mappings().one_or_none()
            if revision is None:raise Problem(404,'resource_not_found','Published revision not found')
            query_spec = revision['spec']['document']
        if not query_spec.get('widgets'):
            raise Problem(422, 'empty_report', 'Report requires at least one widget')
        ident = uuid4().hex
        values = dict(id=ident, owner_id=actor.id, title=spec.title.strip(), visibility='private',
                      dashboard_revision_id=spec.dashboard_revision_id, query_spec=query_spec, version=1)
        now = datetime.now(timezone.utc)
        validate_report(values, fire=now, accepted_at=now)
        row = (await session.execute(reports.insert().values(**values).returning(reports))).mappings().one()
        await record_audit(session,actor_id=actor.id,action='report.create',target=ident,request_id=request.state.request_id,after={'version':1})
        return {'request_id':request.state.request_id,'item':dict(row)}

@router.get('/reports', response_model=ReportList)
async def list_reports(request: Request, actor=Depends(actor_dependency), limit: PageLimit=50, cursor: PageCursor=None):
    return await owned_page(request, actor, select(reports), reports, {'kind': 'report_definitions'}, limit, cursor)


@router.get('/reports/jobs', response_model=ReportJobsList)
async def list_report_jobs(request: Request, actor=Depends(actor_dependency), limit: PageLimit=50, cursor: PageCursor=None):
    kinds = ['export', 'report']
    statement = select(*(job_table.c[k].label(k) for k in PUBLIC_FIELDS)).where(job_table.c.kind.in_(kinds))
    return await owned_page(request, actor, statement, job_table, {'kind': 'report_jobs', 'types': kinds}, limit, cursor)


@router.post('/reports/{id}/run',response_model=JobResponse)
async def run_report(id:str,request:Request,actor=Depends(actor_dependency),key:str=Header(alias='Idempotency-Key',min_length=1,max_length=256),jobs=Depends(store)):
    enforce_permission(actor,'analyze')
    import hashlib
    async with request.app.state.session_factory() as session,session.begin():
        from sqlalchemy import func
        await session.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(actor.id+':'+key,22))))
        row=await owned_report(session,actor,id)
        prior=(await session.execute(select(job_table.c.payload).where(job_table.c.owner_id==actor.id,
            job_table.c.idempotency_hash==hashlib.sha256(key.encode()).hexdigest(),job_table.c.kind=='report'))).scalar_one_or_none()
        payload=ReportPayload.model_validate_json(json.dumps(prior),strict=True).model_dump() if prior and prior.get('report_id')==id else resolve_report(row,datetime.now(timezone.utc)).model_dump()
        return {'request_id':request.state.request_id,'item':await jobs.enqueue(actor,JobKind.REPORT,payload,idempotency_key=key,request_id=request.state.request_id,session=session)}

@router.get('/reports/snapshots/{id}',response_model=ReportSnapshotResponse)
async def snapshot(id:str,request:Request,actor=Depends(actor_dependency)):
    item,path=await request.app.state.artifact_storage.owned(actor,id)
    if not item['metadata'].get('report_id'):raise Problem(404,'resource_not_found','Report snapshot not found')
    return {'request_id':request.state.request_id,'item':json.loads(path.read_text(encoding='utf-8'))}

@router.get('/schedules', response_model=ScheduleList)
async def list_schedules(request: Request, actor=Depends(actor_dependency), limit: PageLimit=50, cursor: PageCursor=None):
    statement = select(*(column for column in schedules.c if column.key != 'spec'),
                       reports.c.title.label('report_title')).select_from(schedules.outerjoin(reports,
                           (reports.c.id == schedules.c.report_id) & (reports.c.owner_id == schedules.c.owner_id)))
    page = await owned_page(request, actor, statement.where(schedules.c.job_type==JobKind.REPORT), schedules, {'kind': 'report_schedules'}, limit, cursor)
    return {**page, 'policy': POLICY}


@router.post('/schedules')
async def create_schedule(spec: ScheduleRequest, request: Request, actor=Depends(actor_dependency)):
    enforce_permission(actor, 'analyze')
    async with request.app.state.session_factory() as session, session.begin():
        row = await owned_report(session, actor, spec.report_id)
        now = datetime.now(timezone.utc)
        fire = next_fire(now, spec.timezone, spec.hour, spec.minute)
        validate_report(row, fire=fire, accepted_at=now)
        request.app.state.job_registry.require(JobKind.REPORT)
        ident = uuid4().hex
        saved = (await session.execute(schedules.insert().values(
            id=ident, owner_id=actor.id, report_id=row['id'], job_type='report',
            spec={**dict(row), 'created_at': row['created_at'].isoformat(), 'updated_at': row['updated_at'].isoformat()},
            timezone=spec.timezone, schedule={'hour': spec.hour, 'minute': spec.minute},
            next_run_at=fire, paused=False).returning(schedules))).mappings().one()
        await record_audit(session, actor_id=actor.id, action='schedule.create', target=ident,
                           request_id=request.state.request_id, after={'state': 'active'})
        return {'request_id': request.state.request_id, 'item': dict(saved), 'policy': POLICY}


@router.patch('/schedules/{id}')
async def pause_schedule(id: str, spec: PauseRequest, request: Request, actor=Depends(actor_dependency)):
    enforce_permission(actor, 'analyze')
    async with request.app.state.session_factory() as session, session.begin():
        row = (await session.execute(select(schedules).where(
            schedules.c.id == id, schedules.c.owner_id == actor.id).with_for_update())).mappings().one_or_none()
        if row is None or row['job_type'] != JobKind.REPORT:
            raise Problem(404, 'resource_not_found', 'Resource not found')
        now = datetime.now(timezone.utc)
        values = {'paused': spec.paused, 'updated_at': now}
        if not spec.paused:
            if row['job_type'] != JobKind.REPORT or row['next_run_at'] is None:
                raise Problem(422, 'schedule_specification', 'Invalid daily schedule')
            fire = row['next_run_at'] if row['next_run_at'] > now else due_fire(row, now)[0]
            validate_report(row['spec'], fire=fire, accepted_at=now)
            request.app.state.job_registry.require(JobKind.REPORT)
            values['error_code'] = None
        saved = (await session.execute(update(schedules).where(
            schedules.c.id == id).values(**values).returning(schedules))).mappings().one()
        await record_audit(session, actor_id=actor.id, action='schedule.pause' if spec.paused else 'schedule.resume',
                           target=id, request_id=request.state.request_id, after={'paused': spec.paused})
        return {'request_id': request.state.request_id, 'item': dict(saved)}
