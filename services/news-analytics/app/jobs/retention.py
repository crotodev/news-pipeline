"""Opt-in byte expiry; count snapshots precede effects, row/body expiry stays blocked."""
from datetime import datetime,timedelta,timezone
from pydantic import BaseModel,ConfigDict
from sqlalchemy import select,update,func,and_
from sqlalchemy.dialects.postgresql import insert
from app.config import RetentionPolicy
from app.models.articles import ingest_receipts
from app.models.history import analytics_rollups
from app.models.access import integration_settings
from app.jobs.handlers import HandlerSpec,JobKind,RetryPolicy,RetryableJobError
from sqlalchemy.exc import DBAPIError
from app.jobs.store import jobs,JobStore,retention_schedule_id
from app.queries.articles import article_rows,dataset_state
from app.auth.audit import record_audit
from app.storage.artifacts import artifacts, artifact_extension, owned_paths

DEFINITION='canonical-article-count-received-day-snapshot-v1'

class RetentionPayload(BaseModel):
    model_config=ConfigDict(extra='forbid')


RETENTION_ID = "retention-byte-expiry"


async def effective_policy(session, settings, *, lock=False):
    """A real row fences first-time edits as well as edits between worker chunks."""
    table = integration_settings
    statement = select(table.c.public_config, table.c.version, table.c.enabled).where(table.c.id == RETENTION_ID)
    if lock:
        await session.execute(insert(table).values(id=RETENTION_ID, kind="retention", enabled=False,
            public_config={}, version=1).on_conflict_do_nothing(index_elements=[table.c.id]))
        statement = statement.with_for_update()
    row = (await session.execute(statement)).mappings().one_or_none()
    startup = settings.retention_policy
    if not row or not row["enabled"]:
        return startup, 0
    saved = row["public_config"]
    # A later deployment can lower the capabilities granted to this policy.
    days = saved["raw_payload_days"]
    return startup.model_copy(update={
        "raw_payload_days": max(startup.raw_payload_days, days) if startup.raw_payload_days and days else None,
        "artifacts": startup.artifacts and saved["artifacts"],
    }), row["version"]


def policy_state(settings, policy=None):
    policy=policy or settings.retention_policy
    return {'raw_payload':'enabled' if policy.raw_payload_days else 'disabled',
        'raw_payload_days':policy.raw_payload_days,'artifacts':'enabled' if policy.artifacts else 'disabled',
        'article_detail':'blocked_unaggregated_queries','operational_events':'blocked_explanatory_evidence',
        'retained':'Article bodies, revisions, observations, results, receipts, source metadata, reviews, incidents, reports, replay identities and audits remain retained.',
        'aggregate_definition':DEFINITION,'aggregate_semantics':'snapshot','aggregate_grains':['receipt','revision'],
        'aggregate_time_basis':'received','aggregate_dimensions':[],'live_dashboard_substitution':False,
        'replay_after_payload_expiry':'unavailable','chunk_rows':policy.chunk_rows}


async def materialize_day(session,day,watermark,observed,cutoff):
    """Use the same canonical relation as direct queries; no incremental double counts."""
    end=day+timedelta(days=1)
    now=await session.scalar(select(func.clock_timestamp()))
    for grain in ('receipt','revision'):
        relation=article_rows(grain).subquery()
        direct=select(func.count()).select_from(relation).where(relation.c.received_at>=day,relation.c.received_at<end)
        count=await session.scalar(direct)
        coverage={'semantics':'snapshot','as_of':now.isoformat(),'observed_at':observed.isoformat() if observed else None,
            'complete_through':min(end,now).isoformat(),'complete_through_scope':'database_snapshot_not_upstream_history',
            'expiry_cutoff':cutoff.isoformat(),'detail_rows':'retained','article_bodies':'retained',
            'raw_payload':'may_be_expired','filters':'none','dimensions':'all','model_cohort':'all',
            'late_observations':'may_move_revision_bucket; refresh explicitly',
            'source_coverage':'partial','parity_verified':True}
        values=dict(definition_version=DEFINITION,grain=grain,time_basis='received',time_bucket=day,
            dimension_key='all',model_version_id='',window_end=end,counts={'article_count':count},sums={},
            coverage=coverage,source_watermark=watermark)
        await session.execute(insert(analytics_rollups).values(**values).on_conflict_do_update(
            index_elements=['definition_version','grain','time_basis','time_bucket','dimension_key','model_version_id'],
            set_={**values,'updated_at':func.now()}))
        stored=await session.scalar(select(analytics_rollups.c.counts).where(
            analytics_rollups.c.definition_version==DEFINITION,analytics_rollups.c.grain==grain,
            analytics_rollups.c.time_bucket==day,analytics_rollups.c.dimension_key=='all',analytics_rollups.c.model_version_id==''))
        if stored['article_count']!=await session.scalar(direct):raise ValueError('retention_aggregate_parity')


async def expire_artifacts(session,root,limit,context=None):
    """Exact owned terminal artifacts only; FK identities and explanatory metadata survive."""
    rows=(await session.execute(select(artifacts, jobs.c.kind.label('job_kind'), jobs.c.payload.label('job_payload')).join(jobs,jobs.c.id==artifacts.c.job_id).where(
        artifacts.c.expires_at<func.clock_timestamp(),jobs.c.state.in_(['succeeded','failed','cancelled','interrupted']),
        artifacts.c.metadata['state'].as_string()!='expired').order_by(artifacts.c.expires_at,artifacts.c.id)
        .limit(limit).with_for_update(of=[jobs,artifacts]))).mappings().all()
    for row in rows:
        if context is not None:await context.lock_effect(session)
        # Validate every target before any effect. No directory/glob deletion.
        paths = owned_paths(root, row, artifact_extension(row['job_kind'], row['job_payload']))
        for path in paths:path.unlink(missing_ok=True)
        now=await session.scalar(select(func.clock_timestamp()))
        await session.execute(update(artifacts).where(artifacts.c.id==row['id']).values(
            metadata={**row['metadata'],'state':'expired','expired_at':now.isoformat(),'retained_byte_count':row['byte_count']},updated_at=func.now()))
    return len(rows)


async def run_retention(context,payload,settings,storage):
    policy=settings.retention_policy
    if not policy.raw_payload_days and not policy.artifacts:raise ValueError('retention_disabled')
    factory=context.store.factory
    while True:
        await context.checkpoint()
        async with factory() as session:
            # A stable snapshot covers parity and expiry. Concurrent writers may cause
            # serialization failure; the shared SAFE_REPEAT job retry is harmless.
            await session.connection(execution_options={'isolation_level':'REPEATABLE READ'})
            try:
                await session.execute(select(func.set_config("statement_timeout",str(settings.analytics_timeout_ms),True)))
                await context.lock_effect(session)
                await context.store.authorize_effect(session, context.lease, settings=settings)
                await session.execute(select(func.pg_advisory_xact_lock(270027)))
                policy, _ = await effective_policy(session, settings, lock=True)
                if not (policy.raw_payload_days or policy.artifacts):
                    await session.commit()
                    return None
                now=await session.scalar(select(func.clock_timestamp()))
                cutoff=now-timedelta(days=policy.raw_payload_days or 3650)
                count=0
                if policy.raw_payload_days:
                    rows=(await session.execute(select(ingest_receipts.c.id,ingest_receipts.c.received_at).where(
                        ingest_receipts.c.received_at<cutoff,func.jsonb_typeof(ingest_receipts.c.payload_json)=='object',
                        ingest_receipts.c.payload_expired_at.is_(None),ingest_receipts.c.origin.in_(['raw','enriched','import']))
                        .order_by(ingest_receipts.c.received_at,ingest_receipts.c.id).limit(policy.chunk_rows)
                        .with_for_update())).all()
                    if rows:
                        watermark,observed,_,_=await dataset_state(session)
                        days={row.received_at.astimezone(timezone.utc).replace(hour=0,minute=0,second=0,microsecond=0) for row in rows}
                        for day in sorted(days):await materialize_day(session,day,watermark,observed,cutoff)
                        await context.lock_effect(session)
                        await session.execute(update(ingest_receipts).where(ingest_receipts.c.id.in_([r.id for r in rows])).values(payload_json=None,payload_expired_at=now,updated_at=func.now()))
                        count=len(rows)
                artifact_count=0
                if policy.artifacts:
                    if storage is None:raise ValueError('artifact_storage_unavailable')
                    await session.execute(select(func.pg_advisory_xact_lock(220022)))
                    await context.lock_effect(session)
                    artifact_count=await expire_artifacts(session,storage.root(),policy.chunk_rows,context)
                await session.execute(update(jobs).where(jobs.c.id==context.lease.id).values(result={
                    'policy':policy_state(settings, policy),'last_chunk_payloads':count,'last_chunk_artifacts':artifact_count,
                    'cutoff':cutoff.isoformat()},updated_at=func.now()))
                if count or artifact_count:
                    await record_audit(session,actor_id=None,action='retention.expire_bytes',target='history',request_id=context.lease.id,
                        after={'payloads':count,'artifacts':artifact_count,'cutoff':cutoff.isoformat(),'aggregate_definition':DEFINITION})
                await session.commit()
            except DBAPIError as error:
                await session.rollback()
                if getattr(error.orig,"sqlstate",None) in ("40001","40P01"):
                    raise RetryableJobError() from None
                raise
            except BaseException:
                await session.rollback()
                raise
        if count<policy.chunk_rows and artifact_count<policy.chunk_rows:return None


def retention_handler(settings,storage):
    async def run(context,payload):return await run_retention(context,payload,settings,storage)
    return HandlerSpec(JobKind.RETENTION,RetentionPayload,run,RetryPolicy.SAFE_REPEAT,3)


async def enqueue_due(factory,registry,settings):
    policy=settings.retention_policy
    if not policy.owner_id or not (policy.raw_payload_days or policy.artifacts):return 0
    from app.jobs.alerts import schedule_actor
    from app.jobs.schedules import schedules
    async with factory() as session,session.begin():
        policy, _ = await effective_policy(session, settings, lock=True)
        if not (policy.raw_payload_days or policy.artifacts):
            return 0
        now=await session.scalar(select(func.clock_timestamp()))
        actor=await schedule_actor(session,policy.owner_id)
        schedule_id=retention_schedule_id(actor.id)
        # Internal delegation is represented by a real owned schedule to satisfy
        # the durable job FK. The daily policy tick owns execution; the generic
        # report/crawl scheduler must never execute this paused marker.
        await session.execute(insert(schedules).values(id=schedule_id,owner_id=actor.id,
            job_type=JobKind.RETENTION,spec={},timezone='UTC',schedule={},paused=True)
            .on_conflict_do_nothing(index_elements=[schedules.c.id]))
        await JobStore(factory,registry).enqueue(actor,JobKind.RETENTION,{},
            idempotency_key='retention:'+now.date().isoformat(),request_id='retention-tick',session=session,
            schedule_id=schedule_id,scheduled_for=now.replace(hour=0,minute=0,second=0,microsecond=0))
    return 1
