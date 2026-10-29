"""Authenticated operations evidence reads against isolated PostgreSQL."""
import json
import os
from datetime import datetime, timezone, timedelta
import pytest
import pytest_asyncio
from test_auth import auth_env, add_user, login
from test_event_projection import event

pytestmark = [pytest.mark.integration, pytest.mark.skipif(os.getenv("ANALYTICS_INTEGRATION") != "1", reason="isolated PostgreSQL required")]

@pytest_asyncio.fixture
async def ops_env(auth_env):
    from app.ingestion.projector import Projector
    from app.domain.normalization import Transport
    app, client, factory = auth_env
    await add_user(factory)
    await login(client)
    now = datetime.now(timezone.utc)
    values = [event("batch.failed", "failed", {"error_preview": "secret article body and password", "attempt": 1}),
        event("sink.completed", "kafka", {"sink": "kafka", "rows": 2, "duration_ms": 3, "attempt": 1}),
        event("sink.failed", "parquet", {"sink": "parquet", "error_preview": "secret article body and password", "error_code": "postgres://credential-secret", "attempt": 1}),
        event("crawl.started", "start", {"source": "alpha", "seed_count": 1, "expectations": {"expected_interval_s": 3600, "heartbeat_timeout_s": 30}}, batch=None),
        event("crawl.completed", "done", {"source": "alpha", "articles_extracted": 2, "pages_crawled": 1, "articles_emitted": 2, "duration_ms": 10, "request_status_families": {"2xx": 1}, "rejection_reasons": {"dropped": 0}}, batch=None)]
    async with factory() as session, session.begin():
        for i, value in enumerate(values):
            value["observed_at"] = (now-timedelta(seconds=120-i)).isoformat().replace("+00:00", "Z")
            outcome = await Projector(session).project(json.dumps(value).encode(), Transport("ops-test", "events", 0, i), kind="event", received_at=now)
            assert not outcome.quarantined
    return app, client, factory, now

@pytest.mark.asyncio
async def test_all_operations_require_read(auth_env):
    _, client, _ = auth_env
    for path in ("overview", "batches", "batches/gen1/7", "sources", "runs/run1", "events", "metrics/pipeline_status"):
        assert (await client.get("/api/v1/operations/"+path)).status_code == 401

@pytest.mark.asyncio
async def test_overview_keeps_failure_evidence_when_metrics_unavailable(ops_env):
    _, client, _, _ = ops_env
    response = await client.get("/api/v1/operations/overview")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["incidents_available"] is False
    assert body["metrics"]["state"] == "unavailable"
    assert body["failures"][0]["kind"] in ("batch.failed", "sink.failed")
    assert "secret article body" not in response.text
    assert any(stage["id"] == "spark" for stage in body["stages"])

@pytest.mark.asyncio
async def test_batch_sinks_and_expected_idle_sources(ops_env):
    _, client, _, _ = ops_env
    batch = (await client.get("/api/v1/operations/batches/gen1/7")).json()["item"]
    assert batch["status"] == "failed"
    assert {(s["sink"], s["status"]) for s in batch["sinks"]} == {("kafka", "completed"), ("parquet", "failed")}
    sources = (await client.get("/api/v1/operations/sources")).json()["items"]
    assert sources[0]["state"] == "idle"
    assert sources[0]["status"] == "completed"
    assert sources[0]["expectations"]["expected_interval_s"] == 3600
    assert sources[0]["last_activity_at"] != sources[0]["expectations"]
    run = (await client.get("/api/v1/operations/runs/run1")).json()["item"]
    assert run["status"] == "completed" and run["finished_at"]
    assert run["counters"]["pages_crawled"] == 1
    assert run["counters"]["seed_count"] == 1
    assert run["counters"]["request_status_families"] == {"2xx": 1}
    assert run["counters"]["rejection_reasons"] == {"dropped": 0}

@pytest.mark.asyncio
async def test_event_cursor_is_bound_to_filters_and_preview_is_safe(ops_env, caplog):
    _, client, _, _ = ops_env
    first = (await client.get("/api/v1/operations/events?limit=2")).json()
    assert len(first["items"]) == 2 and first["next_cursor"]
    second = (await client.get("/api/v1/operations/events", params={"limit": 2, "cursor": first["next_cursor"]})).json()
    assert not ({v["event_id"] for v in first["items"]} & {v["event_id"] for v in second["items"]})
    assert (await client.get("/api/v1/operations/events", params={"q": "sink", "cursor": first["next_cursor"]})).status_code == 422
    assert "secret article body" not in json.dumps(first)+json.dumps(second)+caplog.text
    assert all(len(v["message_preview"]) <= 240 for v in first["items"])

@pytest.mark.asyncio
async def test_named_metrics_reject_arbitrary_queries_and_bounds(ops_env):
    _, client, _, now = ops_env
    assert (await client.get("/api/v1/operations/metrics/arbitrary")).status_code == 422
    assert (await client.get("/api/v1/operations/metrics/spark_backlog?query=up" )).status_code == 422
    assert (await client.get("/api/v1/operations/metrics/spark_backlog?step=0")).status_code == 422
    from app.queries.prometheus import read_metrics
    import httpx
    def handler(request):
        return httpx.Response(200, json={"status":"success", "data":{"resultType":"vector", "result":[
          {"metric":{"__name__":"pipeline_collector_observed_timestamp_seconds"},"value":[now.timestamp(),str((now-timedelta(minutes=2)).timestamp())]},
          {"metric":{"__name__":"pipeline_collector_fresh"},"value":[now.timestamp(),"0"]},
          {"metric":{"__name__":"pipeline_spark_backlog","topic":"raw_news"},"value":[now.timestamp(),"0"]}]}})
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        result = await read_metrics("http://prometheus:9090", "pipeline_status", now=now, client=http)
    assert result.state == "stale" and result.observed_at == now-timedelta(minutes=2)
    assert all(p.value is None for p in result.series)

@pytest.mark.asyncio
async def test_overview_uses_actual_collector_component_names_and_preserves_reasons(ops_env, monkeypatch):
    app, client, _, now = ops_env
    from app.schemas.operations import MetricsView, MetricPoint
    async def read(*args, **kwargs):
        def point(name, value, **labels): return MetricPoint(name=name,value=value,labels=labels,timestamp=now)
        return MetricsView(state="ok", observed_at=now, series=[
            point("pipeline_state",1,component="streamer",state="running"),
            point("pipeline_state",1,component="database",state="healthy"),
            point("pipeline_state",1,component="source:alpha",state="idle"),
            point("pipeline_state",1,component="model_api",state="unknown"),
            point("pipeline_spark_backlog",0,topic="raw_news"),
            point("pipeline_offset_unavailable",1,topic="raw_news",stage="spark",reason="topic_identity_unavailable")])
    monkeypatch.setattr("app.api.operations_read.read_metrics",read)
    body=(await client.get("/api/v1/operations/overview")).json()
    states={item["id"]:item["state"] for item in body["stages"]}
    assert states["spark"] == "running" and states["analytics"] == "healthy" and states["sources"] == "idle"
    assert states["model_api"] == "unknown" and body["backlog"] is None
    assert body["metrics"]["series"][-1]["labels"]["reason"] == "topic_identity_unavailable"

@pytest.mark.asyncio
async def test_bounded_batch_and_source_pagination(ops_env):
    _, client, _, _ = ops_env
    for path in ("batches", "sources"):
        response=await client.get("/api/v1/operations/"+path,params={"limit":1})
        assert response.status_code==200, response.text
        assert len(response.json()["items"])==1

@pytest.mark.asyncio
async def test_batch_and_source_windows_use_observed_evidence_not_database_update_time(ops_env):
    _, client, _, now = ops_env
    # These events were observed two minutes ago, but ingested just now.
    params={"from":(now-timedelta(seconds=60)).isoformat(),"to":(now+timedelta(seconds=1)).isoformat()}
    for path in ("batches","sources"):
        response=await client.get("/api/v1/operations/"+path,params=params)
        assert response.status_code==200,response.text
        assert response.json()["items"]==[]

@pytest.mark.asyncio
async def test_prometheus_millisecond_rounding_does_not_stale_a_fresh_collector():
    from app.queries.prometheus import read_metrics
    import httpx
    now=datetime.now(timezone.utc).replace(microsecond=999999)
    rounded=now.timestamp()+0.001
    def handler(request):
        return httpx.Response(200,json={"status":"success","data":{"resultType":"vector","result":[
            {"metric":{"__name__":"pipeline_collector_fresh"},"value":[rounded,"1"]},
            {"metric":{"__name__":"pipeline_collector_observed_timestamp_seconds"},"value":[rounded,str(now.timestamp())]},
            {"metric":{"__name__":"pipeline_state","component":"database","state":"healthy"},"value":[rounded,"1"]}]}})
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        result=await read_metrics("http://prometheus:9090","pipeline_status",now=now,client=http)
    assert result.state=="ok"
    assert result.series[-1].value==1

@pytest.mark.asyncio
@pytest.mark.parametrize("age",[31,-1])
async def test_genuinely_stale_or_future_collector_still_has_null_numeric_values(age):
    from app.queries.prometheus import read_metrics
    import httpx
    now=datetime.now(timezone.utc)
    def handler(request):
        return httpx.Response(200,json={"status":"success","data":{"resultType":"vector","result":[
            {"metric":{"__name__":"pipeline_collector_fresh"},"value":[now.timestamp(),"1"]},
            {"metric":{"__name__":"pipeline_collector_observed_timestamp_seconds"},"value":[now.timestamp(),str((now-timedelta(seconds=age)).timestamp())]},
            {"metric":{"__name__":"pipeline_spark_backlog","topic":"raw_news"},"value":[now.timestamp(),"0"]}]}})
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        result=await read_metrics("http://prometheus:9090","pipeline_status",now=now,client=http)
    assert result.state=="stale" and all(point.value is None for point in result.series)

@pytest.mark.asyncio
async def test_sink_error_metadata_cannot_leak_unrecognized_raw_detail(ops_env):
    _,client,_,_=ops_env
    response=await client.get("/api/v1/operations/batches/gen1/7")
    assert response.status_code==200
    assert "credential-secret" not in response.text
    assert "secret article body" not in response.text
    assert response.json()["item"]["sinks"][1]["status"]=="failed"

@pytest.mark.asyncio
async def test_operational_window_end_is_exclusive_as_labeled_in_shell(ops_env):
    _,client,_,now=ops_env
    response=await client.get("/api/v1/operations/events",params={"from":(now-timedelta(seconds=121)).isoformat(),"to":(now-timedelta(seconds=116)).isoformat()})
    assert response.status_code==200
    assert "done" not in {item["event_id"] for item in response.json()["items"]}
