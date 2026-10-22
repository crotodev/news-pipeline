"""Explicit, bounded repair of provable pre-migration receipt lineage."""

import argparse
import asyncio
import json
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import async_sessionmaker
from app.config import Settings
from app.db import create_engine
from app.repositories.articles import backfill_receipt_links


async def run(limit: int, after: str | None):
    settings = Settings()
    engine = create_engine(settings)
    try:
        async with async_sessionmaker(engine)() as session:
            await session.execute(select(func.set_config("statement_timeout", str(settings.article_timeout_ms), True)))
            result = await backfill_receipt_links(session, limit=limit, after=after)
            await session.commit()
            print(json.dumps(result))
    finally:
        await engine.dispose()


def main():
    parser = argparse.ArgumentParser(description="Backfill one page of provable receipt links; repeat using next_after")
    parser.add_argument("--limit", type=int, default=200)
    parser.add_argument("--after")
    args = parser.parse_args()
    if not 1 <= args.limit <= 1000:
        parser.error("limit requires 1 to 1000")
    try:
        asyncio.run(run(args.limit, args.after))
    except Exception:
        parser.exit(1, "Receipt backfill failed; no page was committed.\n")


if __name__ == "__main__":
    main()
