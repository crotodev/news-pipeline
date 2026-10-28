"""Dependency observations carry explicit unknown states and no exception details."""
import asyncio
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import time
import httpx


@dataclass(frozen=True)
class Observation:
    state: str
    value: object | None = None
    observed_at: datetime | None = None
    latency_ms: float | None = None


async def bounded_probe(probe, *, timeout_s):
    started=time.monotonic()
    try:
        async with asyncio.timeout(timeout_s):
            value=await probe()
        return Observation("healthy",value,datetime.now(timezone.utc),(time.monotonic()-started)*1000)
    except Exception:
        return Observation("unknown",observed_at=datetime.now(timezone.utc))


def active_models(payload):
    entries=payload.get("models") if isinstance(payload,dict) else None
    if not isinstance(entries,list) or len(entries)>64: return {}
    result={}
    for entry in entries:
        if not isinstance(entry,dict): continue
        kind=entry.get("model_name")
        if kind in {"sentiment","topic"} and type(entry.get("loaded")) is bool:
            result[kind]=entry["loaded"]
    return result


async def http_document(url, *, timeout_s, client=None):
    """Internal configured URL only; no redirects, <=64KiB uncompressed response."""
    async def read(session):
        async with session.stream("GET",str(url),follow_redirects=False,headers={"Accept-Encoding":"identity"}) as response:
            response.raise_for_status()
            if response.headers.get("content-encoding","identity")!="identity":
                raise ValueError("unsupported_probe_encoding")
            body=bytearray()
            async for chunk in response.aiter_bytes():
                body.extend(chunk)
                if len(body)>65536: raise ValueError("probe_payload_budget")
            return json.loads(body)
    if client is not None: return await read(client)
    async with httpx.AsyncClient(timeout=timeout_s,trust_env=False) as session:
        return await read(session)


def source_state(row, *, now, freshness_s):
    if row is None: return "unknown"
    if row["status"]=="completed": return "idle"
    if row["status"]=="failed": return "degraded"
    observed=row["last_heartbeat"]
    if observed is None: return "unknown"
    if not 0 <= (now-observed).total_seconds() <= freshness_s: return "stale"
    return "running" if row["status"]=="running" else "unknown"
