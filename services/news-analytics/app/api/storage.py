"""Bounded collector observations and unavailable backup evidence."""
from datetime import datetime, timezone
from hashlib import sha256
import json
from typing import Literal
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from app.api.exports import released_actor
from app.api.problems import Problem
from app.api.reports import PageLimit, PageCursor
from app.queries.cursors import CursorCodec, InvalidCursor
from app.queries.prometheus import read_metrics

router = APIRouter(prefix="/api/v1")
INVENTORY = {
    "backup": ("Latest verified backup", None, None, "No backup verification evidence is connected."),
    "checkpoint_free": ("Checkpoint storage", "pipeline_storage_bytes", "bytes free", "Configure the checkpoint mount in ANALYTICS_COLLECTOR_STORAGE_PATHS."),
    "collector_cpu": ("Collector process CPU", "pipeline_collector_process_cpu_seconds", "CPU seconds", "Connect the collector to Prometheus."),
    "collector_memory": ("Collector process memory", "pipeline_collector_process_resident_bytes", "resident bytes", "Resident memory is unavailable on this collector platform."),
    "database": ("Analytics database", "pipeline_storage_bytes", "bytes used", "Check the collector database connection."),
    "host": ("Host and container resources", None, None, "Host-wide resource telemetry is unavailable."),
    "parquet_free": ("Parquet archive", "pipeline_storage_bytes", "bytes free", "Configure the archive mount in ANALYTICS_COLLECTOR_STORAGE_PATHS."),
}


class StorageItem(BaseModel):
    id: str
    name: str
    state: str
    value: float | None
    unit: str | None
    reachability: str | None
    observed_at: datetime | None
    detail: str | None


class StoragePage(BaseModel):
    request_id: str
    as_of: datetime
    items: list[StorageItem]
    next_cursor: str | None
    refresh_required: bool


@router.get("/storage", response_model=StoragePage)
async def storage(request: Request, limit: PageLimit=50, cursor: PageCursor=None, actor=Depends(released_actor("read"))):
    settings = request.app.state.settings
    codec = CursorCodec(settings.session_secret.get_secret_value(), settings.cursor_ttl_seconds)
    scope = f"storage-v1:{actor.id}:{actor.role}:{limit}"
    try:
        previous = codec.decode(cursor, filter_hash=scope, sort="id") if cursor else None
    except InvalidCursor:
        raise Problem(422, "invalid_cursor", "Invalid storage page") from None
    metrics = await read_metrics(settings.prometheus_url, "storage_status")
    items = []
    for ident, (name, metric, unit, guidance) in INVENTORY.items():
        readings = [p for p in metrics.series if metric and p.name == metric
                    and (metric != "pipeline_storage_bytes" or p.labels.get("storage") == ident)]
        states = [p for p in metrics.series if p.name == "pipeline_state"
                  and p.labels.get("component") == ident]
        evidence = readings + states
        targets = {p._scrape_target for p in evidence}
        singular = len(targets) == 1 and len(readings) <= 1 and len(states) <= 1
        value = readings[0].value if singular and readings and metrics.state == "ok" else None
        reachability = (states[0].labels.get("state") if singular and states
                        and states[0].value == 1 and metrics.state == "ok" else None)
        clocks = {p._observed_at for p in evidence}
        observed = clocks.pop() if singular and len(clocks) == 1 else None
        state = "ok" if value is not None else metrics.state if metric and metrics.state != "ok" else "unavailable"
        items.append(StorageItem(id=ident, name=name, state=state, unit=unit, value=value,
            reachability=reachability, observed_at=observed, detail=None if value is not None else guidance))
    watermark = sha256(json.dumps([i.model_dump(mode="json") for i in items], sort_keys=True).encode()).hexdigest()
    rest = [i for i in items if not previous or i.id > previous["last"][1]]
    page = rest[:limit]
    origin = previous["watermark"] if previous else watermark
    next_cursor = codec.encode(filter_hash=scope, sort="id", last=[None, page[-1].id], watermark=origin,
                               window=[None, None]) if len(rest) > limit else None
    return StoragePage(request_id=request.state.request_id, as_of=datetime.now(timezone.utc),
                       items=page, next_cursor=next_cursor, refresh_required=origin != watermark)
