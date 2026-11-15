"""Owner-scoped job observation and audited cooperative cancellation/retry."""
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict
from app.auth.permissions import require_permission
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


@router.get('/{id}',response_model=JobResponse)
async def read_job(id: str,request: Request,actor=Depends(require_permission('read')),jobs=Depends(store)):
    return {'request_id':request.state.request_id,'item':await jobs.get(actor,id)}


@router.post('/{id}/cancel',response_model=JobResponse)
async def cancel_job(id: str,spec: CancelRequest,request: Request,actor=Depends(require_permission('analyze')),jobs=Depends(store)):
    return {'request_id':request.state.request_id,'item':await jobs.cancel(actor,id,request_id=request.state.request_id)}


@router.post('/{id}/retry',response_model=JobResponse)
async def retry_job(id: str,spec: RetryRequest,request: Request,actor=Depends(require_permission('operate')),jobs=Depends(store)):
    return {'request_id':request.state.request_id,'item':await jobs.retry(actor,id,
        request_id=request.state.request_id,acknowledge_side_effects=spec.acknowledge_side_effects)}
