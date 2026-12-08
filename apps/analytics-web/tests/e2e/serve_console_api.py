"""Task 29's isolated accounts, static archive and inert worker capabilities."""
import asyncio
import json
import secrets
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import pyarrow as pa
import pyarrow.parquet as pq
import uvicorn
from alembic import command
from alembic.config import Config
from sqlalchemy.ext.asyncio import async_sessionmaker
from app.auth.local import hash_password
from app.config import Settings, CrawlWorkerCredential, ImportEntry, RetentionPolicy
from app.db import create_engine
from app.main import create_app
from app.models.access import users
from app.repositories.articles import ArticleRepository
from app.domain.normalization import Transport


async def seed(settings):
    engine = create_engine(settings)
    digest = hash_password("console-test-password-29")
    try:
        async with async_sessionmaker(engine)() as session, session.begin():
            for role in ("admin","operator","viewer"):
                await session.execute(users.insert().values(id=role, subject="local:"+role,
                    email=role+"@example.test", password_hash=digest, role=role))
            record = json.loads(Path("/workspace/contracts/analytics/v1/raw-valid.json").read_text())
            record.pop("_pipeline")
            outcome = await ArticleRepository(session).project(
                json.dumps(record).encode(), Transport("fixture", "raw_news", 0, 1),
                received_at=datetime.now(timezone.utc), origin="raw")
            assert outcome.revision_id and not outcome.quarantined
            return record
    finally:
        await engine.dispose()


if __name__ == "__main__":
    settings = Settings()
    assert "@postgres:5432/analytics_test" in settings.database_url.get_secret_value()
    command.upgrade(Config("alembic.ini"), "head")
    with TemporaryDirectory() as root:
        settings.crawl_workers = {"static-fixture":CrawlWorkerCredential(token=secrets.token_urlsafe(32),spiders=["cnn"])}
        settings.retention_policy = RetentionPolicy(raw_payload_days=7,owner_id="operator",chunk_rows=1)
        settings.import_roots = {"fixture":root}
        settings.import_catalog = {"static-news":ImportEntry(root="fixture",path="news.parquet",format="legacy",kind="raw")}
        record = asyncio.run(seed(settings))
        pq.write_table(pa.Table.from_pylist([record]),Path(root)/"news.parquet")
        # No worker loop, publisher, crawl process, schedule tick or network integration starts here.
        uvicorn.run(create_app(settings), host="0.0.0.0", port=8000,access_log=False)
