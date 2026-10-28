"""Contract D, freshness and bounded exporter policy."""
from datetime import datetime, timedelta, timezone
import asyncio
import pytest


def test_contract_d():
    from app.domain.metrics import spark_backlog, ratio
    assert spark_backlog(0, 100, None, True).value is None
    assert spark_backlog(0, 100, 70, True).value == 30
    assert spark_backlog(50, 100, 40, True).reason == "retention_gap"
    assert spark_backlog(0, 100, 101, True).reason == "offset_generation_mismatch"
    assert spark_backlog(0, 100, 100, False).reason == "progress_unavailable"
    assert spark_backlog(0, 0, 0, True).value == 0
    assert ratio(0, 0) is None
    assert ratio(1, 2) == .5
    for args in [(-1, 2), (1, -1), (3, 2)]:
        with pytest.raises(ValueError, match="invalid cohort counts"):
            ratio(*args)


def test_generation_and_topic_recreation_fail_closed_even_with_overlapping_offsets():
    from app.domain.metrics import measured_backlog
    now = datetime.now(timezone.utc)
    kw = dict(earliest=0, latest=100, completed_end=70, observed_at=now, now=now,
              freshness_s=30, generation="one", expected_generation="one", topic_id="uuid-a", bound_topic_id="uuid-a")
    assert measured_backlog(**kw).value == 30
    assert measured_backlog(**dict(kw, topic_id="uuid-b")).reason == "offset_generation_mismatch"
    assert measured_backlog(**dict(kw, bound_topic_id=None)).reason == "topic_identity_unavailable"
    assert measured_backlog(**dict(kw, generation="two")).reason == "offset_generation_mismatch"
    assert measured_backlog(**dict(kw, observed_at=now-timedelta(seconds=31))).value is None
    assert measured_backlog(**dict(kw, observed_at=now+timedelta(seconds=1))).value is None


@pytest.mark.asyncio
async def test_probe_timeout_and_failure_are_unknown_without_zero_or_exception_leaks():
    from app.collector.health import bounded_probe
    async def blocked():
        await asyncio.sleep(5)
    async def failed():
        raise OSError("secret-url")
    for probe in (blocked, failed):
        result = await bounded_probe(probe, timeout_s=.02)
        assert result.state == "unknown" and result.value is None
        assert "secret" not in repr(result)


def test_exporter_omits_unknown_values_and_expires_stale_snapshot():
    from app.collector.exporter import Snapshot, render
    from app.domain.metrics import Backlog
    now = datetime.now(timezone.utc)
    snapshot = Snapshot(now, spark={"raw_news": Backlog(None, "progress_unavailable")},
                        analytics={"raw_news": Backlog(0, None)}, states={"source:configured": "idle"})
    output = render(snapshot, now=now, freshness_s=30)
    assert 'pipeline_analytics_lag{topic="raw_news"} 0' in output
    assert 'pipeline_spark_backlog{' not in output
    assert 'pipeline_state{component="source:configured",state="idle"} 1' in output
    expired = render(snapshot, now=now+timedelta(seconds=31), freshness_s=30)
    assert 'pipeline_analytics_lag{' not in expired
    assert 'pipeline_collector_fresh 0' in expired


def test_model_inventory_budget_never_exports_full_versions_or_accumulates_history():
    from app.collector.health import active_models
    from app.collector.exporter import Snapshot, render
    now = datetime.now(timezone.utc)
    for index in range(100):
        models = active_models({"models": [{"model_name": "sentiment", "model_version": str(index)*64,
                                           "loaded": True}, {"model_name": "article-url", "loaded": True}]})
        assert list(models) == ["sentiment"]
        output = render(Snapshot(now, models=models), now=now, freshness_s=30)
        assert 'pipeline_model_loaded{kind="sentiment"} 1' in output
        assert "version=" not in output and "article-url" not in output
    assert active_models({"models": [{}]*65}) == {}


@pytest.mark.asyncio
async def test_http_probe_bounds_json_body_and_rejects_redirects():
    import httpx
    from app.collector.health import http_document, bounded_probe
    async def oversized(request): return httpx.Response(200,content=b' ' * 65537)
    async def redirect(request): return httpx.Response(302,headers={"location":"https://external.invalid"})
    for handler in (oversized,redirect):
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            result=await bounded_probe(lambda:http_document("http://internal/ready",timeout_s=.1,client=client),timeout_s=.1)
            assert result.state=="unknown" and result.value is None


def test_unknown_partition_never_becomes_partial_topic_total():
    from app.domain.metrics import Backlog,total_backlog
    assert total_backlog([Backlog(0,None),Backlog(None,"retention_gap")])==Backlog(None,"retention_gap")
    assert total_backlog([Backlog(3,None),Backlog(5,None)]).value==8


@pytest.mark.asyncio
async def test_repeated_storage_timeout_never_accumulates_background_threads(monkeypatch):
    import threading
    from app.collector.main import Collector
    calls=[]; release=threading.Event()
    def blocked(path):
        calls.append(path); release.wait(1)
    monkeypatch.setattr("app.collector.main.shutil.disk_usage",blocked)
    class Broker:
        timeout_s=.02
        def snapshot(self,topics): return []
    collector=Collector(None,Broker(),group="g",generation="c",checkpoint_generation="checkpoint",topics=["raw"],
                        timeout_s=.02,storage_paths={"checkpoint_free":"/mounted"})
    async def database(): return [],None,None,[],0
    collector.read_database=database
    try:
        for _ in range(3):
            snapshot=await collector.collect()
            assert snapshot.states["checkpoint_free"]=="unknown"
            assert "checkpoint_free" not in snapshot.storage
        assert len(calls)==1
    finally:
        release.set()
        await asyncio.sleep(.02)
