"""PostgreSQL row locks and monotonic epochs fence partition writers."""
import json
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert

from app.models.articles import consumer_leases


class StaleOwner(RuntimeError):
    """The caller no longer owns a live partition epoch."""


@dataclass(frozen=True)
class Partition:
    group: str
    generation: str
    topic: str
    partition: int

    @property
    def key(self) -> str:
        # Canonical tuple avoids delimiters colliding in user-configured names.
        return json.dumps([self.group, self.generation, self.topic, self.partition], separators=(",", ":"))

    @property
    def values(self) -> dict:
        return dict(group_name=self.group, cluster_generation=self.generation,
                    topic=self.topic, partition=self.partition)

    def where(self, table):
        return and_(*(table.c[name] == value for name, value in self.values.items()))


@dataclass(frozen=True)
class LeaseToken:
    partition: Partition
    owner: str
    epoch: int


class LeaseStore:
    def __init__(self, sessions, *, seconds=30):
        if seconds <= 0:
            raise ValueError("lease_seconds_must_be_positive")
        self.sessions = sessions
        self.duration = timedelta(seconds=seconds)

    async def acquire(self, partition: Partition, owner: str) -> LeaseToken | None:
        async with self.sessions() as session, session.begin():
            epoch = await session.scalar(insert(consumer_leases).values(
                partition_key=partition.key, owner=owner, epoch=1,
                expires_at=func.clock_timestamp() + self.duration)
                .on_conflict_do_update(index_elements=[consumer_leases.c.partition_key],
                    set_={"owner": owner, "epoch": consumer_leases.c.epoch + 1,
                          "expires_at": func.clock_timestamp() + self.duration,
                          "updated_at": func.clock_timestamp()},
                    where=or_(consumer_leases.c.expires_at <= func.clock_timestamp(),
                              consumer_leases.c.owner == owner))
                .returning(consumer_leases.c.epoch))
            return LeaseToken(partition, owner, epoch) if epoch is not None else None

    async def lock(self, session, token: LeaseToken, *, renew=True):
        """Hold the row lock until caller commit, serializing all epoch changes.

        Use the database wall clock, not transaction-start now() or host time.
        Even an owner that was valid on entry is rechecked immediately before
        commit; writes taking longer than the renewed lease roll back.
        """
        row = (await session.execute(select(consumer_leases)
            .where(consumer_leases.c.partition_key == token.partition.key)
            .with_for_update())).mappings().one_or_none()
        now = await session.scalar(select(func.clock_timestamp()))
        if row is None or row["owner"] != token.owner or row["epoch"] != token.epoch or row["expires_at"] <= now:
            raise StaleOwner("partition_lease_lost")
        if renew:
            await session.execute(update(consumer_leases)
                .where(consumer_leases.c.partition_key == token.partition.key)
                .values(expires_at=func.clock_timestamp() + self.duration,
                        updated_at=func.clock_timestamp()))

    async def renew(self, token: LeaseToken):
        async with self.sessions() as session, session.begin():
            await self.lock(session, token)

    async def release(self, token: LeaseToken):
        # Never delete the row: epochs must survive release and reassignment.
        async with self.sessions() as session, session.begin():
            await session.execute(update(consumer_leases).where(
                consumer_leases.c.partition_key == token.partition.key,
                consumer_leases.c.owner == token.owner,
                consumer_leases.c.epoch == token.epoch).values(
                    expires_at=func.clock_timestamp(), updated_at=func.clock_timestamp()))
