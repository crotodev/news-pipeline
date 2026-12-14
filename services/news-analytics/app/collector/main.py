"""Independent internal collector process. Run python -m app.collector.main."""
import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timezone
import shutil
import httpx

from fastapi import FastAPI
from fastapi.responses import PlainTextResponse
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.collector.exporter import Snapshot, render
from app.collector.health import bounded_probe, source_state, active_models, http_document
from app.collector.kafka import KafkaOffsets
from app.domain.metrics import Backlog, measured_backlog, total_backlog
from app.models.articles import consumer_offsets, consumer_coverage
from app.models.operations import pipeline_events, stream_batches, service_observations, crawl_runs


MODEL_NOT_READY = object()


def _retrieve_exception(task):
    if not task.cancelled(): task.exception()  # Timed-out optional work may finish later.


class Collector:
    def __init__(self, sessions, broker, *, group, generation, checkpoint_generation, topics,
                 sources=(), freshness_s=30, timeout_s=3, probe_urls=None, model_inventory_url=None, storage_paths=None):
        if (not 1 <= len(topics) <= 32 or len(sources)>64 or not .01 <= timeout_s <= 30
                or not 1 <= freshness_s <= 3600 or set(probe_urls or {})-{"model_api","ollama","spark"}
                or set(storage_paths or {})-{"checkpoint_free","parquet_free"}):
            raise ValueError("invalid_collector_bounds")
        self.sessions,self.broker=sessions,broker
        self.group,self.generation,self.checkpoint_generation=group,generation,checkpoint_generation
        self.topics,self.sources=tuple(topics),tuple(sources)
        self.freshness_s,self.timeout_s=freshness_s,timeout_s
        self.probe_urls=probe_urls or {}
        self.model_inventory_url=model_inventory_url
        self.storage_paths=storage_paths or {}
        self._collect_lock=asyncio.Lock()
        self._broker_task=None
        self._storage_tasks={}

    async def read_database(self):
        async with self.sessions() as session:
            # One read transaction, no projection/cursor/coverage mutations.
            await session.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY"))
            offsets=(await session.execute(select(consumer_offsets,consumer_coverage.c.status.label("coverage_status"))
                .join(consumer_coverage, (consumer_offsets.c.group_name==consumer_coverage.c.group_name)
                    & (consumer_offsets.c.cluster_generation==consumer_coverage.c.cluster_generation)
                    & (consumer_offsets.c.topic==consumer_coverage.c.topic)
                    & (consumer_offsets.c.partition==consumer_coverage.c.partition))
                .where(consumer_offsets.c.group_name==self.group,consumer_offsets.c.cluster_generation==self.generation,
                       consumer_offsets.c.topic.in_(self.topics)).limit(257))).mappings().all()
            if len(offsets)>256: raise ValueError("partition_budget_exceeded")
            progress=(await session.execute(select(pipeline_events.c.payload,pipeline_events.c.observed_at)
                .join(stream_batches,stream_batches.c.progress_order[2].astext==pipeline_events.c.event_id)
                .where(stream_batches.c.checkpoint_generation==self.checkpoint_generation)
                .order_by(stream_batches.c.batch_id.desc()).limit(1))).mappings().one_or_none()
            heartbeat=(await session.execute(select(service_observations)
                .join(pipeline_events,pipeline_events.c.event_id==service_observations.c.event_id)
                .where(service_observations.c.service=="news-streamer",pipeline_events.c.checkpoint_generation==self.checkpoint_generation)
                .order_by(service_observations.c.observed_at.desc()).limit(1))).mappings().one_or_none()
            sources=(await session.execute(select(crawl_runs).distinct(crawl_runs.c.source)
                .where(crawl_runs.c.source.in_(self.sources))
                .order_by(crawl_runs.c.source,crawl_runs.c.started_at.desc().nulls_last(),crawl_runs.c.last_heartbeat.desc().nulls_last())
                .limit(64))).mappings().all()
            size=await session.scalar(text("SELECT pg_database_size(current_database())"))
            return offsets,progress,heartbeat,sources,size

    async def collect(self, *, now=None):
        async with self._collect_lock:
            return await self._collect(now=now)

    async def _collect(self, *, now=None):
        now=now or datetime.now(timezone.utc)
        # If a timed-out thread is still unwinding, never enqueue more work for it.
        if self._broker_task is None or self._broker_task.done():
            self._broker_task=asyncio.create_task(asyncio.to_thread(self.broker.snapshot,self.topics))
            self._broker_task.add_done_callback(_retrieve_exception)
        async def broker_snapshot(): return await asyncio.shield(self._broker_task)
        db,broker=await asyncio.gather(bounded_probe(self.read_database,timeout_s=self.timeout_s),
                                     bounded_probe(broker_snapshot,timeout_s=self.broker.timeout_s+.1))
        states={"database":db.state,"kafka":broker.state}
        spark={topic:Backlog(None,"database_unavailable" if db.value is None else "kafka_unavailable") for topic in self.topics}
        analytics=dict(spark)
        storage={}
        times={}
        if db.value is not None:
            rows,progress,heartbeat,sources,size=db.value
            storage["database"]=size
            times["analytics"]=now
            by_source={row["source"]:row for row in sources}
            states.update({"source:"+source:source_state(by_source.get(source),now=now,freshness_s=self.freshness_s) for source in self.sources})
            if heartbeat:
                age=(now-heartbeat["observed_at"]).total_seconds()
                states["streamer"]=heartbeat["state"] if 0<=age<=self.freshness_s else "stale"
            else: states["streamer"]="unknown"
        else:
            states.update({"source:"+source:"unknown" for source in self.sources})
            states["streamer"]="unknown"
        if broker.value is not None:
            # Preserve the oldest actual broker observation, including a probe
            # that completed only after an earlier collection timed out.
            times["kafka"]=min([now, *(part.observed_at for part in broker.value)])
        if db.value is not None and broker.value is not None:
            by_offset={(row["topic"],row["partition"]):row for row in rows}
            payload=progress["payload"] if progress else {}
            completed={(v["topic"],v["partition"]):v for v in payload.get("completed_offsets",[])}
            bound=payload.get("topic_ids",{})
            if not isinstance(bound,dict) or len(bound)>32:
                bound={}
            bound={topic:identity for topic,identity in bound.items()
                   if topic in self.topics and isinstance(identity,str) and 1<=len(identity)<=64}
            progress_at=progress["observed_at"] if progress else None
            if heartbeat and states["streamer"] in {"stale","stopping","degraded"}: progress_at=None
            if progress: times["spark"]=progress["observed_at"]
            for topic in self.topics:
                spark_parts=[]; analytics_parts=[]
                for part in broker.value:
                    if part.topic!=topic: continue
                    coordinate=(topic,part.partition)
                    item=completed.get(coordinate,{})
                    spark_parts.append(measured_backlog(earliest=part.earliest,latest=part.latest,
                        completed_end=item.get("end_offset"),observed_at=progress_at,now=now,freshness_s=self.freshness_s,
                        generation=item.get("cluster_generation",self.generation),expected_generation=self.generation,
                        topic_id=part.topic_id,bound_topic_id=bound.get(topic)))
                    cursor=by_offset.get(coordinate)
                    lag=measured_backlog(earliest=part.earliest,latest=part.latest,
                        completed_end=cursor["next_offset"] if cursor else None,observed_at=min(now,part.observed_at),now=now,
                        freshness_s=self.freshness_s,generation=part.generation,expected_generation=self.generation,
                        topic_id=part.topic_id,bound_topic_id=cursor["topic_id"] if cursor else None)
                    if cursor and cursor["coverage_status"]=="gapped" and lag.value is not None:
                        lag=Backlog(None,"coverage_gap")
                    analytics_parts.append(lag)
                spark[topic]=total_backlog(spark_parts); analytics[topic]=total_backlog(analytics_parts)
        latency={key:probe.latency_ms for key,probe in (("database",db),("kafka",broker)) if probe.latency_ms is not None}
        models={}
        async def http_probe(name, url):
            async def read():
                try:
                    return await http_document(url, timeout_s=self.timeout_s)
                except httpx.HTTPStatusError as error:
                    if name == "model_api" and error.response.status_code == 503:
                        return MODEL_NOT_READY  # Explicit readiness failure from an observed response.
                    raise
            return await bounded_probe(read, timeout_s=self.timeout_s)
        names=list(self.probe_urls)
        urls=list(self.probe_urls.values())
        if self.model_inventory_url: names.append("model_inventory"); urls.append(self.model_inventory_url)
        probes=await asyncio.gather(*(http_probe(name, url) for name, url in zip(names, urls)))
        for name,probe in zip(names,probes):
            states[name]="degraded" if name == "model_api" and probe.value is MODEL_NOT_READY else probe.state
            if probe.latency_ms is not None and probe.value is not MODEL_NOT_READY:
                latency[name]=probe.latency_ms
            if name=="model_inventory" and probe.value is not None: models=active_models(probe.value)
        for kind,path in self.storage_paths.items():
            pending=self._storage_tasks.get(kind)
            if pending is None or pending.done():
                pending=asyncio.create_task(asyncio.to_thread(shutil.disk_usage,path))
                pending.add_done_callback(_retrieve_exception)
                self._storage_tasks[kind]=pending
            async def storage_result(): return await asyncio.shield(pending)
            probe=await bounded_probe(storage_result,timeout_s=self.timeout_s)
            states[kind]=probe.state
            if probe.value is not None: storage[kind]=probe.value.free
        partitions=[]
        for part in broker.value or []:
            completed_offset=None
            if db.value is not None:
                item=completed.get((part.topic,part.partition),{})
                if bound.get(part.topic)==part.topic_id and part.topic_id and item.get('cluster_generation',self.generation)==self.generation:
                    completed_offset=item.get('end_offset')
            partitions.append({'topic':part.topic,'partition':part.partition,'low':part.earliest,'high':part.latest,'completed':completed_offset})
        return Snapshot(now,spark,analytics,states,models,storage,latency,times,(self.group,self.generation),partitions)


def create_app(settings=None):
    from app.config import Settings
    from app.db import create_engine
    settings=settings or Settings()
    @asynccontextmanager
    async def lifespan(app):
        engine=create_engine(settings)
        collector=Collector(async_sessionmaker(engine,expire_on_commit=False),
            KafkaOffsets(settings.kafka_bootstrap_servers,settings.cluster_generation,timeout_s=settings.collector_timeout_seconds),
            group=settings.consumer_group,generation=settings.cluster_generation,checkpoint_generation=settings.checkpoint_generation,
            topics=[settings.raw_topic,settings.enriched_topic,settings.events_topic],sources=settings.collector_sources,
            freshness_s=settings.collector_freshness_seconds,timeout_s=settings.collector_timeout_seconds,
            probe_urls=settings.collector_probe_urls,model_inventory_url=settings.collector_model_inventory_url,
            storage_paths=settings.collector_storage_paths)
        app.state.snapshot=None
        async def run():
            while True:
                app.state.snapshot=await collector.collect()
                await asyncio.sleep(settings.collector_interval_seconds)
        task=asyncio.create_task(run())
        try: yield
        finally:
            task.cancel()
            try: await task
            except asyncio.CancelledError: pass
            await engine.dispose()
    app=FastAPI(title="Internal pipeline collector",lifespan=lifespan,docs_url=None,redoc_url=None,openapi_url=None)
    @app.get("/metrics",response_class=PlainTextResponse)
    async def metrics():
        return PlainTextResponse(render(getattr(app.state,"snapshot",None),freshness_s=settings.collector_freshness_seconds),
                                 media_type="text/plain; version=0.0.4")
    return app


if __name__=="__main__":
    import uvicorn
    # Loopback by default; Compose may explicitly select its private interface.
    from app.config import Settings
    settings=Settings()
    uvicorn.run(create_app(settings),host=settings.collector_host,port=settings.collector_port,access_log=False)
