"""Application factory. Only non-sensitive liveness/readiness routes are public."""
import asyncio
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

from app.config import Settings
from app.api.audit import router as audit_router
from app.api.storage import router as storage_router
from app.api.settings import router as settings_router
from app.api.imports import router as imports_router
from app.api.replay import router as replay_router
from app.api.crawl_jobs import router as crawl_router
from app.api.alerts import router as alerts_router
from app.api.jobs import router as jobs_router
from app.jobs.handlers import HandlerRegistry
from app.jobs.runtime import registry
from app.storage.artifacts import ArtifactStorage
from app.api.exports import router as exports_router
from app.api.reports import router as reports_router
from app.api.workspace import router as workspace_router
from app.api.models import router as models_router
from app.api.quality import router as quality_router
from app.api.reviews import router as reviews_router
from app.api.auth import router as auth_router
from app.api.articles import router as article_router
from app.api.analytics import router as analytics_router
from app.api.operations_read import router as operations_router
from app.api.capabilities import router as capabilities_router
from app.api.problems import install_problems
from app.auth.local import LoginLimiter
from app.db import create_engine, get_engine


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings if settings is not None else Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        engine = create_engine(settings)
        app.state.engine = engine
        app.state.session_factory = async_sessionmaker(engine, expire_on_commit=False)
        export_engine = create_engine(settings.model_copy(update={'database_pool_size':settings.export_pool_size,'database_timeout_seconds':settings.export_timeout_ms/1000}))
        app.state.export_factory = async_sessionmaker(export_engine,expire_on_commit=False)
        app.state.artifact_storage = ArtifactStorage(settings,app.state.session_factory)
        app.state.job_registry = registry(settings,app.state.session_factory,app.state.export_factory,app.state.artifact_storage)
        try:
            yield
        finally:
            await export_engine.dispose()
            await engine.dispose()
            app.state.engine = None
            app.state.session_factory = None

    app = FastAPI(title="News Analytics", lifespan=lifespan)
    app.state.settings = settings
    app.state.job_registry = HandlerRegistry()
    app.state.login_limiter = LoginLimiter(settings.login_rate_limit, settings.login_rate_window_seconds,
                                          settings.login_rate_max_keys)
    install_problems(app)
    app.include_router(storage_router)
    app.include_router(settings_router)
    app.include_router(audit_router)
    app.include_router(imports_router)
    app.include_router(exports_router)
    app.include_router(reports_router)
    app.include_router(jobs_router)
    app.include_router(crawl_router)
    app.include_router(replay_router)
    app.include_router(alerts_router)
    app.include_router(workspace_router)
    app.include_router(models_router)
    app.include_router(quality_router)
    app.include_router(reviews_router)
    app.include_router(auth_router)
    app.include_router(article_router)
    app.include_router(analytics_router)
    app.include_router(operations_router)
    app.include_router(capabilities_router)

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/ready")
    async def ready(engine: Annotated[AsyncEngine, Depends(get_engine)]) -> JSONResponse:
        try:
            async with asyncio.timeout(settings.database_timeout_seconds):
                async with engine.connect() as connection:
                    await connection.execute(text("SELECT 1"))
        except Exception:
            # Deliberately omit exception text, URL, credentials and optional systems.
            return JSONResponse(status_code=503, content={"status": "unavailable", "database": "unavailable"})
        return JSONResponse(content={"status": "ready", "database": "ok"})

    return app
