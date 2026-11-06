"""Owner-only immutable report definitions, snapshots, and daily schedules."""
import json
from datetime import datetime,timezone
from uuid import uuid4
from typing import Literal
from fastapi import APIRouter,Depends,Request,Header
from pydantic import BaseModel,ConfigDict
from sqlalchemy import select,update,or_
from app.auth.permissions import enforce_permission
from app.auth.audit import record_audit
from app.models.access import dashboards,dashboard_revisions
from app.api.exports import released_actor
from app.api.jobs import JobResponse,store
from app.api.problems import Problem
from app.jobs.handlers import JobKind
from app.jobs.store import jobs as job_table,PUBLIC_FIELDS
from app.jobs.reports import reports,ReportRequest,ReportPayload,resolve_report
from app.jobs.schedules import schedules,ScheduleRequest,PauseRequest,next_fire,POLICY
from app.schemas.dashboard import DashboardDocument,DashboardWidget
from app.schemas.analytics import AnalyticsResponse,MetricDefinition

router=APIRouter(prefix='/api/v1')
actor_dependency=released_actor('read')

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
        document=spec.document
        if spec.dashboard_revision_id:
            revision=(await session.execute(select(dashboard_revisions).join(dashboards,dashboards.c.id==dashboard_revisions.c.dashboard_id)
                .where(dashboard_revisions.c.id==spec.dashboard_revision_id,dashboards.c.published_revision_id==dashboard_revisions.c.id,
                    or_(dashboards.c.owner_id==actor.id,dashboards.c.visibility=='shared')))).mappings().one_or_none()
            if revision is None:raise Problem(404,'resource_not_found','Published revision not found')
            document=DashboardDocument.model_validate(revision['spec']['document'])
        if not document.widgets:raise Problem(422,'empty_report','Report requires at least one widget')
        ident=uuid4().hex
        row=(await session.execute(reports.insert().values(id=ident,owner_id=actor.id,title=spec.title.strip(),visibility='private',
            dashboard_revision_id=spec.dashboard_revision_id,query_spec=document.model_dump(mode='json',by_alias=True),version=1).returning(reports))).mappings().one()
        await record_audit(session,actor_id=actor.id,action='report.create',target=ident,request_id=request.state.request_id,after={'version':1})
        return {'request_id':request.state.request_id,'item':dict(row)}

@router.get('/reports')
async def list_reports(request:Request,actor=Depends(actor_dependency)):
    async with request.app.state.session_factory() as session:
        rows=(await session.execute(select(reports).where(reports.c.owner_id==actor.id).order_by(reports.c.created_at.desc(),reports.c.id).limit(101))).mappings().all()
        recent=(await session.execute(select(*(job_table.c[k].label(k) for k in PUBLIC_FIELDS)).where(job_table.c.owner_id==actor.id,
            job_table.c.kind.in_(['report','export'])).order_by(job_table.c.created_at.desc(),job_table.c.id).limit(100))).mappings().all()
        return {'request_id':request.state.request_id,'items':[dict(r) for r in rows[:100]],'has_more':len(rows)>100,'jobs':[dict(r) for r in recent]}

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

@router.get('/schedules')
async def list_schedules(request:Request,actor=Depends(actor_dependency)):
    async with request.app.state.session_factory() as session:
        rows=(await session.execute(select(schedules).where(schedules.c.owner_id==actor.id).order_by(schedules.c.created_at.desc(),schedules.c.id).limit(101))).mappings().all()
        return {'request_id':request.state.request_id,'items':[dict(r) for r in rows[:100]],'has_more':len(rows)>100,'policy':POLICY}

@router.post('/schedules')
async def create_schedule(spec:ScheduleRequest,request:Request,actor=Depends(actor_dependency)):
    enforce_permission(actor,'analyze')
    async with request.app.state.session_factory() as session,session.begin():
        row=await owned_report(session,actor,spec.report_id)
        ident=uuid4().hex
        saved=(await session.execute(schedules.insert().values(id=ident,owner_id=actor.id,report_id=row['id'],job_type='report',
            spec={**dict(row),'created_at':row['created_at'].isoformat(),'updated_at':row['updated_at'].isoformat()},timezone=spec.timezone,
            schedule={'hour':spec.hour,'minute':spec.minute},next_run_at=next_fire(datetime.now(timezone.utc),spec.timezone,spec.hour,spec.minute),paused=False).returning(schedules))).mappings().one()
        await record_audit(session,actor_id=actor.id,action='schedule.create',target=ident,request_id=request.state.request_id,after={'state':'active'})
        return {'request_id':request.state.request_id,'item':dict(saved),'policy':POLICY}

@router.patch('/schedules/{id}')
async def pause_schedule(id:str,spec:PauseRequest,request:Request,actor=Depends(actor_dependency)):
    enforce_permission(actor,'analyze')
    async with request.app.state.session_factory() as session,session.begin():
        row=(await session.execute(select(schedules).where(schedules.c.id==id,schedules.c.owner_id==actor.id).with_for_update())).mappings().one_or_none()
        if row is None:raise Problem(404,'resource_not_found','Resource not found')
        saved=(await session.execute(update(schedules).where(schedules.c.id==id).values(paused=spec.paused).returning(schedules))).mappings().one()
        await record_audit(session,actor_id=actor.id,action='schedule.pause',target=id,request_id=request.state.request_id,after={'paused':spec.paused})
        return {'request_id':request.state.request_id,'item':dict(saved)}
