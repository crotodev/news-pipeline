"""Shared service imports and explicit test-only settings."""
import asyncio
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())


@pytest.fixture
def settings():
    from app.config import Settings

    return Settings(
        database_url="postgresql+psycopg://analytics:private-password@127.0.0.1:1/analytics_test",
        session_secret="test-session-secret-with-at-least-32-characters",
        database_timeout_seconds=1,
    )

def pytest_configure(config):
    # Root omnibus collection does not load this service's pyproject.toml.
    config.addinivalue_line("markers", "integration: requires isolated analytics PostgreSQL/Kafka")
