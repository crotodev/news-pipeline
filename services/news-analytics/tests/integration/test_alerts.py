"""PostgreSQL-backed alert contract, jobs, and authenticated incident actions."""
import asyncio
import os
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

from test_auth import add_user, auth_env, login

pytestmark = [pytest.mark.integration, pytest.mark.skipif(
    os.getenv("ANALYTICS_INTEGRATION") != "1", reason="requires isolated PostgreSQL")]

RULE = {
    "title": "Model API down",
    "signal": {"kind": "operational", "metric": "model_availability"},
    "direction": "below", "threshold": 1, "recovery_threshold": 1,
    "persistence_seconds": 0, "minimum_samples": 1, "no_data_policy": "hold",
}


async def actor(client, factory, ident="admin", role="admin"):
    await add_user(factory, id=ident, role=role)
    response = await login(client, ident + "@example.test")
    assert response.status_code == 200, response.text
    client.headers["X-CSRF-Token"] = response.json()["csrf_token"]


@pytest.mark.asyncio
async def test_fenced_concurrent_tick_creates_one_frozen_incident(auth_env, monkeypatch):
    from app.jobs.alerts import enqueue_due
    from app.jobs.runtime import registry
    from app.jobs.store import JobStore
    from app.jobs.worker import Worker
    from app.alerts import evaluator
    from app.schemas.alerts import Evidence

    app, client, factory = auth_env
    await actor(client, factory)
    registry_ = registry(app.state.settings, factory, factory, None)
    clock = datetime.now(UTC).replace(microsecond=0) + timedelta(seconds=1)
    value = 0

    async def observed(settings, dataset_factory, spec, *, now):
        return Evidence(
            value=value, sample_count=1, eligible_count=1, observed_at=now,
            definition="Model API health probe", unit="availability",
            window_from=now-timedelta(seconds=spec.window_seconds), window_to=now,
            coverage="observed",
        )
    monkeypatch.setattr(evaluator, "observe", observed)

    created = await client.post("/api/v1/alert-rules", json=RULE)
    assert created.status_code == 200, created.text
    rule_id = created.json()["item"]["id"]
    assert sum(await asyncio.gather(*(enqueue_due(factory, registry_, now=clock) for _ in range(2)))) == 1
    store = JobStore(factory, registry_)
    assert sum(await asyncio.gather(*(Worker(store, name).run_once() for name in ("alert-one", "alert-two")))) == 1

    listing = await client.get("/api/v1/incidents")
    assert listing.status_code == 200, listing.text
    incident, = listing.json()["items"]
    ident = incident["id"]
    assert incident["rule_version"] == 1 and incident["trigger"]["evidence"]["value"] == 0
    ack = await client.post(f"/api/v1/incidents/{ident}/ack")
    assert ack.status_code == 200 and ack.json()["item"]["state"] == "firing"
    assert ack.json()["item"]["acknowledged_at"]
    changed = await client.put(f"/api/v1/alert-rules/{rule_id}", json={**RULE, "title": "Edited model rule"},
                               headers={"If-Match": '"1"'})
    assert changed.status_code == 200, changed.text
    assert (await client.get(f"/api/v1/incidents/{ident}")).json()["item"]["trigger"]["rule"]["title"] == RULE["title"]

    value = 1
    assert await enqueue_due(factory, registry_, now=clock+timedelta(seconds=60)) == 1
    assert await Worker(store, "alert-recovery").run_once()
    item = (await client.get(f"/api/v1/incidents/{ident}")).json()["item"]
    assert item["state"] == "resolved" and item["acknowledged_at"] is not None
    async with factory() as session:
        assert await session.scalar(text("SELECT count(*) FROM incidents")) == 1
        assert await session.scalar(text("SELECT count(*) FROM incident_events WHERE kind='notification'")) == 1
        assert await session.scalar(text("SELECT count(*) FROM notification_outbox")) == 0


@pytest.mark.asyncio
async def test_rule_preview_and_role_policy(auth_env):
    _, client, factory = auth_env
    assert (await client.get("/api/v1/incidents")).status_code == 401
    await actor(client, factory, "observer", "viewer")
    assert (await client.get("/api/v1/incidents")).status_code == 200
    assert (await client.post("/api/v1/alert-rules", json=RULE)).status_code == 403
    await actor(client, factory, "operator", "operator")
    preview = await client.post("/api/v1/alert-rules/preview", json=RULE)
    assert preview.status_code == 200, preview.text
    assert preview.json()["evaluation"]["state"] == "no_data"
    assert preview.json()["evaluation"]["evidence"]["value"] is None
    assert (await client.get("/api/v1/alert-rules")).json()["items"] == []
    malformed = await client.post("/api/v1/alert-rules/preview", json={
        **RULE, "signal": {"kind": "operational", "metric": "arbitrary_promql"},
    })
    assert malformed.status_code == 422



async def firing_evidence(settings, dataset_factory, spec, *, now):
    from app.schemas.alerts import Evidence

    return Evidence(value=0, sample_count=1, eligible_count=1, observed_at=now, definition="Model API health probe",
                    unit="availability", window_from=now - timedelta(seconds=spec.window_seconds),
                    window_to=now, coverage="observed")


async def run_firing_rule(app, client, factory, monkeypatch, *, overrides=None):
    from app.alerts import evaluator
    from app.jobs.alerts import enqueue_due
    from app.jobs.runtime import registry
    from app.jobs.store import JobStore
    from app.jobs.worker import Worker

    monkeypatch.setattr(evaluator, "observe", firing_evidence)
    response = await client.post("/api/v1/alert-rules", json={**RULE, **(overrides or {})})
    assert response.status_code == 200, response.text
    rule = response.json()["item"]
    handlers = registry(app.state.settings, factory, factory, None)
    assert await enqueue_due(factory, handlers) == 1
    store = JobStore(factory, handlers)
    assert await Worker(store, "fixture").run_once()
    response = await client.get("/api/v1/incidents", params={"rule_id": rule["id"]})
    incident, = response.json()["items"]
    return rule, incident, store


@pytest.mark.asyncio
async def test_actions_silence_expiration_paging_and_validated_annotation(auth_env, monkeypatch):
    app, client, factory = auth_env
    await actor(client, factory, "owner", "operator")
    rule, incident, _ = await run_firing_rule(app, client, factory, monkeypatch)
    ident, rule_id = incident["id"], rule["id"]
    await actor(client, factory, "other", "operator")
    assert (await client.put(f"/api/v1/alert-rules/{rule_id}", json=RULE, headers={"If-Match": '"1"'})).status_code == 403
    assert (await client.post(f"/api/v1/incidents/{ident}/ack", headers={"X-CSRF-Token": "invalid"})).status_code == 403
    for _ in range(2):
        response = await client.post(f"/api/v1/incidents/{ident}/ack")
        assert response.status_code == 200 and response.json()["item"]["state"] == "firing"
    response = await client.post(f"/api/v1/incidents/{ident}/notes", json={"note": "Observed failure. token=note-secret"})
    assert response.status_code == 200 and "note-secret" not in response.text
    annotation = {"target_type": "incident", "target_id": ident, "body": "Fixture annotation"}
    assert (await client.post("/api/v1/annotations", json=annotation)).status_code == 200
    assert (await client.post("/api/v1/annotations", json={**annotation, "target_id": "a" * 32})).status_code == 404

    end = datetime.now(UTC) + timedelta(minutes=10)
    response = await client.post("/api/v1/silences", json={
        "rule_id": rule_id, "ends_at": end.isoformat(), "reason": "Investigating api_key=silence-secret",
    })
    assert response.status_code == 200 and "silence-secret" not in response.text
    silence_id = response.json()["item"]["id"]
    item = (await client.get(f"/api/v1/incidents/{ident}")).json()["item"]
    assert item["active_silence_until"] and item["state"] == "firing"
    async with factory() as session, session.begin():
        await session.execute(text("""
            UPDATE silences SET created_at=clock_timestamp()-interval '2 minutes',
                ends_at=clock_timestamp()-interval '1 minute' WHERE id=:id
        """), {"id": silence_id})
        assert await session.scalar(text("SELECT count(*) FROM incident_events WHERE kind='acknowledged'")) == 1
        audit = (await session.execute(text("SELECT reason, after_redacted FROM audit_events WHERE action LIKE 'alert.%'"))).all()
        assert "note-secret" not in str(audit) and "silence-secret" not in str(audit)
    assert (await client.get(f"/api/v1/incidents/{ident}")).json()["item"]["active_silence_until"] is None
    expired = (await client.get("/api/v1/silences", params={"rule_id": rule_id})).json()["items"]
    assert expired[0]["id"] == silence_id and expired[0]["revoked_at"] is None
    events = f"/api/v1/incidents/{ident}/events"
    params = {"limit": 1}
    first = (await client.get(events, params=params)).json()
    params["cursor"] = first["next_cursor"]
    second = (await client.get(events, params=params)).json()
    assert first["items"][0]["id"] != second["items"][0]["id"]
    assert (await client.get(events, params={"incident_id": ident})).status_code == 422
    await actor(client, factory, "viewer", "viewer")
    assert (await client.get(events, params=params)).status_code == 422
    assert (await client.get(events)).status_code == 200
    assert (await client.post(f"/api/v1/incidents/{ident}/notes", json={"note": "forbidden"})).status_code == 403

    await actor(client, factory, "root", "admin")
    assert (await client.put(f"/api/v1/alert-rules/{rule_id}", json=RULE, headers={"If-Match": '"5"'})).status_code == 409
    response = await client.put(f"/api/v1/alert-rules/{rule_id}", json={**RULE, "enabled": False}, headers={"If-Match": '"1"'})
    assert response.status_code == 200 and response.json()["item"]["state"] == "disabled"
    assert (await client.get(f"/api/v1/incidents/{ident}")).json()["item"]["state"] == "firing"


@pytest.mark.asyncio
async def test_evaluation_lease_expiry_and_transaction_rollback(auth_env, monkeypatch):
    from app.alerts import delivery, evaluator
    from app.jobs.alerts import enqueue_due
    from app.jobs.runtime import registry
    from app.jobs.store import JobStore
    from app.jobs.worker import Worker

    app, client, factory = auth_env
    await actor(client, factory)
    assert (await client.post("/api/v1/alert-rules", json=RULE)).status_code == 200
    handlers = registry(app.state.settings, factory, factory, None)
    store = JobStore(factory, handlers)
    assert await enqueue_due(factory, handlers) == 1

    async def expires_while_observing(settings, dataset, spec, *, now):
        async with factory() as session, session.begin():
            await session.execute(text("UPDATE jobs SET lease_until=clock_timestamp()-interval '1 second' WHERE state='running'"))
        return await firing_evidence(settings, dataset, spec, now=now)

    monkeypatch.setattr(evaluator, "observe", expires_while_observing)
    assert await Worker(store, "stale-epoch").run_once()
    async with factory() as session:
        assert await session.scalar(text("SELECT count(*) FROM alert_evaluations")) == 0
        assert await session.scalar(text("SELECT count(*) FROM incidents")) == 0
    monkeypatch.setattr(evaluator, "observe", firing_evidence)

    async def fails_before_notice(*args):
        raise RuntimeError("synthetic transactional error")

    monkeypatch.setattr(delivery, "queue_notifications", fails_before_notice)
    assert await Worker(store, "recovered-epoch").run_once()
    async with factory() as session:
        assert await session.scalar(text("SELECT count(*) FROM alert_evaluations")) == 0
        assert await session.scalar(text("SELECT count(*) FROM incidents")) == 0
        assert await session.scalar(text("SELECT count(*) FROM incident_events")) == 0
        row = (await session.execute(text("SELECT attempts, state, error FROM jobs"))).one()
        assert row.attempts == 2 and row.state == "failed" and "synthetic" not in row.error


@pytest.mark.asyncio
async def test_outbox_retries_with_stable_key_and_redacted_status(auth_env, monkeypatch):
    from app.alerts import delivery
    from app.config import AlertDestination
    from app.jobs.worker import Worker

    app, client, factory = auth_env
    await actor(client, factory)
    app.state.settings.alert_destinations = {
        "fixture": AlertDestination(url="https://test.invalid/private", bearer_token="fixture-secret"),
    }
    assert (await client.post("/api/v1/alert-rules", json={**RULE, "destinations": ["https://invalid"]})).status_code == 422
    assert (await client.post("/api/v1/alert-rules", json={**RULE, "destinations": ["unconfigured"]})).status_code == 422
    _, incident, store = await run_firing_rule(app, client, factory, monkeypatch, overrides={"destinations": ["fixture"]})
    calls = []

    async def fake_send(destination, key, ident):
        assert destination.bearer_token.get_secret_value() == "fixture-secret"
        calls.append((key, ident))
        return ("destination_retryable", True) if len(calls) < 3 else (None, False)

    monkeypatch.setattr(delivery, "send", fake_send)
    listing = f"/api/v1/incidents/{incident['id']}/deliveries"
    for attempt in range(1, 4):
        assert sum(await asyncio.gather(*(delivery.enqueue_deliveries(factory, store.registry) for _ in range(2)))) == 1
        assert await Worker(store, f"delivery-{attempt}").run_once()
        response = await client.get(listing)
        assert response.status_code == 200, response.text
        item, = response.json()["items"]
        assert item["attempts"] == attempt and item["state"] == ("pending" if attempt < 3 else "sent")
        assert all(secret not in response.text for secret in ("fixture-secret", "test.invalid", calls[0][0]))
        if attempt < 3:
            async with factory() as session, session.begin():
                await session.execute(text("UPDATE notification_outbox SET next_attempt_at=clock_timestamp()"))
    assert calls == [(calls[0][0], incident["id"])] * 3
    assert await delivery.enqueue_deliveries(factory, store.registry) == 0


@pytest.mark.asyncio
async def test_silenced_firing_keeps_incident_and_suppresses_outbox(auth_env, monkeypatch):
    from app.alerts import evaluator
    from app.config import AlertDestination
    from app.jobs.alerts import enqueue_due
    from app.jobs.runtime import registry
    from app.jobs.store import JobStore
    from app.jobs.worker import Worker

    app, client, factory = auth_env
    await actor(client, factory)
    app.state.settings.alert_destinations = {"fixture": AlertDestination(url="https://test.invalid/")}
    monkeypatch.setattr(evaluator, "observe", firing_evidence)
    response = await client.post("/api/v1/alert-rules", json={**RULE, "destinations": ["fixture"]})
    rule_id = response.json()["item"]["id"]
    end = datetime.now(UTC) + timedelta(minutes=1)
    assert (await client.post("/api/v1/silences", json={
        "rule_id": rule_id, "ends_at": end.isoformat(), "reason": "Maintenance",
    })).status_code == 200
    handlers = registry(app.state.settings, factory, factory, None)
    assert await enqueue_due(factory, handlers) == 1
    assert await Worker(JobStore(factory, handlers), "silenced-fixture").run_once()
    incident, = (await client.get("/api/v1/incidents")).json()["items"]
    assert incident["state"] == "firing" and incident["active_silence_until"]
    url = f"/api/v1/incidents/{incident['id']}"
    assert {e["kind"] for e in (await client.get(url + "/events")).json()["items"]} == {"fired", "notification_suppressed"}
    delivery, = (await client.get(url + "/deliveries")).json()["items"]
    assert (delivery["state"], delivery["attempts"], delivery["error_code"]) == ("suppressed", 0, "silenced")


def metric_snapshot(at, collector_at, *extra):
    from app.schemas.operations import MetricPoint

    def point(name, value, **labels):
        return MetricPoint(name=name, timestamp=at, value=value, labels=labels)

    return [point("pipeline_collector_fresh", 1),
            point("pipeline_collector_observed_timestamp_seconds", collector_at.timestamp()),
            *(point(name, value, **labels) for name, value, labels in extra)]


@pytest.mark.asyncio
async def test_source_freshness_uses_real_active_generation_observations_and_idle_before_collector(auth_env, monkeypatch):
    from app.alerts import evaluator
    from app.models.access import source_settings
    from app.models.articles import article_observations, article_revisions, ingest_receipts
    from app.models.operations import pipeline_events
    from app.schemas.alerts import RuleWrite
    from app.schemas.operations import MetricObservation

    app, _, factory = auth_env
    settings = app.state.settings
    now = datetime(2026, 10, 19, 14, tzinfo=UTC)
    source = "news.example.test"
    raw_at, ack_at = now - timedelta(seconds=35), now - timedelta(seconds=18)
    async with factory() as session, session.begin():
        await session.execute(source_settings.insert().values(source_id=source, freshness_threshold=60, expected_schedule={}))
        await session.execute(article_revisions.insert().values(id="r", url_hash="url", fingerprint="body",
            title="Fixture", text="Body", url="https://news.example.test/a", source=source, origin="raw", provenance={}))
        for index, (ident, generation, stamp) in enumerate((
            ("raw", settings.cluster_generation, raw_at), ("old", "prior-generation", now - timedelta(seconds=5)),
            ("replay", settings.cluster_generation, now - timedelta(seconds=4)),
        )):
            await session.execute(ingest_receipts.insert().values(id=ident, cluster_generation=generation, topic=settings.raw_topic,
                partition=0, offset=index, kafka_timestamp=stamp, received_at=stamp, payload_hash="fixture", origin="raw"))
            await session.execute(article_observations.insert().values(event_id=ident, revision_id="r", raw_receipt_id=ident,
                received_at=stamp, transport_order=[], ordering_key=[], replay_id="fixture" if ident == "replay" else None,
                quality_flags=[]))
        for index, stamp in enumerate((ack_at, now - timedelta(seconds=8))):
            ident = f"event-{index}"
            await session.execute(ingest_receipts.insert().values(id=ident, cluster_generation=settings.cluster_generation,
                topic=settings.events_topic, partition=0, offset=index, received_at=stamp, payload_hash="fixture", origin="event"))
            await session.execute(pipeline_events.insert().values(event_id=ident, kind="crawl.progress", service="news-scraper",
                observed_at=stamp, run_id="same-run", severity="info", receipt_id=ident,
                payload={"source": source, "delivery_acknowledged": 1}))
    data = dict(RULE, signal={"kind": "operational", "metric": "source_freshness", "source": source},
                direction="above", threshold=10, recovery_threshold=5, no_data_policy="fire")
    spec = RuleWrite.model_validate(data)
    fail = False

    async def metrics(url, name, **window):
        assert not fail, "expected idle should skip Prometheus"
        assert name == "alert_source_freshness"
        series = metric_snapshot(now, now - timedelta(seconds=2),
            ("pipeline_analytics_lag", 0, {"topic": settings.raw_topic}),
            ("pipeline_analytics_lag", 0, {"topic": settings.events_topic}),
            ("pipeline_state", 1, {"component": "database", "state": "healthy"}))
        return MetricObservation(state="ok", series=series)

    monkeypatch.setattr(evaluator, "read_metrics", metrics)
    reading = await evaluator.observe(settings, factory, spec, now=now)
    assert reading.value == 16 and reading.observed_at == ack_at
    assert reading.collector_observed_at == now - timedelta(seconds=2)
    assert reading.source_freshness_threshold_seconds == 60
    assert evaluator.evaluate(None, spec, reading, now)[1] == "fired"

    fail = True
    async with factory() as session, session.begin():
        await session.execute(source_settings.update().where(source_settings.c.source_id == source).values(
            expected_schedule={"timezone": "America/New_York", "paused": False,
                               "intervals": [{"weekday": 0, "start_minute": 540, "end_minute": 600}]},
        ))
    reading = await evaluator.observe(settings, factory, spec, now=now)
    result, action = evaluator.evaluate(None, spec, reading, now)
    assert result.state == "suppressed" and result.evidence.reason == "expected_idle" and action is None


@pytest.mark.asyncio
async def test_spark_backlog_and_analytics_lag_require_fresh_distinct_current_evidence(auth_env, monkeypatch):
    from app.alerts import evaluator
    from app.schemas.alerts import RuleWrite
    from app.schemas.operations import MetricObservation

    app, _, factory = auth_env
    settings = app.state.settings
    now = datetime(2026, 10, 19, 14, tzinfo=UTC)
    old = now - timedelta(seconds=30)
    raw, enriched, events = settings.raw_topic, settings.enriched_topic, settings.events_topic
    reason = None

    async def metrics(url, name, **window):
        series = []
        assert name in {"alert_spark_backlog", "alert_analytics_lag"}
        for at in (old, now):
            collector_at = at - timedelta(seconds=2)
            series += metric_snapshot(at, collector_at,
                ("pipeline_evidence_timestamp_seconds", collector_at.timestamp(), {"stage": "spark"}),
                ("pipeline_evidence_timestamp_seconds", collector_at.timestamp(), {"stage": "analytics"}),
                ("pipeline_spark_backlog", 20, {"topic": raw}),
                ("pipeline_analytics_lag", 1, {"topic": raw}),
                ("pipeline_analytics_lag", 2, {"topic": enriched}),
                ("pipeline_analytics_lag", 0, {"topic": events}))
        if reason:
            series += metric_snapshot(now, now - timedelta(seconds=2),
                ("pipeline_offset_unavailable", 1, {"topic": raw, "stage": "spark", "reason": reason}))[2:]
        return MetricObservation(state="ok", series=series)

    monkeypatch.setattr(evaluator, "read_metrics", metrics)
    spec = RuleWrite.model_validate({**RULE, "signal": {"kind": "operational", "metric": "spark_backlog"},
        "direction": "above", "threshold": 10, "recovery_threshold": 8, "minimum_samples": 2})
    spark = await evaluator.observe(settings, factory, spec, now=now)
    assert (spark.value, spark.sample_count, spark.stage) == (20, 2, "spark")
    lag_spec = spec.model_copy(update={"signal": spec.signal.model_copy(update={"metric": "analytics_lag"})})
    lag = await evaluator.observe(settings, factory, lag_spec, now=now)
    assert (lag.value, lag.sample_count, lag.stage) == (3, 2, "analytics")
    firing, action = evaluator.evaluate(None, spec, spark, now)
    assert action == "fired"
    for reason in ("retention_gap", "offset_generation_mismatch", "progress_unavailable"):
        missing = await evaluator.observe(settings, factory, spec, now=now)
        assert (missing.value, missing.sample_count, missing.reason) == (None, 1, reason)
        state, action = evaluator.evaluate(firing, spec, missing, now + timedelta(seconds=30))
        assert state.state == "firing" and action is None
    repeated, action = evaluator.evaluate(firing, spec, spark.model_copy(update={"value": 0}), now + timedelta(seconds=30))
    assert repeated.evidence.reason == "collector_observation_unchanged" and action is None


@pytest.mark.asyncio
async def test_analytics_alert_captures_exact_query_model_grain_and_coverage(auth_env, monkeypatch):
    from app.alerts import evaluator
    from app.domain.normalization import Transport
    from app.ingestion.projector import Projector
    from app.models.articles import consumer_coverage
    from app.schemas.alerts import RuleWrite
    from test_article_projection import article
    import json

    app, _, factory = auth_env
    settings = app.state.settings
    now = datetime.now(UTC)
    delivery_at = now - timedelta(seconds=10)
    async def metrics(url, name, **window):
        from app.schemas.operations import MetricObservation
        series = analytics_snapshot(settings, window["now"], now)
        for point in series:
            if point.labels.get("stage") == "kafka":
                point.value = (now - timedelta(seconds=2)).timestamp()
        return MetricObservation(state="ok", series=series)
    monkeypatch.setattr(evaluator, "read_metrics", metrics)
    spec = RuleWrite.model_validate({**RULE, "signal": {"kind": "analytics", "metric": "count",
        "filters": {"grain": "receipt", "model_version_ids": ["sentiment-1"]}}})
    async with factory() as session, session.begin():
        value = article("enriched-valid.json")
        await Projector(session).project(json.dumps(value).encode(), Transport(settings.enriched_topic, settings.cluster_generation, 0, 0),
                                         kind="enriched", received_at=delivery_at)
        for topic in (settings.raw_topic, settings.enriched_topic):
            await session.execute(consumer_coverage.insert().values(group_name=settings.consumer_group,
                cluster_generation=settings.cluster_generation, topic=topic, partition=0, initial_earliest=0,
                initial_highwater=1, next_offset=1, complete_through=0, observed_earliest=0, observed_highwater=1,
                status="complete"))
    observed = await evaluator.observe(settings, factory, spec, now=now)
    assert observed.coverage == "complete" and observed.watermark
    assert observed.query.filters.grain == "receipt" and observed.query.filters.time_basis == "received"
    assert observed.query.filters.model_version_ids == ["sentiment-1"]
    assert (observed.value, observed.sample_count, observed.eligible_count) == (1, 1, 1)
    assert "sentiment-1" in observed.selected_model_versions
    assert observed.query.filters.from_ == now - timedelta(seconds=spec.window_seconds + 2)
    assert observed.query.filters.to == now - timedelta(seconds=2)
    assert observed.window_to == observed.query.filters.to
    async with factory() as session, session.begin():
        await session.execute(consumer_coverage.update().where(consumer_coverage.c.topic == settings.enriched_topic)
                              .values(status="gapped"))
    missing = await evaluator.observe(settings, factory, spec, now=now)
    assert missing.coverage == "incomplete" and missing.value is None and missing.reason == "coverage_incomplete"


def analytics_snapshot(settings, stamp, observed, *, lag=0, binding=None):
    return metric_snapshot(stamp, observed,
        ("pipeline_analytics_binding", 1, binding or {
            "group_name": settings.consumer_group, "cluster_generation": settings.cluster_generation}),
        ("pipeline_evidence_timestamp_seconds", observed.timestamp(), {"stage": "analytics"}),
        ("pipeline_evidence_timestamp_seconds", observed.timestamp(), {"stage": "kafka"}),
        ("pipeline_analytics_lag", 0, {"topic": settings.raw_topic}),
        ("pipeline_analytics_lag", lag, {"topic": settings.enriched_topic}))


@pytest.mark.asyncio
async def test_shrinking_nonempty_analytics_cohort_never_fires_or_recovers_without_current_coverage(auth_env, monkeypatch):
    import json
    from app.alerts import evaluator
    from app.domain.normalization import Transport
    from app.ingestion.projector import Projector
    from app.models.articles import consumer_coverage
    from app.schemas.alerts import RuleWrite
    from app.schemas.operations import MetricObservation
    from test_article_projection import article

    app, _, factory = auth_env
    settings = app.state.settings
    now = datetime.now(UTC) - timedelta(seconds=1)
    end = now
    lag = 0
    async def metrics(url, name, **window):
        assert name == "alert_analytics_coverage"
        return MetricObservation(state="ok", series=analytics_snapshot(settings, window["now"], end - timedelta(seconds=2), lag=lag))
    monkeypatch.setattr(evaluator, "read_metrics", metrics)
    async with factory() as session, session.begin():
        for offset, age in enumerate((50, 40, 10)):
            await Projector(session).project(json.dumps(article("raw-valid.json")).encode(),
                Transport(settings.raw_topic, settings.cluster_generation, 0, offset), kind="raw",
                received_at=now - timedelta(seconds=age))
        for topic in (settings.raw_topic, settings.enriched_topic):
            await session.execute(consumer_coverage.insert().values(group_name=settings.consumer_group,
                cluster_generation=settings.cluster_generation, topic=topic, partition=0, initial_earliest=0,
                initial_highwater=3, next_offset=3, complete_through=2, observed_earliest=0,
                observed_highwater=3, status="complete"))
    spec = RuleWrite.model_validate({**RULE, "signal": {"kind": "analytics", "metric": "count",
        "filters": {"grain": "receipt"}}, "direction": "above", "threshold": 2,
        "recovery_threshold": 1, "window_seconds": 60})
    first = await evaluator.observe(settings, factory, spec, now=now)
    firing, action = evaluator.evaluate(None, spec, first, now)
    assert first.value == 3 and action == "fired"
    assert first.window_to == now - timedelta(seconds=2)
    assert first.window_from == first.window_to - timedelta(seconds=60)
    assert first.query.filters.to == first.window_to
    # A collector running just BEFORE each 30s tick qualifies both rolling
    # windows. Its independent completed boundary is recorded exactly.

    # The historical initial-highwater coverage stays complete, while the rolling
    # cohort loses two old receipts and upstream continues past the stopped cursor.
    end = now + timedelta(seconds=30)
    lag = 10
    partial = await evaluator.observe(settings, factory, spec, now=end)
    assert partial.eligible_count == 1 and partial.dataset_coverage.status == "complete"
    assert partial.value is None and partial.reason == "analytics_consumer_lag"
    held, action = evaluator.evaluate(firing, spec, partial, end)
    assert held.state == "firing" and action is None
    below = spec.model_copy(update={"direction": "below", "threshold": 2, "recovery_threshold": 3})
    held, action = evaluator.evaluate(None, below, partial, end)
    assert held.state == "no_data" and action is None
    fired, action = evaluator.evaluate(None, below.model_copy(update={"no_data_policy": "fire"}), partial, end)
    assert fired.cause == "no_data" and action == "fired"

    lag = 0
    complete = await evaluator.observe(settings, factory, spec, now=end)
    recovered, action = evaluator.evaluate(firing, spec, complete, end)
    assert complete.value == 1 and complete.coverage == "complete" and action == "resolved"
    assert complete.window_to == end - timedelta(seconds=2)
    assert complete.window_from == complete.window_to - timedelta(seconds=60)
    assert complete.collector_observed_at > first.collector_observed_at
    unchanged, unchanged_action = evaluator.evaluate(firing, spec,
        first.model_copy(update={"value": 1}), end)
    assert unchanged_action is None and unchanged.evidence.reason == "collector_observation_unchanged"
    assert firing.evidence.window_to == now - timedelta(seconds=2)
    assert recovered.state == "normal"


@pytest.mark.asyncio
@pytest.mark.parametrize("failure,reason", [
    ("missing", "collector_evidence_unavailable"), ("stale", "collector_stale"),
    ("stale_normalized", "collector_stale"), ("timeout", "prometheus_timeout"),
    ("raw_missing", "offsets_unavailable"), ("enriched_missing", "offsets_unavailable"),
    ("group", "analytics_binding_mismatch"), ("generation", "analytics_binding_mismatch"),
    ("binding_missing", "analytics_binding_mismatch"),
    ("kafka_missing", "offset_evidence_stale"), ("kafka_stale", "offset_evidence_stale"),
    ("database_stale", "offset_evidence_stale"),
    ("retention_gap", "retention_gap"), ("coverage_gap", "coverage_gap"),
    ("offset_generation_mismatch", "offset_generation_mismatch"),
    ("topic_identity_unavailable", "topic_identity_unavailable"),
])
async def test_analytics_current_coverage_failures_remain_unknown(auth_env, monkeypatch, failure, reason):
    from app.alerts import evaluator
    from app.schemas.alerts import RuleWrite
    from app.schemas.operations import MetricObservation
    app, _, factory = auth_env
    settings = app.state.settings
    now = datetime.now(UTC) - timedelta(seconds=1)
    async def metrics(url, name, **window):
        if failure == "timeout":
            raise TimeoutError
        if failure == "stale_normalized":
            return MetricObservation(state="stale", reason="collector_stale",
                observed_at=now - timedelta(seconds=60))
        observed = now - timedelta(seconds=60) if failure == "stale" else now
        series = analytics_snapshot(settings, window["now"], observed)
        if failure == "missing":
            series = []
        elif failure in {"raw_missing", "enriched_missing"}:
            topic = settings.raw_topic if failure == "raw_missing" else settings.enriched_topic
            series = [point for point in series if point.labels.get("topic") != topic]
        elif failure in {"group", "generation"}:
            binding = next(point for point in series if point.name == "pipeline_analytics_binding")
            binding.labels["group_name" if failure == "group" else "cluster_generation"] = "other"
        elif failure == "binding_missing":
            series = [point for point in series if point.name != "pipeline_analytics_binding"]
        elif failure in {"kafka_missing", "kafka_stale", "database_stale"}:
            stage = "analytics" if failure == "database_stale" else "kafka"
            series = [point for point in series if not (failure == "kafka_missing" and point.labels.get("stage") == stage)]
            for point in series:
                if point.labels.get("stage") == stage:
                    point.value = (now - timedelta(seconds=60)).timestamp()
        else:
            series += metric_snapshot(window["now"], observed,
                ("pipeline_offset_unavailable", 1, {"stage": "analytics", "topic": settings.raw_topic, "reason": failure}))[2:]
        return MetricObservation(state="ok", series=series)
    monkeypatch.setattr(evaluator, "read_metrics", metrics)
    spec = RuleWrite.model_validate({**RULE, "signal": {"kind": "analytics", "metric": "count"}})
    evidence = await evaluator.observe(settings, factory, spec, now=now)
    assert evidence.value is None and evidence.coverage == "unknown" and evidence.reason == reason
    if failure == "stale_normalized":
        assert evidence.collector_observed_at == now - timedelta(seconds=60)
