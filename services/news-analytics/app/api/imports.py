"""Operator catalog IDs, bounded signed history pages and explicit retention policy."""
from datetime import datetime,timezone
from fastapi import APIRouter,Depends,Header,Query,Request
from pydantic import BaseModel,ConfigDict,Field
from sqlalchemy import select,func,or_,and_
from app.api.exports import released_actor
from app.api.jobs import JobResponse,store
from app.api.problems import Problem
from app.jobs.handlers import JobKind
from app.jobs.imports import catalog_hash
from app.jobs.retention import effective_policy,DEFINITION,RetentionPayload
from app.schemas.administration import Catalog, ImportHistory, SnapshotHistory
from app.models.articles import import_manifests
from app.models.history import analytics_rollups
from app.queries.cursors import CursorCodec,InvalidCursor

router=APIRouter(prefix='/api/v1')
class ImportRequest(BaseModel):
    model_config=ConfigDict(extra='forbid')
    catalog_id:str=Field(min_length=1,max_length=128)

@router.get('/imports/catalog',response_model=Catalog)
async def catalog(request:Request,actor=Depends(released_actor('operate'))):
    return {'request_id':request.state.request_id,'items':[{'id':name,'format':entry.format,'kind':entry.kind}
        for name,entry in sorted(request.app.state.settings.import_catalog.items())]}

@router.post('/operations/imports',response_model=JobResponse)
async def create_import(spec:ImportRequest,request:Request,actor=Depends(released_actor('operate')),
        key:str=Header(alias='Idempotency-Key',min_length=1,max_length=256),jobs=Depends(store)):
    settings=request.app.state.settings;entry=settings.import_catalog.get(spec.catalog_id)
    if entry is None:raise Problem(404,'import_catalog','Catalog entry unavailable')
    item=await jobs.enqueue(actor,JobKind.IMPORT,{'catalog_id':spec.catalog_id,'config_hash':catalog_hash(settings,entry)},
        idempotency_key=key,request_id=request.state.request_id)
    return {'request_id':request.state.request_id,'item':item}

async def history_page(request,table,scope,limit,cursor):
    codec=CursorCodec(request.app.state.settings.session_secret.get_secret_value())
    query=select(table)
    if scope=='imports':
        first=table.c.updated_at;second=table.c.id
    else:
        query=query.where(table.c.definition_version==DEFINITION)
        first=table.c.time_bucket;second=table.c.grain
    if cursor:
        try:
            token=codec.decode(cursor,filter_hash=scope,sort='history')
            at=datetime.fromisoformat(token['last'][0]);ident=token['last'][1]
        except (InvalidCursor,ValueError,TypeError):raise Problem(422,'history_cursor','Invalid history cursor') from None
        query=query.where(or_(first<at,and_(first==at,second<ident)))
    async with request.app.state.session_factory() as session:
        rows=(await session.execute(query.order_by(first.desc(),second.desc()).limit(limit+1))).mappings().all()
    page=rows[:limit];next_cursor=None
    if len(rows)>limit:
        row=page[-1]
        next_cursor=codec.encode(filter_hash=scope,sort='history',last=[row[first.name].isoformat(),row[second.name]],watermark='live',window=[None,None])
    if scope=='imports':
        items=[{k:r[k] for k in ('id','path_id','file_hash','row_cursor','status','coverage','updated_at')} for r in page]
        for item in items:
            coverage = item['coverage']
            complete = (item['status'] == 'completed' and coverage.get('partial') is False
                        and coverage.get('complete_through_scope') == 'catalog_files_only'
                        and bool(coverage.get('complete_through')))
            item['coverage'] = {**coverage, 'partial': not complete}
    else:items=[dict(r) for r in page]
    return {'request_id':request.state.request_id,'as_of':datetime.now(timezone.utc),
        'observed_at':max((r['updated_at'] for r in page),default=None),'items':items,'next_cursor':next_cursor,
        'coverage':{'scope':'catalog_files' if scope=='imports' else 'retained_database_count_snapshots','complete':False},
        'warnings':['partial_history','live_pagination_may_change']+(['snapshot_counts_not_live_dashboards'] if scope!='imports' else [])}

@router.get('/imports/coverage',response_model=ImportHistory,response_model_exclude_unset=True)
async def import_coverage(request:Request,limit:int=Query(50,ge=1,le=200),cursor:str|None=Query(None,max_length=8192),actor=Depends(released_actor('read'))):
    return await history_page(request,import_manifests,'imports',limit,cursor)

@router.get('/retention/snapshots',response_model=SnapshotHistory)
async def snapshots(request:Request,limit:int=Query(50,ge=1,le=200),cursor:str|None=Query(None,max_length=8192),actor=Depends(released_actor('read'))):
    return await history_page(request,analytics_rollups,'snapshots',limit,cursor)


@router.post('/operations/retention',response_model=JobResponse)
async def create_retention(spec:RetentionPayload,request:Request,actor=Depends(released_actor('admin')),
        key:str=Header(alias='Idempotency-Key',min_length=1,max_length=256),jobs=Depends(store)):
    async with jobs.factory() as session, session.begin():
        policy, _ = await effective_policy(session, request.app.state.settings, lock=True)
        if not (policy.raw_payload_days or policy.artifacts):
            raise Problem(503, "retention_disabled", "Byte expiry is disabled")
        item=await jobs.enqueue(actor,JobKind.RETENTION,{},idempotency_key=key,request_id=request.state.request_id,session=session)
    return {'request_id':request.state.request_id,'item':item}
