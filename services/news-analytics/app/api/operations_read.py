"""Authenticated operational dashboards; external metrics remain server-side."""
from datetime import datetime, timezone, timedelta
from typing import Literal
from fastapi import APIRouter, Depends, Request
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from app.auth.permissions import require_permission
from app.api.problems import Problem
from app.api.articles import codec
from app.db import get_session
from app.models import operations as t
from app.schemas.operations import OperationsFilters, OverviewView, EventPage, BatchPage, RunPage, BatchDetail, RunDetail, MetricsView, SourceDirectory
from app.queries import operations as queries
from app.queries.prometheus import read_metrics
from app.queries.cursors import InvalidCursor

router=APIRouter(prefix="/api/v1",dependencies=[Depends(require_permission("read"))])

async def filters(request: Request):
    if len(request.url.query)>16384: raise Problem(422,"query_limit","Query specification is too large")
    values={}
    for key in request.query_params:
        field=key.removesuffix("[]")
        entries=request.query_params.getlist(key)
        if field in values or field!="sources" and (len(entries)!=1 or key.endswith("[]")):
            raise Problem(422,"validation","Repeated scalar query field")
        values[field]=entries if field=="sources" else entries[0]
    try: return OperationsFilters.model_validate(values)
    except ValidationError as error: raise RequestValidationError(error.errors()) from None

def envelope(request, *, items=()):
    observed=[v.get("observed_at") or v.get("last_activity_at") for v in items]
    return dict(request_id=request.state.request_id,as_of=datetime.now(timezone.utc),observed_at=max((v for v in observed if v),default=None),coverage={"status":"unknown","scope":"operational_events","detail":"Stored projections do not certify producer delivery or upstream completeness."},warnings=["operational_coverage_unknown"])

def metric_envelope(request, observation):
    return MetricsView(**observation.model_dump(),request_id=request.state.request_id,as_of=datetime.now(timezone.utc),coverage={"status":"partial" if observation.state=="ok" else "unknown","scope":"collector_metrics","detail":"Allowlisted collector samples do not certify upstream event completeness or historical availability."},warnings=["metric_coverage_partial" if observation.state=="ok" else "metrics_"+observation.state])

async def listing(kind,request,session,spec):
    await queries.bounded(session,request.app.state.settings)
    try: result=await getattr(queries,kind)(session,spec,codec(request))
    except InvalidCursor: raise Problem(422,"invalid_cursor","Cursor is invalid, expired or belongs to a different query") from None
    items,next_cursor=result[:2]
    body={**envelope(request,items=items),"items":items,"next_cursor":next_cursor}
    if kind!="events":
        body.update(refresh_required=result[2],watermark=result[3])
        if result[2]: body["warnings"].append("dataset_changed")
    return body

@router.get("/events",response_model=EventPage)
async def events(request: Request,spec: OperationsFilters=Depends(filters),session: AsyncSession=Depends(get_session)):
    return await listing("events",request,session,spec)

@router.get("/streaming",response_model=BatchPage)
async def batches(request: Request,spec: OperationsFilters=Depends(filters),session: AsyncSession=Depends(get_session)):
    return await listing("batches",request,session,spec)

@router.get("/sources",response_model=RunPage)
async def sources(request: Request,spec: OperationsFilters=Depends(filters),session: AsyncSession=Depends(get_session)):
    return await listing("runs",request,session,spec)

@router.get('/sources/directory', response_model=SourceDirectory)
async def source_directory(request:Request,session:AsyncSession=Depends(get_session)):
    from app.models.access import source_settings
    await queries.bounded(session,request.app.state.settings)
    configured=set(request.app.state.settings.collector_sources)
    configured.update((await session.execute(select(source_settings.c.source_id).limit(201))).scalars())
    observed=set((await session.execute(select(t.crawl_runs.c.source).where(t.crawl_runs.c.source.is_not(None)).distinct().order_by(t.crawl_runs.c.source).limit(201))).scalars())
    sources=sorted(configured|observed)
    items=[]
    for source in sources[:200]:
        row=(await session.execute(select(t.crawl_runs).where(t.crawl_runs.c.source==source)
            .order_by(t.crawl_runs.c.updated_at.desc(),t.crawl_runs.c.run_id).limit(1))).mappings().one_or_none()
        items.append({'source_id':source,'configured':source in configured,'latest_run':await queries.run_view(session,row) if row else None})
    return {**envelope(request),'items':items,'truncated':len(sources)>200}

@router.get("/batches/{id}",response_model=BatchDetail)
async def batch(id: str,request: Request,session: AsyncSession=Depends(get_session)):
    try: generation,batch_id=queries.decode_batch_id(id)
    except ValueError: raise Problem(422,"validation","Invalid versioned batch identity") from None
    await queries.bounded(session,request.app.state.settings)
    row=(await session.execute(select(t.stream_batches).where(t.stream_batches.c.checkpoint_generation==generation,t.stream_batches.c.batch_id==batch_id))).mappings().one_or_none()
    if row is None: raise Problem(404,"batch_missing","Batch was not found")
    item=await queries.batch_view(session,row)
    return {**envelope(request,items=[item]),"item":item}

@router.get("/runs/{id}",response_model=RunDetail)
async def run(id: str,request: Request,session: AsyncSession=Depends(get_session)):
    if len(id)>256: raise Problem(422,"validation","Invalid run identity")
    await queries.bounded(session,request.app.state.settings)
    row=(await session.execute(select(t.crawl_runs).where(t.crawl_runs.c.run_id==id))).mappings().one_or_none()
    if row is None: raise Problem(404,"run_missing","Run was not found")
    item=await queries.run_view(session,row,detail=True)
    return {**envelope(request,items=[item]),"item":item}

class MetricQuery(BaseModel):
    model_config=ConfigDict(extra="forbid")
    start: datetime | None=None
    end: datetime | None=None
    step: int=Field(default=30,ge=10,le=3600)

@router.get("/operations/metrics/{name}",response_model=MetricsView)
async def metrics(name: Literal["pipeline_status","spark_backlog","analytics_lag","model_latency","model_serving"],request: Request):
    try:
        spec=MetricQuery.model_validate(dict(request.query_params))
        if any(len(request.query_params.getlist(k))!=1 for k in request.query_params): raise ValueError()
        return metric_envelope(request,await read_metrics(request.app.state.settings.prometheus_url,name,**spec.model_dump()))
    except (ValidationError,ValueError): raise Problem(422,"metric_bounds","Invalid named metric query or time bounds") from None

@router.get("/overview",response_model=OverviewView)
async def overview(request: Request,spec: OperationsFilters=Depends(filters),session: AsyncSession=Depends(get_session)):
    await queries.bounded(session,request.app.state.settings)
    try: failures,_=await queries.events(session,spec.model_copy(update={"limit":20,"cursor":None}),codec(request),failures=True)
    except InvalidCursor: raise Problem(422,"invalid_cursor","Invalid overview window") from None
    metrics=metric_envelope(request,await read_metrics(request.app.state.settings.prometheus_url,"pipeline_status"))
    stages=[]
    components={"sources":"source:","kafka":"kafka","spark":"streamer","model_api":"model_api","analytics":"database"}
    for stage,component in components.items():
        points=[p for p in metrics.series if p.name=="pipeline_state" and (p.labels.get("component", "").startswith(component) if stage=="sources" else p.labels.get("component")==component) and p.value==1]
        times=[p.value for p in metrics.series if p.name=="pipeline_evidence_timestamp_seconds" and p.labels.get("stage")==stage and p.value is not None]
        states={p.labels.get("state","unknown") for p in points}
        current=next((state for state in ("degraded","stale","unknown","running","idle","healthy") if state in states),"unknown")
        stages.append(dict(id=stage,state=current if metrics.state=="ok" else "unknown",observed_at=datetime.fromtimestamp(max(times),timezone.utc) if times else metrics.observed_at))
    def total(name,stage,topics):
        points=[p for p in metrics.series if p.name==name and p.value is not None]
        reasons=[p for p in metrics.series if p.name=="pipeline_offset_unavailable" and p.labels.get("stage")==stage and p.value==1]
        by_topic={p.labels.get("topic"):p.value for p in points}
        return sum(by_topic[topic] for topic in topics) if metrics.state=="ok" and not reasons and all(topic in by_topic for topic in topics) else None
    settings=request.app.state.settings
    from app.models.articles import ingest_receipts
    from app.alerts.tables import incidents
    end=spec.to or datetime.now(timezone.utc); start=spec.from_ or end-timedelta(days=7)
    duration=end-start
    if not timedelta(0)<duration<=timedelta(days=366):raise Problem(422,'query_window','Invalid comparison window')
    prior=start-duration
    receipt_clauses=[ingest_receipts.c.origin.in_(['raw','enriched']),ingest_receipts.c.received_at>=prior,ingest_receipts.c.received_at<end]
    # Operational source filtering follows correlated run events. Do not imply
    # receipt counts match source filters without exact source attribution.
    from app.models.articles import article_revisions
    relation=ingest_receipts.outerjoin(article_revisions,article_revisions.c.id==ingest_receipts.c.revision_id)
    if spec.sources:receipt_clauses.append(article_revisions.c.source.in_(spec.sources))
    current,previous=(await session.execute(select(func.count().filter(ingest_receipts.c.received_at>=start),
        func.count().filter(ingest_receipts.c.received_at<start)).select_from(relation).where(*receipt_clauses))).one()
    last=await session.scalar(select(func.max(t.sink_deliveries.c.completed_at)).where(t.sink_deliveries.c.status=='completed',t.sink_deliveries.c.completed_at>=start,t.sink_deliveries.c.completed_at<end))
    active=(await session.execute(select(incidents.c.id,incidents.c.state,incidents.c.cause).where(incidents.c.resolved_at.is_(None)).order_by(incidents.c.created_at.desc(),incidents.c.id).limit(21))).mappings().all()
    comparison={'from':start,'to':end,'prior_from':prior,'current_receipts':current,'prior_receipts':previous,
        'receipts_per_second':current/duration.total_seconds(),'prior_receipts_per_second':previous/duration.total_seconds(),
        'last_successful_delivery':last,'comparison_state':'observed_partial' if previous else 'insufficient_prior_history'}
    return {'comparison':comparison,'active_incidents':active[:20],'incidents_truncated':len(active)>20,**envelope(request,items=failures),"incidents_available":True,"failures":failures,"stages":stages,"metrics":metrics,"backlog":total("pipeline_spark_backlog","spark",[settings.raw_topic]),"analytics_lag":total("pipeline_analytics_lag","analytics",[settings.raw_topic,settings.enriched_topic,settings.events_topic])}
