"""Authenticated workspace CRUD with owner checks and explicit If-Match CAS."""
import re
from typing import Literal
from datetime import datetime
from fastapi import APIRouter,Depends,Request,Response,Header,Query
from app.auth.permissions import require_permission
from app.db import get_session
from app.api.problems import Problem,ProblemBody
from app.repositories.workspace import WorkspaceRepository
from app.schemas.dashboard import (AnnotationWindow,ViewWrite,ViewResponse,ViewList,DashboardWrite,DashboardResponse,DashboardList,AnnotationWrite,AnnotationResponse,AnnotationList,RevisionList,DeleteResponse)

router=APIRouter(prefix='/api/v1',dependencies=[Depends(require_permission('read'))],responses={409:{'model':ProblemBody},422:{'model':ProblemBody}})

def expected(if_match: str | None=Header(default=None)) -> int:
    if if_match is None or not re.fullmatch(r'"[1-9][0-9]{0,9}"',if_match):
        raise Problem(422,'workspace_precondition','A quoted current version is required in If-Match')
    return int(if_match[1:-1])

async def repository(request:Request,principal=Depends(require_permission('read')),session=Depends(get_session)):
    from app.queries.articles import set_query_timeout
    await set_query_timeout(session,request.app.state.settings.analytics_timeout_ms)
    return WorkspaceRepository(session,principal,request.state.request_id,request.app.state.settings)

def item_response(request,response,item):
    response.headers['ETag']='"'+str(item['version'])+'"'
    response.headers['Cache-Control']='no-store'
    return {'request_id':request.state.request_id,'item':item}

async def created(kind,spec,request,response,repo):
    item=await repo.create(kind,spec)
    await repo.session.commit()
    return item_response(request,response,item)

async def edited(kind,id,spec,version,request,response,repo):
    item=await repo.edit(kind,id,spec,version)
    await repo.session.commit()
    return item_response(request,response,item)

async def removed(kind,id,version,request,repo):
    await repo.remove(kind,id,version)
    await repo.session.commit()
    return {'request_id':request.state.request_id,'deleted':True}

def page_parameters(request):
    allowed={'limit','cursor'}
    if request.url.path.endswith('/annotations'): allowed|={'target_type','target_id','window_from','window_to'}
    if any(key not in allowed or len(request.query_params.getlist(key))!=1 for key in request.query_params):
        raise Problem(422,'workspace_page','Unknown or repeated workspace page parameter')

async def listing(kind,request,repo,limit,cursor,**target):
    page_parameters(request)
    return {'request_id':request.state.request_id,**await repo.listing(kind,limit,cursor,**target)}

@router.get('/views',response_model=ViewList)
async def views(request:Request,repo=Depends(repository),limit:int=Query(50,ge=1,le=200),cursor:str|None=Query(None,min_length=1,max_length=8192)):
    return await listing('views',request,repo,limit,cursor)

@router.post('/views',response_model=ViewResponse)
async def create_view(spec:ViewWrite,request:Request,response:Response,repo=Depends(repository)):
    return await created('views',spec,request,response,repo)

@router.get('/views/{id}',response_model=ViewResponse)
async def view(id:str,request:Request,response:Response,repo=Depends(repository)):
    return item_response(request,response,await repo.present('views',await repo.get('views',id)))

@router.put('/views/{id}',response_model=ViewResponse)
async def edit_view(id:str,spec:ViewWrite,request:Request,response:Response,version=Depends(expected),repo=Depends(repository)):
    return await edited('views',id,spec,version,request,response,repo)

@router.delete('/views/{id}',response_model=DeleteResponse)
async def delete_view(id:str,request:Request,version=Depends(expected),repo=Depends(repository)):
    return await removed('views',id,version,request,repo)

@router.get('/dashboards',response_model=DashboardList)
async def dashboards(request:Request,repo=Depends(repository),limit:int=Query(50,ge=1,le=200),cursor:str|None=Query(None,min_length=1,max_length=8192)):
    return await listing('dashboards',request,repo,limit,cursor)

@router.post('/dashboards',response_model=DashboardResponse)
async def create_dashboard(spec:DashboardWrite,request:Request,response:Response,repo=Depends(repository)):
    return await created('dashboards',spec,request,response,repo)

@router.get('/dashboards/{id}',response_model=DashboardResponse)
async def dashboard(id:str,request:Request,response:Response,repo=Depends(repository)):
    return item_response(request,response,await repo.present('dashboards',await repo.get('dashboards',id)))

@router.put('/dashboards/{id}',response_model=DashboardResponse)
async def edit_dashboard(id:str,spec:DashboardWrite,request:Request,response:Response,version=Depends(expected),repo=Depends(repository)):
    return await edited('dashboards',id,spec,version,request,response,repo)

@router.delete('/dashboards/{id}',response_model=DeleteResponse)
async def delete_dashboard(id:str,request:Request,version=Depends(expected),repo=Depends(repository)):
    return await removed('dashboards',id,version,request,repo)

@router.post('/dashboards/{id}/publish',response_model=DashboardResponse)
async def publish(id:str,request:Request,response:Response,version=Depends(expected),repo=Depends(repository)):
    item=await repo.publish(id,version)
    await repo.session.commit()
    return item_response(request,response,item)

@router.post('/dashboards/{id}/clone',response_model=DashboardResponse)
async def clone(id:str,request:Request,response:Response,version=Depends(expected),repo=Depends(repository)):
    item=await repo.clone(id,version)
    await repo.session.commit()
    return item_response(request,response,item)

@router.get('/dashboards/{id}/revisions',response_model=RevisionList)
async def history(id:str,request:Request,repo=Depends(repository),limit:int=Query(50,ge=1,le=200),cursor:str|None=Query(None,min_length=1,max_length=8192)):
    page_parameters(request)
    return {'request_id':request.state.request_id,**await repo.history(id,limit,cursor)}

@router.get('/annotations',response_model=AnnotationList)
async def annotations(request:Request,repo=Depends(repository),limit:int=Query(50,ge=1,le=200),cursor:str|None=Query(None,min_length=1,max_length=8192),target_type:Literal['article','run','time_window','incident']|None=None,target_id:str|None=Query(None,min_length=1,max_length=256),window_from:datetime|None=None,window_to:datetime|None=None):
    if (target_type is None)!=(target_id is None): raise Problem(422,'annotation_target','Supply both target type and identity')
    if (window_from is None)!=(window_to is None) or (window_from is not None and target_type!='time_window'):
        raise Problem(422,'annotation_window','Supply both bounds for a time-window target')
    from pydantic import ValidationError
    try:
        bounds=AnnotationWindow(from_=window_from,to=window_to).model_dump(mode='json',by_alias=True) if window_from is not None else None
    except ValidationError:
        raise Problem(422,'annotation_window','Supply a valid bounded time window')
    return await listing('annotations',request,repo,limit,cursor,target_type=target_type,target_id=target_id,time_range=bounds)

@router.post('/annotations',response_model=AnnotationResponse)
async def create_annotation(spec:AnnotationWrite,request:Request,response:Response,repo=Depends(repository)):
    return await created('annotations',spec,request,response,repo)

@router.get('/annotations/{id}',response_model=AnnotationResponse)
async def annotation(id:str,request:Request,response:Response,repo=Depends(repository)):
    return item_response(request,response,await repo.present('annotations',await repo.get('annotations',id)))

@router.put('/annotations/{id}',response_model=AnnotationResponse)
async def edit_annotation(id:str,spec:AnnotationWrite,request:Request,response:Response,version=Depends(expected),repo=Depends(repository)):
    return await edited('annotations',id,spec,version,request,response,repo)

@router.delete('/annotations/{id}',response_model=DeleteResponse)
async def delete_annotation(id:str,request:Request,version=Depends(expected),repo=Depends(repository)):
    return await removed('annotations',id,version,request,repo)
