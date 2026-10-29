"""Bounded read-only operational evidence, separate from live metric freshness."""
import hashlib
import json
import math
from datetime import datetime, timedelta, timezone
from sqlalchemy import select, func, and_, or_, text, DateTime
from app.models import operations as t
from app.repositories.operations import OperationsRepository
from app.queries.cursors import InvalidCursor

COUNTERS={"pages_crawled","articles_emitted","seed_count","input_rows","output_rows","progress_input_rows","input_rows_per_second","processed_rows_per_second","articles_extracted","articles_delivered","articles_failed","articles_pending","articles_unknown","requests","responses","items_dropped","request_failures","delivery_submitted","delivery_acknowledged","delivery_failed","delivery_pending","delivery_unknown"}

def numbers(values, allowed=None):
    return {k:v for k,v in (values.items() if isinstance(values,dict) else ()) if (allowed is None or k in allowed) and type(v) in (int,float) and math.isfinite(v)}

def crawl_values(values):
    result=numbers(values,COUNTERS)
    for name,allowed in (("request_status_families",{"1xx","2xx","3xx","4xx","5xx","other"}), ("rejection_reasons",{"dropped","item_error"})):
        if name in values:
            result[name]={k:v for k,v in numbers(values[name],allowed).items() if type(v) is int and v>=0}
    return result

def event_view(row):
    # Raw payload/error_preview can contain body text, credentials or exception messages.
    # Routine views search and display structured metadata only.
    return {k:row[k] for k in ("event_id","kind","service","severity","observed_at","run_id","checkpoint_generation","batch_id")} | {"message_preview":row["kind"].replace("."," · ")[:240]}

async def bounded(session, settings):
    await session.execute(text("SELECT set_config('statement_timeout', :timeout, true)"), {"timeout":str(settings.article_timeout_ms)})

async def page_rows(session, table, stamp, identity, filters, codec, scope, *, predicates=()):
    now=datetime.now(timezone.utc)
    fingerprint=hashlib.sha256(json.dumps({"scope":scope,**filters.model_dump(mode="json",by_alias=True,exclude={"cursor"})},sort_keys=True).encode()).hexdigest()
    cursor=codec.decode(filters.cursor,filter_hash=fingerprint,sort="operations-desc") if filters.cursor else None
    if cursor:
        start,end=(datetime.fromisoformat(v) for v in cursor["window"])
        watermark=datetime.fromisoformat(cursor["watermark"])
    else:
        end=filters.to or now; start=filters.from_ or end-timedelta(days=7); watermark=now
    if not timedelta(0)<end-start<=timedelta(days=366): raise InvalidCursor()
    clauses=[stamp>=start,stamp<end,table.c.created_at<=watermark,*predicates]
    if cursor:
        try: last=datetime.fromisoformat(cursor["last"][0])
        except (ValueError,TypeError): raise InvalidCursor() from None
        clauses.append(or_(stamp<last,and_(stamp==last,identity<cursor["last"][1])))
    rows=(await session.execute(select(table, stamp.label("_cursor_at"), identity.label("_cursor_id")).where(*clauses).order_by(stamp.desc(),identity.desc()).limit(filters.limit+1))).mappings().all()
    more=len(rows)>filters.limit; rows=rows[:filters.limit]
    token=codec.encode(filter_hash=fingerprint,sort="operations-desc",last=[rows[-1]["_cursor_at"].isoformat(),str(rows[-1]["_cursor_id"])],watermark=watermark.isoformat(),window=[start.isoformat(),end.isoformat()]) if more else None
    return rows,token

async def events(session, filters, codec, *, failures=False):
    c=t.pipeline_events.c; clauses=[]
    if failures: clauses.append(or_(c.severity.in_(["error","critical"]), c.kind.in_(["batch.failed","sink.failed","crawl.failed","delivery.failed"])))
    for name in ("service","severity","run_id","checkpoint_generation","batch_id"):
        if getattr(filters,name) is not None: clauses.append(c[name]==getattr(filters,name))
    if filters.sources:
        clauses.append(c.run_id.in_(select(t.crawl_runs.c.run_id).where(t.crawl_runs.c.source.in_(filters.sources))))
    if filters.q:
        query="%"+filters.q.replace("\\","\\\\").replace("%","\\%").replace("_","\\_")+"%"
        clauses.append(or_(*(column.ilike(query,escape="\\") for column in (c.kind,c.service,c.event_id,c.run_id))))
    rows,token=await page_rows(session,t.pipeline_events,c.observed_at,c.event_id,filters,codec,"failures" if failures else "events",predicates=clauses)
    return [event_view(row) for row in rows],token

SAFE_ERROR_CODES={"TimeoutError","ConnectionError","OSError","PermissionError","RuntimeError","KafkaException","KafkaError","Py4JJavaError"}

def sink_view(row):
    result={k:row[k] for k in ("sink","attempt","status","rows","completed_at")}
    result["error_code"]=row["error_code"] if row["error_code"] in SAFE_ERROR_CODES else None
    return result

async def batch_view(session,row):
    sinks=(await session.execute(select(t.sink_deliveries).where(t.sink_deliveries.c.checkpoint_generation==row["checkpoint_generation"],t.sink_deliveries.c.batch_id==row["batch_id"]).order_by(t.sink_deliveries.c.sink,t.sink_deliveries.c.attempt).limit(100))).mappings().all()
    return {k:row[k] for k in ("checkpoint_generation","batch_id","status")} | {"observed_at":datetime.fromisoformat(row["projection_order"][2].replace("Z","+00:00")) if len(row["projection_order"])>2 else None,"counters":numbers(row["counters"],COUNTERS),"timing":numbers(row["timing"]),"source_offsets":row["source_offsets"],"sinks":[sink_view(s) for s in sinks]}

async def batches(session,filters,codec):
    c=t.stream_batches.c; clauses=[]
    for key in ("checkpoint_generation","batch_id"):
        if getattr(filters,key) is not None: clauses.append(c[key]==getattr(filters,key))
    # A compound identity is needed because batch IDs repeat in new generations.
    identity=(c.checkpoint_generation+":"+func.lpad(c.batch_id.cast(t.Text),20,"0")).label("identity")
    stamp=func.greatest(c.timing["observed_at"].astext.cast(DateTime(timezone=True)),c.progress_order[1].astext.cast(DateTime(timezone=True))).label("event_at")
    rows,token=await page_rows(session,t.stream_batches,stamp,identity,filters,codec,"batches",predicates=clauses)
    return [await batch_view(session,r) for r in rows],token

async def run_view(session,row,*,detail=False):
    start=(await session.execute(select(t.pipeline_events.c.payload).where(t.pipeline_events.c.run_id==row["run_id"],t.pipeline_events.c.kind=="crawl.started").order_by(t.pipeline_events.c.observed_at.desc(),t.pipeline_events.c.event_id.desc()).limit(1))).scalar_one_or_none()
    expectations=numbers((start or {}).get("expectations",{}),{"expected_interval_s","heartbeat_timeout_s"})
    expectations={k:v for k,v in expectations.items() if v>0}
    status=row["status"]; expired=None
    if expectations.get("heartbeat_timeout_s"):
        derived=await OperationsRepository(session).crawl_state(row["run_id"],now=datetime.now(timezone.utc),heartbeat_timeout_s=expectations["heartbeat_timeout_s"])
        status=derived["status"]; expired=derived["heartbeat_expired"]
    observed=max((v for v in (row["finished_at"],row["last_heartbeat"],row["started_at"]) if v),default=None)
    result={k:row[k] for k in ("run_id","source","started_at","finished_at","last_heartbeat")}
    result.update(status=status,observed_status=row["status"],state="idle" if status=="completed" else "degraded" if status=="failed" else "stale" if status=="interrupted" else status,last_activity_at=observed,heartbeat_expired=expired,counters=crawl_values(row["counters"]),expectations=expectations,events=[])
    if detail:
        rows=(await session.execute(select(t.pipeline_events).where(t.pipeline_events.c.run_id==row["run_id"]).order_by(t.pipeline_events.c.observed_at.desc(),t.pipeline_events.c.event_id.desc()).limit(50))).mappings().all()
        result["events"]=[event_view(r) for r in rows]
    return result

async def runs(session,filters,codec):
    c=t.crawl_runs.c
    clauses=[c.source.in_(filters.sources)] if filters.sources else []
    if filters.run_id: clauses.append(c.run_id==filters.run_id)
    stamp=func.greatest(c.started_at,c.finished_at,c.last_heartbeat).label("event_at")
    rows,token=await page_rows(session,t.crawl_runs,stamp,c.run_id,filters,codec,"runs",predicates=clauses)
    return [await run_view(session,r) for r in rows],token
