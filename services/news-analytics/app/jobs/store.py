"""Short owned transactions; PostgreSQL time is authoritative for every fence."""
import hashlib
import re
from dataclasses import dataclass, field
from datetime import timedelta
from uuid import uuid4

from sqlalchemy import (Table, Column, Text, Integer, BigInteger, Boolean, DateTime,
                        ForeignKey, select, update, func)
from sqlalchemy.dialects.postgresql import JSONB, insert
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.api.problems import Problem
from app.auth.permissions import Principal, enforce_permission
from app.domain.audit import record_job_audit
from app.jobs.handlers import HandlerRegistry, JobKind, RetryPolicy, canonical_job_payload
from app.models.access import users
from app.models.articles import metadata

jobs = Table('jobs', metadata,
    Column('id', Text, primary_key=True), Column('owner_id', Text, ForeignKey('users.id'), nullable=False),
    Column('type', Text, key='kind', nullable=False), Column('state', Text, nullable=False),
    Column('spec', JSONB, key='payload', nullable=False), Column('payload_hash', Text, nullable=False),
    Column('idempotency_key', Text, key='idempotency_hash', nullable=False), Column('request_id', Text, nullable=False),
    Column('retry_policy', Text, nullable=False), Column('max_attempts', Integer, nullable=False),
    Column('attempts', Integer, nullable=False), Column('lease_epoch', BigInteger, key='epoch', nullable=False),
    Column('lease_owner', Text), Column('lease_until', DateTime(timezone=True), key='lease_expires_at'),
    Column('progress', JSONB, nullable=False), Column('result', JSONB, nullable=False),
    Column('schedule_id', Text), Column('scheduled_for', DateTime(timezone=True)),
    Column('cancel_requested', Boolean, nullable=False), Column('error', Text, key='error_code'), Column('artifact_id', Text),
    Column('created_at', DateTime(timezone=True), nullable=False),
    Column('updated_at', DateTime(timezone=True), nullable=False))

# Label aliases keep the typed store interface stable while physical names match
# the shared migration contract used by later feature tasks.
JOB_FIELDS = tuple(column.label(column.key) for column in jobs.c)
job_attempts = Table('job_attempts', metadata,
    Column('job_id', Text, ForeignKey('jobs.id'), primary_key=True),
    Column('attempt', BigInteger, primary_key=True), Column('worker', Text, nullable=False),
    Column('started_at', DateTime(timezone=True), nullable=False),
    Column('finished_at', DateTime(timezone=True)), Column('outcome', Text, nullable=False),
    Column('retry_policy', Text))

PUBLIC_FIELDS = ('id','owner_id','kind','state','attempts','cancel_requested','error_code',
                 'artifact_id','created_at','updated_at')


@dataclass(frozen=True)
class Lease:
    id: str
    owner: str
    epoch: int
    kind: JobKind
    payload: dict = field(repr=False)
    retry_policy: RetryPolicy = RetryPolicy.OPERATOR_ONLY


def permission(kind):
    return 'admin' if kind == JobKind.RETENTION else 'analyze' if kind in (JobKind.EXPORT, JobKind.REPORT) else 'operate'


def public(row):
    return {key: row[key] for key in PUBLIC_FIELDS}


def fence(lease):
    return (jobs.c.id == lease.id, jobs.c.state == 'running', jobs.c.lease_owner == lease.owner,
            jobs.c.epoch == lease.epoch, jobs.c.lease_expires_at > func.clock_timestamp())


def retention_schedule_id(owner_id):
    return 'retention-byte-expiry:' + hashlib.sha256(owner_id.encode()).hexdigest()


class JobStore:
    def __init__(self, factory: async_sessionmaker, registry: HandlerRegistry):
        self.factory, self.registry = factory, registry

    async def _actor(self, session, actor, required):
        row = (await session.execute(select(users).where(users.c.id == actor.id,
            users.c.disabled.is_(False), users.c.bootstrap_pending.is_(False)).with_for_update())).mappings().one_or_none()
        if row is None:
            raise Problem(403, 'permission_denied', 'Permission denied')
        current = Principal(row['id'], row['email'], row['role'])
        enforce_permission(current, required)
        return current

    async def authorize_effect(self, session, lease, *, settings=None):
        if lease.kind not in (JobKind.IMPORT, JobKind.RETENTION):
            return
        row = (await session.execute(select(*JOB_FIELDS).where(*fence(lease)))).mappings().one()
        required = permission(lease.kind)
        if lease.kind == JobKind.RETENTION and row['schedule_id'] == retention_schedule_id(row['owner_id']):
            if settings is None or settings.retention_policy.owner_id != row['owner_id']:
                raise Problem(403, 'permission_denied', 'Scheduled retention delegation unavailable')
            required = 'operate'
        await self._actor(session, Principal(row['owner_id'], '', 'reader'), required)

    async def _owned(self, session, actor, id):
        row = (await session.execute(select(*JOB_FIELDS).where(jobs.c.id == id,
            jobs.c.owner_id == actor.id).with_for_update())).mappings().one_or_none()
        if row is None:
            raise Problem(404, 'resource_not_found', 'Resource not found')
        return row

    async def enqueue(self, actor: Principal, kind: JobKind, payload: dict, *,
                      idempotency_key: str, request_id: str, session=None,
                      schedule_id: str | None=None, scheduled_for=None):
        spec = self.registry.require(kind)
        validated, canonical = canonical_job_payload(spec.validate(payload))
        if not isinstance(idempotency_key, str) or not 1 <= len(idempotency_key) <= 256:
            raise Problem(422, 'job_specification', 'Invalid bounded job specification')
        payload_hash = hashlib.sha256(canonical).hexdigest()
        key_hash = hashlib.sha256(idempotency_key.encode()).hexdigest()
        async def persist(session):
            await self._actor(session, actor, 'operate' if kind == JobKind.RETENTION and schedule_id == retention_schedule_id(actor.id) else permission(kind))
            row = (await session.execute(insert(jobs).values(id=uuid4().hex,owner_id=actor.id,
                kind=kind.value,state='queued',payload=validated,payload_hash=payload_hash,
                idempotency_hash=key_hash,request_id=request_id,retry_policy=spec.retry_policy.value,
                max_attempts=spec.max_attempts,attempts=0,epoch=0,cancel_requested=False,
                schedule_id=schedule_id,scheduled_for=scheduled_for,
                created_at=func.clock_timestamp(),updated_at=func.clock_timestamp())
                .on_conflict_do_nothing(constraint='uq_job_idempotency').returning(*JOB_FIELDS))).mappings().one_or_none()
            if row is None:
                row = (await session.execute(select(*JOB_FIELDS).where(jobs.c.owner_id==actor.id,
                    jobs.c.idempotency_hash==key_hash))).mappings().one()
                if (row['kind'] != kind.value or row['payload_hash'] != payload_hash
                        or (row['schedule_id'], row['scheduled_for']) != (schedule_id, scheduled_for)):
                    raise Problem(409, 'job_idempotency_conflict', 'Idempotency key already used for another specification')
            else:
                await record_job_audit(session,row=row,action='enqueue',actor_id=actor.id,request_id=request_id)
            return public(row)

        if session is not None:
            return await persist(session)
        async with self.factory() as owned_session, owned_session.begin():
            return await persist(owned_session)

    async def get(self, actor: Principal, id: str):
        async with self.factory() as session, session.begin():
            row = await self._owned(session,actor,id)
            await self._actor(session,actor,'read')
            return public(row)

    async def cancel(self, actor: Principal, id: str, *, request_id: str):
        async with self.factory() as session, session.begin():
            row = await self._owned(session,actor,id)
            await self._actor(session,actor,permission(row['kind']))
            if row['kind'] in (JobKind.ALERT_EVALUATION, JobKind.ALERT_DELIVERY):
                raise Problem(409, 'job_cancel_state', 'Alert work is managed by the scheduler')
            if row['state'] in ('preview','queued','running') and not row['cancel_requested']:
                row = (await session.execute(update(jobs).where(jobs.c.id==id,
                    jobs.c.epoch==row['epoch'],jobs.c.lease_owner==row['lease_owner']).values(
                    state='cancelled' if row['state'] in ('preview','queued') else 'running',cancel_requested=True,
                    updated_at=func.clock_timestamp()).returning(*JOB_FIELDS))).mappings().one()
                await record_job_audit(session,row=row,action='cancel',actor_id=actor.id,
                    request_id=request_id,reason='user_request')
            return public(row)

    async def retry(self, actor: Principal, id: str, *, request_id: str, acknowledge_side_effects: bool=False):
        async with self.factory() as session, session.begin():
            row = await self._owned(session,actor,id)
            await self._actor(session,actor,'operate')
            await self._actor(session,actor,permission(row['kind']))
            if row['kind'] in (JobKind.ALERT_EVALUATION, JobKind.ALERT_DELIVERY):
                raise Problem(409, 'job_retry_state', 'Alert work is managed by the scheduler')
            spec = self.registry.require(JobKind(row['kind']))
            validated = spec.validate_wire(row['payload'])
            if row['kind']==JobKind.REPLAY and getattr(validated,'reason',None) is None:
                raise Problem(409,'replay_unconfirmed','A signed preview confirmation is required before replay execution')
            if row['state'] not in ('failed','interrupted'):
                raise Problem(409,'job_retry_state','Only failed or interrupted jobs can be retried')
            if not self._repeat_allowed(row,await self._attempt_policy(session,row),spec) and not acknowledge_side_effects:
                raise Problem(409,'job_retry_acknowledgement','Explicit acknowledgement of uncertain side effects required')
            row = (await session.execute(update(jobs).where(jobs.c.id==id).values(state='queued',
                attempts=0,cancel_requested=False,error_code=None,updated_at=func.clock_timestamp()).returning(*JOB_FIELDS))).mappings().one()
            await record_job_audit(session,row=row,action='retry',actor_id=actor.id,
                request_id=request_id,reason='operator_retry')
            return public(row)

    async def resolve_interrupted_crawl(self, actor, id, *, epoch, reason, shutdown_evidence, request_id):
        from app.auth.audit import record_audit
        async with self.factory() as session, session.begin():
            await self._actor(session, actor, 'admin')
            row = (await session.execute(select(*JOB_FIELDS).where(jobs.c.id == id,
                jobs.c.kind == JobKind.CRAWL).with_for_update())).mappings().one_or_none()
            if row is None:
                raise Problem(404, 'resource_not_found', 'Resource not found')
            active = await session.scalar(select(job_attempts.c.job_id).where(
                job_attempts.c.job_id == id, job_attempts.c.outcome == 'running').limit(1))
            if (row['state'] != 'interrupted' or row['epoch'] != epoch or active
                    or row['lease_owner'] is not None or row['lease_expires_at'] is not None):
                raise Problem(409, 'crawl_resolution_conflict', 'Refresh the interrupted attempt before resolving')
            attempt = (await session.execute(select(job_attempts).where(
                job_attempts.c.job_id == id, job_attempts.c.attempt == epoch))).mappings().one_or_none()
            if attempt is None or attempt['finished_at'] is None:
                raise Problem(409, 'crawl_resolution_conflict', 'Attempt is not quiescent')
            resolution = {'method':'operator_attested_shutdown', 'expected_epoch':epoch,
                'reason':reason, 'shutdown_evidence':shutdown_evidence, 'worker':attempt['worker'],
                'original_outcome':row['result'].get('worker_outcome'), 'resolved_by':actor.id}
            saved = (await session.execute(update(jobs).where(jobs.c.id == id).values(
                state='failed', error_code='interrupted_admin_resolved',
                result={**row['result'], 'resolution':resolution}, updated_at=func.clock_timestamp())
                .returning(*JOB_FIELDS))).mappings().one()
            await record_audit(session, actor_id=actor.id, action='crawl.resolve_interrupted',
                target='job:'+id, request_id=request_id, reason=reason,
                before={'state':row['state'],'epoch':epoch,'owner_id':row['owner_id']}, after=resolution)
            return public(saved)

    async def claim(self, owner: str, *, lease_seconds: float=30, kinds=None, crawl_spiders=None) -> Lease | None:
        self._validate_lease(owner,lease_seconds)
        async with self.factory() as session, session.begin():
            expired = (await session.execute(select(*JOB_FIELDS).where(jobs.c.state=='running',
                jobs.c.lease_expires_at<=func.clock_timestamp()).order_by(jobs.c.lease_expires_at,jobs.c.id)
                .limit(100).with_for_update(skip_locked=True))).mappings().all()
            for old in expired:
                safe = self._repeat_allowed(old,await self._attempt_policy(session,old))
                can_retry = safe and old['attempts']<old['max_attempts']
                # Pending intent alone cannot certify that unsafe remote effects
                # stopped when their process disappeared. Keep intent for operators.
                state = ('cancelled' if safe else 'interrupted') if old['cancel_requested'] else 'queued' if can_retry else 'interrupted'
                recovered = (await session.execute(update(jobs).where(jobs.c.id==old['id'],
                    jobs.c.lease_owner==old['lease_owner'],jobs.c.epoch==old['epoch'],
                    jobs.c.lease_expires_at<=func.clock_timestamp()).values(state=state,
                    lease_owner=None,lease_expires_at=None,error_code='lease_expired',
                    updated_at=func.clock_timestamp()).returning(*JOB_FIELDS))).mappings().one()
                await session.execute(update(job_attempts).where(job_attempts.c.job_id==old['id'],
                    job_attempts.c.attempt==old['epoch'],job_attempts.c.outcome=='running').values(
                    outcome='cancelled' if state=='cancelled' else 'interrupted',finished_at=func.clock_timestamp()))
                await record_job_audit(session,row=recovered,action='recover',request_id=old['request_id'],reason='lease_expired')
            # Analytics workers never dispatch crawls. The scoped HTTP adapter
            # alone asks for crawl claims, using the same durable state machine.
            eligible=[jobs.c.state=='queued',jobs.c.cancel_requested.is_(False)]
            eligible.append(jobs.c.kind.in_(kinds) if kinds is not None else jobs.c.kind!=JobKind.CRAWL)
            if crawl_spiders is not None:
                eligible.append(jobs.c.payload['spider'].astext.in_(crawl_spiders))
            if kinds is not None and JobKind.CRAWL in kinds:
                other=jobs.alias('source_blocker')
                eligible.append(~select(other.c.id).where(other.c.id!=jobs.c.id,
                    other.c.kind==JobKind.CRAWL,other.c.payload['spider'].astext==jobs.c.payload['spider'].astext,
                    other.c.state.in_(('running','interrupted'))).exists())
            candidates=(await session.execute(select(*JOB_FIELDS).where(*eligible)
                .order_by(jobs.c.created_at,jobs.c.id).limit(100 if kinds is not None and JobKind.CRAWL in kinds else 1).with_for_update(skip_locked=True))).mappings().all()
            row=None
            for candidate in candidates:
                if candidate['kind']==JobKind.CRAWL:
                    from app.jobs.crawls import CrawlPayload
                    from pydantic import ValidationError
                    try:
                        payload=CrawlPayload.model_validate(candidate['payload'],strict=True)
                        user=(await session.execute(select(users).where(users.c.id==candidate['owner_id']))).mappings().one()
                        if user['disabled'] or user['bootstrap_pending']:
                            raise Problem(403,'permission_denied','Permission denied')
                        enforce_permission(Principal(user['id'],user['email'],user['role']),'operate')
                    except (ValidationError,Problem):
                        await self._reject_queued_crawl(session,candidate)
                        continue
                    # Same source across every owner/schedule. The transaction
                    # lock closes the two-candidate race; interrupted uncertain
                    # work blocks automatic launches until acknowledged retry.
                    locked=await session.scalar(select(func.pg_try_advisory_xact_lock(
                        func.hashtextextended('managed-crawl:'+payload.spider,25))))
                    if not locked:
                        continue
                    blocked=await session.scalar(select(jobs.c.id).where(jobs.c.id!=candidate['id'],
                        jobs.c.kind==JobKind.CRAWL,jobs.c.payload['spider'].astext==payload.spider,
                        jobs.c.state.in_(('running','interrupted'))).limit(1))
                    if blocked is not None:
                        continue
                row=candidate
                break
            if row is None:
                return None
            if row['attempts'] > 0 and not self._repeat_allowed(row,await self._attempt_policy(session,row)):
                await self._interrupt(session,row,'retry_policy_changed')
                return None
            effective = RetryPolicy.SAFE_REPEAT if self._repeat_allowed(row,RetryPolicy.SAFE_REPEAT) else RetryPolicy.OPERATOR_ONLY
            row = (await session.execute(update(jobs).where(jobs.c.id==row['id']).values(state='running',
                epoch=jobs.c.epoch+1,attempts=jobs.c.attempts+1,lease_owner=owner,
                lease_expires_at=func.clock_timestamp()+timedelta(seconds=lease_seconds),error_code=None,
                **({'progress':{},'result':{}} if row['kind']==JobKind.CRAWL else {}),
                updated_at=func.clock_timestamp()).returning(*JOB_FIELDS))).mappings().one()
            await session.execute(job_attempts.insert().values(job_id=row['id'],attempt=row['epoch'],
                worker=owner,started_at=func.clock_timestamp(),outcome='running',retry_policy=effective.value))
            await record_job_audit(session,row=row,action='claim',request_id=row['request_id'])
            return Lease(row['id'],owner,row['epoch'],JobKind(row['kind']),row['payload'],effective)

    async def _reject_queued_crawl(self, session, row):
        # This boundary precedes claim/dispatch and every child effect. A known
        # prelaunch rejection is not evidence of an uncertain running attempt.
        rejected=(await session.execute(update(jobs).where(jobs.c.id==row['id'],
            jobs.c.state=='queued',jobs.c.epoch==row['epoch']).values(state='failed',
                error_code='crawl_owner_or_spec_invalid',updated_at=func.clock_timestamp())
            .returning(*JOB_FIELDS))).mappings().one()
        await record_job_audit(session,row=rejected,action='finish',request_id=row['request_id'],
            reason='crawl_owner_or_spec_invalid')

    async def _attempt_policy(self, session, row):
        return await session.scalar(select(job_attempts.c.retry_policy).where(
            job_attempts.c.job_id==row['id'],job_attempts.c.attempt==row['epoch']))

    def _repeat_allowed(self, row, attempt_policy, spec=None):
        try:
            actual = spec or self.registry.require(JobKind(row['kind']))
        except Problem:
            return False
        return (attempt_policy==RetryPolicy.SAFE_REPEAT and row['retry_policy']==RetryPolicy.SAFE_REPEAT
            and actual.retry_policy==RetryPolicy.SAFE_REPEAT)

    async def _interrupt(self, session, row, code):
        predicates = [jobs.c.id==row['id'],jobs.c.state==row['state'],
            jobs.c.epoch==row['epoch'],jobs.c.lease_owner==row['lease_owner']]
        if row['state']=='running':
            predicates.append(jobs.c.lease_expires_at>func.clock_timestamp())
        updated = (await session.execute(update(jobs).where(*predicates).values(
                state='interrupted',lease_owner=None,lease_expires_at=None,error_code=code,
                updated_at=func.clock_timestamp()).returning(*JOB_FIELDS))).mappings().one_or_none()
        if updated is None:
            return
        if row['state']=='running':
            await session.execute(update(job_attempts).where(job_attempts.c.job_id==row['id'],
                job_attempts.c.attempt==row['epoch'],job_attempts.c.outcome=='running').values(
                    outcome='interrupted',finished_at=func.clock_timestamp()))
        await record_job_audit(session,row=updated,action='finish',request_id=row['request_id'],reason=code)

    async def prepare_dispatch(self, lease: Lease, spec) -> bool:
        """Recheck the actual captured worker handler, not a claim-time registry.

        attempts=1 denotes a first or explicitly authorized manual attempt;
        attempts>1 denotes automatic repetition. Only retry() resets the counter.
        """
        async with self.factory() as session, session.begin():
            row = (await session.execute(select(*JOB_FIELDS).where(*fence(lease))
                .with_for_update())).mappings().one_or_none()
            if row is None:
                return False
            # The lock may have waited; re-evaluate expiry in a new statement.
            valid = await session.scalar(select(jobs.c.id).where(*fence(lease)))
            if valid is None:
                return False
            effective = RetryPolicy.SAFE_REPEAT if self._repeat_allowed(row,await self._attempt_policy(session,row),spec) else RetryPolicy.OPERATOR_ONLY
            if row['attempts'] > 1 and effective!=RetryPolicy.SAFE_REPEAT:
                await self._interrupt(session,row,'retry_policy_changed')
                return False
            # Never upgrade an unsafe/unknown attempt, even if a second caller
            # captures another registry after execution already began.
            recorded = await session.scalar(update(job_attempts).where(
                job_attempts.c.job_id==lease.id,job_attempts.c.attempt==lease.epoch,
                job_attempts.c.worker==lease.owner,job_attempts.c.outcome=='running',
                select(jobs.c.id).where(*fence(lease)).exists()).values(
                    retry_policy=effective.value).returning(job_attempts.c.job_id))
            return recorded is not None

    @staticmethod
    def _validate_lease(owner,seconds):
        if not isinstance(owner,str) or not re.fullmatch(r'[A-Za-z0-9_.:-]{1,128}',owner) or not .1 <= seconds <= 300:
            raise ValueError('Invalid bounded worker lease')

    async def heartbeat(self, lease: Lease, *, lease_seconds: float=30) -> bool | None:
        self._validate_lease(lease.owner,lease_seconds)
        async with self.factory() as session, session.begin():
            # A single UPDATE can evaluate clock_timestamp before blocking on an
            # unchanged reader lock. Acquire the lock before the fresh-time write.
            await session.execute(select(jobs.c.id).where(jobs.c.id==lease.id).with_for_update())
            if lease.kind==JobKind.CRAWL:
                user=(await session.execute(select(users).join(jobs,jobs.c.owner_id==users.c.id)
                    .where(jobs.c.id==lease.id))).mappings().one_or_none()
                if (user is None or user['disabled'] or user['bootstrap_pending']
                        or user['role'] not in ('operator','admin')):
                    return None
            row = (await session.execute(update(jobs).where(*fence(lease)).values(
                lease_expires_at=func.clock_timestamp()+timedelta(seconds=lease_seconds),
                updated_at=func.clock_timestamp()).returning(jobs.c.cancel_requested))).one_or_none()
            return row[0] if row else None

    async def complete(self, lease: Lease, *, artifact_id: str | None=None) -> bool:
        """Return whether this lease recorded its terminal outcome."""
        self.registry.require(lease.kind)
        if artifact_id is not None and (not isinstance(artifact_id,str) or not re.fullmatch(r'[a-f0-9]{32,64}',artifact_id)):
            raise ValueError('Artifact identity required')
        return await self._finish(lease,'succeeded',artifact_id=artifact_id)

    async def fail(self, lease: Lease, *, retryable: bool=False, unsupported: bool=False,
                   cancellation_confirmed: bool=False, artifact_expired: bool=False) -> bool:
        return await self._finish(lease,'failed',retryable=retryable,unsupported=unsupported,
            cancellation_confirmed=cancellation_confirmed,artifact_expired=artifact_expired)

    async def report_crawl(self, lease: Lease, outcome: str) -> bool:
        if lease.kind!=JobKind.CRAWL or outcome not in ('succeeded','failed','cancelled','runtime_limit'):
            raise ValueError('Invalid crawl outcome')
        return await self._finish(lease,'succeeded' if outcome=='succeeded' else 'failed',
            cancellation_confirmed=outcome=='cancelled',result={'worker_outcome':outcome})

    async def _finish(self, lease, outcome, *, artifact_id=None,retryable=False,unsupported=False,
                      cancellation_confirmed=False,artifact_expired=False,result=None):
        async with self.factory() as session, session.begin():
            row = (await session.execute(select(*JOB_FIELDS).where(*fence(lease)).with_for_update())).mappings().one_or_none()
            if row is None:
                return False
            safe = self._repeat_allowed(row,await self._attempt_policy(session,row))
            if row['cancel_requested']:
                state='cancelled' if outcome=='succeeded' or cancellation_confirmed else 'interrupted'
            elif outcome=='succeeded':
                state='succeeded'
            elif unsupported:
                state='failed'
            elif not safe:
                state='interrupted'
            else:
                state='queued' if retryable and row['attempts']<row['max_attempts'] else 'failed'
            code = None if state=='cancelled' else 'handler_unsupported' if unsupported else 'handler_failed' if outcome=='failed' else None
            if state == 'failed' and artifact_expired:
                code = 'artifact_expired'
            values = dict(state=state, lease_owner=None, lease_expires_at=None, error_code=code,
                artifact_id=artifact_id if state == 'succeeded' else None,
                result=(row['result'] if result is None and lease.kind in (JobKind.IMPORT, JobKind.RETENTION) else result or {}),
                updated_at=func.clock_timestamp())
            finish = update(jobs).where(*fence(lease)).returning(*JOB_FIELDS)
            completed = None
            if values['artifact_id'] is not None:
                from app.storage.artifacts import artifact_id as owned_artifact_id, artifacts

                if lease.kind not in (JobKind.EXPORT, JobKind.REPORT) or artifact_id != owned_artifact_id(lease.id):
                    raise ValueError('Invalid artifact identity for job')
                identity = (artifacts.c.id == artifact_id, artifacts.c.job_id == lease.id,
                            artifacts.c.owner_id == row['owner_id'])
                artifact_state = artifacts.c.metadata['state'].as_string()
                stored_state = await session.scalar(select(artifact_state).where(*identity).with_for_update())
                if stored_state not in ('prepared', 'expired'):
                    raise ValueError('Job requires a prepared artifact')
                # A handler can spend the remaining TTL on checksum validation.
                # Test the clock in the same fenced statement that attaches the artifact.
                attachable = select(artifacts.c.id).where(*identity, artifact_state == 'prepared',
                    artifacts.c.expires_at > func.clock_timestamp()).exists()
                completed = (await session.execute(finish.where(attachable).values(**values))).mappings().one_or_none()
                if completed is None:
                    # The artifact row remains locked. An expired lease also makes this update a no-op.
                    values.update(state='failed', error_code='artifact_expired', artifact_id=None)
            if completed is None:
                completed = (await session.execute(finish.values(**values))).mappings().one_or_none()
            row = completed
            if row is None:
                return False
            state = row['state']
            await session.execute(update(job_attempts).where(job_attempts.c.job_id==lease.id,
                job_attempts.c.attempt==lease.epoch,job_attempts.c.worker==lease.owner,
                job_attempts.c.outcome=='running').values(finished_at=func.clock_timestamp(),
                    outcome='failed' if state=='queued' else state))
            await record_job_audit(session,row=row,action='finish',request_id=row['request_id'],reason=row['error_code'])
            return True
