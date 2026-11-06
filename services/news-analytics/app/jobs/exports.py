"""Streaming canonical grain exports in a dedicated bounded RR snapshot."""
import asyncio
import csv
import io
import json
import unicodedata
from datetime import datetime,timezone,timedelta
from typing import Literal
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel,ConfigDict,Field,field_validator,model_validator
from sqlalchemy import select,func
from app.schemas.queries import ArticleFilters,ArticleItem,ArticlePage
from app.queries.articles import filtered_rows,dataset_state,set_query_timeout
from app.api.problems import Problem
from app.storage.artifacts import BoundedFile

COLUMNS=set(ArticleItem.model_fields)

class ExportRequest(BaseModel):
    model_config=ConfigDict(extra='forbid')
    filters: ArticleFilters=Field(default_factory=ArticleFilters)
    columns: list[str]=Field(min_length=1,max_length=32)
    format: Literal['csv','jsonl','parquet']='csv'
    scope: Literal['filtered','selected']='filtered'
    row_ids: list[str]=Field(default_factory=list,max_length=200)
    sort: str='-scraped_at'
    confirm_large: bool=False
    @field_validator('columns')
    @classmethod
    def columns_valid(cls,value):
        if len(set(value))!=len(value) or set(value)-COLUMNS:raise ValueError('Unsupported or duplicate columns')
        return value
    @field_validator('row_ids')
    @classmethod
    def ids_valid(cls,value):
        if any(len(v)>300 or not v for v in value):raise ValueError('Invalid row ID')
        return sorted(set(value))
    @field_validator('sort')
    @classmethod
    def sort_valid(cls,value):return ArticlePage(sort=value).sort
    @model_validator(mode='after')
    def selection(self):
        if (self.scope=='selected')!=bool(self.row_ids):raise ValueError('Selected scope requires explicit page row IDs')
        if not self.confirm_large:raise ValueError('Confirm bounded asynchronous export')
        return self

class ExportPayload(ExportRequest):
    request_spec: dict
    accepted_at: datetime
    @field_validator('filters',mode='before')
    @classmethod
    def json_dates(cls,value,info):
        if info.mode=='json' and isinstance(value,dict):
            value=dict(value)
            for key in ('from','from_','to'):
                if isinstance(value.get(key),str):value[key]=datetime.fromisoformat(value[key].replace('Z','+00:00'))
            return ArticleFilters.model_validate(value,strict=True)
        return value
    @model_validator(mode='after')
    def fixed_window(self):
        if self.filters.from_ is None or self.filters.to is None:raise ValueError('Execution requires resolved UTC bounds')
        if self.accepted_at.tzinfo is None:raise ValueError('Acceptance requires timezone')
        return self


def resolve_export(spec,now):
    start,end=spec.filters.window(now)
    return ExportPayload(**spec.model_dump(exclude={'filters'}),filters=spec.filters.model_copy(update={'from_':start,'to':end}),accepted_at=now,request_spec=spec.model_dump(mode="json"))


def csv_cell(value):
    if value is None:return ''
    if isinstance(value,(dict,list)):value=json.dumps(jsonable_encoder(value),ensure_ascii=False,sort_keys=True)
    if not isinstance(value,str):return value
    significant=''.join(c for c in value if not (c.isspace() or unicodedata.category(c).startswith('C')))
    return "'"+value if significant.startswith(('=','+','-','@')) else value


def _parquet_schema(columns):
    import pyarrow as pa
    def kind(c):
        if c in {'sentiment_score','category_score'}:return pa.float64()
        if c=='has_error':return pa.bool_()
        if c.endswith('_at'):return pa.timestamp('us',tz='UTC')
        return pa.string()
    return pa.schema([(c,kind(c)) for c in columns])


def _parquet_rows(rows,columns):
    return [{c:json.dumps(jsonable_encoder(r[c]),sort_keys=True,ensure_ascii=False) if isinstance(r[c],(dict,list)) else r[c] for c in columns} for r in rows]


async def export_job(context,payload,settings,dataset_factory,storage):
    if datetime.now(timezone.utc)-payload.accepted_at>timedelta(seconds=settings.export_queue_timeout_seconds):
        raise Problem(422,'export_queue_expired','Export exceeded queue wait bound; submit again')
    ident,path,temporary,prior=await storage.reserve(context,payload.format)
    if prior:return ident
    try:
        async with asyncio.timeout(settings.export_timeout_ms/1000):
            async with dataset_factory() as session:
                await session.connection(execution_options={'isolation_level':'REPEATABLE READ'})
                await session.execute(select(func.set_config('transaction_read_only','on',True)))
                await set_query_timeout(session,settings.export_timeout_ms)
                started=await session.scalar(select(func.clock_timestamp()))
                watermark,observed,coverage,warnings=await dataset_state(session)
                query=filtered_rows(payload.filters,payload.filters.window(payload.accepted_at))
                rows=query.subquery('export_rows')
                query=select(rows)
                if payload.scope=='selected':query=query.where(rows.c.id.in_(payload.row_ids))
                desc=payload.sort.startswith('-');column=rows.c[payload.sort.lstrip('-')]
                query=query.order_by((column.desc() if desc else column.asc()).nulls_last(),rows.c.id.desc() if desc else rows.c.id.asc()).limit(settings.export_max_rows+1)
                result=await session.stream(query.execution_options(yield_per=100))
                count=0;versions=set()
                writer=None
                with temporary.open('xb') as raw:
                    output=BoundedFile(raw,settings.export_max_bytes)
                    if payload.format=='parquet':
                        import pyarrow as pa
                        import pyarrow.parquet as pq
                        schema=_parquet_schema(payload.columns);writer=pq.ParquetWriter(output,schema,compression='snappy')
                    try:
                        if payload.format=='csv':
                            line=io.StringIO(newline='');csv.writer(line).writerow(payload.columns);output.write(line.getvalue().encode())
                        async for batch in result.mappings().partitions(100):
                            await context.checkpoint()
                            count+=len(batch)
                            if count>settings.export_max_rows:raise Problem(429,'export_rows','Export exceeds row limit; narrow filters')
                            for row in batch:
                                if isinstance(row['model_version_ids'],dict):versions.update(v for v in row['model_version_ids'].values() if v)
                            if len(versions)>100:raise Problem(429,'model_versions','Export exceeds model context limit')
                            if payload.format=='csv':
                                line=io.StringIO(newline='');csv.writer(line).writerows([[csv_cell(row[c]) for c in payload.columns] for row in batch]);output.write(line.getvalue().encode())
                            elif payload.format=='jsonl':
                                for row in batch:output.write((json.dumps(jsonable_encoder({c:row[c] for c in payload.columns}),ensure_ascii=False,sort_keys=True,allow_nan=False)+'\n').encode())
                            else:writer.write_table(pa.Table.from_pylist(_parquet_rows(batch,payload.columns),schema=schema))
                            output.flush()
                            if output.tell()>settings.export_max_bytes:raise Problem(429,'artifact_size','Export exceeds byte limit')
                    finally:
                        await result.close()
                        if writer:writer.close()
                    output.flush();__import__('os').fsync(output.fileno())
                await session.rollback()
                manifest=jsonable_encoder({'schema_version':1,'definition_version':'canonical-articles-v1','serializer_version':1,
                    'format':payload.format,'columns':payload.columns,'scope':payload.scope,'selected_row_ids':payload.row_ids,
                    'sort':payload.sort,'filters':payload.filters.model_dump(by_alias=True),'grain':payload.filters.grain,
                    'accepted_at':payload.accepted_at,'snapshot_started_at':started,'as_of':started,'observed_at':observed,
                    'coverage':{**coverage,'window':{'from':payload.filters.from_,'to':payload.filters.to,'time_basis':payload.filters.time_basis}},
                    'warnings':warnings,'watermark':watermark,'snapshot':'PostgreSQL repeatable read','selected_model_versions':sorted(versions),
                    'row_count':count,'csv_formula_policy':'apostrophe before original cell when first significant character is = + - @'})
            await context.checkpoint()
            return await storage.prepare(context,ident,path,temporary,manifest)
    except BaseException:
        await storage.discard(context,ident,path,temporary)
        raise
