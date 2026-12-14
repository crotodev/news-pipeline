"""Browser operations and separately authenticated scraper-worker control."""
from datetime import datetime
import hashlib
import hmac
from typing import Literal
from uuid import NAMESPACE_URL,uuid4,uuid5
from fastapi import APIRouter,Depends,Header,Query,Request
from pydantic import BaseModel,ConfigDict,Field,field_validator
from sqlalchemy import select,update,func
from sqlalchemy.dialects.postgresql import insert
from app.domain.identity import stable_id
from app.api.exports import released_actor
from app.api.jobs import JobItem,JobResponse,store
from app.api.problems import Problem,ProblemBody
from app.api.reports import owned_page
from app.auth.audit import record_audit
from app.jobs.crawls import CrawlPayload,CrawlSchedule,SOURCES,payload_from_schedule
from app.jobs.handlers import JobKind
from app.jobs.schedules import schedules,PauseRequest,next_fire,due_fire,POLICY
from app.jobs.store import JobStore,Lease,fence,jobs as job_table,PUBLIC_FIELDS
from app.schemas.dashboard import WorkspacePage

router=APIRouter(responses={code:{'model':ProblemBody} for code in (401,403,404,409,422,503)})
BASE='/api/v1/operations/crawls'
INTERNAL='/internal/v1/crawl-jobs'


class CrawlCapability(BaseModel):
    request_id: str
    configured: bool
    spiders: list[str]
    available_spiders: list[str]
    max_runtime_seconds: int=3600
    max_requests: int=10000
    concurrency: int=16
    recovery_policy: str='Interrupted work blocks its source until its owner retries or an administrator resolves externally verified shutdown.'


class CrawlItem(JobItem):
    spider: str
    source_id: str
    epoch: int
    run_id: str | None
    elapsed_seconds: int
    worker_outcome: Literal['succeeded','failed','cancelled','runtime_limit'] | None


class CrawlPage(WorkspacePage):
    items: list[CrawlItem]


class CrawlScheduleItem(BaseModel):
    id: str
    owner_id: str
    job_type: Literal['crawl']
    spec: CrawlPayload | None
    spec_valid: bool=True
    timezone: str
    schedule: dict
    next_run_at: datetime | None
    paused: bool
    error_code: str | None
    created_at: datetime
    updated_at: datetime


class CrawlSchedulePage(WorkspacePage):
    items: list[CrawlScheduleItem]
    policy: str


class CrawlScheduleResponse(BaseModel):
    request_id: str
    item: CrawlScheduleItem


def available(settings):
    return sorted({spider for worker in settings.crawl_workers.values() for spider in worker.spiders})


def require_crawl(request,spider=None):
    allowed=available(request.app.state.settings)
    if not allowed or spider is not None and spider not in allowed:
        raise Problem(503,'crawl_unconfigured','Managed crawl worker unavailable for this source')
    request.app.state.job_registry.require(JobKind.CRAWL)


def run_identity(id,epoch):
    return uuid5(NAMESPACE_URL,'managed-crawl:'+id+':'+str(epoch)).hex


@router.get(BASE+'/capabilities',response_model=CrawlCapability)
async def capabilities(request:Request,actor=Depends(released_actor('read'))):
    supported=available(request.app.state.settings)
    return {'request_id':request.state.request_id,'configured':bool(supported),
            'spiders':list(SOURCES),'available_spiders':supported}


@router.post(BASE,response_model=JobResponse)
async def create_crawl(spec:CrawlPayload,request:Request,actor=Depends(released_actor('operate')),
                       key:str=Header(alias='Idempotency-Key',min_length=1,max_length=256),jobs=Depends(store)):
    require_crawl(request,spec.spider)
    return {'request_id':request.state.request_id,'item':await jobs.enqueue(actor,JobKind.CRAWL,spec.model_dump(),
        idempotency_key=key,request_id=request.state.request_id)}


@router.get(BASE,response_model=CrawlPage)
async def list_crawls(request:Request,actor=Depends(released_actor('read')),
                      limit:int=Query(default=50,ge=1,le=200),cursor:str | None=Query(default=None,min_length=1,max_length=8192)):
    statement=select(*(job_table.c[k].label(k) for k in PUBLIC_FIELDS),job_table.c.payload.label('payload'),job_table.c.epoch.label('epoch'),job_table.c.progress,job_table.c.result).where(job_table.c.kind==JobKind.CRAWL)
    page=await owned_page(request,actor,statement,job_table,{'kind':'crawl_jobs'},limit,cursor)
    for item in page['items']:
        payload=item.pop('payload'); progress=item.pop('progress'); result=item.pop('result')
        item.update(spider=payload['spider'],source_id=SOURCES[payload['spider']],
            run_id=run_identity(item['id'],item['epoch']) if item['epoch'] else None,
            elapsed_seconds=progress.get('elapsed_seconds',0),worker_outcome=result.get('worker_outcome'))
    return page


class CrawlResolution(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True)
    expected_epoch: int=Field(ge=1)
    verified_shutdown: bool
    reason: str=Field(min_length=1,max_length=160)
    shutdown_evidence: str=Field(min_length=1,max_length=1000)

    @field_validator('verified_shutdown')
    @classmethod
    def confirmed(cls, value):
        if value is not True: raise ValueError('External worker and child shutdown must be verified')
        return value

    @field_validator('reason','shutdown_evidence')
    @classmethod
    def nonempty(cls,value):
        if not value.strip(): raise ValueError('Required evidence')
        return value.strip()


class InterruptedCrawl(BaseModel):
    id: str
    owner_id: str
    epoch: int
    spider: str
    worker: str
    finished_at: datetime | None
    worker_outcome: str | None


class InterruptedCrawls(BaseModel):
    request_id: str
    items: list[InterruptedCrawl]
    truncated: bool


@router.get(BASE+'/interrupted', response_model=InterruptedCrawls)
async def interrupted_crawls(request:Request, actor=Depends(released_actor('admin'))):
    from app.jobs.store import job_attempts
    async with request.app.state.session_factory() as session:
        rows=(await session.execute(select(job_table.c.id,job_table.c.owner_id,job_table.c.epoch,
            job_table.c.payload['spider'].astext.label('spider'),job_attempts.c.worker,
            job_attempts.c.finished_at,job_table.c.result['worker_outcome'].astext.label('worker_outcome'))
            .join(job_attempts,(job_attempts.c.job_id==job_table.c.id)&(job_attempts.c.attempt==job_table.c.epoch))
            .where(job_table.c.kind==JobKind.CRAWL,job_table.c.state=='interrupted')
            .order_by(job_table.c.updated_at,job_table.c.id).limit(101))).mappings().all()
    return {'request_id':request.state.request_id,'items':rows[:100],'truncated':len(rows)>100}


@router.post(BASE+'/{id}/resolve-interrupted', response_model=JobResponse)
async def resolve_interrupted(id:str,spec:CrawlResolution,request:Request,
        actor=Depends(released_actor('admin')),jobs=Depends(store)):
    item=await jobs.resolve_interrupted_crawl(actor,id,epoch=spec.expected_epoch,reason=spec.reason,
        shutdown_evidence=spec.shutdown_evidence,request_id=request.state.request_id)
    return {'request_id':request.state.request_id,'item':item}


def present_schedule(row):
    item=dict(row)
    try:
        item['spec']=CrawlPayload.model_validate(item['spec'],strict=True)
    except ValueError:
        item['spec']=None
        item['spec_valid']=False
    return item


@router.post(BASE+'/schedules',response_model=CrawlScheduleResponse)
async def create_schedule(spec:CrawlSchedule,request:Request,actor=Depends(released_actor('operate')),
                          key:str | None=Header(None, alias='Idempotency-Key', min_length=1, max_length=256)):
    require_crawl(request,spec.spider)
    async with request.app.state.session_factory() as session,session.begin():
        await JobStore(request.app.state.session_factory,request.app.state.job_registry)._actor(session,actor,'operate')
        now=await session.scalar(select(func.clock_timestamp()))
        # The primary key atomically claims a confirmation for this owner. Keyless
        # clients retain their existing independent-create semantics.
        ident = stable_id('crawl-schedule', actor.id, key) if key is not None else uuid4().hex
        payload = payload_from_schedule(spec.model_dump()).model_dump()
        daily = {'hour': spec.hour, 'minute': spec.minute}
        statement = insert(schedules).values(id=ident, owner_id=actor.id, job_type='crawl',
            spec=payload, timezone=spec.timezone, schedule=daily, paused=False,
            next_run_at=next_fire(now, spec.timezone, spec.hour, spec.minute))
        row = (await session.execute(statement.on_conflict_do_nothing(index_elements=[schedules.c.id])
                                     .returning(schedules))).mappings().one_or_none()
        if row is None:
            row = (await session.execute(select(schedules).where(schedules.c.id == ident,
                schedules.c.owner_id == actor.id, schedules.c.job_type == 'crawl'))).mappings().one_or_none()
            if row is None or row['spec'] != payload or row['timezone'] != spec.timezone or row['schedule'] != daily:
                raise Problem(409, 'idempotency_conflict', 'This confirmation already belongs to a different schedule')
            return {'request_id':request.state.request_id, 'item':present_schedule(row)}
        await record_audit(session,actor_id=actor.id,action='schedule.create',target=row['id'],
            request_id=request.state.request_id,reason='operator_schedule',after={'state':'active','kind':'crawl'})
        return {'request_id':request.state.request_id,'item':present_schedule(row)}


@router.get(BASE+'/schedules',response_model=CrawlSchedulePage)
async def list_schedules(request:Request,actor=Depends(released_actor('read')),
                         limit:int=Query(default=50,ge=1,le=200),cursor:str | None=Query(default=None,min_length=1,max_length=8192)):
    page=await owned_page(request,actor,select(schedules).where(schedules.c.job_type==JobKind.CRAWL),schedules,
        {'kind':'crawl_schedules'},limit,cursor)
    page['items']=[present_schedule(item) for item in page['items']]
    return {**page,'policy':POLICY}


@router.patch(BASE+'/schedules/{id}',response_model=CrawlScheduleResponse)
async def pause_schedule(id:str,spec:PauseRequest,request:Request,actor=Depends(released_actor('operate'))):
    async with request.app.state.session_factory() as session,session.begin():
        await JobStore(request.app.state.session_factory,request.app.state.job_registry)._actor(session,actor,'operate')
        row=(await session.execute(select(schedules).where(schedules.c.id==id,schedules.c.owner_id==actor.id,
            schedules.c.job_type==JobKind.CRAWL).with_for_update())).mappings().one_or_none()
        if row is None: raise Problem(404,'resource_not_found','Resource not found')
        now=await session.scalar(select(func.clock_timestamp()))
        if not spec.paused:
            if row['next_run_at'] is None:
                raise Problem(422,'schedule_specification','Invalid daily schedule')
            payload=request.app.state.job_registry.require(JobKind.CRAWL).validate_wire(row['spec'])
            require_crawl(request,payload.spider)
            due_fire(row,max(now,row['next_run_at']))
        saved=(await session.execute(update(schedules).where(schedules.c.id==id).values(paused=spec.paused,
            error_code=row['error_code'] if spec.paused else None,updated_at=now).returning(schedules))).mappings().one()
        await record_audit(session,actor_id=actor.id,action='schedule.pause' if spec.paused else 'schedule.resume',
            target=id,request_id=request.state.request_id,reason='operator_schedule',after={'paused':spec.paused})
        return {'request_id':request.state.request_id,'item':present_schedule(saved)}


class WorkerIdentity(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True)
    worker_id: str=Field(pattern=r'^[A-Za-z0-9_.-]{1,128}$')


class WorkerAttempt(WorkerIdentity):
    epoch: int=Field(ge=1,le=9223372036854775807)


class Heartbeat(WorkerAttempt):
    elapsed_seconds: int=Field(default=0,ge=0,le=86400)


class Completion(WorkerAttempt):
    outcome: Literal['succeeded','failed','cancelled','runtime_limit']


class CrawlLease(BaseModel):
    id: str
    epoch: int
    run_id: str
    payload: CrawlPayload
    lease_seconds: int=30
    heartbeat_seconds: int=5


class ClaimResponse(BaseModel):
    request_id: str
    item: CrawlLease | None


class HeartbeatResponse(BaseModel):
    request_id: str
    cancel_requested: bool


class CompletionResponse(BaseModel):
    request_id: str
    accepted: bool


def authenticate_worker(request,identity):
    credential=request.app.state.settings.crawl_workers.get(identity.worker_id)
    supplied=request.headers.get('Authorization','')
    expected='Bearer '+(credential.token.get_secret_value() if credential else '')
    # Hash to fixed lengths and compare regardless of a valid configured ID.
    good=hmac.compare_digest(hashlib.sha256(supplied.encode()).digest(),hashlib.sha256(expected.encode()).digest())
    if credential is None or not good:
        raise Problem(401,'worker_authentication','Worker authentication required')
    return credential


def crawl_lease_owner(worker_id: str) -> str:
    # Preserve existing lease identities. A separate prefix keeps long IDs
    # disjoint from short IDs that happen to look like a digest.
    if len(worker_id) <= 122:
        return 'crawl:' + worker_id
    return 'crawl:sha256:' + hashlib.sha256(worker_id.encode()).hexdigest()


async def current_lease(request,identity,id):
    credential=authenticate_worker(request,identity)
    async with request.app.state.session_factory() as session:
        row=(await session.execute(select(job_table.c.payload).where(job_table.c.id==id,job_table.c.kind==JobKind.CRAWL))).scalar_one_or_none()
    if row is None or row.get('spider') not in credential.spiders:
        raise Problem(409,'crawl_lease_lost','Crawl lease unavailable')
    return Lease(id,crawl_lease_owner(identity.worker_id),identity.epoch,JobKind.CRAWL,row)


@router.post(INTERNAL+'/claim',response_model=ClaimResponse)
async def claim(spec:WorkerIdentity,request:Request,jobs=Depends(store)):
    credential=authenticate_worker(request,spec)
    require_crawl(request)
    lease=await jobs.claim(crawl_lease_owner(spec.worker_id),kinds=(JobKind.CRAWL,),crawl_spiders=credential.spiders)
    if lease is None: return {'request_id':request.state.request_id,'item':None}
    handler=jobs.registry.require(JobKind.CRAWL)
    if not await jobs.prepare_dispatch(lease,handler):
        return {'request_id':request.state.request_id,'item':None}
    payload=handler.validate_wire(lease.payload)
    return {'request_id':request.state.request_id,'item':{'id':lease.id,'epoch':lease.epoch,
        'payload':payload,'run_id':run_identity(lease.id,lease.epoch)}}


@router.post(INTERNAL+'/{id}/heartbeat',response_model=HeartbeatResponse)
async def heartbeat(id:str,spec:Heartbeat,request:Request,jobs=Depends(store)):
    lease=await current_lease(request,spec,id)
    cancelled=await jobs.heartbeat(lease)
    if cancelled is None: raise Problem(409,'crawl_lease_lost','Crawl lease unavailable')
    async with request.app.state.session_factory() as session,session.begin():
        await session.execute(update(job_table).where(*fence(lease)).values(progress={'elapsed_seconds':spec.elapsed_seconds}))
    return {'request_id':request.state.request_id,'cancel_requested':cancelled}


@router.post(INTERNAL+'/{id}/complete',response_model=CompletionResponse)
async def complete(id:str,spec:Completion,request:Request,jobs=Depends(store)):
    lease=await current_lease(request,spec,id)
    # Every outcome is after owned child quiescence; epoch/time remains checked
    # by the shared store. A lost lease can never certify stale success.
    if await jobs.heartbeat(lease) is None:
        raise Problem(409,'crawl_lease_lost','Crawl lease unavailable')
    accepted=await jobs.report_crawl(lease,spec.outcome)
    if not accepted: raise Problem(409,'crawl_lease_lost','Crawl lease unavailable')
    return {'request_id':request.state.request_id,'accepted':True}
