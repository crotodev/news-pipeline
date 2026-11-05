"""Authenticated model read models. Browser never contacts model services."""
import asyncio
import json
from datetime import datetime,timezone
from fastapi import APIRouter,Depends,Request,Query
from pydantic import TypeAdapter,ValidationError
from sqlalchemy import select,func
from app.models.operations import model_versions,training_runs
from app.api.analytics import dataset_session
from app.api.articles import parse_query,QuerySpec
from app.api.problems import Problem
from app.auth.permissions import require_permission
from app.queries.articles import dataset_state,set_query_timeout
from app.queries import models
from app.schemas.models import ModelsResponse,ModelDetailResponse,TrainingRunsResponse,DriftResponse,EvaluationResponse,ReviewSelection

router=APIRouter(prefix='/api/v1',dependencies=[Depends(require_permission('read'))])

async def read(request,session,query,*,filters=None):
    now=datetime.now(timezone.utc)
    await session.connection(execution_options={'isolation_level':'REPEATABLE READ'})
    try:
        async with asyncio.timeout(request.app.state.settings.analytics_timeout_ms/1000):
            await set_query_timeout(session,request.app.state.settings.analytics_timeout_ms)
            watermark,observed,coverage,warnings=await dataset_state(session)
            registry_observed=await session.scalar(select(func.greatest(
                select(func.max(model_versions.c.updated_at)).scalar_subquery(),
                select(func.max(training_runs.c.updated_at)).scalar_subquery())))
            observed=max((v for v in (observed,registry_observed) if v is not None),default=None)
            data=await query(now)
            if filters:
                start,end=filters.window(now)
                coverage={**coverage,'window':{'from':start,'to':end,'time_basis':filters.time_basis}}
            return dict(request_id=request.state.request_id,as_of=now,observed_at=observed,coverage=coverage,warnings=warnings,watermark=watermark,watermark_scope='database',**data)
    except TimeoutError:raise Problem(503,'models_timeout','Model evidence unavailable; narrow the request') from None

@router.get('/models',response_model=ModelsResponse)
async def catalog(request:Request,session=Depends(dataset_session)):
    return await read(request,session,lambda now:models.catalog(session))

@router.get('/training-runs',response_model=TrainingRunsResponse)
async def training(request:Request,session=Depends(dataset_session)):
    return await read(request,session,lambda now:models.training_history(session))

@router.get('/models/{id}',response_model=ModelDetailResponse)
async def detail(id:str,request:Request,session=Depends(dataset_session)):
    return await read(request,session,lambda now:models.detail(session,id))

@router.get('/models/{id}/drift',response_model=DriftResponse)
async def drift(id:str,request:Request,spec:QuerySpec=Depends(parse_query),session=Depends(dataset_session)):
    return await read(request,session,lambda now:models.drift(session,id,spec.filters,now),filters=spec.filters)

@router.get('/models/{id}/evaluation',response_model=EvaluationResponse)
async def evaluation(id:str,request:Request,selection:str=Query(min_length=2,max_length=16384),session=Depends(dataset_session)):
    try:
        if len(selection.encode())>16384:raise ValueError()
        selected=TypeAdapter(list[ReviewSelection]).validate_json(selection)
        if not 1<=len(selected)<=200:raise ValueError()
    except (ValidationError,ValueError,RecursionError):raise Problem(422,'evaluation_selection','Explicit selection requires 1 to 200 immutable review versions') from None
    data=await read(request,session,lambda now:models.evaluation(session,id,selected))
    data['warnings']=[*data['warnings'],'Hand-selected reviewed history sample; no probability or representativeness claim. Accuracy describes only included labeled predictions. Client watermark was not snapshot-certified.']
    return data
