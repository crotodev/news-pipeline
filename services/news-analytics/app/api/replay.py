"""Preview and explicit confirmation of bounded article receipt replays."""
from datetime import datetime
from typing import Literal
from fastapi import APIRouter,Depends,Header,Request
from pydantic import BaseModel
from sqlalchemy import select
from app.api.exports import released_actor
from app.api.jobs import JobResponse,store
from app.api.problems import ProblemBody
from app.jobs.replay import PreviewRequest,ConfirmRequest,materialize,confirm,job_items

router=APIRouter(prefix='/api/v1/operations',responses={code:{'model':ProblemBody} for code in (401,403,404,409,422,503)})


class ReplayExample(BaseModel):
    receipt_id:str
    retained:bool


class ReplayLimits(BaseModel):
    max_selection:int
    rate_per_second:int
    preview_ttl_seconds:int


class ReplayPreview(BaseModel):
    request_id:str
    preview_id:str
    preview_token:str
    count:int
    retained_count:int
    unavailable_count:int
    examples:list[ReplayExample]
    limits:ReplayLimits
    expires_at:datetime
    expired:bool
    state:Literal['preview','queued','running','succeeded','failed','cancelled','interrupted']


class ReplayOutcome(BaseModel):
    item_id:str
    replay_id:str
    state:str
    outcome:dict


class ReplayOutcomes(BaseModel):
    request_id:str
    items:list[ReplayOutcome]
    counts:dict[str,int]
    delivery_semantics:str='At-least-once. Sent is an acknowledged lower bound; send_attempts include pre-send intent. Uncertainty may include unsent intent. Lease fencing cannot retract a Kafka send.'


@router.post('/replay-preview',response_model=ReplayPreview)
async def preview(spec:PreviewRequest,request:Request,actor=Depends(released_actor('operate')),
                  key:str=Header(alias='Idempotency-Key',min_length=1,max_length=256),jobs=Depends(store)):
    return await materialize(jobs,actor,spec,key,request.state.request_id,request.app.state.settings)


@router.post('/replays',response_model=JobResponse)
async def create(spec:ConfirmRequest,request:Request,actor=Depends(released_actor('operate')),jobs=Depends(store)):
    return {'request_id':request.state.request_id,'item':await confirm(jobs,actor,spec,request.state.request_id,request.app.state.settings)}


@router.get('/replays/{id}/items',response_model=ReplayOutcomes)
async def outcomes(id:str,request:Request,actor=Depends(released_actor('read')),jobs=Depends(store)):
    await jobs.get(actor,id)
    async with jobs.factory() as session:
        rows=(await session.execute(select(job_items.c.item_id,job_items.c.replay_id,job_items.c.state,job_items.c.outcome).where(job_items.c.job_id==id,job_items.c.replay_id.is_not(None)).order_by(job_items.c.item_id).limit(1000))).mappings().all()
    counts={name:sum(int(r['outcome'].get(name,0)) for r in rows) for name in ('send_attempts','acknowledged','uncertain','unavailable')}
    counts['sent']=counts['acknowledged']
    counts['unsent']=sum(not r['outcome'].get('send_attempts',0) and not r['outcome'].get('unavailable',False) for r in rows)
    return {'request_id':request.state.request_id,'items':[dict(r) for r in rows],'counts':counts}
