"""Replay-safe Kafka ingestion with durable coverage and fenced DB ownership."""
import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import uuid4

from confluent_kafka import Consumer, KafkaError, KafkaException, TopicPartition
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError

from app.domain.normalization import Transport
from app.ingestion.leases import LeaseStore, LeaseToken, Partition, StaleOwner
from app.ingestion.projector import Projector
from app.models.articles import consumer_coverage, consumer_offsets, ingest_receipts

logger = logging.getLogger(__name__)
UTC = timezone.utc


class RecoveryRequired(RuntimeError):
    """History has missing coordinates; explicit operator recovery is required."""


@dataclass(frozen=True)
class Record:
    topic: str
    partition: int
    offset: int
    value: bytes
    timestamp: datetime | None = None


@dataclass(frozen=True)
class Assignment:
    token: LeaseToken
    next_offset: int
    recovery_required: bool


def _gap(gaps, start, end, reason):
    gap = dict(start=start, end=end, reason=reason)  # half-open [start, end)
    return gaps if gap in gaps else [*gaps, gap]


def blocking_gaps(coverage):
    """Only the exact recorded pre-bootstrap prefix lacks a durable obligation.

    Retain it as incomplete coverage for readers and alerts. Old parked histories
    use the same immutable initial baseline; no cursor movement is needed.
    """
    prefix = {'start': 0, 'end': coverage['initial_earliest'], 'reason': 'initial_retention'}
    return any(gap != prefix or coverage['initial_earliest'] <= 0 for gap in coverage['gaps'])


class Ingestor:
    """One-record transactions; Kafka offsets never select the replay cursor."""
    def __init__(self, sessions, *, group: str, generation: str, topic_kinds: dict,
                 owner: str | None = None, lease_seconds=30):
        if not group or not generation or not topic_kinds or any(
                kind not in ("raw", "enriched", "event") for kind in topic_kinds.values()):
            raise ValueError("invalid_ingestion_configuration")
        self.sessions = sessions
        self.group, self.generation = group, generation
        self.topic_kinds = dict(topic_kinds)
        self.owner = owner or uuid4().hex
        self.leases = LeaseStore(sessions, seconds=lease_seconds)

    def capabilities(self):
        return {"operational_history": "unavailable", "operational_history_reason": "receipt_only"}

    async def assign(self, topic, partition, earliest, highwater, *, topic_id=None) -> Assignment | None:
        if topic not in self.topic_kinds or partition < 0 or earliest < 0 or highwater < earliest:
            raise ValueError("invalid_partition_boundaries")
        identity = Partition(self.group, self.generation, topic, partition)
        token = await self.leases.acquire(identity, self.owner)
        if token is None:
            return None
        try:
            async with self.sessions() as session, session.begin():
                await self.leases.lock(session, token)
                await session.execute(insert(consumer_offsets).values(
                    **identity.values, next_offset=earliest, owner_epoch=token.epoch, topic_id=topic_id)
                    .on_conflict_do_nothing())
                cursor_row = (await session.execute(select(consumer_offsets)
                    .where(identity.where(consumer_offsets)))).mappings().one()
                cursor = cursor_row["next_offset"]
                coverage = (await session.execute(select(consumer_coverage)
                    .where(identity.where(consumer_coverage)))).mappings().one_or_none()
                if coverage is None:
                    gaps = _gap([], 0, earliest, "initial_retention") if earliest else []
                    await session.execute(insert(consumer_coverage).values(
                        **identity.values, topic_id=cursor_row["topic_id"], initial_earliest=earliest, initial_highwater=highwater,
                        observed_earliest=earliest, observed_highwater=highwater,
                        next_offset=cursor, complete_through=None, gaps=gaps,
                        status="gapped" if gaps else ("complete" if cursor >= highwater else "catching_up")))
                    coverage = (await session.execute(select(consumer_coverage)
                        .where(identity.where(consumer_coverage)))).mappings().one()
                gaps = coverage["gaps"]
                if topic_id and any(bound and bound != topic_id for bound in
                                    (cursor_row["topic_id"], coverage["topic_id"])):
                    gaps = _gap(gaps, cursor, cursor, "topic_identity_mismatch")
                if cursor < earliest:
                    gaps = _gap(gaps, cursor, earliest, "retention")
                elif cursor > highwater:
                    gaps = _gap(gaps, highwater, cursor, "offset_regression")
                status = "gapped" if gaps else ("complete" if cursor >= coverage["initial_highwater"] else "catching_up")
                await session.execute(update(consumer_coverage).where(identity.where(consumer_coverage))
                    .values(observed_earliest=earliest, observed_highwater=highwater,
                            gaps=gaps, status=status, updated_at=func.clock_timestamp()))
                await session.execute(update(consumer_offsets).where(identity.where(consumer_offsets))
                    .values(owner_epoch=token.epoch, updated_at=func.clock_timestamp()))
                await self.leases.lock(session, token, renew=False)
            return Assignment(token, cursor, blocking_gaps({**coverage, "gaps": gaps}))
        except BaseException:
            # Session rollback happens before release. DB outage may prevent release;
            # retaining a short-lived lease is safer than masking the original error.
            try:
                await self.leases.release(token)
            except SQLAlchemyError:
                pass
            raise

    async def process(self, record: Record, token: LeaseToken, *, hook=None) -> int:
        identity = token.partition
        if (identity.group, identity.generation, identity.topic, identity.partition) != (
                self.group, self.generation, record.topic, record.partition):
            raise StaleOwner("partition_token_mismatch")
        recovery = False
        async with self.sessions() as session, session.begin():
            await self.leases.lock(session, token)
            cursor = await session.scalar(select(consumer_offsets.c.next_offset)
                .where(identity.where(consumer_offsets), consumer_offsets.c.owner_epoch == token.epoch))
            if cursor is None:
                raise StaleOwner("partition_epoch_mismatch")
            coverage = (await session.execute(select(consumer_coverage)
                .where(identity.where(consumer_coverage)))).mappings().one()
            recovery = blocking_gaps(coverage)
            if record.offset > cursor and not recovery:
                await session.execute(update(consumer_coverage).where(identity.where(consumer_coverage))
                    .values(status="gapped", gaps=_gap(coverage["gaps"], cursor, record.offset, "noncontiguous"),
                            updated_at=func.clock_timestamp()))
                recovery = True
            if not recovery:
                transport = Transport(self.generation, record.topic, record.partition,
                                      record.offset, record.timestamp)
                if record.offset < cursor:
                    # A previously persisted duplicate must have its immutable receipt.
                    exists = await session.scalar(select(ingest_receipts.c.id)
                        .where(ingest_receipts.c.id == transport.receipt_id))
                    if exists is None:
                        raise RecoveryRequired("cursor_receipt_missing")
                await Projector(session).project(record.value, transport,
                    kind=self.topic_kinds[record.topic], received_at=datetime.now(UTC))
                next_offset = max(cursor, record.offset + 1)
                await session.execute(update(consumer_offsets).where(identity.where(consumer_offsets))
                    .values(next_offset=next_offset, updated_at=func.clock_timestamp()))
                await session.execute(update(consumer_coverage).where(identity.where(consumer_coverage))
                    .values(next_offset=next_offset, complete_through=next_offset - 1,
                            status="gapped" if coverage["gaps"] else "complete" if next_offset >= coverage["initial_highwater"] else "catching_up",
                            updated_at=func.clock_timestamp()))
                if hook:
                    await hook("before_commit")
            await self.leases.lock(session, token, renew=False)
        if recovery:
            raise RecoveryRequired("partition_history_gap")
        if hook:
            await hook("after_commit")
        return next_offset


class KafkaRunner:
    """Confluent callbacks bridge to the event loop while polling a worker thread.

    Polling, callbacks, assignment, seek and commits are serialized. Disable both
    auto-commit and auto-offset-store; ack only after the DB transaction commits.
    Leases also fence zombies while Kafka is still detecting a dead member.
    """
    def __init__(self, ingestor: Ingestor, bootstrap_servers: str, *, hook=None):
        self.ingestor, self.hook = ingestor, hook
        from confluent_kafka.admin import AdminClient
        self.admin = AdminClient({"bootstrap.servers": bootstrap_servers, "socket.timeout.ms": 2000})
        self.consumer = Consumer({
            "bootstrap.servers": bootstrap_servers, "group.id": ingestor.group,
            "enable.auto.commit": False, "enable.auto.offset.store": False,
            "auto.offset.reset": "error", "enable.partition.eof": True,
            "partition.assignment.strategy": "range", "session.timeout.ms": 6000,
            "max.poll.interval.ms": 300000, "allow.auto.create.topics": False,
        })
        self.assignments: dict[tuple[str, int], Assignment] = {}
        self.pending: set[tuple[str, int]] = set()
        self.revocations = 0
        self.status = "disconnected"
        self.loop = None
        self._renew_at = 0.0
        self._retry_at = 0.0
        self._closed = False

    async def start(self):
        self.loop = asyncio.get_running_loop()
        self.consumer.subscribe(list(self.ingestor.topic_kinds), on_assign=self._on_assign,
                                on_revoke=self._on_revoke, on_lost=self._on_revoke)
        self.status = "connecting"

    def _bridge(self, coroutine):
        return asyncio.run_coroutine_threadsafe(coroutine, self.loop).result()

    def _on_assign(self, consumer, partitions):
        assigned = []
        paused = []
        failure = None
        for part in partitions:
            key = (part.topic, part.partition)
            low, high = consumer.get_watermark_offsets(part, timeout=10, cached=False)
            try:
                from app.collector.kafka import observed_topic_ids
                identity = observed_topic_ids(self.admin, [part.topic]).get(part.topic)
                owned = self._bridge(self.ingestor.assign(*key, low, high, topic_id=identity))
            except SQLAlchemyError as error:
                # Finish assignment paused even if DB is unavailable. Retain its
                # coordinates so recovery can retry without another rebalance.
                failure = error
                owned = None
            if owned is None:
                self.pending.add(key)
                assigned.append(TopicPartition(*key, low))
                paused.append(TopicPartition(*key))
            else:
                self.assignments[key] = owned
                assigned.append(TopicPartition(*key, max(low, owned.next_offset)))
                if owned.recovery_required:
                    paused.append(TopicPartition(*key))
        consumer.assign(assigned)
        if paused:
            consumer.pause(paused)
        self._set_status()
        if failure is not None:
            raise failure

    def _on_revoke(self, consumer, partitions):
        self.revocations += 1
        revoked = []
        for part in partitions:
            key = (part.topic, part.partition)
            owned = self.assignments.pop(key, None)
            self.pending.discard(key)
            if owned:
                revoked.append(owned.token)
        failure = None
        for token in revoked:
            try:
                self._bridge(self.ingestor.leases.release(token))
            except SQLAlchemyError as error:
                # All revoked tokens are already discarded locally. A DB outage
                # leaves a bounded lease expiry, never a still-active local writer.
                failure = error
        self._set_status()
        if failure is not None:
            raise failure

    def _set_status(self):
        if any(assignment.recovery_required for assignment in self.assignments.values()):
            self.status = "recovery_required"
        elif self.pending:
            self.status = "waiting_for_lease"
        elif self.assignments:
            self.status = "running"
        else:
            self.status = "connecting"

    async def _maintain_leases(self):
        now = self.loop.time()
        if now >= self._renew_at:
            for key, owned in list(self.assignments.items()):
                try:
                    await self.ingestor.leases.renew(owned.token)
                except StaleOwner:
                    self.assignments.pop(key)
                    self.pending.add(key)
                    await asyncio.to_thread(self.consumer.pause, [TopicPartition(*key)])
            self._renew_at = now + min(5, self.ingestor.leases.duration.total_seconds() / 3)
        if self.pending and now >= self._retry_at:
            for key in list(self.pending):
                low, high = await asyncio.to_thread(self.consumer.get_watermark_offsets,
                    TopicPartition(*key), timeout=10, cached=False)
                from app.collector.kafka import observed_topic_ids
                identities = await asyncio.to_thread(observed_topic_ids, self.admin, [key[0]])
                owned = await self.ingestor.assign(*key, low, high, topic_id=identities.get(key[0]))
                if owned:
                    self.pending.remove(key)
                    self.assignments[key] = owned
                    # Gaps stay paused; offset-reset errors can stop Kafka fetching.
                    if not owned.recovery_required:
                        await asyncio.to_thread(self.consumer.seek, TopicPartition(*key, owned.next_offset))
                        await asyncio.to_thread(self.consumer.resume, [TopicPartition(*key)])
            self._retry_at = now + .5
        self._set_status()

    async def poll_once(self, timeout=.2):
        """One poll/write/ack cycle. Database errors rewind the unacked record."""
        message = None
        try:
            await self._maintain_leases()
            message = await asyncio.to_thread(self.consumer.poll, timeout)
            if message is None:
                return
            if message.error():
                if message.error().code() == KafkaError._PARTITION_EOF:
                    return
                if message.error().code() in (KafkaError._AUTO_OFFSET_RESET, KafkaError.OFFSET_OUT_OF_RANGE):
                    key = (message.topic(), message.partition())
                    owned = self.assignments.pop(key, None)
                    # Preserve retry coordinates before DB release can fail.
                    self.pending.add(key)
                    await asyncio.to_thread(self.consumer.pause, [TopicPartition(*key)])
                    self.status = "recovery_required"
                    if owned:
                        await self.ingestor.leases.release(owned.token)
                    return
                raise KafkaException(message.error())
            key = (message.topic(), message.partition())
            owned = self.assignments.get(key)
            if owned is None or owned.recovery_required:
                return
            _, milliseconds = message.timestamp()
            record = Record(*key, message.offset(), message.value() or b"",
                datetime.fromtimestamp(milliseconds / 1000, UTC) if milliseconds >= 0 else None)
            try:
                next_offset = await self.ingestor.process(record, owned.token, hook=self.hook)
            except RecoveryRequired:
                self.assignments[key] = Assignment(owned.token, owned.next_offset, True)
                await asyncio.to_thread(self.consumer.pause, [TopicPartition(*key)])
                self.status = "recovery_required"
                return
            except StaleOwner:
                self.assignments.pop(key, None)
                self.pending.add(key)
                await asyncio.to_thread(self.consumer.pause, [TopicPartition(*key)])
                self.status = "waiting_for_lease"
                return
            self.assignments[key] = Assignment(owned.token, next_offset, False)
            await asyncio.to_thread(self.consumer.commit,
                offsets=[TopicPartition(*key, next_offset)], asynchronous=False)
            self._set_status()
        except SQLAlchemyError:
            self.status = "database_unavailable"
            if message is not None and not message.error():
                await asyncio.to_thread(self.consumer.seek,
                    TopicPartition(message.topic(), message.partition(), message.offset()))
            raise
        except KafkaException:
            self.status = "disconnected"
            raise

    async def run(self, stop: asyncio.Event):
        await self.start()
        try:
            while not stop.is_set():
                try:
                    await self.poll_once()
                except (SQLAlchemyError, KafkaException):
                    # Fixed diagnostic excludes message payloads, URLs, and secrets.
                    logger.warning("ingestion_dependency_unavailable", extra={"state": self.status})
                    try:
                        await asyncio.wait_for(stop.wait(), timeout=1)
                    except TimeoutError:
                        pass
        finally:
            await self.close()

    async def close(self):
        if not self._closed:
            self._closed = True
            try:
                await asyncio.to_thread(self.consumer.close)
            finally:
                self.status = "disconnected"
