"""Authenticated console settings, role boundaries and effective worker policy."""
import os

import pytest
from test_auth import add_user, auth_env, login

pytestmark = [pytest.mark.integration, pytest.mark.skipif(
    os.getenv("ANALYTICS_INTEGRATION") != "1", reason="isolated PostgreSQL")]


async def sign_in(env, ident, role):
    _, client, factory = env
    await add_user(factory, id=ident, role=role)
    result = await login(client, email=ident + "@example.test")
    client.headers["X-CSRF-Token"] = result.json()["csrf_token"]
    return client


@pytest.mark.asyncio
async def test_admin_policy_cas_and_cross_process_ceiling(auth_env):
    from app.config import RetentionPolicy
    app, _, factory = auth_env
    app.state.settings.retention_policy = RetentionPolicy(raw_payload_days=7, owner_id="operator", chunk_rows=2)
    worker_settings = app.state.settings.model_copy(deep=True)
    client = await sign_in(auth_env, "admin", "admin")
    route = "/api/v1/settings/retention"
    before = (await client.get(route)).json()
    assert before["version"] == 0
    patch = dict(version=0, raw_payload_days=None, artifacts=False, reason="maintenance")
    changed = await client.put(route, json=patch)
    assert changed.status_code == 200, changed.text
    assert changed.json()["policy"]["raw_payload"] == "disabled"
    assert (await client.put(route, json=patch)).status_code == 409
    assert (await client.put(route, json={**patch, "version": 1, "artifacts": True})).status_code == 422
    from app.jobs.retention import effective_policy
    async with factory() as session:
        policy, version = await effective_policy(session, worker_settings)
    assert (policy.raw_payload_days, policy.artifacts, policy.chunk_rows, policy.owner_id, version) == (
        None, False, 2, "operator", 1)
    audit = (await client.get("/api/v1/audit", params={"action": "settings.retention"})).json()
    assert [(x["actor_id"], x["reason"]) for x in audit["items"]] == [("admin", "maintenance")]


@pytest.mark.asyncio
async def test_viewer_preferences_and_direct_role_denial(auth_env):
    client = await sign_in(auth_env, "viewer", "viewer")
    prefs = dict(timezone="America/New_York", theme="dark", density="compact")
    response = await client.put("/api/v1/settings/preferences", json=prefs)
    assert response.status_code == 200, response.text
    assert (await client.get("/api/v1/me")).json()["timezone"] == prefs["timezone"]
    assert (await client.put("/api/v1/settings/preferences", json={**prefs, "timezone": "Moon/Base"})).status_code == 422
    assert (await client.get("/api/v1/jobs")).json()["items"] == []
    for route in ("audit", "settings/users", "settings/integrations"):
        assert (await client.get("/api/v1/" + route)).status_code == 403
    assert (await client.post("/api/v1/operations/crawls", json={"spider": "cnn"},
                              headers={"Idempotency-Key": "viewer"})).status_code == 403


@pytest.mark.asyncio
async def test_admin_last_active_user_and_redacted_configuration(auth_env):
    from app.config import AlertDestination
    client = await sign_in(auth_env, "admin", "admin")
    auth_env[0].state.settings.alert_destinations = {
        "team": AlertDestination(url="https://private.example.test/alerts", bearer_token="hidden-value")}
    result = await client.get("/api/v1/settings/integrations")
    assert result.status_code == 200 and "team" in result.text
    assert "private.example" not in result.text and "hidden-value" not in result.text
    change = dict(role="viewer", disabled=False, observed={"role":"admin", "disabled":False}, reason="maintenance")
    assert (await client.patch("/api/v1/settings/users/admin", json=change)).status_code == 409
    assert (await client.get("/api/v1/settings/users")).json()["items"][0]["role"] == "admin"


@pytest.mark.asyncio
async def test_worker_stops_between_committed_chunks_and_scheduler_skips(auth_env):
    from datetime import datetime, timedelta, timezone
    from sqlalchemy import func, select
    from app.auth.permissions import Principal
    from app.config import RetentionPolicy
    from app.domain.identity import stable_id
    from app.jobs.handlers import JobKind
    from app.jobs.retention import enqueue_due, RetentionPayload, run_retention
    from app.jobs.runtime import registry
    from app.jobs.store import JobStore
    from app.jobs.worker import JobContext
    from app.models.articles import ingest_receipts
    from test_article_projection import article
    app, _, factory = auth_env
    client = await sign_in(auth_env, "admin", "admin")
    await add_user(factory, id="operator", role="operator")
    startup = RetentionPolicy(raw_payload_days=7, chunk_rows=1, owner_id="operator")
    app.state.settings.retention_policy = startup
    worker = app.state.settings.model_copy(deep=True)
    handlers = registry(worker, factory, factory, None)
    store = JobStore(factory, handlers)
    assert await enqueue_due(factory, handlers, worker) == 1
    assert await enqueue_due(factory, handlers, worker) == 1
    from app.jobs.store import jobs, retention_schedule_id
    from app.jobs.schedules import schedules, tick
    marker = retention_schedule_id('operator')
    async with factory() as session:
        assert await session.scalar(select(func.count()).select_from(jobs)) == 1
        row = (await session.execute(select(schedules).where(schedules.c.id == marker))).mappings().one()
        assert row['paused'] and row['next_run_at'] is None
    assert await tick(factory, handlers) == 0
    identity = await login(client, email='operator@example.test')
    client.headers['X-CSRF-Token'] = identity.json()['csrf_token']
    for path in ('/api/v1/schedules', '/api/v1/operations/crawls/schedules'):
        listed = await client.get(path)
        assert listed.status_code == 200, listed.text
        assert not listed.json()['items']
        denied = await client.patch(path+'/'+marker, json={'paused':False})
        assert denied.status_code == 404, denied.text
    identity = await login(client, email='admin@example.test')
    client.headers['X-CSRF-Token'] = identity.json()['csrf_token']
    async with factory() as session, session.begin():
        for i in range(3):
            await session.execute(ingest_receipts.insert().values(id=f"r{i}", cluster_generation="fixture",
                topic="raw_news", partition=0, offset=i, payload_json=article(), origin="raw",
                received_at=datetime.now(timezone.utc)-timedelta(days=14), payload_hash=stable_id("fixture",i)))
    lease = await store.claim("retainer")
    base = JobContext(store, lease, 30)
    class PausingContext:
        def __init__(self):
            self.lease, self.store, self.calls = lease, store, 0
        async def checkpoint(self):
            self.calls += 1
            await base.checkpoint()
            if self.calls == 2:
                reply = await client.put("/api/v1/settings/retention", json=dict(
                    version=0, raw_payload_days=None, artifacts=False, reason="pause"))
                assert reply.status_code == 200, reply.text
        async def lock_effect(self, session):
            await base.lock_effect(session)
    await run_retention(PausingContext(), RetentionPayload(), worker, None)
    assert await enqueue_due(factory, handlers, worker) == 0
    assert (await client.post("/api/v1/operations/retention", json={}, headers={"Idempotency-Key":"deny"})).status_code == 503
    async with factory() as session:
        assert await session.scalar(select(func.count()).select_from(ingest_receipts).where(
            ingest_receipts.c.payload_expired_at.is_not(None))) == 1


@pytest.mark.asyncio
async def test_concurrent_admin_demotion_cannot_remove_last_admin(auth_env):
    import asyncio
    from sqlalchemy import select
    from app.models.access import users
    client = await sign_in(auth_env, "one", "admin")
    await add_user(auth_env[2], id="two", role="admin")
    change = dict(role="viewer", disabled=False, observed={"role":"admin", "disabled":False}, reason="reduce access")
    results = await asyncio.gather(*(client.patch("/api/v1/settings/users/"+ident, json=change) for ident in ("one","two")))
    assert sum(r.status_code == 200 for r in results) == 1
    async with auth_env[2]() as session:
        assert len((await session.execute(select(users.c.id).where(users.c.role=="admin",users.c.disabled.is_(False)))).all()) == 1


@pytest.mark.asyncio
async def test_source_cas_audit_storage_pages_and_redaction(auth_env, monkeypatch):
    from datetime import datetime, timezone
    from app.schemas.operations import MetricObservation
    from app.models.access import audit_events
    from sqlalchemy import select
    from test_auth import PASSWORD
    client = await sign_in(auth_env, "admin", "admin")
    source = dict(version=0, expected_schedule={"timezone":"UTC","intervals":[{"weekday":1,"start_minute":10,"end_minute":20}]},
                  freshness_threshold=900, reason="publisher timetable")
    assert (await client.put("/api/v1/settings/sources/cnn.com", json=source)).status_code == 200
    assert (await client.put("/api/v1/settings/sources/cnn.com", json=source)).status_code == 409
    assert (await client.put("/api/v1/settings/sources/cnn.com", json={**source,"version":1,
        "expected_schedule":{"intervals":source["expected_schedule"]["intervals"]*2}})).status_code == 422
    seed = dict(email="new@example.test", initial_password=PASSWORD, role="analyst", reason="staff access")
    created = await client.post("/api/v1/settings/users",json=seed)
    assert created.status_code==200 and PASSWORD not in created.text and created.json()["bootstrap_pending"]
    audit = await client.get("/api/v1/audit",params={"limit":1})
    token = audit.json()["next_cursor"]
    assert token and PASSWORD not in audit.text
    assert (await client.get("/api/v1/audit",params={"limit":1,"cursor":token,"action":"auth.login"})).status_code == 422
    async with auth_env[2]() as session:
        events = (await session.execute(select(audit_events).where(audit_events.c.action=="settings.source"))).all()
        assert len(events)==1 and "publisher timetable" in str(events)
    async def stale(*args):
        return MetricObservation(state="stale", observed_at=datetime.now(timezone.utc),reason="collector_stale")
    monkeypatch.setattr("app.api.storage.read_metrics", stale)
    page = (await client.get("/api/v1/storage", params={"limit":2})).json()
    assert page["items"][1]["state"]=="stale" and page["items"][1]["value"] is None
    assert page["items"][0]["id"]=="backup" and page["items"][0]["observed_at"] is None
    assert (await client.get("/api/v1/storage",params={"limit":2,"cursor":page["next_cursor"]})).json()["items"][0]["id"]=="collector_cpu"
    assert (await client.get("/api/v1/storage",params={"limit":1,"cursor":page["next_cursor"]})).status_code==422


@pytest.mark.asyncio
async def test_job_list_identity_cursors_and_activity_are_owner_only(auth_env):
    import httpx
    from test_auth import ORIGIN
    from test_crawl_jobs import configured, submit
    _, client, factory, _ = await configured(auth_env)
    created = (await submit(client, key="private-a")).json()["item"]
    await submit(client, key="private-b")
    page = (await client.get("/api/v1/jobs", params={"limit":1})).json()
    assert len(page["items"]) == 1 and page["next_cursor"]
    activity = (await client.get("/api/v1/jobs/"+created["id"]+"/activity")).json()
    assert activity["item"]["id"] == created["id"] and activity["history"] == []
    await add_user(factory,id="other",role="admin")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=auth_env[0]),base_url=ORIGIN,headers={"Origin":ORIGIN}) as other:
        assert (await login(other,email="other@example.test")).status_code == 200
        assert (await other.get("/api/v1/jobs")).json()["items"] == []
        assert (await other.get("/api/v1/jobs",params={"limit":1,"cursor":page["next_cursor"]})).status_code == 422
        assert (await other.get("/api/v1/jobs/"+created["id"]+"/activity")).status_code == 404
        assert (await other.get("/api/v1/jobs/"+created["id"])).status_code == 404


@pytest.mark.asyncio
async def test_user_edit_observed_state_protects_disabled_account(auth_env):
    client = await sign_in(auth_env, "admin", "admin")
    await add_user(auth_env[2], id="staff", role="operator")
    path = "/api/v1/settings/users/staff"
    initial = dict(role="operator", disabled=False)
    patch = dict(**initial, observed=initial, reason="access review")
    assert (await client.patch(path, json={**patch, "disabled": True})).status_code == 200
    assert (await client.patch(path, json={**patch, "role": "viewer"})).status_code == 409
    current = next(x for x in (await client.get("/api/v1/settings/users")).json()["items"] if x["id"] == "staff")
    assert current["disabled"] and current["role"] == "operator"
    assert (await client.patch(path, json={**patch, "role": "viewer", "disabled": True,
        "observed": {"role": current["role"], "disabled": True}})).status_code == 200


@pytest.mark.asyncio
async def test_legacy_manifest_coverage_requires_partial(auth_env):
    from app.models.articles import import_manifests
    client = await sign_in(auth_env, "viewer", "viewer")
    async with auth_env[2]() as session, session.begin():
        for state in ("pending", "failed"):
            await session.execute(import_manifests.insert().values(id=state, path_id=state,
                file_hash=state, status=state, coverage={}))
    items = (await client.get("/api/v1/imports/coverage")).json()["items"]
    assert len(items) == 2 and all(item["coverage"]["partial"] is True for item in items)


@pytest.mark.asyncio
async def test_storage_resource_clock_matches_its_collector(auth_env, monkeypatch):
    from datetime import datetime, timedelta, timezone
    from httpx import AsyncClient, MockTransport, Response
    from app.queries.prometheus import read_metrics
    now = datetime.now(timezone.utc)
    old = now - timedelta(hours=1)
    def sample(name, value, target, **labels):
        return {"metric": {"__name__":name, "instance":target, **labels},
                "value": [now.timestamp(), str(value)]}
    series = [sample("pipeline_collector_process_cpu_seconds", 72, "old"),
              sample("pipeline_storage_bytes", 0, "fresh", storage="parquet_free")]
    for target, clock in (("old", old), ("fresh", now)):
        series.extend([sample("pipeline_collector_fresh", 1, target),
                       sample("pipeline_collector_observed_timestamp_seconds", clock.timestamp(), target)])
    async def measured(*args):
        transport = MockTransport(lambda _: Response(200, json={"status":"success", "data":{"result":series}}))
        async with AsyncClient(transport=transport) as http:
            return await read_metrics("http://fixture", "storage_status", now=now, client=http)
    monkeypatch.setattr("app.api.storage.read_metrics", measured)
    client = await sign_in(auth_env, "viewer", "viewer")
    resources = {r["id"]: r for r in (await client.get("/api/v1/storage")).json()["items"]}
    cpu = resources["collector_cpu"]
    assert cpu["value"] is None and datetime.fromisoformat(cpu["observed_at"]) == old
    archive = resources["parquet_free"]
    assert archive["value"] == 0 and datetime.fromisoformat(archive["observed_at"]) == now
    assert resources["checkpoint_free"]["observed_at"] is None
