"""Authenticated operations evidence reads against isolated PostgreSQL."""
import json
import os
from datetime import datetime, timezone, timedelta
import pytest
import pytest_asyncio
from test_auth import auth_env, add_user, login
from test_event_projection import event
from app.queries.operations import encode_batch_id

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
    for path in ("overview", "streaming", "batches/batch_v1_WyJnZW4xIiw3XQ", "sources", "runs/run1", "events", "operations/metrics/pipeline_status"):
        assert (await client.get("/api/v1/"+path)).status_code == 401

@pytest.mark.asyncio
async def test_overview_keeps_failure_evidence_when_metrics_unavailable(ops_env):
    _, client, _, _ = ops_env
    response = await client.get("/api/v1/overview")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["incidents_available"] is True
    assert body["metrics"]["state"] == "unavailable"
    assert body["failures"][0]["kind"] in ("batch.failed", "sink.failed")
    assert "secret article body" not in response.text
    assert any(stage["id"] == "spark" for stage in body["stages"])

@pytest.mark.asyncio
async def test_batch_sinks_and_expected_idle_sources(ops_env):
    _, client, _, _ = ops_env
    batch = (await client.get("/api/v1/batches/batch_v1_WyJnZW4xIiw3XQ")).json()["item"]
    assert batch["status"] == "failed"
    assert {(s["sink"], s["status"]) for s in batch["sinks"]} == {("kafka", "completed"), ("parquet", "failed")}
    sources = (await client.get("/api/v1/sources")).json()["items"]
    assert sources[0]["state"] == "idle"
    assert sources[0]["status"] == "completed"
    assert sources[0]["expectations"]["expected_interval_s"] == 3600
    assert sources[0]["last_activity_at"] != sources[0]["expectations"]
    run = (await client.get("/api/v1/runs/run1")).json()["item"]
    assert run["status"] == "completed" and run["finished_at"]
    assert run["counters"]["pages_crawled"] == 1
    assert run["counters"]["seed_count"] == 1
    assert run["counters"]["request_status_families"] == {"2xx": 1}
    assert run["counters"]["rejection_reasons"] == {"dropped": 0}

@pytest.mark.asyncio
async def test_event_cursor_is_bound_to_filters_and_preview_is_safe(ops_env, caplog):
    _, client, _, _ = ops_env
    first = (await client.get("/api/v1/events?limit=2")).json()
    assert len(first["items"]) == 2 and first["next_cursor"]
    second = (await client.get("/api/v1/events", params={"limit": 2, "cursor": first["next_cursor"]})).json()
    assert not ({v["event_id"] for v in first["items"]} & {v["event_id"] for v in second["items"]})
    assert (await client.get("/api/v1/events", params={"q": "sink", "cursor": first["next_cursor"]})).status_code == 422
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
    from app.schemas.operations import MetricObservation, MetricPoint
    async def read(*args, **kwargs):
        def point(name, value, **labels): return MetricPoint(name=name,value=value,labels=labels,timestamp=now)
        return MetricObservation(state="ok", observed_at=now, series=[
            point("pipeline_state",1,component="streamer",state="running"),
            point("pipeline_state",1,component="database",state="healthy"),
            point("pipeline_state",1,component="source:alpha",state="idle"),
            point("pipeline_state",1,component="model_api",state="unknown"),
            point("pipeline_spark_backlog",0,topic="raw_news"),
            point("pipeline_offset_unavailable",1,topic="raw_news",stage="spark",reason="topic_identity_unavailable")])
    monkeypatch.setattr("app.api.operations_read.read_metrics",read)
    body=(await client.get("/api/v1/overview")).json()
    states={item["id"]:item["state"] for item in body["stages"]}
    assert states["spark"] == "running" and states["analytics"] == "healthy" and states["sources"] == "idle"
    assert states["model_api"] == "unknown" and body["backlog"] is None
    assert body["metrics"]["series"][-1]["labels"]["reason"] == "topic_identity_unavailable"

@pytest.mark.asyncio
async def test_bounded_batch_and_source_pagination(ops_env):
    _, client, _, _ = ops_env
    for path in ("streaming", "sources"):
        response=await client.get("/api/v1/"+path,params={"limit":1})
        assert response.status_code==200, response.text
        assert len(response.json()["items"])==1

@pytest.mark.asyncio
async def test_batch_and_source_windows_use_observed_evidence_not_database_update_time(ops_env):
    _, client, _, now = ops_env
    # These events were observed two minutes ago, but ingested just now.
    params={"from":(now-timedelta(seconds=60)).isoformat(),"to":(now+timedelta(seconds=1)).isoformat()}
    for path in ("streaming","sources"):
        response=await client.get("/api/v1/"+path,params=params)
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
    response=await client.get("/api/v1/batches/batch_v1_WyJnZW4xIiw3XQ")
    assert response.status_code==200
    assert "credential-secret" not in response.text
    assert "secret article body" not in response.text
    assert response.json()["item"]["sinks"][1]["status"]=="failed"

@pytest.mark.asyncio
async def test_operational_window_end_is_exclusive_as_labeled_in_shell(ops_env):
    _,client,_,now=ops_env
    response=await client.get("/api/v1/events",params={"from":(now-timedelta(seconds=121)).isoformat(),"to":(now-timedelta(seconds=116)).isoformat()})
    assert response.status_code==200
    assert "done" not in {item["event_id"] for item in response.json()["items"]}

# Task14 review fix1: mutable pages, independent clocks, envelope and canonical routes.
async def project_review_events(factory, values, now):
    from app.ingestion.projector import Projector
    from app.domain.normalization import Transport
    async with factory() as session, session.begin():
        for index,value in enumerate(values):
            result=await Projector(session).project(json.dumps(value).encode(),Transport("ops-review", "events",0,int(value["payload"].get("test_offset",100+index))),kind="event",received_at=now)
            assert not result.quarantined

@pytest.mark.asyncio
@pytest.mark.parametrize("grain",["batches","sources"])
async def test_mutable_pages_signal_replaced_rows_between_requests(ops_env, grain):
    _,client,factory,now=ops_env
    newer=event("batch.started","review-new-batch",{"input_rows":1,"attempt":1,"test_offset":100},batch=8,observed=(now-timedelta(seconds=90)).isoformat().replace("+00:00","Z"))
    source=event("crawl.started","review-new-run",{"source":"alpha","seed_count":1,"test_offset":101},batch=None,observed=(now-timedelta(seconds=90)).isoformat().replace("+00:00","Z"));source["run_id"]="run2"
    await project_review_events(factory,[newer,source],now)
    params={"limit":1,"from":(now-timedelta(days=1)).isoformat(),"to":(now+timedelta(seconds=1)).isoformat()}
    first=(await client.get("/api/v1/"+("streaming" if grain=="batches" else grain),params=params)).json()
    assert first["next_cursor"]
    if grain=="batches":
        update=event("batch.completed","review-update-batch",{"input_rows":2,"output_rows":2,"duration_ms":1,"attempt":2,"test_offset":102},observed=(now-timedelta(seconds=10)).isoformat().replace("+00:00","Z"))
    else:
        update=event("crawl.completed","review-update-run",{"source":"alpha","pages_crawled":2,"articles_emitted":3,"duration_ms":1,"sequence":2,"test_offset":103},batch=None,observed=(now-timedelta(seconds=10)).isoformat().replace("+00:00","Z"))
    await project_review_events(factory,[update],now)
    second=(await client.get("/api/v1/"+("streaming" if grain=="batches" else grain),params={**params,"cursor":first["next_cursor"]})).json()
    assert second.get("refresh_required") is True
    assert "dataset_changed" in second["warnings"]
    assert second["watermark"] != first["watermark"]
    refreshed=(await client.get("/api/v1/"+("streaming" if grain=="batches" else grain),params=params)).json()
    assert refreshed["refresh_required"] is False
    assert (refreshed["items"][0]["batch_id"]==7) if grain=="batches" else (refreshed["items"][0]["run_id"]=="run1")

@pytest.mark.asyncio
@pytest.mark.parametrize("progress_only",[False,True])
async def test_batch_observed_clock_includes_newer_and_progress_only_evidence(ops_env,progress_only):
    _,client,factory,now=ops_env
    batch=9 if progress_only else 7
    value=event("stream.progress","review-progress",{"sequence":2,"input_rows":5,"processed_rows_per_second":1,"completed_offsets":[],"test_offset":110},batch=batch,observed=(now-timedelta(seconds=10)).isoformat().replace("+00:00","Z"))
    await project_review_events(factory,[value],now)
    listed=(await client.get("/api/v1/streaming",params={"batch_id":batch})).json()
    detail=(await client.get(f"/api/v1/batches/{encode_batch_id('gen1',batch)}")).json()
    expected=datetime.fromisoformat(value["observed_at"].replace("Z","+00:00"))
    for envelope in (listed,detail):
        assert datetime.fromisoformat(envelope["observed_at"].replace("Z","+00:00"))==expected
    assert listed["items"][0]["observed_at"]==detail["item"]["observed_at"]

@pytest.mark.asyncio
async def test_all_dataset_and_metric_envelopes_have_required_metadata(ops_env):
    _,client,_,_=ops_env
    for path in ("overview","streaming","sources","events","runs/run1","batches/batch_v1_WyJnZW4xIiw3XQ","operations/metrics/pipeline_status"):
        response=await client.get("/api/v1/"+path)
        assert response.status_code==200,response.text
        body=response.json()
        assert {"request_id","as_of","observed_at","coverage","warnings"} <= body.keys(), path
        assert body["request_id"]==response.headers["X-Request-ID"]
        assert body["coverage"]["status"] in ("unknown","partial")
        assert body["warnings"]

@pytest.mark.asyncio
async def test_canonical_contract_routes_and_opaque_batch_identity(ops_env):
    _,client,factory,now=ops_env
    for path in ("overview","sources","streaming","events","runs/run1"):
        response=await client.get("/api/v1/"+path)
        assert response.status_code==200,response.text
    listed=(await client.get("/api/v1/streaming")).json()
    identifier=listed["items"][0]["id"]
    response=await client.get("/api/v1/batches/"+identifier)
    assert response.status_code==200 and response.json()["item"]["batch_id"]==7
    value=event("batch.started","review-other-generation",{"input_rows":1,"attempt":1,"test_offset":120},observed=(now-timedelta(seconds=5)).isoformat().replace("+00:00","Z"));value["checkpoint_generation"]="other-gen"
    await project_review_events(factory,[value],now)
    rows=(await client.get("/api/v1/streaming")).json()["items"]
    assert len({item["id"] for item in rows})==2
    for item in rows:
        detail=(await client.get("/api/v1/batches/"+item["id"])).json()["item"]
        assert detail["checkpoint_generation"]==item["checkpoint_generation"]
    assert (await client.get("/api/v1/batches/not-a-versioned-id")).status_code==422
    # A separate anonymous HTTP client avoids sharing the authenticated cookie jar.
    import httpx
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=ops_env[0]),base_url="http://testserver") as anonymous:
        for path in ("overview","sources","streaming","events","runs/run1","batches/"+identifier):
            assert (await anonymous.get("/api/v1/"+path)).status_code==401

@pytest.mark.asyncio
@pytest.mark.parametrize("grain",["batches","sources"])
async def test_mutable_version_detects_a_transaction_that_commits_after_first_page(ops_env,grain):
    from sqlalchemy import update
    from app.models import operations as tables
    _,client,factory,now=ops_env
    table=tables.stream_batches if grain=="batches" else tables.crawl_runs
    route="/api/v1/streaming" if grain=="batches" else "/api/v1/sources"
    newer=event("batch.started","review-before-late",{"input_rows":1,"attempt":1,"test_offset":130},batch=8,observed=(now-timedelta(seconds=90)).isoformat().replace("+00:00","Z")) if grain=="batches" else event("crawl.started","review-before-late",{"source":"alpha","seed_count":1,"test_offset":130},batch=None,observed=(now-timedelta(seconds=90)).isoformat().replace("+00:00","Z"))
    if grain=="sources":newer["run_id"]="run2"
    await project_review_events(factory,[newer],now)
    params={"limit":1,"from":(now-timedelta(days=1)).isoformat(),"to":(now+timedelta(seconds=1)).isoformat()}
    async with factory() as writer:
        async with writer.begin():
            key=table.c.batch_id==7 if grain=="batches" else table.c.run_id=="run1"
            # Hold an allocated write transaction before page1; its old timestamp
            # cannot increase any max(updated_at) after the delayed commit.
            await writer.execute(update(table).where(key).values(updated_at=now-timedelta(days=2)))
            first=(await client.get(route,params=params)).json()
            assert first["next_cursor"] and first["refresh_required"] is False
        second=(await client.get(route,params={**params,"cursor":first["next_cursor"]})).json()
        assert second["refresh_required"] is True
        assert "dataset_changed" in second["warnings"]

@pytest.mark.asyncio
@pytest.mark.parametrize("state",["stale","disconnected"])
async def test_named_metric_failure_envelope_retains_request_and_coverage(ops_env,monkeypatch,state):
    from app.schemas.operations import MetricObservation
    async def read(*args,**kwargs):return MetricObservation(state=state,reason="collector_stale" if state=="stale" else "prometheus_unreachable")
    monkeypatch.setattr("app.api.operations_read.read_metrics",read)
    _,client,_,_=ops_env
    response=await client.get("/api/v1/operations/metrics/pipeline_status")
    body=response.json()
    assert response.status_code==200 and body["request_id"]==response.headers["X-Request-ID"]
    assert body["as_of"] and body["observed_at"] is None
    assert body["coverage"]["status"]=="unknown" and body["warnings"]==["metrics_"+state]


@pytest.mark.asyncio
async def test_directory_includes_configured_idle_and_observed_comparison(ops_env):
    app,client,_,_=ops_env
    app.state.settings.collector_sources=['never-ran']
    response=await client.get('/api/v1/sources/directory')
    assert response.status_code==200,response.text
    rows={item['source_id']:item for item in response.json()['items']}
    assert rows['never-ran']['configured'] and rows['never-ran']['latest_run'] is None
    assert rows['alpha']['latest_run']['state']=='idle'
    body=(await client.get('/api/v1/overview')).json()
    assert body['comparison']['comparison_state']=='insufficient_prior_history'
    assert body['comparison']['last_successful_delivery'] is not None
    events=(await client.get('/api/v1/events')).json()['items']
    assert all('article_event_id' in event for event in events)
    assert any('sink=kafka' in event['message_preview'] for event in events)
