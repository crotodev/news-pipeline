"""Disposable local PostgreSQL review fixture through the real ingestion path."""

import asyncio
import json
from pathlib import Path
from datetime import datetime, timedelta, timezone
from alembic import command
from alembic.config import Config
from sqlalchemy import update
from sqlalchemy.ext.asyncio import async_sessionmaker
from app.config import Settings
from app.db import create_engine
from app.auth.local import hash_password
from app.models.access import users
from app.models.articles import inference_results
from app.models.operations import model_versions
from app.repositories.articles import ArticleRepository
from app.domain.normalization import Transport


async def seed():
    settings = Settings()
    assert "@postgres:5432/analytics_test" in settings.database_url.get_secret_value()
    engine = create_engine(settings)
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        for name, role in [("analyst", "analyst"), ("viewer", "viewer")]:
            await session.execute(
                users.insert().values(
                    id=name,
                    subject="local:" + name,
                    email=name + "@example.test",
                    password_hash=hash_password("local-quality-test-password"),
                    role=role,
                    disabled=False,
                )
            )
        for id, kind, labels in [
            ("sentiment-review-v1", "sentiment", ["negative", "neutral", "positive"]),
            ("topic-review-v1", "topic", ["politics", "science"]),
        ]:
            await session.execute(
                model_versions.insert().values(id=id, kind=kind, labels=labels)
            )
        await session.commit()
        repo = ArticleRepository(session)
        base = json.loads(
            Path("/workspace/contracts/analytics/v1/enriched-valid.json").read_text()
        )
        now = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(minutes=5)
        for i in range(5):
            value = dict(base)
            value.pop("_pipeline", None)
            value.pop("url_hash", None)
            value.update(
                url=f"https://example.test/quality/{i}",
                fingerprint="shared" if i < 2 else f"quality-{i}",
                title=f"Quality record {i}",
                text="Private browser fixture body",
                source="alpha",
                scraped_at=now.isoformat(),
                published_at=None if i < 2 else now.isoformat(),
                sentiment_label="positive",
                sentiment_score=0.8,
                category_label="politics",
                category_score=0.7,
                sentiment_error=None,
                category_error=None,
                llm_error=None,
            )
            if i == 4:
                value.update(text="", api_key="private-browser-token", extra="x" * 8000)
            await repo.ingest(
                json.dumps(value).encode(),
                Transport("quality-browser", "enriched", 0, i),
                received_at=now,
                origin="enriched",
            )
        await session.execute(
            update(inference_results).values(
                model_version_ids={
                    "sentiment": "sentiment-review-v1",
                    "topic": "topic-review-v1",
                }
            )
        )
        await session.commit()
    await engine.dispose()


if __name__ == "__main__":
    command.upgrade(Config("alembic.ini"), "head")
    asyncio.run(seed())
    import uvicorn

    uvicorn.run("app.main:create_app", factory=True, host="0.0.0.0", port=8000)
