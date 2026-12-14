"""Behavioral fixed-query regression against the real isolated Prometheus scrape.

Requires the Task24 fixture collector/Prometheus and local model. No mocked series.
Run with ANALYTICS_LIVE_PROMETHEUS=1 in compose.analytics-alerts-test.yml.
"""
import os
from datetime import datetime, timedelta, timezone
import httpx
import pytest
from app.queries.prometheus import CATALOG, read_metrics

pytestmark = pytest.mark.skipif(os.getenv("ANALYTICS_LIVE_PROMETHEUS") != "1", reason="requires isolated live Prometheus scrape")

@pytest.mark.asyncio
@pytest.mark.parametrize("name", tuple(name for name in CATALOG if name != "model_serving"))
@pytest.mark.parametrize("historical", (False, True))
async def test_fixed_queries_retain_same_label_controls_in_real_prometheus(name, historical):
    now = datetime.now(timezone.utc)
    window = {"start": now - timedelta(seconds=60), "end": now, "step": 30} if historical else {}
    params = {"query": CATALOG[name]}
    params.update({"start": window["start"].timestamp(), "end": now.timestamp(), "step": 30} if historical else {"time": now.timestamp()})
    url = "http://prometheus:9090"
    async with httpx.AsyncClient() as client:
        response = await client.get(url + "/api/v1/" + ("query_range" if historical else "query"), params=params)
        response.raise_for_status()
        rows = response.json()["data"]["result"]
        controls = {row["metric"]["__name__"]: row for row in rows if row["metric"]["__name__"].startswith("pipeline_collector_")}
        assert {"pipeline_collector_fresh", "pipeline_collector_observed_timestamp_seconds"} <= controls.keys(), response.text
        # They intentionally share all labels except metric name; PromQL's default
        # vector `or` matching must not erase the independent observation clock.
        labels = [{k: v for k, v in row["metric"].items() if k != "__name__"} for row in controls.values()]
        assert labels[0] == labels[1]
        observation = await read_metrics(url, name, now=now, client=client, **window)
    assert observation.observed_at is not None
    assert observation.state not in {"stale", "disconnected", "empty"}, observation
    if name == "alert_model_availability":
        states = [point for point in observation.series if point.name == "pipeline_state" and point.labels.get("component") == "model_api" and point.value == 1]
        assert states and states[-1].labels["state"] == "healthy"
