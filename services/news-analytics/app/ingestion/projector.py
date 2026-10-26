"""Article and operational handlers inside the fenced receipt transaction."""
import hashlib
from datetime import datetime

from jsonschema import ValidationError
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.domain.contracts import validate_event
from app.domain.normalization import Transport, preview, utc
from app.models.articles import ingest_receipts, quarantine_records
from app.repositories.articles import ArticleRepository, IngestOutcome
from app.ingestion.events import project_event


class Projector:
    def __init__(self, session):
        self.session = session

    async def project(self, wire: bytes, transport: Transport, *, kind: str,
                      received_at: datetime) -> IngestOutcome:
        if not self.session.in_transaction():
            raise RuntimeError("project_requires_transaction")
        if kind in ("raw", "enriched"):
            return await ArticleRepository(self.session).project(
                wire, transport, received_at=received_at, origin=kind)
        if kind != "event":
            raise ValueError("unknown_topic_kind")
        digest = hashlib.sha256(wire).hexdigest()
        value, reason = None, None
        try:
            value = validate_event(wire)
            # PostgreSQL JSONB/text cannot retain NUL even in otherwise valid JSON.
            pending = [value]
            while pending:
                item = pending.pop()
                if isinstance(item, str) and "\x00" in item:
                    raise ValueError("unsupported_nul_character")
                if isinstance(item, dict):
                    pending.extend(item.keys())
                    pending.extend(item.values())
                elif isinstance(item, list):
                    pending.extend(item)
        except ValidationError:
            value, reason = None, "invalid_event_schema"
        except (ValueError, RecursionError, OverflowError):
            value, reason = None, "invalid_event_payload"
        inserted = await self.session.scalar(insert(ingest_receipts).values(
            id=transport.receipt_id, cluster_generation=transport.cluster_generation,
            topic=transport.topic, partition=transport.partition, offset=transport.offset,
            kafka_timestamp=utc(transport.kafka_timestamp) if transport.kafka_timestamp else None,
            received_at=utc(received_at), payload_hash=digest, payload_json=value, origin="event")
            .on_conflict_do_nothing().returning(ingest_receipts.c.id))
        if inserted is None:
            existing = (await self.session.execute(select(ingest_receipts)
                .where(ingest_receipts.c.id == transport.receipt_id))).mappings().one()
            if existing["payload_hash"] != digest or existing["origin"] != "event":
                raise ValueError("transport_payload_conflict")
            quarantined = await self.session.scalar(select(quarantine_records.c.receipt_id)
                .where(quarantine_records.c.receipt_id == transport.receipt_id))
            return IngestOutcome(transport.receipt_id, duplicate=True, quarantined=quarantined is not None)
        if reason:
            await self.session.execute(insert(quarantine_records).values(
                receipt_id=transport.receipt_id, reason=reason, preview=preview(wire), payload_hash=digest))
        if not reason:
            reason = await project_event(self.session, value, transport.receipt_id,
                wire=wire, payload_hash=digest)
        return IngestOutcome(transport.receipt_id, quarantined=bool(reason))
