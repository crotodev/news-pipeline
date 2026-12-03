"""Real PostgreSQL and HTTP checks for local authentication and session security."""
import os
from datetime import datetime, timedelta, timezone

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import select, update, text

pytestmark = [pytest.mark.integration, pytest.mark.skipif(
    os.getenv("ANALYTICS_INTEGRATION") != "1", reason="requires Compose PostgreSQL")]
ORIGIN = "http://testserver"
PASSWORD = "a-long-test-password-123"


@pytest_asyncio.fixture
async def auth_env(ingestion_db):
    from app.config import Settings
    from app.main import create_app
    factory, engine = ingestion_db
    settings = Settings(database_url=os.environ["ANALYTICS_DATABASE_URL"],
                        session_secret="test-session-secret-with-at-least-32-characters",
                        trusted_origins=[ORIGIN], login_rate_limit=30)
    app = create_app(settings)
    app.state.engine = engine
    app.state.session_factory = factory
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=ORIGIN,
                                headers={"Origin": ORIGIN}) as client:
        yield app, client, factory


async def add_user(factory, *, id="admin", role="admin", disabled=False):
    from app.auth.local import hash_password
    from app.models.access import users
    async with factory() as session:
        await session.execute(users.insert().values(id=id, subject="local:" + id,
            email=id + "@example.test", password_hash=hash_password(PASSWORD),
            role=role, disabled=disabled))
        await session.commit()


async def login(client, email="admin@example.test", **extra):
    return await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD, **extra})


@pytest.mark.asyncio
async def test_login_me_capabilities_logout_and_hashed_storage(auth_env):
    from app.auth.sessions import hash_token
    from app.models.access import sessions, audit_events
    app, client, factory = auth_env
    await add_user(factory)
    assert (await client.get("/api/v1/me")).status_code == 401
    response = await login(client)
    assert response.status_code == 200, response.text
    body = response.json()
    token = client.cookies["analytics_session"]
    assert body["request_id"] and body["csrf_token"] != token
    assert "httponly" in response.headers["set-cookie"].lower()
    assert "samesite=lax" in response.headers["set-cookie"].lower()
    assert "path=/api/v1" in response.headers["set-cookie"].lower()
    async with factory() as session:
        row = (await session.execute(select(sessions))).mappings().one()
        assert row["token_hash"] == hash_token(token, app.state.settings)
        assert row["csrf_hash"] == hash_token(body["csrf_token"], app.state.settings)
        assert token not in str(row) and body["csrf_token"] not in str(row)
    me = (await client.get("/api/v1/me")).json()
    assert me["user"]["email"] == "admin@example.test"
    assert me["permissions"] == ["read", "analyze", "operate", "admin"]
    assert me["timezone"] == "UTC" and me["csrf_token"] == body["csrf_token"]
    assert (await client.get("/api/v1/capabilities")).status_code == 200
    response = await client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": body["csrf_token"]})
    assert response.status_code == 200
    assert (await client.get("/api/v1/me")).status_code == 401
    async with factory() as session:
        assert not (await session.execute(select(sessions))).all()
        events = (await session.execute(select(audit_events))).mappings().all()
        assert [e["action"] for e in events] == ["auth.login", "auth.logout"]
        assert all(e["request_id"] for e in events)
        assert PASSWORD not in str(events) and token not in str(events)


@pytest.mark.asyncio
@pytest.mark.parametrize("case", ["expired", "disabled", "invalid"])
async def test_expired_disabled_invalid_sessions_rejected(auth_env, case):
    from app.models.access import sessions, users
    _, client, factory = auth_env
    await add_user(factory)
    assert (await login(client)).status_code == 200
    async with factory() as session:
        if case == "expired":
            await session.execute(update(sessions).values(expires_at=datetime.now(timezone.utc)-timedelta(seconds=1)))
        elif case == "disabled":
            await session.execute(update(users).values(disabled=True))
        else:
            client.cookies.set("analytics_session", "made-up", domain="testserver.local", path="/api/v1")
        await session.commit()
    response = await client.get("/api/v1/me")
    assert response.status_code == 401
    assert response.json()["request_id"]


@pytest.mark.asyncio
@pytest.mark.parametrize("headers", [{}, {"X-CSRF-Token": "wrong"},
    {"Origin": "https://evil.test", "X-CSRF-Token": "valid"}, {"Origin": "null"}])
async def test_logout_rejects_csrf_or_untrusted_origin(auth_env, headers):
    _, client, factory = auth_env
    await add_user(factory)
    body = (await login(client)).json()
    headers = {k: body["csrf_token"] if v == "valid" else v for k, v in headers.items()}
    response = await client.post("/api/v1/auth/logout", headers=headers)
    assert response.status_code == 403
    assert (await client.get("/api/v1/me")).status_code == 200


@pytest.mark.asyncio
async def test_login_requires_explicit_trusted_origin(auth_env):
    _, client, factory = auth_env
    await add_user(factory)
    for origin in [None, "https://evil.test", "null"]:
        client.headers.pop("Origin", None)
        response = await client.post("/api/v1/auth/login", headers={} if origin is None else {"Origin": origin},
                                     json={"email": "admin@example.test", "password": PASSWORD})
        assert response.status_code == 403


@pytest.mark.asyncio
async def test_wrong_unknown_and_disabled_credentials_have_identical_errors(auth_env):
    _, client, factory = auth_env
    await add_user(factory, disabled=True)
    disabled = await login(client)
    unknown = await login(client, "unknown@example.test")
    wrong = await client.post("/api/v1/auth/login", json={"email": "admin@example.test", "password": "wrong"})
    bodies = []
    for response in [disabled, unknown, wrong]:
        assert response.status_code == 401
        body = response.json()
        assert PASSWORD not in str(body)
        body.pop("request_id")
        bodies.append(body)
    assert bodies[0] == bodies[1] == bodies[2]


@pytest.mark.asyncio
async def test_bootstrap_secret_consumed_once_and_cli_cannot_rebootstrap(auth_env):
    from app.cli.bootstrap_admin import bootstrap_admin, BootstrapUnavailable
    from app.models.access import users, audit_events
    _, client, factory = auth_env
    async with factory() as session:
        secret = await bootstrap_admin(session, "first@example.test")
    assert len(secret) >= 32
    request = {"email": "first@example.test", "password": secret}
    pending = await client.post("/api/v1/auth/login", json=request)
    assert pending.status_code == 422 and pending.json()["type"].endswith("bootstrap_password_required")
    response = await client.post("/api/v1/auth/login", json={**request, "new_password": PASSWORD})
    assert response.status_code == 200, response.text
    assert (await client.post("/api/v1/auth/login", json={**request, "new_password": PASSWORD})).status_code == 401
    assert (await login(client, "first@example.test")).status_code == 200
    async with factory() as session:
        row = (await session.execute(select(users))).mappings().one()
        assert not row["bootstrap_pending"] and row["password_hash"].startswith("$argon2id$")
        events = (await session.execute(select(audit_events))).mappings().all()
        assert secret not in str(events) and PASSWORD not in str(events)
        with pytest.raises(BootstrapUnavailable):
            await bootstrap_admin(session, "another@example.test")


@pytest.mark.asyncio
async def test_concurrent_bootstrap_login_consumes_secret_once(auth_env):
    import asyncio
    from app.cli.bootstrap_admin import bootstrap_admin
    app, _, factory = auth_env
    async with factory() as session:
        secret = await bootstrap_admin(session, "first@example.test")
    async def attempt():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=ORIGIN) as client:
            return await client.post("/api/v1/auth/login", headers={"Origin": ORIGIN},
                json={"email": "first@example.test", "password": secret, "new_password": PASSWORD})
    assert sorted(r.status_code for r in await asyncio.gather(attempt(), attempt())) == [200, 401]


@pytest.mark.asyncio
async def test_secure_cookie_mode_and_bounded_login_rate_limit(auth_env):
    app, client, factory = auth_env
    await add_user(factory)
    app.state.settings.session_cookie_secure = True
    response = await login(client)
    assert response.status_code == 200 and "; secure" in response.headers["set-cookie"].lower()
    # Fresh app limiter has the configured capacity; diverse account names cannot bypass the IP limit.
    for n in range(29):
        assert (await login(client, f"unknown{n}@example.test")).status_code == 401
    limited = await login(client)
    assert limited.status_code == 429 and limited.headers["retry-after"]
    assert len(app.state.login_limiter.buckets) <= app.state.settings.login_rate_max_keys


@pytest.mark.asyncio
async def test_typed_redacted_validation_and_dependency_errors(auth_env):
    app, client, factory = auth_env
    response = await client.post("/api/v1/auth/login", json={"email": "admin@example.test", "password": "sensitive" * 500})
    assert response.status_code == 422
    body = response.json()
    assert {"type", "title", "status", "detail", "request_id", "errors"} <= body.keys()
    assert "sensitive" not in str(body)
    await add_user(factory)
    assert (await login(client)).status_code == 200
    async with factory() as session:
        await session.execute(text("DROP TABLE sessions"))
        await session.commit()
    response = await client.get("/api/v1/me")
    assert response.status_code == 503
    body = response.json()
    assert body["detail"] == "Database unavailable" and body["request_id"]
    assert "SELECT" not in str(body) and "password" not in str(body)


def test_password_and_rate_limiter_security_contract():
    from app.auth.local import hash_password, verify_password, LoginLimiter
    digest = hash_password(PASSWORD)
    assert digest.startswith("$argon2id$") and digest != hash_password(PASSWORD)
    assert verify_password(digest, PASSWORD) and not verify_password(digest, "wrong")
    assert not verify_password("invalid-hash", PASSWORD)
    limiter = LoginLimiter(limit=2, window_seconds=60, max_keys=2)
    assert limiter.allow("first", now=0) and limiter.allow("first", now=1)
    assert not limiter.allow("first", now=2)
    assert limiter.allow("second", now=2)
    assert not limiter.allow("third", now=3)  # Full capacity fails closed; cannot evict a throttled key.
    assert len(limiter.buckets) == 2 and limiter.allow("third", now=61)


@pytest.mark.asyncio
async def test_concurrent_first_admin_cli_provisioning_has_one_winner(auth_env):
    import asyncio
    from app.cli.bootstrap_admin import bootstrap_admin, BootstrapUnavailable
    _, _, factory = auth_env
    async def attempt(n):
        async with factory() as session:
            try:
                return await bootstrap_admin(session, f"first{n}@example.test")
            except BootstrapUnavailable:
                return None
    secrets = await asyncio.gather(attempt(1), attempt(2))
    assert sum(secret is not None for secret in secrets) == 1


@pytest.mark.asyncio
async def test_logout_revokes_copied_cookie(auth_env):
    app, client, factory = auth_env
    await add_user(factory)
    body = (await login(client)).json()
    token = client.cookies["analytics_session"]
    assert (await client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": body["csrf_token"]})).status_code == 200
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=ORIGIN,
                                headers={"Cookie": "analytics_session=" + token}) as attacker:
        assert (await attacker.get("/api/v1/me")).status_code == 401


@pytest.mark.asyncio
async def test_oidc_mode_disallows_local_password_login(auth_env):
    app, client, factory = auth_env
    await add_user(factory)
    app.state.settings.auth_mode = "oidc"
    client.base_url = httpx.URL("https://testserver")
    response = await login(client)
    assert response.status_code == 403 and response.json()["type"].endswith("local_login_unavailable")


def test_auth_configuration_bounds_and_origin_validation():
    from app.config import Settings
    from pydantic import ValidationError
    values = dict(database_url="postgresql+psycopg://u:password@postgres/db", session_secret="s" * 32)
    for name, value in [("session_ttl_seconds", 0), ("session_ttl_seconds", 604801),
                        ("login_rate_limit", 0), ("login_rate_max_keys", 0),
                        ("login_rate_window_seconds", 3601), ("trusted_origins", []),
                        ("trusted_origins", ["*"]), ("trusted_origins", ["https://example.test/path"]),
                        ("trusted_origins", ["https://user:pass@example.test"]),
                        ("trusted_origins", ["https://example.test:99999"])]:
        with pytest.raises(ValidationError):
            Settings(**values, **{name: value})


@pytest.mark.asyncio
async def test_unexpected_errors_have_redacted_typed_problem_and_request_id(auth_env, caplog):
    app, _, _ = auth_env
    @app.get("/api/v1/test-unexpected-error")
    async def broken():
        raise RuntimeError("private-password private-token postgresql://private-user@host/db")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app, raise_app_exceptions=False), base_url=ORIGIN) as client:
        response = await client.get("/api/v1/test-unexpected-error")
    assert response.status_code == 500
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    assert body["request_id"] == response.headers["x-request-id"]
    assert body["detail"] == "Request failed"
    for secret in ["private-password", "private-token", "private-user"]:
        assert secret not in response.text and secret not in caplog.text
