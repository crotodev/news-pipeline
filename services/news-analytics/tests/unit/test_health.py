"""Health checks expose process/required-database status without secrets."""
from contextlib import asynccontextmanager

from fastapi.testclient import TestClient

from app.db import get_engine
from app.main import create_app


def test_liveness_stays_up_when_database_is_down(settings):
    with TestClient(create_app(settings)) as client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readiness_fails_when_real_postgresql_is_unreachable(settings):
    with TestClient(create_app(settings)) as client:
        response = client.get("/ready")
    assert response.status_code == 503
    assert response.json() == {"status": "unavailable", "database": "unavailable"}


def test_credential_bearing_errors_are_redacted_and_dependency_is_overridable(settings, caplog):
    class BrokenEngine:
        @asynccontextmanager
        async def connect(self):
            raise RuntimeError("postgresql://username:private-password@host/db token=private-token")
            yield

    app = create_app(settings)
    app.dependency_overrides[get_engine] = lambda: BrokenEngine()
    with TestClient(app) as client:
        response = client.get("/ready")
    assert response.status_code == 503
    for value in ("username", "private-password", "private-token", settings.session_secret.get_secret_value()):
        assert value not in response.text
        assert value not in caplog.text


def test_readiness_timeout_is_bounded(settings):
    import asyncio

    class HangingEngine:
        @asynccontextmanager
        async def connect(self):
            await asyncio.sleep(30)
            yield

    app = create_app(settings.model_copy(update={"database_timeout_seconds": 0.05}))
    app.dependency_overrides[get_engine] = lambda: HangingEngine()
    with TestClient(app) as client:
        response = client.get("/ready")
    assert response.status_code == 503


def test_lifespan_owns_independent_engine_and_session_factory(settings):
    first, second = create_app(settings), create_app(settings)
    assert not hasattr(first.state, "engine")
    with TestClient(first), TestClient(second):
        assert first.state.engine is not second.state.engine
        assert first.state.session_factory.kw["bind"] is first.state.engine
        assert second.state.session_factory.kw["expire_on_commit"] is False
    assert first.state.engine is None
    assert first.state.session_factory is None
