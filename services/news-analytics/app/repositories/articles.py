"""Transactional PostgreSQL projection; transport and logical identities stay distinct."""
import hashlib
import json
from dataclasses import dataclass
from datetime import datetime

from jsonschema import ValidationError
from sqlalchemy import BigInteger, cast, select, update, func, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.normalization import ImportTransport, Transport, decode, normalize, preview, utc
from app.models import articles as tables


@dataclass(frozen=True)
class IngestOutcome:
    receipt_id: str
    duplicate: bool = False
    quarantined: bool = False
    revision_id: str | None = None
    event_id: str | None = None
    processing_id: str | None = None


def _placeholder_order(observation) -> tuple:
    """Choose a canonical enriched observation from fixed receipt metadata.

    Source ordering wins first, then receipt time, validated scrape presence,
    replay identity and quality flags. Equal keys describe the same observation;
    database creation/update times never participate.
    """
    return (observation["ordering_key"], observation["received_at"],
            observation["scraped_at"] is not None, observation["replay_id"] or "",
            observation["quality_flags"])


class ArticleRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def ingest(self, wire: bytes, transport: Transport, *, received_at: datetime,
                     origin: str = "raw", import_kind: str | None = None) -> IngestOutcome:
        """Own and commit one receipt transaction (including durable quarantine)."""
        async with self.session.begin():
            return await self.project(wire, transport, received_at=received_at, origin=origin, import_kind=import_kind)

    async def project(self, wire: bytes, transport: Transport, *, received_at: datetime,
                      origin: str = "raw", import_kind: str | None = None,
                      import_analysis_source: str | None = None) -> IngestOutcome:
        """Project inside caller's transaction so consumer offsets can commit atomically.

        Caller owns the transaction and transport acknowledgment. For imports,
        wire is the normalized archive row used to compute the projection digest.
        The original archive analysis string, if supplied, lives in the expirable
        receipt payload alongside the other decoded fields.
        """
        if not self.session.in_transaction():
            raise RuntimeError("project_requires_transaction")
        if not isinstance(wire, bytes):
            raise ValueError("wire_requires_bytes")
        if origin not in ("raw", "enriched", "import"):
            raise ValueError("invalid_origin")
        if origin == "import" and (not isinstance(transport, ImportTransport) or import_kind not in ("raw", "enriched") or transport.kind != import_kind):
            raise ValueError("explicit_import_transport_and_kind_required")
        if origin != "import" and isinstance(transport, ImportTransport):
            raise ValueError("import_transport_origin_required")
        if import_analysis_source is not None and origin != "import":
            raise ValueError("analysis_source_requires_import")
        received_at = utc(received_at)
        kafka_timestamp = utc(transport.kafka_timestamp) if transport.kafka_timestamp else None
        receipt_id = transport.receipt_id
        digest = hashlib.sha256(wire).hexdigest()
        value = normalized = None
        reason = None
        try:
            value = decode(wire, import_analysis_source=import_analysis_source)
            normalized = normalize(value, transport, received_at, origin, digest, import_kind=import_kind)
        except ValidationError:
            reason = "invalid_article_schema"
        except (ValueError, RecursionError, OverflowError):
            reason = "invalid_article_payload"
        if normalized is not None and import_analysis_source is not None:
            value = {**value, "llm_analysis": import_analysis_source}
        receipt = dict(id=receipt_id, cluster_generation=transport.cluster_generation,
                       topic=transport.topic, partition=transport.partition, offset=transport.offset,
                       kafka_timestamp=kafka_timestamp, received_at=received_at, payload_hash=digest,
                       payload_json=value if normalized else None, origin=origin,
                       import_provenance=transport.provenance if origin == "import" else None)
        inserted = await self.session.scalar(insert(tables.ingest_receipts).values(**receipt)
            .on_conflict_do_nothing().returning(tables.ingest_receipts.c.id))
        if inserted is None:
            stored = (await self.session.execute(select(tables.ingest_receipts)
                .where(tables.ingest_receipts.c.id == receipt_id))).mappings().one()
            if stored["payload_hash"] != digest or stored["origin"] != origin:
                raise ValueError("transport_payload_conflict")
            quarantined = await self.session.scalar(select(tables.quarantine_records.c.receipt_id)
                .where(tables.quarantine_records.c.receipt_id == receipt_id))
            return IngestOutcome(receipt_id, duplicate=True, quarantined=quarantined is not None)
        if reason:
            await self.session.execute(insert(tables.quarantine_records).values(
                receipt_id=receipt_id, reason=reason, preview=preview(wire), payload_hash=digest))
            return IngestOutcome(receipt_id, quarantined=True)

        revision = normalized.revision
        observation = normalized.observation
        # Serializes only the affected URL, including absent latest/revision rows.
        # PostgreSQL releases this lock at transaction end; hash collisions are safe.
        await self.session.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:url_hash, 0))"),
                                   {"url_hash": revision["url_hash"]})
        prior_revision = (await self.session.execute(select(tables.article_revisions)
            .where(tables.article_revisions.c.id == revision["id"]))).mappings().one_or_none()
        if prior_revision is None:
            await self.session.execute(insert(tables.article_revisions).values(**revision))
        elif revision["provenance"]["canonical_order"] > prior_revision["provenance"]["canonical_order"]:
            # Raw source fields supersede enriched placeholders without touching
            # separately stored model results. Stable source order resolves ties.
            await self.session.execute(update(tables.article_revisions)
                .where(tables.article_revisions.c.id == revision["id"])
                .values(**revision, updated_at=func.now()))
        existing = (await self.session.execute(select(tables.article_observations)
            .where(tables.article_observations.c.event_id == observation["event_id"]))).mappings().one_or_none()
        if existing is None:
            await self.session.execute(insert(tables.article_observations).values(**observation))
        else:
            if existing["revision_id"] != revision["id"]:
                raise ValueError("event_revision_conflict")
            # Physical raw receipts supersede archive raw receipts, which in turn
            # supersede enriched placeholders. Keep the stable ID tie-breaker.
            current_raw = observation["raw_receipt_id"]
            prior_raw = existing["raw_receipt_id"]
            if current_raw is not None and prior_raw is not None:
                receipts = tables.ingest_receipts
                prior_origin = await self.session.scalar(select(receipts.c.origin).where(receipts.c.id == prior_raw))
                replace = (origin != "raw", current_raw) < (prior_origin != "raw", prior_raw)
            elif current_raw is not None:
                replace = True
            else:
                replace = (prior_raw is None and
                           _placeholder_order(observation) > _placeholder_order(existing))
            if replace:
                await self.session.execute(update(tables.article_observations)
                    .where(tables.article_observations.c.event_id == observation["event_id"])
                    .values(**observation, updated_at=func.now()))
        if normalized.result:
            result = normalized.result
            previous = (await self.session.execute(select(tables.inference_results)
                .where(tables.inference_results.c.id == result["id"]))).mappings().one_or_none()
            if previous is None:
                await self.session.execute(insert(tables.inference_results).values(**result))
            else:
                prior_pipeline = previous["provenance"].get("pipeline", {})
                current_pipeline = result["provenance"].get("pipeline", {})
                same_replay = bool(current_pipeline.get("replay_id")) and bool(current_pipeline.get("replay_of")) and (
                    prior_pipeline.get("replay_id") == current_pipeline["replay_id"]
                    and prior_pipeline.get("replay_of") == current_pipeline.get("replay_of"))
                different_input = previous["input_event_id"] != result["input_event_id"]
                if previous["revision_id"] != revision["id"] or (different_input and not same_replay):
                    raise ValueError("processing_revision_conflict")
                # A repeated send of one replay item is another physical attempt,
                # not a replacement logical prediction. Keep its first accepted
                # result and input reference together; receipts retain every body.
                if not (same_replay and different_input) and result["result_order"] > previous["result_order"]:
                    await self.session.execute(update(tables.inference_results)
                        .where(tables.inference_results.c.id == result["id"])
                        .values(**result, updated_at=func.now()))
            await self.session.execute(insert(tables.inference_attempts).values(**normalized.attempt))
        await self.session.execute(update(tables.ingest_receipts)
            .where(tables.ingest_receipts.c.id == receipt_id)
            .values(revision_id=revision["id"], observation_id=observation["event_id"], updated_at=func.now()))
        await self._refresh_latest(revision["url_hash"])
        return IngestOutcome(receipt_id, revision_id=revision["id"], event_id=observation["event_id"],
                             processing_id=normalized.result["id"] if normalized.result else None)

    async def _refresh_latest(self, url_hash: str) -> None:
        obs = tables.article_observations
        rev = tables.article_revisions
        # Extract typed keys so PostgreSQL JSONB's object/string comparison rules
        # do not accidentally define business ordering.
        key = obs.c.ordering_key
        observation = (await self.session.execute(select(obs).join(rev, obs.c.revision_id == rev.c.id)
            .where(rev.c.url_hash == url_hash)
            .order_by(key[0].as_string().desc(), key[1].as_string().desc(), key[2].as_string().desc(),
                      cast(key[3].as_string(), BigInteger).desc(), cast(key[4].as_string(), BigInteger).desc(), key[5].as_string().desc())
            .limit(1))).mappings().one()
        results = tables.inference_results
        order = results.c.result_order
        result_id = await self.session.scalar(select(results.c.id)
            .where(results.c.revision_id == observation["revision_id"])
            .order_by(order[0].as_integer().desc(), order[1].as_string().desc(),
                      order[2].as_string().desc(), results.c.id.desc()).limit(1))
        values = dict(url_hash=url_hash, observation_id=observation["event_id"],
                      revision_id=observation["revision_id"], result_id=result_id,
                      ordering_key=observation["ordering_key"])
        await self.session.execute(insert(tables.article_latest).values(**values)
            .on_conflict_do_update(index_elements=["url_hash"], set_={**values, "updated_at": func.now()}))


async def backfill_receipt_links(session: AsyncSession, *, limit: int = 200, after: str | None = None) -> dict:
    """One bounded, resumable page; caller owns transaction and persistence.

    Re-run the existing normalizer and only attach identities already present in
    the projection. Null/quarantined payloads and conflicts remain unresolved.
    No payload-derived SQL or article mutation is performed.
    """
    if not 1 <= limit <= 1000:
        raise ValueError("Backfill limit must be between 1 and 1000")
    receipts = tables.ingest_receipts
    statement = select(receipts).where(
        receipts.c.revision_id.is_(None), receipts.c.origin.in_(["raw", "enriched", "import"])
    )
    if after is not None:
        statement = statement.where(receipts.c.id > after)
    rows = (await session.execute(statement.order_by(receipts.c.id).limit(limit))).mappings().all()
    linked = 0
    for row in rows:
        if row["payload_json"] is None:
            continue
        try:
            value = decode(json.dumps(row["payload_json"], ensure_ascii=False, allow_nan=False).encode("utf-8"))
            provenance = row["import_provenance"] or {}
            transport = (ImportTransport(provenance["file_sha256"],provenance["row"],provenance["kind"],provenance)
                if row["origin"] == "import" else Transport(row["cluster_generation"],row["topic"],row["partition"],row["offset"],row["kafka_timestamp"]))
            normalized = normalize(
                value,
                transport,
                row["received_at"],
                row["origin"],
                row["payload_hash"],
                import_kind=provenance.get("kind"),
            )
        except (ValidationError, ValueError, TypeError, KeyError, RecursionError, OverflowError):
            continue
        rid = normalized.revision["id"]
        eid = normalized.observation["event_id"]
        existing = await session.scalar(
            select(tables.article_observations.c.event_id).where(
                tables.article_observations.c.event_id == eid, tables.article_observations.c.revision_id == rid
            )
        )
        if existing is None:
            continue
        await session.execute(
            update(receipts)
            .where(receipts.c.id == row["id"], receipts.c.revision_id.is_(None))
            .values(revision_id=rid, observation_id=eid, updated_at=func.now())
        )
        linked += 1
    return {"processed": len(rows), "linked": linked, "next_after": rows[-1]["id"] if len(rows) == limit else None}
