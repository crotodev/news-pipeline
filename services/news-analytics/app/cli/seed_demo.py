"""Load deterministic, explicitly synthetic import rows into the isolated demo."""
import asyncio
from datetime import datetime, timezone
import hashlib
import json
import os

from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.config import Settings
from app.db import create_engine
from app.domain.normalization import ImportTransport
from app.repositories.articles import ArticleRepository

OBSERVED = datetime(2026, 10, 17, 12, tzinfo=timezone.utc)
TITLES = ("Community solar project opens", "Researchers publish a water survey",
          "City museum announces its winter program")


def demo_rows():
    for i, title in enumerate(TITLES):
        article = dict(source="demo.example", title=title, author="Demo newsroom",
                       text=f"Synthetic demonstration article about {title.lower()}.",
                       url=f"https://demo.example/articles/{i + 1}",
                       published_at=OBSERVED.isoformat(), scraped_at=OBSERVED.isoformat())
        yield json.dumps(article, sort_keys=True, separators=(",", ":")).encode()


async def seed():
    if not os.environ.get("COMPOSE_PROJECT_NAME", "").endswith("-demo"):
        raise SystemExit("Use the dedicated demo Compose project")
    engine = create_engine(Settings())
    try:
        async with async_sessionmaker(engine)() as session, session.begin():
            if await session.scalar(text("select current_database()")) != "analytics_demo":
                raise SystemExit("Demo seeding requires the analytics_demo database")
            await session.execute(text("select pg_advisory_xact_lock(701031)"))
            rows = list(demo_rows())
            digest = hashlib.sha256(b"\n".join(rows)).hexdigest()
            for i, wire in enumerate(rows):
                evidence = dict(file_sha256=digest, row=i, kind="raw", source="synthetic_demo")
                result = await ArticleRepository(session).project(
                    wire, ImportTransport(digest, i, "raw", evidence), received_at=OBSERVED,
                    origin="import", import_kind="raw")
                if result.quarantined:
                    raise RuntimeError("Invalid demo article")
            print(f"Verified {len(rows)} synthetic demo articles")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(seed())
