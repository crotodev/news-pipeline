"""Immutable report definitions and captured chart/table result snapshots."""
import asyncio
import json
from datetime import datetime,timezone,timedelta
from pydantic import BaseModel,ConfigDict,Field,model_validator,field_validator
from sqlalchemy import Table,Column,Text,Integer,DateTime,select,func
from sqlalchemy.dialects.postgresql import JSONB
from fastapi.encoders import jsonable_encoder
from app.models.articles import metadata
from app.schemas.dashboard import DashboardDocument
from app.schemas.analytics import AnalyticsResponse
from app.queries.aggregates import query_analytics
from app.queries.catalog import catalog
from app.api.problems import Problem

reports=Table('report_definitions',metadata,Column('id',Text,primary_key=True),Column('owner_id',Text),
    Column('visibility',Text),Column('title',Text),Column('dashboard_revision_id',Text),Column('query_spec',JSONB),
    Column('version',Integer),Column('created_at',DateTime(timezone=True)),Column('updated_at',DateTime(timezone=True)))

class ReportRequest(BaseModel):
    model_config=ConfigDict(extra='forbid')
    title: str=Field(min_length=1,max_length=120)
    dashboard_revision_id: str | None=Field(default=None,min_length=1,max_length=128)
    document: DashboardDocument | None=None
    @model_validator(mode='after')
    def source(self):
        if bool(self.dashboard_revision_id)==bool(self.document):raise ValueError('Choose published revision or explicit document')
        if not self.title.strip():raise ValueError('Visible title required')
        return self

class ReportPayload(BaseModel):
    model_config=ConfigDict(extra='forbid')
    report_id: str=Field(min_length=1,max_length=128)
    title: str=Field(min_length=1,max_length=120)
    dashboard_revision_id: str | None=None
    definition_version: int=Field(ge=1)
    document: DashboardDocument
    accepted_at: datetime
    @field_validator('document',mode='before')
    @classmethod
    def json_dates(cls,value,info):
        if info.mode=='json' and isinstance(value,dict):
            import copy
            value=copy.deepcopy(value)
            for widget in value.get('widgets',[]):
                filters=widget.get('query',{}).get('filters',{})
                for key in ('from','from_','to'):
                    if isinstance(filters.get(key),str):filters[key]=datetime.fromisoformat(filters[key].replace('Z','+00:00'))
            return DashboardDocument.model_validate(value,strict=True)
        return value
    @model_validator(mode='after')
    def fixed(self):
        if self.accepted_at.tzinfo is None:raise ValueError('Acceptance requires timezone')
        for widget in self.document.widgets:
            if widget.query.filters.from_ is None or widget.query.filters.to is None:raise ValueError('Resolved report bounds required')
        if not self.document.widgets:raise ValueError('Report requires widgets')
        return self


def resolve_report(row,now):
    try:
        document = DashboardDocument.model_validate(row['query_spec'], context={'analytics_as_of': now})
        widgets = []
        for widget in document.widgets:
            _, (start, end) = widget.query.windows(now)[0]
            filters = widget.query.filters.model_copy(update={'from_': start, 'to': end})
            query = widget.query.model_copy(update={'filters': filters})
            widgets.append(widget.model_copy(update={'query': query}))
        return ReportPayload(report_id=row['id'], title=row['title'],
            dashboard_revision_id=row['dashboard_revision_id'], definition_version=row['version'],
            document=document.model_copy(update={'widgets': widgets}), accepted_at=now)
    except (ValueError, KeyError):
        raise Problem(422, 'report_query', 'Report query is invalid for this capture time') from None


async def report_job(context,payload,settings,dataset_factory,storage):
    if datetime.now(timezone.utc)-payload.accepted_at>timedelta(seconds=settings.export_queue_timeout_seconds):
        raise Problem(422,'report_queue_expired','Report exceeded queue wait bound; submit again')
    ident,path,temporary,prior=await storage.reserve(context,'json')
    if prior:return ident
    try:
        async with asyncio.timeout(settings.export_timeout_ms/1000):
            async with dataset_factory() as session:
                await session.connection(execution_options={'isolation_level':'REPEATABLE READ'})
                await session.execute(select(func.set_config('transaction_read_only','on',True)))
                started=await session.scalar(select(func.clock_timestamp()))
                widgets=[]
                for widget in payload.document.widgets:
                    await context.checkpoint()
                    result=await query_analytics(session,widget.query,settings,shared_snapshot=True)
                    result['as_of']=started
                    data=AnalyticsResponse.model_validate({'request_id':context.lease.id,**result}).model_dump(mode='json',by_alias=True)
                    definition=next(item for item in catalog()['metrics'] if item['id']==widget.query.metric)
                    widgets.append({'widget':widget.model_dump(mode='json',by_alias=True),'definition':definition,'data':data})
                await session.rollback()
            content=jsonable_encoder({'schema_version':1,'report_id':payload.report_id,'title':payload.title,
                'dashboard_revision_id':payload.dashboard_revision_id,'definition_version':payload.definition_version,
                'document':payload.document,'accepted_at':payload.accepted_at,'as_of':started,'widgets':widgets})
            wire=json.dumps(content,ensure_ascii=False,sort_keys=True,allow_nan=False).encode()
            if len(wire)>settings.export_max_bytes:raise Problem(429,'report_size','Report exceeds byte limit')
            with temporary.open('xb') as output:
                output.write(wire);output.flush();__import__('os').fsync(output.fileno())
            await context.checkpoint()
            return await storage.prepare(context,ident,path,temporary,{'format':'json','report_id':payload.report_id,
                'dashboard_revision_id':payload.dashboard_revision_id,'as_of':started.isoformat(),'accepted_at':payload.accepted_at.isoformat(),
                'definition_version':payload.definition_version,'snapshot':'PostgreSQL repeatable read'})
    except BaseException:
        await storage.discard(context,ident,path,temporary)
        raise
