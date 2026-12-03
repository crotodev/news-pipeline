"""Startup settings reject unsafe bounds and keep secrets out of diagnostics."""
import pytest
from pydantic import ValidationError

from app.config import Settings
from app.main import create_app


VALID = {
    "database_url": "postgresql+psycopg://analytics:private-password@127.0.0.1:1/analytics_test",
    "session_secret": "test-session-secret-with-at-least-32-characters",
}


def test_documented_defaults():
    settings = Settings(**VALID)
    assert [getattr(settings, f"retention_{kind}_days") for kind in
            ("article", "event", "metrics", "audit", "artifact", "rollup")] == [90, 7, 30, 180, 7, 365]
    assert (settings.page_default, settings.page_max, settings.replay_max) == (50, 200, 1000)
    assert settings.auth_mode == "local"


@pytest.mark.parametrize("field,value", [
    ("page_default", 0), ("page_default", 201), ("page_max", 201), ("page_max", 0),
    ("replay_max", 0), ("replay_max", 1001), ("database_pool_size", 0),
    ("database_timeout_seconds", 0), ("database_timeout_seconds", 61),
    ("cluster_generation", ""), ("cluster_generation", "bad generation"),
    ("checkpoint_generation", ""), ("kafka_bootstrap_servers", ""),
    ("kafka_bootstrap_servers", "http://kafka:9092"), ("kafka_bootstrap_servers", "kafka:99999"),
    ("auth_mode", "disabled"), ("session_secret", "short"),
    ("database_url", "sqlite:///analytics.db"),
])
def test_invalid_settings_fail_configuration(field, value):
    with pytest.raises(ValidationError):
        Settings(**(VALID | {field: value}))


@pytest.mark.parametrize("kind", ["article", "event", "metrics", "audit", "artifact", "rollup"])
@pytest.mark.parametrize("value", [0, 3651])
def test_retention_bounds(kind, value):
    with pytest.raises(ValidationError):
        Settings(**(VALID | {f"retention_{kind}_days": value}))


def test_page_default_cannot_exceed_page_max():
    with pytest.raises(ValidationError):
        Settings(**VALID, page_default=51, page_max=50)


def test_secret_is_required_and_redacted(monkeypatch):
    monkeypatch.delenv("ANALYTICS_SESSION_SECRET", raising=False)
    with pytest.raises(ValidationError):
        Settings(database_url=VALID["database_url"])
    settings = Settings(**VALID)
    assert "private-password" not in repr(settings)
    assert VALID["session_secret"] not in repr(settings)
    with pytest.raises(ValidationError) as error:
        Settings(**(VALID | {"database_url": "invalid://user:private-password@host"}))
    assert "private-password" not in str(error.value)


def test_environment_is_read_at_factory_startup(monkeypatch):
    monkeypatch.setenv("ANALYTICS_DATABASE_URL", VALID["database_url"])
    monkeypatch.setenv("ANALYTICS_SESSION_SECRET", VALID["session_secret"])
    monkeypatch.setenv("ANALYTICS_PAGE_MAX", "0")
    with pytest.raises(ValidationError):
        create_app()
    monkeypatch.setenv("ANALYTICS_PAGE_MAX", "100")
    assert create_app().state.settings.page_max == 100

@pytest.mark.parametrize("change", [
    {"session_cookie_secure": False}, {"trusted_origins": ["http://console.test"]},
    {"oidc_redirect_uri": "https://other.test/api/v1/auth/oidc/callback"},
    {"oidc_issuer_url": "http://provider.test"}, {"oidc_issuer_url": "https://user@host/path"},
    {"oidc_issuer_url": "https://provider.test/path?next=1"}, {"trusted_proxy_ips": ["*"]},
    {"oidc_group_roles": {"unknown": "superuser"}},
])
def test_oidc_shared_policy_rejects_unsafe_settings(change):
    config = dict(auth_mode="oidc", oidc_issuer_url="https://provider.test", oidc_client_id="client",
                  oidc_client_secret="fixture-only", oidc_redirect_uri="https://console.test/api/v1/auth/oidc/callback",
                  trusted_origins=["https://console.test"], session_cookie_secure=True)
    with pytest.raises(ValidationError):
        Settings(**(VALID | config | change))


def test_oidc_mode_requires_provider_configuration():
    with pytest.raises(ValidationError):
        Settings(**VALID, auth_mode="oidc")
    settings = Settings(**VALID, auth_mode="oidc", oidc_issuer_url="https://identity.example.test",
                        oidc_client_id="analytics", oidc_client_secret="oidc-private-secret",
                        session_cookie_secure=True, trusted_origins=["https://console.test"],
                        oidc_redirect_uri="https://console.test/api/v1/auth/oidc/callback")
    assert "oidc-private-secret" not in repr(settings)

@pytest.mark.parametrize("length", [0, 31])
def test_session_secret_minimum_boundary(length):
    with pytest.raises(ValidationError):
        Settings(**(VALID | {"session_secret": "x" * length}))
    assert Settings(**(VALID | {"session_secret": "x" * 32})).session_secret.get_secret_value() == "x" * 32


@pytest.mark.parametrize("change", [
    {"consumer_group": ""}, {"consumer_lease_seconds": 0}, {"consumer_lease_seconds": 121},
    {"raw_topic": "bad topic"}, {"raw_topic": "pipeline_events"},
])
def test_invalid_consumer_settings_fail_startup(change):
    with pytest.raises(ValidationError):
        Settings(**(VALID | change))


@pytest.mark.parametrize("change", [
    {"collector_timeout_seconds":0}, {"collector_timeout_seconds":31},
    {"collector_interval_seconds":0}, {"collector_freshness_seconds":0},
    {"collector_sources":["configured"]*65}, {"collector_sources":["https://article.test/id"]},
    {"collector_probe_urls":{"arbitrary-job":"http://localhost"}},
    {"collector_storage_paths":{"article-id":"/tmp"}},
])
def test_collector_configuration_budget_is_bounded(change):
    with pytest.raises(ValidationError): Settings(**(VALID | change))
