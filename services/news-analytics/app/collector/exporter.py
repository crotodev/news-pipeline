"""Prometheus text with fixed dimensions; unknown and stale samples are omitted."""
from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
import math
import time
from app.domain.metrics import Backlog

STARTED=time.time()
STATES={"healthy","running","idle","degraded","stopping","stale","unknown"}
REASONS={"progress_unavailable","retention_gap","offset_generation_mismatch","topic_identity_unavailable",
         "offsets_unavailable","database_unavailable","kafka_unavailable","coverage_gap"}


@dataclass(frozen=True)
class Snapshot:
    observed_at: datetime
    spark: dict[str,Backlog]=field(default_factory=dict)
    analytics: dict[str,Backlog]=field(default_factory=dict)
    states: dict[str,str]=field(default_factory=dict)
    models: dict[str,bool]=field(default_factory=dict)
    storage: dict[str,int]=field(default_factory=dict)
    latency: dict[str,float]=field(default_factory=dict)
    evidence_times: dict[str,datetime]=field(default_factory=dict)
    analytics_binding: tuple[str,str] | None = None
    partitions: list[dict] = field(default_factory=list)


def render(snapshot, *, now=None, freshness_s=30):
    now=now or datetime.now(timezone.utc)
    fresh=snapshot is not None and 0 <= (now-snapshot.observed_at).total_seconds() <= freshness_s
    lines=[]
    def sample(name,value,**labels):
        if value is None or not isinstance(value,(int,float)) or not math.isfinite(value): return
        suffix="{"+",".join(k+"="+json.dumps(v) for k,v in labels.items())+"}" if labels else ""
        lines.append(name+suffix+" "+str(int(value) if type(value) is bool else value))
    sample("pipeline_collector_fresh",int(fresh))
    sample("pipeline_collector_process_start_time_seconds",STARTED)
    sample("pipeline_collector_process_cpu_seconds",time.process_time())
    # Linux exposes current process RSS without privileged host/container access.
    try:
        import os
        with open("/proc/self/statm", encoding="ascii") as status:
            pages = int(status.read(128).split()[1])
        sample("pipeline_collector_process_resident_bytes", pages * os.sysconf("SC_PAGE_SIZE"))
    except (OSError, ValueError, IndexError, AttributeError):
        pass
    if snapshot:
        sample("pipeline_collector_observed_timestamp_seconds",snapshot.observed_at.timestamp())
    if fresh:
        if snapshot.analytics_binding:
            group, generation = snapshot.analytics_binding
            sample("pipeline_analytics_binding", 1, group_name=group, cluster_generation=generation)
        for part in snapshot.partitions:
            for field in ('low','high','completed'):
                sample('pipeline_partition_'+field,part.get(field),topic=part['topic'],partition=str(part['partition']))
        for stage,values in (("spark",snapshot.spark),("analytics",snapshot.analytics)):
            for topic,value in values.items():
                sample("pipeline_"+("spark_backlog" if stage=="spark" else "analytics_lag"),value.value,topic=topic)
                if value.reason in REASONS: sample("pipeline_offset_unavailable",1,stage=stage,topic=topic,reason=value.reason)
        for component,state in snapshot.states.items():
            sample("pipeline_state",1,component=component,state=state if state in STATES else "unknown")
        for kind,loaded in snapshot.models.items():
            if kind in {"sentiment","topic"}: sample("pipeline_model_loaded",int(loaded),kind=kind)
        for kind,value in snapshot.storage.items():
            if kind in {"database","checkpoint_free","parquet_free"}: sample("pipeline_storage_bytes",value,storage=kind)
        for service,value in snapshot.latency.items():
            sample("pipeline_probe_latency_ms",value,service=service)
        for stage,at in snapshot.evidence_times.items():
            if stage in {"spark","analytics","kafka"}: sample("pipeline_evidence_timestamp_seconds",at.timestamp(),stage=stage)
    return "\n".join(lines)+"\n"
