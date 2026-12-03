"""Code flow against an in-process HTTPS-origin provider and isolated PostgreSQL."""
import asyncio
import base64
import hashlib
import os
import secrets
import time
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
import pytest_asyncio
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from joserfc import jwt
from joserfc.jwk import RSAKey
from sqlalchemy import func, select, text, update

from test_auth import add_user, login

pytestmark = [pytest.mark.asyncio, pytest.mark.integration, pytest.mark.skipif(
    os.getenv("ANALYTICS_INTEGRATION") != "1", reason="requires isolated PostgreSQL")]
ORIGIN = "https://console.example.test"
ISSUER = "https://provider.example.test/tenant"
AUTH = "/api/v1/auth"
CALLBACK = AUTH + "/oidc/callback"


@pytest.fixture(scope="module")
def keys():
    return [RSAKey.generate_key(2048, {"kid": "fixture"}) for _ in range(2)]


@pytest_asyncio.fixture
async def env(ingestion_db, keys):
    from app.config import Settings
    from app.main import create_app
    factory, engine = ingestion_db
    settings = Settings(database_url=os.environ["ANALYTICS_DATABASE_URL"], session_secret="x" * 48,
        auth_mode="oidc", oidc_issuer_url=ISSUER, oidc_client_id="console", oidc_client_secret="fixture-only",
        oidc_redirect_uri=ORIGIN + CALLBACK, oidc_group_roles={"ops": "operator", "admins": "admin"},
        trusted_origins=[ORIGIN], session_cookie_secure=True, login_rate_limit=100)
    app = create_app(settings)
    app.state.session_factory = factory
    app.state.engine = engine
    provider = FastAPI()
    data = {"codes": {}, "claims": {}, "mode": "ok", "exchanges": 0}

    @provider.get("/tenant/.well-known/openid-configuration")
    async def discovery():
        if data["mode"] == "malformed":
            return {"issuer": ISSUER, "id_token_signing_alg_values_supported": None}
        if data["mode"] == "oversize":
            return {"unused": "x" * 65536}
        if data["mode"] == "outage":
            return JSONResponse({}, 503)
        return {"issuer": ISSUER, "authorization_endpoint": ISSUER + "/authorize",
                "token_endpoint": ("https://not-provider.test" if data["mode"] == "external" else ISSUER) + "/token",
                "jwks_uri": ISSUER + "/keys",
                "id_token_signing_alg_values_supported": ["RS256"]}

    @provider.get("/tenant/keys")
    async def jwks():
        return {"keys": [keys[0].as_dict(private=False)]}

    @provider.post("/tenant/token")
    async def token(request: Request):
        data["exchanges"] += 1
        form = parse_qs((await request.body()).decode())
        flow = data["codes"].pop(form["code"][0], None)
        expected = base64.b64encode(b"console:fixture-only").decode()
        verifier = form["code_verifier"][0].encode()
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier).digest()).decode().rstrip("=")
        if (not flow or challenge != flow["code_challenge"] or flow["code_challenge_method"] != "S256"
                or form["redirect_uri"] != [ORIGIN + CALLBACK] or form["grant_type"] != ["authorization_code"]
                or request.headers.get("authorization") != "Basic " + expected):
            return JSONResponse({}, 400)
        now = int(time.time())
        claims = {"iss": ISSUER, "sub": "fixture-id", "aud": "console", "exp": now + 120,
                  "iat": now, "nonce": flow["nonce"], "groups": ["ops"], "email": "reader@example.test",
                  "email_verified": True, **data["claims"]}
        signed = jwt.encode({"alg": "RS256", "kid": "fixture"}, claims, keys[data["mode"] == "wrong-key"])
        return {"id_token": signed, "access_token": "fixture-only-access", "token_type": "Bearer"}

    app.state.oidc_transport = httpx.ASGITransport(app=provider)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=ORIGIN,
                                headers={"Origin": ORIGIN}) as client:
        yield app, client, data, factory


async def begin(client, data):
    result = await client.get(AUTH + "/oidc/start", params={"return_to": "/overview"})
    assert result.status_code == 303
    cookie = result.headers["set-cookie"].lower()
    assert "httponly" in cookie and "secure" in cookie
    target = urlsplit(result.headers["location"])
    assert target.netloc == "provider.example.test"
    flow = {k: v[0] for k, v in parse_qs(target.query).items()}
    assert flow["redirect_uri"] == ORIGIN + CALLBACK and flow["response_type"] == "code"
    code = secrets.token_urlsafe()
    data["codes"][code] = flow
    return {"state": flow["state"], "code": code}


async def finish(client, data):
    return await client.get(CALLBACK, params=await begin(client, data))


async def test_oidc_success_replay_logout_and_audit(env):
    from app.models.access import audit_events
    _, client, data, factory = env
    query = await begin(client, data)
    first, second = await asyncio.gather(*(client.get(CALLBACK, params=query) for _ in range(2)))
    assert sorted([first.status_code, second.status_code]) == [303, 401]
    accepted = first if first.status_code == 303 else second
    assert accepted.headers["location"] == "/overview" and data["exchanges"] == 1
    me = (await client.get("/api/v1/me")).json()
    assert me["user"]["role"] == "operator"
    assert (await client.get("/api/v1/settings/users")).status_code == 403
    assert (await client.post(AUTH + "/logout", headers={"X-CSRF-Token": me["csrf_token"]})).is_success
    assert (await client.get("/api/v1/me")).status_code == 401
    async with factory() as session:
        events = str((await session.execute(select(audit_events))).all())
        assert "auth.oidc_login" in events
        assert all(value not in events for value in [query["code"], query["state"], "fixture-only", me["csrf_token"]])


@pytest.mark.parametrize("bad", ["nonce", "iss", "aud", "azp", "extra-aud", "exp", "wrong-key", "pkce", "state", "cookie"])
async def test_invalid_callback(env, bad):
    _, client, data, _ = env
    params = await begin(client, data)
    if bad == "extra-aud":
        data["claims"].update(aud=["console", "another"], azp="console")
    elif bad in ("nonce", "iss", "aud", "azp", "exp"):
        data["claims"][bad] = 1 if bad == "exp" else "invalid"
    elif bad == "wrong-key":
        data["mode"] = bad
    elif bad == "pkce":
        data["codes"][params["code"]]["code_challenge"] = "different"
    elif bad == "state":
        params["state"] = "x" * 43
    else:
        client.cookies.clear()
    assert (await client.get(CALLBACK, params=params)).status_code in (401, 503)
    assert (await client.get("/api/v1/me")).status_code == 401


async def test_return_allowlist_outage_and_least_privilege(env):
    _, client, data, _ = env
    assert (await client.get(AUTH + "/oidc/start", params={"return_to": "//external.example"})).status_code == 422
    for invalid_mode in ["outage", "malformed", "oversize", "external"]:
        data["mode"] = invalid_mode
        assert (await client.get(AUTH + "/oidc/start")).status_code == 503
    assert (await client.get("/api/v1/me")).status_code == 401
    data["mode"] = "ok"
    data["claims"]["groups"] = ["administrator@example.test"]
    assert (await finish(client, data)).status_code == 303
    assert (await client.get("/api/v1/me")).json()["user"]["role"] == "viewer"


async def test_ordinary_local_denied_emergency_audited_and_revocable(env):
    from app.models.access import audit_events
    app, client, _, factory = env
    await add_user(factory)
    assert (await login(client)).status_code == 403
    app.state.settings.oidc_emergency_user_id = "admin"
    assert (await login(client)).status_code == 200
    assert (await client.get("/api/v1/me")).status_code == 200
    app.state.settings.oidc_emergency_user_id = None
    assert (await client.get("/api/v1/me")).status_code == 401
    async with factory() as session:
        assert "auth.emergency_login" in (await session.scalars(select(audit_events.c.action))).all()


async def test_no_email_merge_and_provider_revocation(env):
    _, client, data, factory = env
    await add_user(factory)
    data["claims"].update(email="admin@example.test", groups=["admins"])
    assert (await finish(client, data)).status_code == 403
    data["claims"]["email"] = "other@example.test"
    assert (await finish(client, data)).status_code == 303
    old_cookie = client.cookies["analytics_session"]
    data["claims"]["groups"] = []
    assert (await finish(client, data)).status_code == 303
    assert (await client.get("/api/v1/me")).json()["user"]["role"] == "viewer"
    assert (await client.get("/api/v1/me", headers={"Cookie": "analytics_session=" + old_cookie})).status_code == 401


async def test_admin_cap_disabled_state_and_stale_edits(env):
    app, client, data, _ = env
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=ORIGIN,
                                headers={"Origin": ORIGIN}) as admin:
        data["claims"].update(sub="manager", email="manager@example.test", groups=["admins"])
        assert (await finish(admin, data)).status_code == 303
        admin.headers["X-CSRF-Token"] = (await admin.get("/api/v1/me")).json()["csrf_token"]
        data["claims"].update(sub="staff", email="staff@example.test", groups=["ops"])
        assert (await finish(client, data)).status_code == 303
        ident = (await client.get("/api/v1/me")).json()["user"]["id"]
        path = "/api/v1/settings/users/" + ident

        async def patch(role, observed, disabled=False):
            return await admin.patch(path, json={"role": role, "disabled": disabled, "reason": "access review",
                                                 "observed": {"role": observed, "disabled": False}})

        assert (await patch("admin", "operator")).status_code == 409
        assert (await patch("viewer", "operator")).status_code == 200
        assert (await patch("operator", "operator")).status_code == 409
        assert (await client.get("/api/v1/me")).status_code == 401
        assert (await finish(client, data)).status_code == 303
        assert (await client.get("/api/v1/me")).json()["user"]["role"] == "viewer"
        assert (await patch("operator", "viewer")).status_code == 200
        assert (await client.get("/api/v1/me")).status_code == 401
        assert (await patch("operator", "operator", disabled=True)).status_code == 200
        assert (await finish(client, data)).status_code == 403

        admin_id = (await admin.get("/api/v1/me")).json()["user"]["id"]
        await add_user(env[3], id="ineligible-local")
        last = await admin.patch("/api/v1/settings/users/" + admin_id, json={"role": "viewer", "disabled": False,
            "observed": {"role": "admin", "disabled": False}, "reason": "access review"})
        assert last.status_code == 409


async def test_expiry_browser_binding_provider_failure_consumes_flow(env):
    from app.models.access import oidc_flows
    app, client, data, factory = env
    params = await begin(client, data)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=ORIGIN) as other:
        assert (await other.get(CALLBACK, params=params)).status_code == 401
    async with factory() as session, session.begin():
        await session.execute(update(oidc_flows).values(expires_at=func.now()))
    assert (await client.get(CALLBACK, params=params)).status_code == 401
    params = await begin(client, data)
    data["mode"] = "outage"
    assert (await client.get(CALLBACK, params=params)).status_code == 503
    data["mode"] = "ok"
    assert (await client.get(CALLBACK, params=params)).status_code == 401
    assert data["exchanges"] == 0


async def test_shared_tls_and_direct_proxy_peer(env):
    from ipaddress import ip_address
    app, client, _, _ = env
    assert (await client.get("/api/v1/me")).headers["x-analytics-sign-in"] == "oidc"
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app, client=("192.0.2.2", 443)),
                                 base_url="http://console.example.test") as proxy:
        path = AUTH + "/oidc/start"
        assert (await proxy.get(path, headers={"X-Forwarded-Proto": "https"})).status_code == 403
        app.state.settings.trusted_proxy_ips = [ip_address("192.0.2.2")]
        assert (await proxy.get(path)).status_code == 403
        assert (await proxy.get(path, headers={"X-Forwarded-Proto": "http,https"})).status_code == 403
        res = await proxy.get(path, headers={"X-Forwarded-Proto": "https", "X-Forwarded-Host": "ignored.test"})
        assert res.status_code == 303
        assert parse_qs(urlsplit(res.headers["location"]).query)["redirect_uri"] == [ORIGIN + CALLBACK]
        assert (await proxy.get(ORIGIN + path)).status_code == 403


async def test_routing_path_drives_tls_and_headers(env, monkeypatch):
    from starlette.datastructures import URL
    app, client, _, _ = env
    # A presentation URL is independent of ASGI route selection. Exercise that boundary directly.
    monkeypatch.setattr(Request, "url", property(lambda self: URL("https://display.example.test/presentation")))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://console.example.test") as http:
        for probe in ("/health", "/ready"):
            assert (await http.get(probe)).status_code == 200
            assert (await http.get(probe + "/")).status_code == 403
        assert (await http.get("/api/v1/me")).status_code == 403
    anonymous = await client.get("/api/v1/me")
    assert anonymous.headers["x-analytics-sign-in"] == "oidc"
    assert anonymous.headers["cache-control"] == "no-store"
    assert (await client.get(AUTH + "/oidc/start")).headers["referrer-policy"] == "no-referrer"


async def test_authenticated_identity_advertises_provider_mode(env):
    app, client, data, _ = env
    assert (await finish(client, data)).status_code == 303
    for emergency, mode in [(None, "oidc"), ("recovery", "oidc-emergency")]:
        app.state.settings.oidc_emergency_user_id = emergency
        identity = await client.get("/api/v1/me")
        assert identity.status_code == 200 and identity.headers.get("x-analytics-sign-in") == mode


async def test_explicit_role_cap_prevents_downgrade(env):
    from alembic import command
    from alembic.config import Config
    from sqlalchemy.exc import DBAPIError
    from app.models.access import users
    _, client, data, factory = env
    data["claims"]["groups"] = ["admins"]
    assert (await finish(client, data)).status_code == 303
    ident = (await client.get("/api/v1/me")).json()["user"]["id"]
    async with factory() as session, session.begin():
        await session.execute(update(users).where(users.c.id == ident).values(role="viewer", oidc_role_cap="viewer"))

    def downgrade(connection):
        config = Config("alembic.ini")
        config.attributes["connection"] = connection
        command.downgrade(config, "0007_history_retention")

    with pytest.raises(DBAPIError, match="role caps prevent downgrade"):
        async with factory() as session, session.begin():
            await (await session.connection()).run_sync(downgrade)
    async with factory() as session:
        assert await session.scalar(text("SELECT version_num FROM alembic_version")) == "0008_oidc_auth"
        assert await session.scalar(select(users.c.oidc_role_cap).where(users.c.id == ident)) == "viewer"
    assert (await finish(client, data)).status_code == 303
    assert (await client.get("/api/v1/me")).json()["user"]["role"] == "viewer"


async def test_populated_0007_upgrade_and_auth_mode_switch(env):
    from alembic import command
    from alembic.config import Config
    from app.auth.sessions import hash_token
    from app.models.access import sessions, users
    app, client, _, factory = env
    settings = app.state.settings
    await add_user(factory)
    config = Config("alembic.ini")

    def migrate(connection, operation, revision):
        config.attributes["connection"] = connection
        operation(config, revision)

    token = secrets.token_urlsafe()
    async with factory() as session, session.begin():
        connection = await session.connection()
        await connection.run_sync(migrate, command.downgrade, "0007_history_retention")
        await session.execute(text("INSERT INTO sessions(token_hash,csrf_hash,user_id,expires_at) "
            "VALUES(:digest,:csrf,'admin',now() + interval '1 hour')"),
            {"digest": hash_token(token, settings), "csrf": "0" * 64})
        await connection.run_sync(migrate, command.upgrade, "head")
        assert await session.scalar(select(sessions.c.auth_method)) == "local"
        assert await session.scalar(select(users.c.oidc_role_cap)) is None
        assert await session.scalar(select(users.c.oidc_mapped_role)) is None
    headers = {"Cookie": "analytics_session=" + token}
    settings.oidc_emergency_user_id = "admin"
    assert (await client.get("/api/v1/me", headers=headers)).status_code == 401
    settings.auth_mode = "local"
    assert (await client.get("/api/v1/me", headers=headers)).status_code == 200
