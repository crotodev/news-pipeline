"""Named numeric series need collector evidence, not Prometheus evaluation time."""
from datetime import datetime, timedelta, timezone
import httpx
import pytest
from app.queries.prometheus import read_metrics

NOW=datetime(2026,10,28,12,tzinfo=timezone.utc)

def sample(name,value,**labels):
    return {"metric":{"__name__":name,**labels},"value":[NOW.timestamp(),str(value)]}

async def read(rows, name="spark_backlog", **kwargs):
    def handle(request):
        return httpx.Response(200,json={"status":"success","data":{"resultType":"vector","result":rows}})
    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        return await read_metrics("http://prometheus:9090",name,now=NOW,client=client,**kwargs)

@pytest.mark.asyncio
@pytest.mark.parametrize("name,metric",[("spark_backlog","pipeline_spark_backlog"),("analytics_lag","pipeline_analytics_lag"),("model_latency","pipeline_probe_latency_ms")])
async def test_named_zero_stays_unknown_after_collector_evidence_ages(name,metric):
    observed=NOW-timedelta(seconds=60)
    result=await read([sample(metric,0),sample("pipeline_collector_fresh",1),sample("pipeline_collector_observed_timestamp_seconds",observed.timestamp())],name)
    assert result.state=="stale" and result.observed_at==observed
    assert all(point.value is None for point in result.series)

@pytest.mark.asyncio
async def test_named_zero_without_collector_evidence_cannot_look_current():
    result=await read([sample("pipeline_spark_backlog",0)])
    assert result.state=="stale" and result.observed_at is None
    assert result.series[0].value is None

@pytest.mark.asyncio
async def test_observed_zero_with_fresh_complete_collector_is_retained():
    result=await read([sample("pipeline_spark_backlog",0,topic="raw_news"),sample("pipeline_collector_fresh",1),sample("pipeline_collector_observed_timestamp_seconds",NOW.timestamp())])
    assert result.state=="ok" and result.observed_at==NOW
    assert len(result.series)==1 and result.series[0].value==0

@pytest.mark.asyncio
async def test_named_offset_query_keeps_unknown_reason_without_inventing_zero():
    result=await read([sample("pipeline_offset_unavailable",1,stage="spark",topic="raw_news",reason="topic_identity_unavailable"),sample("pipeline_collector_fresh",1),sample("pipeline_collector_observed_timestamp_seconds",NOW.timestamp())])
    assert result.state=="unavailable" and result.reason=="topic_identity_unavailable"
    assert result.series[0].name=="pipeline_offset_unavailable"

@pytest.mark.asyncio
async def test_range_marks_each_stale_collector_interval_as_a_gap():
    start=NOW-timedelta(seconds=60)
    rows=[{"metric":{"__name__":name},"values":[[start.timestamp(),str(values[0])],[NOW.timestamp(),str(values[1])]]} for name,values in (
        ("pipeline_spark_backlog",[0,0]),("pipeline_collector_fresh",[1,1]),("pipeline_collector_observed_timestamp_seconds",[start.timestamp(),(NOW-timedelta(seconds=40)).timestamp()]))]
    result=await read(rows,start=start,end=NOW,step=30)
    assert [point.value for point in result.series]==[0,None]
    assert result.state=="insufficient-history"

@pytest.mark.asyncio
@pytest.mark.parametrize("kwargs",[{"start":NOW-timedelta(days=8),"end":NOW},{"start":NOW-timedelta(days=1),"end":NOW,"step":10},{"start":NOW,"end":NOW+timedelta(minutes=1)},{"start":NOW},{"step":9}])
async def test_named_range_bounds_are_enforced_before_any_request(kwargs):
    with pytest.raises(ValueError):
        await read_metrics("http://prometheus:9090","spark_backlog",now=NOW,**kwargs)


def test_public_metric_dto_requires_standard_response_metadata():
    from app.schemas.operations import MetricsView
    from pydantic import ValidationError
    with pytest.raises(ValidationError):MetricsView(state="unavailable")
    required={name for name,field in MetricsView.model_fields.items() if field.is_required()}
    assert {"request_id","as_of","observed_at","coverage","warnings"} <= required


@pytest.mark.asyncio
async def test_analytics_coverage_query_retains_bound_offsets_and_independent_times():
    rows = [sample("pipeline_collector_fresh", 1),
        sample("pipeline_collector_observed_timestamp_seconds", NOW.timestamp()),
        sample("pipeline_analytics_binding", 1, group_name="group", cluster_generation="generation"),
        sample("pipeline_analytics_lag", 0, topic="raw_news"),
        sample("pipeline_evidence_timestamp_seconds", NOW.timestamp(), stage="kafka"),
        sample("pipeline_evidence_timestamp_seconds", NOW.timestamp(), stage="analytics")]
    result = await read(rows, "alert_analytics_coverage")
    assert result.state == "ok"
    binding, = [point for point in result.series if point.name == "pipeline_analytics_binding"]
    assert binding.labels == {"group_name": "group", "cluster_generation": "generation"}
    assert {point.labels["stage"] for point in result.series if point.name == "pipeline_evidence_timestamp_seconds"} == {"analytics", "kafka"}
    stale = await read([*rows[:1], sample("pipeline_collector_observed_timestamp_seconds", (NOW-timedelta(seconds=60)).timestamp()), *rows[2:]], "alert_analytics_coverage")
    assert stale.state == "stale" and all(point.value is None for point in stale.series)


@pytest.mark.asyncio
async def test_storage_freshness_and_clock_belong_to_same_scrape_target():
    def controls(target, clock):
        return [sample("pipeline_collector_fresh", 1, instance=target),
                sample("pipeline_collector_observed_timestamp_seconds", clock.timestamp(), instance=target)]
    old = NOW - timedelta(hours=1)
    rows = [sample("pipeline_collector_process_cpu_seconds", 72, instance="old"),
            *controls("old", old), *controls("new", NOW)]
    result = await read(rows, "storage_status")
    assert result.state == "ok"
    assert result.series[0].value is None
    assert result.series[0]._observed_at == old
    cpu = sample("pipeline_collector_process_cpu_seconds", 72, instance="same")
    fresh, observed = controls("same", NOW)
    assert (await read([cpu, fresh, observed], "storage_status")).series[0].value == 72
    for duplicate in (fresh, observed):
        ambiguous = await read([cpu, fresh, observed, duplicate], "storage_status")
        assert ambiguous.series[0].value is None
