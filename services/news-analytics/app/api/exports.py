"""Authenticated export acceptance; fixed queue bounds precede dataset snapshot."""
from datetime import datetime,timezone
from fastapi import APIRouter,Depends,Request,Header
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession
from app.auth.permissions import require_permission
from app.db import get_session
from app.api.jobs import JobResponse,store
from app.jobs.handlers import JobKind
from app.jobs.exports import ExportRequest,ExportPayload,resolve_export
from app.api.problems import Problem

router=APIRouter(prefix='/api/v1')

def released_actor(permission):
    async def dependency(actor=Depends(require_permission(permission)),session: AsyncSession=Depends(get_session)):
        await session.rollback()
        return actor
    return dependency

@router.post('/exports',response_model=JobResponse)
async def create_export(spec:ExportRequest,request:Request,actor=Depends(released_actor('analyze')),
                        key:str=Header(alias='Idempotency-Key',min_length=1,max_length=256),jobs=Depends(store)):
    # For relative-window replays use an already accepted payload only when the
    # caller request matches its original canonical request. Persisted fixed bounds
    # are then reused; a reused key cannot silently change query/filter scope.
    from app.jobs.store import jobs as table
    from sqlalchemy import select
    import hashlib
    async with request.app.state.session_factory() as session, session.begin():
        from sqlalchemy import func
        await session.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(actor.id+':'+key,22))))
        prior=(await session.execute(select(table.c.payload).where(table.c.owner_id==actor.id,
            table.c.idempotency_hash==hashlib.sha256(key.encode()).hexdigest(),table.c.kind=='export'))).scalar_one_or_none()
        if prior and prior.get('request_spec')==spec.model_dump(mode='json'):
            payload=ExportPayload.model_validate_json(__import__('json').dumps(prior),strict=True).model_dump()
        else:
            payload=resolve_export(spec,datetime.now(timezone.utc)).model_dump()
            payload['request_spec']=spec.model_dump(mode='json')
        return {'request_id':request.state.request_id,'item':await jobs.enqueue(actor,JobKind.EXPORT,payload,idempotency_key=key,request_id=request.state.request_id,session=session)}

@router.get('/artifacts/{id}')
async def artifact_info(id:str,request:Request,actor=Depends(released_actor('read'))):
    item,_=await request.app.state.artifact_storage.owned(actor,id)
    return {'request_id':request.state.request_id,'item':{k:item[k] for k in ('id','job_id','checksum','byte_count','expires_at','metadata')}}

@router.get('/artifacts/{id}/download')
async def download_artifact(id:str,request:Request,actor=Depends(released_actor('read'))):
    item,path=await request.app.state.artifact_storage.owned(actor,id)
    return FileResponse(path,filename='analytics-'+item['id']+'.'+item['metadata']['format'],media_type='application/octet-stream',
        headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','X-Artifact-SHA256':item['checksum']})
