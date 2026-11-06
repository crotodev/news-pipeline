"""Real PostgreSQL durable job contention, recovery, and fencing."""
import asyncio
import os
from datetime import timedelta

import pytest
from sqlalchemy import select, update, func
from test_auth import add_user

pytestmark = [pytest.mark.integration, pytest.mark.skipif(os.getenv('ANALYTICS_INTEGRATION') != '1', reason='requires isolated PostgreSQL')]


def registry(safe=True, handler=None):
    from pydantic import BaseModel, ConfigDict
    from app.jobs.handlers import HandlerRegistry, HandlerSpec, JobKind, RetryPolicy
    class Payload(BaseModel):
        model_config = ConfigDict(extra='forbid', strict=True)
        value: int
    async def effect(context, payload):
        return None
    return HandlerRegistry([HandlerSpec(JobKind.EXPORT, Payload, handler or effect,
        RetryPolicy.SAFE_REPEAT if safe else RetryPolicy.OPERATOR_ONLY, max_attempts=2)])


async def setup(factory, safe=True, handler=None):
    from app.jobs.store import JobStore
    from app.auth.permissions import Principal
    await add_user(factory, id='owner', role='operator')
    return JobStore(factory, registry(safe, handler)), Principal('owner','owner@example.test','operator')


async def enqueue(store, actor, key='same', value=1):
    from app.jobs.handlers import JobKind
    return await store.enqueue(actor, JobKind.EXPORT, {'value':value}, idempotency_key=key, request_id='request-test')


async def expire(factory, id):
    from app.jobs.store import jobs
    async with factory() as session:
        await session.execute(update(jobs).where(jobs.c.id==id).values(lease_expires_at=func.clock_timestamp()-timedelta(seconds=1)))
        await session.commit()


@pytest.mark.asyncio
async def test_competing_claims_and_expired_epoch_owner_fences(ingestion_db):
    factory,_ = ingestion_db
    store,actor = await setup(factory)
    job=await enqueue(store,actor)
    claims=await asyncio.gather(store.claim('worker-a'),store.claim('worker-b'))
    lease=next(x for x in claims if x)
    assert sum(x is not None for x in claims)==1
    await expire(factory,job['id'])
    assert await store.heartbeat(lease) is None
    assert not await store.complete(lease)
    replacement=await store.claim('replacement')
    assert replacement.epoch==lease.epoch+1
    assert not await store.complete(lease)
    assert await store.heartbeat(lease) is None
    assert await store.complete(replacement)
    assert (await store.get(actor,job['id']))['state']=='succeeded'
    assert await store.claim('again') is None
    assert (await enqueue(store,actor))['id']==job['id']


@pytest.mark.asyncio
async def test_unsafe_expiry_interrupted_and_manual_retry_acknowledged(ingestion_db):
    from app.api.problems import Problem
    factory,_=ingestion_db
    store,actor=await setup(factory,safe=False)
    job=await enqueue(store,actor)
    lease=await store.claim('dead')
    await expire(factory,job['id'])
    assert await store.claim('replacement') is None
    assert (await store.get(actor,job['id']))['state']=='interrupted'
    with pytest.raises(Problem) as caught:
        await store.retry(actor,job['id'],request_id='retry',acknowledge_side_effects=False)
    assert caught.value.status==409
    await store.retry(actor,job['id'],request_id='retry',acknowledge_side_effects=True)
    replacement=await store.claim('manual')
    assert replacement.epoch>lease.epoch
    assert not await store.complete(lease)


@pytest.mark.asyncio
async def test_cancel_intent_survives_heartbeat_completion_and_expiry(ingestion_db):
    factory,_=ingestion_db
    store,actor=await setup(factory)
    for race in ('complete','expire','queued'):
        job=await enqueue(store,actor,key=race)
        lease=await store.claim('worker') if race!='queued' else None
        await store.cancel(actor,job['id'],request_id='cancel')
        if lease:
            assert await store.heartbeat(lease) is True
            if race=='expire':
                await expire(factory,job['id'])
                assert await store.claim('recovery') is None
            else:
                assert await store.complete(lease)
        assert (await store.get(actor,job['id']))['state']=='cancelled'


@pytest.mark.asyncio
async def test_worker_retry_policy_and_redacted_errors(ingestion_db):
    from app.jobs.worker import Worker
    from app.jobs.handlers import RetryableJobError
    factory,_=ingestion_db
    calls=[]
    async def effect(ctx,payload):
        calls.append(payload.value)
        if len(calls)==1: raise RetryableJobError('private-body-secret')
    store,actor=await setup(factory,handler=effect)
    job=await enqueue(store,actor)
    worker=Worker(store,'worker',lease_seconds=1)
    assert await worker.run_once()
    assert (await store.get(actor,job['id']))['state']=='queued'
    assert await worker.run_once()
    assert (await store.get(actor,job['id']))['state']=='succeeded'
    assert calls==[1,1]
    assert not await worker.run_once()


@pytest.mark.asyncio
async def test_idempotency_validation_owner_and_unsupported(ingestion_db):
    from app.api.problems import Problem
    from app.auth.permissions import Principal
    from app.jobs.handlers import HandlerRegistry,JobKind
    from app.jobs.store import JobStore
    factory,_=ingestion_db
    store,actor=await setup(factory)
    job=await enqueue(store,actor)
    with pytest.raises(Problem) as conflict:
        await enqueue(store,actor,value=2)
    assert conflict.value.status==409
    with pytest.raises(Problem) as validation:
        await store.enqueue(actor,JobKind.EXPORT,{'value':'1','secret':'s'},idempotency_key='invalid',request_id='r')
    assert validation.value.status==422
    with pytest.raises(Problem) as unsupported:
        await JobStore(factory,HandlerRegistry()).enqueue(actor,JobKind.CRAWL,{},idempotency_key='bad',request_id='r')
    assert unsupported.value.status==503
    for action in ('get','cancel','retry'):
        with pytest.raises(Problem) as forbidden:
            method=getattr(store,action)
            args={} if action=='get' else {'request_id':'other'}
            await method(Principal('other','other@test','admin'),job['id'],**args)
        assert forbidden.value.status==404

@pytest.mark.asyncio
async def test_concurrent_idempotency_and_skip_locked(ingestion_db):
    from app.jobs.store import jobs
    factory,_=ingestion_db
    store,actor=await setup(factory)
    same=await asyncio.gather(*[enqueue(store,actor) for _ in range(4)])
    assert len({j['id'] for j in same})==1
    second=await enqueue(store,actor,key='second')
    async with factory() as locked,locked.begin():
        await locked.execute(select(jobs).where(jobs.c.id==same[0]['id']).with_for_update())
        lease=await asyncio.wait_for(store.claim('skipper'),timeout=2)
        assert lease.id==second['id']
    first=await store.claim('first')
    wrong=type(first)(first.id,'wrong-worker',first.epoch,first.kind,first.payload,first.retry_policy)
    assert await store.heartbeat(wrong) is None
    assert not await store.complete(wrong)


@pytest.mark.asyncio
async def test_retry_budget_unsafe_exception_and_handler_removed(ingestion_db):
    from app.jobs.worker import Worker
    from app.jobs.handlers import HandlerRegistry,RetryableJobError
    from app.jobs.store import JobStore
    factory,_=ingestion_db
    async def fail(ctx,payload): raise RetryableJobError('private-body-secret')
    store,actor=await setup(factory,handler=fail)
    job=await enqueue(store,actor)
    worker=Worker(store,'bounded')
    assert await worker.run_once()
    assert await worker.run_once()
    assert (await store.get(actor,job['id']))['state']=='failed'
    assert not await worker.run_once()
    store.registry=registry(False,fail)
    unsafe=await enqueue(store,actor,key='unsafe')
    assert await worker.run_once()
    assert (await store.get(actor,unsafe['id']))['state']=='interrupted'
    assert not await worker.run_once()
    removed=await enqueue(store,actor,key='removed')
    empty=JobStore(factory,HandlerRegistry())
    assert await Worker(empty,'unsupported').run_once()
    result=await store.get(actor,removed['id'])
    assert result['state']=='failed' and result['error_code']=='handler_unsupported'


@pytest.mark.asyncio
async def test_worker_heartbeat_cancellation_and_outside_claim_transaction(ingestion_db):
    from app.jobs.worker import Worker
    factory,_=ingestion_db
    started=asyncio.Event()
    stopped=asyncio.Event()
    async def wait(ctx,payload):
        # Independent connection can read the committed claim immediately.
        observed=await store.get(actor,ctx.lease.id)
        assert observed['state']=='running'
        started.set()
        try: await asyncio.Event().wait()
        finally: stopped.set()
    store,actor=await setup(factory,handler=wait)
    job=await enqueue(store,actor)
    task=asyncio.create_task(Worker(store,'cooperative',lease_seconds=.3).run_once())
    await asyncio.wait_for(started.wait(),2)
    await asyncio.sleep(.45)
    assert await store.claim('competitor') is None
    await store.cancel(actor,job['id'],request_id='cancel')
    await asyncio.wait_for(task,2)
    assert stopped.is_set()
    assert (await store.get(actor,job['id']))['state']=='cancelled'


@pytest.mark.asyncio
async def test_current_role_and_disabled_actor_cannot_retry(ingestion_db):
    from app.api.problems import Problem
    from app.models.access import users
    factory,_=ingestion_db
    store,actor=await setup(factory,safe=False)
    job=await enqueue(store,actor)
    lease=await store.claim('dead')
    await expire(factory,job['id'])
    await store.claim('recover')
    async with factory() as session:
        await session.execute(update(users).where(users.c.id==actor.id).values(role='analyst'))
        await session.commit()
    with pytest.raises(Problem) as denied:
        await store.retry(actor,job['id'],request_id='retry',acknowledge_side_effects=True)
    assert denied.value.status==403
    async with factory() as session:
        await session.execute(update(users).where(users.c.id==actor.id).values(disabled=True))
        await session.commit()
    with pytest.raises(Problem) as disabled:
        await enqueue(store,actor,key='disabled')
    assert disabled.value.status==403
    assert not await store.complete(lease)


@pytest.mark.asyncio
async def test_cancel_completion_race_is_serialized(ingestion_db):
    factory,_=ingestion_db
    store,actor=await setup(factory)
    for i in range(8):
        job=await enqueue(store,actor,key='race'+str(i))
        lease=await store.claim('racer')
        cancellation,completion=await asyncio.gather(store.cancel(actor,job['id'],request_id='cancel'),store.complete(lease))
        final=await store.get(actor,job['id'])
        assert completion
        # If cancellation acquired the lock first its intent must survive.
        assert final['state']==('cancelled' if cancellation['cancel_requested'] else 'succeeded')


@pytest.mark.asyncio
@pytest.mark.parametrize('safe',[True,False])
async def test_killed_worker_recovers_only_explicitly_safe_handler(ingestion_db,safe):
    import sys
    factory,engine=ingestion_db
    store,actor=await setup(factory,safe=safe)
    job=await enqueue(store,actor)
    # A real child process claims/commits and blocks in a local handler. SIGKILL
    # leaves no cleanup path; parent observes the durable lease before recovery.
    async with engine.connect() as connection:
        schema=await connection.scalar(__import__('sqlalchemy').text('SELECT current_schema()'))
    script=r'''
import asyncio,sys
from sqlalchemy.ext.asyncio import create_async_engine,async_sessionmaker
from app.jobs.worker import Worker
from app.jobs.store import JobStore
from test_job_leases import registry
async def main():
    engine=create_async_engine(sys.argv[1],connect_args={'options':'-c search_path='+sys.argv[2]})
    async def block(ctx,payload):
        print('HANDLER_STARTED',flush=True)
        await asyncio.Event().wait()
    store=JobStore(async_sessionmaker(engine,expire_on_commit=False),registry(sys.argv[3]=='True',block))
    await Worker(store,'killed-process',lease_seconds=.3).run_once()
asyncio.run(main())
'''
    env={**os.environ,'PYTHONPATH':'tests/integration:.'}
    process=await asyncio.create_subprocess_exec(sys.executable,'-c',script,
        engine.url.render_as_string(hide_password=False),schema,str(safe),
        stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.PIPE,env=env)
    try:
        line=await asyncio.wait_for(process.stdout.readline(),5)
        assert line==b'HANDLER_STARTED\n',await process.stderr.read()
        running=await store.get(actor,job['id'])
        assert running['state']=='running'
    finally:
        if process.returncode is None: process.kill()
        await asyncio.wait_for(process.wait(),5)
    await asyncio.sleep(.4)
    replacement=await store.claim('after-kill')
    if safe:
        assert replacement and replacement.epoch==2
        assert await store.complete(replacement)
        assert (await enqueue(store,actor))['id']==job['id']
        assert await store.claim('no-regeneration') is None
    else:
        assert replacement is None
        assert (await store.get(actor,job['id']))['state']=='interrupted'

@pytest.mark.asyncio
async def test_cross_kind_key_conflict_and_persisted_attempt_outcomes(ingestion_db):
    from app.api.problems import Problem
    from app.jobs.handlers import HandlerRegistry,HandlerSpec,JobKind
    from app.jobs.store import JobStore
    from sqlalchemy import text
    factory,_=ingestion_db
    store,actor=await setup(factory)
    spec=store.registry.require(JobKind.EXPORT)
    store.registry=HandlerRegistry([spec,HandlerSpec(JobKind.REPORT,spec.payload_model,spec.run,spec.retry_policy,2)])
    job=await enqueue(store,actor)
    with pytest.raises(Problem) as conflict:
        await store.enqueue(actor,JobKind.REPORT,{'value':1},idempotency_key='same',request_id='r')
    assert conflict.value.status==409
    first=await store.claim('expired')
    await expire(factory,job['id'])
    second=await store.claim('winner')
    await store.complete(second)
    async with factory() as session:
        attempts=(await session.execute(text('SELECT attempt,worker,outcome,started_at,finished_at FROM job_attempts ORDER BY attempt'))).mappings().all()
        assert [(a['attempt'],a['worker'],a['outcome']) for a in attempts]==[(first.epoch,'expired','interrupted'),(second.epoch,'winner','succeeded')]
        assert all(a['finished_at']>=a['started_at'] for a in attempts)


def test_jobs_migration_physical_contract_and_roundtrip(database):
    from sqlalchemy import create_engine,inspect,text
    from alembic import command
    from alembic.config import Config
    url,options=database
    engine=create_engine(url,connect_args=options)
    try:
        with engine.begin() as connection:
            config=Config('alembic.ini');config.attributes['connection']=connection
            names={'jobs','job_items','job_attempts','artifacts','report_definitions','schedules'}
            assert names <= set(inspect(connection).get_table_names())
            columns={c['name'] for c in inspect(connection).get_columns('jobs')}
            assert {'type','spec','lease_epoch','lease_until','progress','result','error','idempotency_key','schedule_id','scheduled_for'} <= columns
            assert {'job_id','owner_id'} <= {c['name'] for c in inspect(connection).get_columns('artifacts')}
            assert any(set(x['column_names'])=={'owner_id','idempotency_key'} for x in inspect(connection).get_unique_constraints('jobs'))
            assert any(set(x['column_names'])=={'schedule_id','scheduled_for'} for x in inspect(connection).get_unique_constraints('jobs'))
            command.downgrade(config,'0003c_workspace_versions')
            assert not names & set(inspect(connection).get_table_names())
            command.upgrade(config,'head')
            assert connection.scalar(text('SELECT version_num FROM alembic_version'))=='0004_jobs_and_reports'
    finally: engine.dispose()

@pytest.mark.asyncio
async def test_nonfinite_canonical_payload_is_typed_validation(ingestion_db):
    from pydantic import BaseModel,ConfigDict
    from app.api.problems import Problem
    from app.jobs.handlers import HandlerRegistry,HandlerSpec,JobKind,RetryPolicy
    from app.jobs.store import JobStore
    factory,_=ingestion_db
    store,actor=await setup(factory)
    class Payload(BaseModel):
        model_config=ConfigDict(extra='forbid')
        score: float
    async def effect(ctx,payload): return None
    store.registry=HandlerRegistry([HandlerSpec(JobKind.EXPORT,Payload,effect,RetryPolicy.SAFE_REPEAT)])
    with pytest.raises(Problem) as invalid:
        await store.enqueue(actor,JobKind.EXPORT,{'score':float('nan')},idempotency_key='nan',request_id='r')
    assert invalid.value.status==422

@pytest.mark.asyncio
async def test_audit_failure_rolls_back_enqueue_and_handler_error_is_redacted(ingestion_db):
    from sqlalchemy import text
    from sqlalchemy.exc import DBAPIError
    from app.jobs.store import jobs
    from app.jobs.worker import Worker
    from app.models.access import audit_events
    factory,_=ingestion_db
    async def fail(ctx,payload): raise RuntimeError('private-body-secret')
    store,actor=await setup(factory,safe=False,handler=fail)
    async with factory() as session:
        await session.execute(text("CREATE FUNCTION reject_job_audit() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN IF NEW.action='job.enqueue' THEN RAISE EXCEPTION 'audit unavailable'; END IF; RETURN NEW; END $$"))
        await session.execute(text('CREATE TRIGGER reject_job_audit BEFORE INSERT ON audit_events FOR EACH ROW EXECUTE FUNCTION reject_job_audit()'))
        await session.commit()
    with pytest.raises(DBAPIError): await enqueue(store,actor)
    async with factory() as session:
        assert not (await session.execute(select(jobs))).all()
        await session.execute(text('DROP TRIGGER reject_job_audit ON audit_events'))
        await session.commit()
    job=await enqueue(store,actor)
    assert await Worker(store,'redacted-error').run_once()
    assert (await store.get(actor,job['id']))['state']=='interrupted'
    async with factory() as session:
        events=(await session.execute(select(audit_events))).mappings().all()
        assert 'private-body-secret' not in str(events)
        assert 'payload' not in str(events)
        assert 'private-body-secret' not in str(await store.get(actor,job['id']))
