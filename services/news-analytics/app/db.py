"""Async SQLAlchemy resources shared by readiness and later repositories."""
from collections.abc import AsyncIterator
from math import ceil

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine

from app.config import Settings


def create_engine(settings: Settings) -> AsyncEngine:
    return create_async_engine(
        settings.database_url.get_secret_value(),
        pool_size=settings.database_pool_size,
        max_overflow=0,
        pool_timeout=settings.database_timeout_seconds,
        pool_pre_ping=True,
        hide_parameters=True,
        connect_args={
            "connect_timeout": max(1, ceil(settings.database_timeout_seconds)),
            "options": f"-c statement_timeout={ceil(settings.database_timeout_seconds * 1000)}",
        },
    )


def get_engine(request: Request) -> AsyncEngine:
    return request.app.state.engine


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    """A request owns its session; callers explicitly commit their transactions."""
    async with request.app.state.session_factory() as session:
        yield session
