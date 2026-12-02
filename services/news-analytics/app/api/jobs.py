"""Owner-scoped job observation and audited cooperative cancellation/retry."""
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from app.schemas.dashboard import WorkspacePage
from app.jobs.store import PUBLIC_FIELDS, jobs as job_table, job_attempts
from pydantic import BaseModel, ConfigDict
from app.auth.permissions import released_actor
from app.jobs.handlers import JobKind
from app.api.problems import ProblemBody
from app.jobs.store import JobStore

router=APIRouter(prefix='/api/v1/jobs',responses={code:{'model':ProblemBody} for code in (401,403,404,409,422,503)})


class CancelRequest(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True)


class RetryRequest(CancelRequest):
    acknowledge_side_effects: bool=False


class JobItem(BaseModel):
    id: str
    owner_id: str
    kind: JobKind
    state: Literal['preview','queued','running','succeeded','failed','cancelled','interrupted']
    attempts: int
    cancel_requested: bool
    error_code: str | None
    artifact_id: str | None
    created_at: datetime
    updated_at: datetime


class JobResponse(BaseModel):
    request_id: str
    item: JobItem


def store(request: Request):
    return JobStore(request.app.state.session_factory,request.app.state.job_registry)


class JobPage(WorkspacePage):
    items: list[JobItem]


class Attempt(BaseModel):
    attempt: int
    started_at: datetime
    finished_at: datetime | None
    outcome: str


class JobActivity(BaseModel):
    request_id: str
    item: JobItem
    progress: dict[Literal['rows','total','elapsed_seconds'], int]
    worker_outcome: str | None
    last_chunk_payloads: int | None
    last_chunk_artifacts: int | None
    history: list[Attempt]


@router.get('', response_model=JobPage)
async def list_jobs(request: Request, limit: int=Query(50, ge=1, le=200),
                    cursor: str | None=Query(None, max_length=8192), actor=Depends(released_actor('read'))):
    from app.api.reports import owned_page
    return await owned_page(request, actor, select(*(job_table.c[k].label(k) for k in PUBLIC_FIELDS)),
                            job_table, {'kind':'all_jobs'}, limit, cursor)


@router.get('/{id}/activity', response_model=JobActivity)
async def activity(id: str, request: Request, actor=Depends(released_actor('read')), jobs=Depends(store)):
    async with jobs.factory() as session, session.begin():
        row = await jobs._owned(session, actor, id)
        attempts = (await session.execute(select(job_attempts.c.attempt, job_attempts.c.started_at,
            job_attempts.c.finished_at, job_attempts.c.outcome).where(job_attempts.c.job_id == id)
            .order_by(job_attempts.c.attempt.desc()).limit(25))).mappings().all()
        return {'request_id':request.state.request_id, 'item':{k:row[k] for k in PUBLIC_FIELDS},
                'progress':{k:v for k,v in row['progress'].items() if k in ('rows','total','elapsed_seconds')},
                'worker_outcome':row['result'].get('worker_outcome'),
                'last_chunk_payloads':row['result'].get('last_chunk_payloads'),
                'last_chunk_artifacts':row['result'].get('last_chunk_artifacts'), 'history':attempts}


@router.get('/{id}',response_model=JobResponse)
async def read_job(id: str,request: Request,actor=Depends(released_actor('read')),jobs=Depends(store)):
    return {'request_id':request.state.request_id,'item':await jobs.get(actor,id)}


@router.post('/{id}/cancel',response_model=JobResponse)
async def cancel_job(id: str,spec: CancelRequest,request: Request,actor=Depends(released_actor('analyze')),jobs=Depends(store)):
    return {'request_id':request.state.request_id,'item':await jobs.cancel(actor,id,request_id=request.state.request_id)}


@router.post('/{id}/retry',response_model=JobResponse)
async def retry_job(id: str,spec: RetryRequest,request: Request,actor=Depends(released_actor('operate')),jobs=Depends(store)):
    return {'request_id':request.state.request_id,'item':await jobs.retry(actor,id,
        request_id=request.state.request_id,acknowledge_side_effects=spec.acknowledge_side_effects)}
