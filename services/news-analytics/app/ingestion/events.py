"""Bounded recovery of receipt-only operational events from earlier ingestion."""
import argparse
import asyncio
import json
from jsonschema import ValidationError
from sqlalchemy.dialects.postgresql import insert
from app.domain.normalization import preview
from sqlalchemy import select, exists
from sqlalchemy.ext.asyncio import async_sessionmaker
from app.models.articles import ingest_receipts, quarantine_records
from app.domain.contracts import validate_event
from app.repositories.operations import OperationsRepository


async def project_event(session, value, receipt_id, *, wire, payload_hash):
    """Share the same savepoint/quarantine policy for live and recovered receipts."""
    try:
        async with session.begin_nested():
            await OperationsRepository(session).project(validate_event(value), receipt_id)
    except (ValueError, ValidationError) as exc:
        reason = str(exc) if str(exc) in {"logical_event_conflict", "invalid_operational_counter", "invalid_service_latency"} else "invalid_event_projection"
        await session.execute(insert(quarantine_records).values(receipt_id=receipt_id,
            reason=reason, preview=preview(wire), payload_hash=payload_hash))
        return True
    return False


async def recover_events(session, *, after_id=None, limit=100):
    """Project at most limit old receipts in caller's transaction; return keyset cursor.

    Restart from None safely. Concurrent live processing deduplicates by immutable
    event ID. Does not alter any source offsets, leases, receipt data or coverage.
    """
    if not session.in_transaction():
        raise RuntimeError("recovery_requires_transaction")
    if type(limit) is not int or not 1 <= limit <= 1000:
        raise ValueError("invalid_recovery_limit")
    query = select(ingest_receipts.c.id, ingest_receipts.c.payload_json, ingest_receipts.c.payload_hash).where(
        ingest_receipts.c.origin == "event", ingest_receipts.c.payload_json.is_not(None),
        ~exists(select(quarantine_records.c.receipt_id).where(quarantine_records.c.receipt_id == ingest_receipts.c.id)))
    if after_id is not None:
        query = query.where(ingest_receipts.c.id > after_id)
    rows = (await session.execute(query.order_by(ingest_receipts.c.id).limit(limit))).all()
    for receipt_id, value, payload_hash in rows:
        await project_event(session, value, receipt_id,
            wire=json.dumps(value, ensure_ascii=False).encode("utf-8"), payload_hash=payload_hash)
    return rows[-1][0] if rows else None


async def recover(limit):
    from app.config import Settings
    from app.db import create_engine
    engine = create_engine(Settings())
    factory = async_sessionmaker(engine, expire_on_commit=False)
    cursor = None
    try:
        while True:
            async with factory() as session, session.begin():
                next_cursor = await recover_events(session, after_id=cursor, limit=limit)
            if next_cursor is None:
                break
            cursor = next_cursor
    finally:
        await engine.dispose()


def main():
    parser = argparse.ArgumentParser(description="Recover journaled operational event receipts in bounded transactions")
    parser.add_argument("--page-size", type=int, default=100)
    args = parser.parse_args()
    asyncio.run(recover(args.page_size))


if __name__ == "__main__":
    main()
