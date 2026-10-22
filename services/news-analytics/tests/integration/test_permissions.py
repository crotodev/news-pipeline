"""Role and ownership policy against persisted PostgreSQL objects."""
import os

import pytest
from sqlalchemy import select

from test_auth import auth_env, add_user, login

pytestmark = [pytest.mark.integration, pytest.mark.skipif(
    os.getenv("ANALYTICS_INTEGRATION") != "1", reason="requires Compose PostgreSQL")]


@pytest.mark.parametrize("role,permissions", [
    ("viewer", {"read"}), ("analyst", {"read", "analyze"}),
    ("operator", {"read", "analyze", "operate"}), ("admin", {"read", "analyze", "operate", "admin"})])
@pytest.mark.parametrize("permission", ["read", "analyze", "operate", "admin"])
def test_role_matrix(role, permissions, permission):
    from app.auth.permissions import Principal, enforce_permission
    from app.api.problems import Problem
    principal = Principal("u", "u@example.test", role)
    if permission in permissions:
        enforce_permission(principal, permission)
    else:
        with pytest.raises(Problem) as error:
            enforce_permission(principal, permission)
        assert error.value.status == 403


@pytest.mark.asyncio
@pytest.mark.parametrize("role", ["viewer", "analyst", "operator", "admin"])
async def test_repository_ownership_does_not_replace_role_and_hides_private_objects(auth_env, role):
    from app.auth.permissions import Principal, fetch_owned
    from app.api.problems import Problem
    from app.models.access import saved_views
    _, _, factory = auth_env
    await add_user(factory, id="owner", role=role)
    await add_user(factory, id="other")
    principal = Principal("owner", "owner@example.test", role)
    async with factory() as session:
        await session.execute(saved_views.insert(), [
            dict(id="own", owner_id="owner", visibility="private", title="Own", filter_spec={}, column_spec=[]),
            dict(id="secret", owner_id="other", visibility="private", title="Secret", filter_spec={}, column_spec=[]),
            dict(id="shared", owner_id="other", visibility="shared", title="Shared", filter_spec={}, column_spec=[])])
        await session.commit()
        assert (await fetch_owned(session, saved_views, "own", principal))["title"] == "Own"
        assert (await fetch_owned(session, saved_views, "shared", principal))["title"] == "Shared"
        failures = []
        for object_id in ["secret", "missing"]:
            with pytest.raises(Problem) as error:
                await fetch_owned(session, saved_views, object_id, principal)
            failures.append((error.value.status, error.value.detail))
        assert failures == [(404, "Resource not found"), (404, "Resource not found")]
        if role == "viewer":
            with pytest.raises(Problem) as error:
                await fetch_owned(session, saved_views, "own", principal, permission="analyze", write=True)
            assert error.value.status == 403
        else:
            assert (await fetch_owned(session, saved_views, "own", principal, permission="analyze", write=True))["id"] == "own"
            with pytest.raises(Problem) as error:
                await fetch_owned(session, saved_views, "shared", principal, permission="analyze", write=True)
            assert error.value.status == 404


@pytest.mark.asyncio
async def test_permission_dependency_enforces_server_roles_and_csrf(auth_env):
    from fastapi import Depends
    from app.auth.permissions import require_permission
    app, client, factory = auth_env
    @app.post("/api/v1/test-operate", dependencies=[Depends(require_permission("operate"))])
    async def operate():
        return {"status": "ok"}
    await add_user(factory, id="viewer", role="viewer")
    assert (await client.post("/api/v1/test-operate")).status_code == 401
    body = (await login(client, "viewer@example.test")).json()
    assert (await client.post("/api/v1/test-operate", headers={"X-CSRF-Token": body["csrf_token"]})).status_code == 403
    await add_user(factory, id="operator", role="operator")
    body = (await login(client, "operator@example.test")).json()
    assert (await client.post("/api/v1/test-operate")).status_code == 403
    assert (await client.post("/api/v1/test-operate", headers={"X-CSRF-Token": body["csrf_token"]})).status_code == 200


@pytest.mark.asyncio
async def test_audit_redacts_nested_secrets_and_shares_mutation_transaction(auth_env):
    from app.auth.audit import record_audit
    from app.models.access import audit_events, users
    _, _, factory = auth_env
    await add_user(factory)
    async with factory() as session:
        await record_audit(session, actor_id="admin", action="settings.update", target="integration:x",
            request_id="test-request", before={"password": "secret", "nested": {"token": "secret"}},
            after={"enabled": True, "secret_reference": "vault:private", "items": [{"authorization": "secret"}]})
        await session.commit()
        row = (await session.execute(select(audit_events))).mappings().one()
        assert row["before_redacted"] == {"password": "[REDACTED]", "nested": {"token": "[REDACTED]"}}
        assert row["after_redacted"] == {"enabled": True, "secret_reference": "[REDACTED]", "items": [{"authorization": "[REDACTED]"}]}
        await record_audit(session, actor_id="admin", action="rollback", target="user:admin", request_id="rollback")
        await session.rollback()
        assert len((await session.execute(select(audit_events))).all()) == 1


def test_access_migration_roundtrip_and_table_contract(database):
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine, inspect
    url, options = database
    engine = create_engine(url, connect_args=options)
    names = {"users", "sessions", "user_preferences", "source_settings", "integration_settings",
             "notification_destinations", "saved_views", "dashboards", "dashboard_revisions", "annotations", "audit_events"}
    with engine.begin() as connection:
        inspector = inspect(connection)
        assert names <= set(inspector.get_table_names())
        assert {fk["referred_table"] for fk in inspector.get_foreign_keys("dashboards")} == {"users", "dashboard_revisions"}
        config = Config("alembic.ini")
        config.attributes["connection"] = connection
        command.downgrade(config, "0001b_event_receipts")
        assert not names & set(inspect(connection).get_table_names())
        assert "article_revisions" in inspect(connection).get_table_names()
        command.upgrade(config, "head")
        assert names <= set(inspect(connection).get_table_names())
    engine.dispose()
