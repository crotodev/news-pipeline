"""Seed isolated browser data and launch the normal worker beside the real API."""
import asyncio
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker
from app.auth.permissions import Principal
from app.config import Settings
from app.db import create_engine
from app.jobs.reports import reports
from app.jobs.runtime import registry
from app.jobs.schedules import schedules, tick
from app.repositories.workspace import WorkspaceRepository
from app.schemas.dashboard import DashboardDocument, DashboardWrite
from app.storage.artifacts import ArtifactStorage
from serve_article_api import seed


async def seed_report_pages():
    settings = Settings()
    assert '@postgres:5432/analytics_test' in settings.database_url.get_secret_value()
    engine = create_engine(settings)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    owner = 'web-test-admin'
    now = datetime.now(timezone.utc)
    older, newer = now - timedelta(days=1), now + timedelta(days=1)
    document = {'widgets': [{'id': 'count', 'title': 'Article count', 'query': {'metric': 'count'}}]}
    expired_document = {'widgets': [{'id': 'count', 'title': 'Expired range', 'query': {
        'metric': 'count', 'filters': {'from': (now - timedelta(days=369)).isoformat()},
    }}]}
    try:
        async with factory() as session, session.begin():
            workspace = WorkspaceRepository(session, Principal(owner, 'browser@example.test', 'admin'), 'seed', settings)
            for index in range(50):
                await workspace.create('dashboards', DashboardWrite(
                    title=f'New draft {index}', document=DashboardDocument()))
            await session.execute(text('UPDATE dashboards SET created_at=:newer'), {'newer': newer})
            for ident, title, query, due in [
                ('old-active', 'Archived schedule report', document, newer),
                ('old-failed', 'Expired range report', expired_document, older),
            ]:
                report = dict(id=ident, owner_id=owner, title=title, query_spec=query, version=1)
                await session.execute(reports.insert().values(**report, created_at=older))
                await session.execute(schedules.insert().values(
                    id=ident, owner_id=owner, report_id=ident, job_type='report',
                    spec={**report, 'dashboard_revision_id': None}, timezone='UTC',
                    schedule={'hour': 0, 'minute': 0}, next_run_at=due, paused=False, created_at=older))
            await session.execute(reports.insert(), [
                dict(id=f'new-report-{index}', owner_id=owner, title=f'New report {index}', query_spec=document,
                     created_at=newer) for index in range(50)
            ])
            await session.execute(schedules.insert(), [
                dict(id=f'new-schedule-{index}', owner_id=owner, report_id='old-active', job_type='report',
                     timezone='UTC', schedule={'hour': 9, 'minute': 0}, paused=True, created_at=newer)
                for index in range(50)
            ])
            await session.execute(text("""
                INSERT INTO jobs (id, owner_id, type, state, spec, payload_hash, idempotency_key,
                                  request_id, retry_policy, max_attempts, created_at)
                SELECT 'browser-job-' || i, :owner, 'report', 'cancelled', '{}', repeat('a',64),
                       lpad(i::text,64,'0'), 'seed', 'safe_repeat', 3, :newer
                FROM generate_series(1,50) AS i
            """), {'owner': owner, 'newer': newer})
        handlers = registry(settings, factory, factory, ArtifactStorage(settings, factory))
        assert await tick(factory, handlers, now=now) == 0
        async with factory() as session:
            assert await session.scalar(text("SELECT error_code FROM schedules WHERE id='old-failed'")) == 'report_query'
    finally:
        await engine.dispose()


if __name__=='__main__':
    command.upgrade(Config('alembic.ini'),'head')
    asyncio.run(seed())
    asyncio.run(seed_report_pages())
    worker=subprocess.Popen([sys.executable,'-m','app.jobs.main','worker'])
    try:
        import uvicorn
        uvicorn.run('app.main:create_app',factory=True,host='0.0.0.0',port=8000,access_log=False)
    finally:
        worker.terminate();worker.wait(timeout=10)
