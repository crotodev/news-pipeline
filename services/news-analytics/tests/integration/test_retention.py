"""Retention only touches disposable PG fixtures and owned temporary artifacts."""
import os
import pytest
from sqlalchemy import select,func
from test_auth import auth_env
from test_history_import import configured as import_configured,queued

async def configured(env,tmp_path):
    result=await import_configured(env,tmp_path)
    from app.models.access import users
    from sqlalchemy import update
    async with result[2]() as session,session.begin():
        await session.execute(update(users).where(users.c.id=='owner').values(role='admin'))
    return result
pytestmark=[pytest.mark.integration,pytest.mark.skipif(os.getenv('ANALYTICS_INTEGRATION')!='1',reason='isolated PostgreSQL')]

@pytest.mark.asyncio
async def test_disabled_policy_and_explicit_blocked_detail(auth_env):
    from app.jobs.retention import policy_state
    state=policy_state(auth_env[0].state.settings)
    assert state['raw_payload']=='disabled'
    assert state['article_detail']=='blocked_unaggregated_queries'

@pytest.mark.asyncio
async def test_json_null_receipt_has_no_payload_bytes_to_expire(auth_env,tmp_path):
    from sqlalchemy import update, text
    from app.models.articles import ingest_receipts
    from app.jobs.retention import RetentionPolicy
    from app.jobs.worker import Worker
    from app.jobs.runtime import registry
    from app.jobs.store import JobStore
    from app.jobs.handlers import JobKind
    from app.auth.permissions import Principal
    env = await configured(auth_env,tmp_path)
    store, _ = await queued(env)
    await Worker(store,'import').run_once()
    async with env[2]() as session, session.begin():
        await session.execute(update(ingest_receipts).values(payload_json=text("'null'::jsonb"),
            received_at=text("now()-interval '10 days'")))
    env[0].state.settings.retention_policy = RetentionPolicy(raw_payload_days=1)
    store = JobStore(env[2],registry(env[0].state.settings,env[2],env[2],None))
    await store.enqueue(Principal('owner','owner@example.test','operator'),JobKind.RETENTION,{},
                                 idempotency_key='json-null',request_id='test')
    await Worker(store,'retainer').run_once()
    async with env[2]() as session:
        assert (await session.execute(select(ingest_receipts.c.payload_expired_at))).one() == (None,)

@pytest.mark.asyncio
async def test_retained_counts_payload_expiry_preserves_rows(auth_env,tmp_path):
    from app.jobs.worker import Worker
    from app.models.articles import ingest_receipts,article_revisions
    from app.jobs.runtime import registry
    from app.jobs.retention import RetentionPolicy
    from app.jobs.store import JobStore
    from app.auth.permissions import Principal
    from app.jobs.handlers import JobKind
    from app.models.history import analytics_rollups
    env=await configured(auth_env,tmp_path)
    store,_=await queued(env)
    await Worker(store,'importer').run_once()
    from sqlalchemy import update,text
    async with env[2]() as session,session.begin():
        await session.execute(update(ingest_receipts).values(received_at=text("now()-interval '10 days'")))
    env[0].state.settings.retention_policy=RetentionPolicy(raw_payload_days=1)
    handlers=registry(env[0].state.settings,env[2],env[2],None)
    store=JobStore(env[2],handlers)
    await store.enqueue(Principal('owner','owner@example.test','operator'),JobKind.RETENTION,{},idempotency_key='retention',request_id='test')
    await Worker(store,'retainer').run_once()
    async with env[2]() as session:
        receipt=(await session.execute(select(ingest_receipts))).mappings().one()
        assert receipt['payload_json'] is None and receipt['payload_expired_at']
        assert await session.scalar(select(func.count()).select_from(article_revisions))==1
        rows=(await session.execute(select(analytics_rollups))).mappings().all()
        assert any(row['grain']=='receipt' and row['counts']['article_count']==1 for row in rows)
        assert all(row['coverage']['semantics']=='snapshot' for row in rows)
    # Reimport aliases hit the projection duplicate path and cannot restore bytes.
    env[0].state.settings.import_catalog['alias']=env[0].state.settings.import_catalog['legacy']
    response=await env[1].post('/api/v1/operations/imports',json={'catalog_id':'alias'},headers={'Idempotency-Key':'reimport-after-expiry'})
    assert response.status_code==200
    await Worker(store,'reimport').run_once()
    async with env[2]() as session:
        assert await session.scalar(select(func.count()).select_from(ingest_receipts))==1
        assert (await session.execute(select(ingest_receipts.c.payload_json,ingest_receipts.c.payload_expired_at))).one()==(None,receipt['payload_expired_at'])


@pytest.mark.asyncio
async def test_snapshot_parity_late_revision_movement_and_metadata(auth_env,tmp_path):
    from datetime import datetime,timedelta,timezone
    from app.models.articles import article_observations,ingest_receipts
    from app.models.history import analytics_rollups
    from app.jobs.retention import materialize_day,DEFINITION
    from app.queries.articles import article_rows,dataset_state
    from app.jobs.worker import Worker
    from sqlalchemy import update
    env=await configured(auth_env,tmp_path)
    store,_=await queued(env)
    await Worker(store,'import').run_once()
    old=datetime(2026,1,1,tzinfo=timezone.utc);new=old+timedelta(days=1)
    async with env[2]() as session,session.begin():
        await session.execute(update(article_observations).values(received_at=old))
        watermark,observed,_,_=await dataset_state(session)
        await materialize_day(session,old,watermark,observed,new)
    async with env[2]() as session,session.begin():
        await session.execute(update(article_observations).values(received_at=new))
        snapshot=(await session.execute(select(analytics_rollups).where(analytics_rollups.c.grain=='revision'))).mappings().one()
        assert snapshot['counts']['article_count']==1 and snapshot['coverage']['semantics']=='snapshot'
        relation=article_rows('revision').subquery()
        assert await session.scalar(select(func.count()).select_from(relation).where(relation.c.received_at>=old,relation.c.received_at<new))==0
        watermark,observed,_,_=await dataset_state(session)
        await materialize_day(session,old,watermark,observed,new)
        await materialize_day(session,new,watermark,observed,new+timedelta(days=1))
    async with env[2]() as session:
        snapshots=(await session.execute(select(analytics_rollups).where(analytics_rollups.c.grain=='revision').order_by(analytics_rollups.c.time_bucket))).mappings().all()
        assert [r['counts']['article_count'] for r in snapshots]==[0,1]
    response=await env[1].get('/api/v1/retention/snapshots',params={'limit':1})
    assert response.status_code==200 and response.json()['next_cursor']
    next_page=await env[1].get('/api/v1/retention/snapshots',params={'limit':1,'cursor':response.json()['next_cursor']})
    assert next_page.status_code==200 and next_page.json()['items']!=response.json()['items']

@pytest.mark.asyncio
async def test_artifact_expiry_preserves_identity_and_containment(auth_env,tmp_path):
    from app.jobs.retention import expire_artifacts
    from app.storage.artifacts import artifacts
    from app.jobs.store import jobs
    from app.jobs.worker import Worker
    from sqlalchemy import update,text
    from test_exports import configure, spec

    _, client, factory, store = await configure(auth_env, tmp_path)
    queued_export = await client.post('/api/v1/exports', json=spec(), headers={'Idempotency-Key': 'purge'})
    ident = queued_export.json()['item']['id']
    assert await Worker(store, 'export').run_once()
    artifact_id = (await client.get(f'/api/v1/jobs/{ident}')).json()['item']['artifact_id']
    path = tmp_path / f'{artifact_id}.csv'
    assert path.is_file()
    async with factory() as session,session.begin():
        before = (await session.execute(select(artifacts))).mappings().one()
        await session.execute(update(artifacts).values(expires_at=text("clock_timestamp()-interval '1 day'")))
    async with factory() as session,session.begin():
        assert await expire_artifacts(session,tmp_path,1)==1
    assert not path.exists()
    async with factory() as session:
        artifact=(await session.execute(select(artifacts))).mappings().one()
        assert artifact['metadata']['state']=='expired' and artifact['checksum']==before['checksum']
        assert await session.scalar(select(jobs.c.artifact_id).where(jobs.c.id==ident))==artifact_id
    outside=tmp_path.parent/'outside.csv';outside.write_text('must survive')
    path.symlink_to(outside)
    async with factory() as session,session.begin():
        await session.execute(update(artifacts).values(metadata=before['metadata']))
    with pytest.raises(ValueError):
        async with factory() as session,session.begin():await expire_artifacts(session,tmp_path,1)
    assert outside.read_text()=='must survive'

@pytest.mark.asyncio
async def test_expiry_cutoff_frozen_replay_and_review_explanation(auth_env,tmp_path):
    from datetime import datetime,timedelta,timezone
    from app.jobs.runtime import registry
    from app.jobs.retention import RetentionPolicy
    from app.jobs.store import JobStore,jobs
    from app.jobs.handlers import JobKind
    from app.jobs.worker import Worker,JobContext,LeaseLost
    from app.auth.permissions import Principal
    from app.models.articles import ingest_receipts,article_revisions
    from app.models.operations import review_labels
    from app.repositories.articles import ArticleRepository
    from app.domain.normalization import Transport
    from app.jobs.replay import run_replay,ReplayPayload,job_items
    from test_article_projection import article
    import json
    from sqlalchemy import update,text
    env=await configured(auth_env,tmp_path)
    old=datetime.now(timezone.utc)-timedelta(days=3)
    async with env[2]() as session:
        result=await ArticleRepository(session).ingest(json.dumps(article()).encode(),Transport('fixture','raw',0,1),received_at=old)
        fresh=await ArticleRepository(session).ingest(json.dumps(article()).encode(),Transport('fixture','raw',0,2),received_at=datetime.now(timezone.utc))
    async with env[2]() as session,session.begin():
        await session.execute(review_labels.insert().values(id='review',revision_id=result.revision_id,reviewer_id='owner',dimension='sentiment',label='positive',reviewed_at=old,sample_provenance={'reason':'retained explanation'}))
    query={'receipt_ids':[result.receipt_id]}
    preview=(await env[1].post('/api/v1/operations/replay-preview',json={'query':query},headers={'Idempotency-Key':'frozen'})).json()
    env[0].state.settings.retention_policy=RetentionPolicy(raw_payload_days=1,chunk_rows=1)
    store=JobStore(env[2],registry(env[0].state.settings,env[2],env[2],None))
    actor=Principal('owner','owner@example.test','operator')
    await store.enqueue(actor,JobKind.RETENTION,{},idempotency_key='expire',request_id='retention-test')
    await Worker(store,'retention').run_once()
    async with env[2]() as session:
        assert await session.scalar(select(ingest_receipts.c.payload_expired_at).where(ingest_receipts.c.id==result.receipt_id))
        assert await session.scalar(select(ingest_receipts.c.payload_json).where(ingest_receipts.c.id==fresh.receipt_id))
        review=(await session.execute(select(review_labels))).mappings().one()
        assert review['sample_provenance']=={'reason':'retained explanation'}
        assert await session.scalar(select(article_revisions.c.text))==article()['text']
    response=await env[1].post('/api/v1/operations/replays',json={'preview_id':preview['preview_id'],'preview_token':preview['preview_token'],'query':query,'confirm':True,'reason':'investigation'})
    assert response.status_code==200,response.text
    lease=await store.claim('replay')
    class NoPublish:
        async def send(self,*args,**kwargs):raise AssertionError('Expired frozen payload must never publish')
    await run_replay(JobContext(store,lease,30),ReplayPayload.model_validate(lease.payload),env[0].state.settings,NoPublish())
    async with env[2]() as session:
        item=(await session.execute(select(job_items))).mappings().one()
        assert item['state']=='failed' and item['outcome']['unavailable'] and item['replay_id'] and item['payload_checksum']
    # Stale retention attempts cannot alter any metadata after reclaim.
    await store.enqueue(actor,JobKind.RETENTION,{},idempotency_key='stale-retention',request_id='retention-test')
    stale=await store.claim('old-retainer')
    async with env[2]() as session,session.begin():
        await session.execute(update(jobs).where(jobs.c.id==stale.id).values(lease_expires_at=text("clock_timestamp()-interval '1 second'")))
    await store.claim('new-retainer')
    from app.jobs.retention import run_retention,RetentionPayload
    with pytest.raises(LeaseLost):await run_retention(JobContext(store,stale,30),RetentionPayload(),env[0].state.settings,None)

@pytest.mark.asyncio
@pytest.mark.parametrize('corrupt', ['extension', 'epoch', 'other_id'])
async def test_artifact_expiry_excludes_active_and_mismatched_owned_keys(auth_env, tmp_path, corrupt):
    from app.jobs.retention import expire_artifacts
    from app.storage.artifacts import artifacts
    from app.jobs.worker import JobContext
    from sqlalchemy import update,text
    from test_exports import configure, spec

    app, client, factory, store = await configure(auth_env, tmp_path)
    response = await client.post('/api/v1/exports', json=spec(), headers={'Idempotency-Key': 'retention-keys'})
    assert response.status_code == 200
    lease = await store.claim('reserve')
    ident, final, temporary, _ = await app.state.artifact_storage.reserve(JobContext(store, lease, 30), 'csv')
    final.write_text('original final')
    temporary.write_text('original temp')
    async with factory() as session,session.begin():
        await session.execute(update(artifacts).values(expires_at=text("clock_timestamp()-interval '1 day'")))
        assert await expire_artifacts(session,tmp_path,100)==0
    assert await store.fail(lease)
    final_key, temporary_key = final.name, temporary.name
    if corrupt == 'extension':
        final_key = f'{ident}.json'
        unrelated = tmp_path / final_key
    elif corrupt == 'epoch':
        temporary_key = f'{ident}.{lease.epoch + 1}.tmp'
        unrelated = tmp_path / temporary_key
    else:
        final_key = 'f' * 32 + '.csv'
        unrelated = tmp_path / final_key
    unrelated.write_text('unrelated owner')
    async with factory() as session,session.begin():
        await session.execute(update(artifacts).values(path_key=final_key, metadata={
            'state': 'reserved', 'epoch': lease.epoch, 'temporary_key': temporary_key}))
    with pytest.raises(ValueError):
        async with factory() as session,session.begin():await expire_artifacts(session,tmp_path,100)
    assert unrelated.read_text() == 'unrelated owner'
    assert final.read_text() == 'original final' and temporary.read_text() == 'original temp'

@pytest.mark.asyncio
async def test_retention_api_rejects_caller_policy_and_reports_blocked_details(auth_env):
    from test_auth import add_user,login
    app,client,factory=auth_env
    await add_user(factory,id='admin',role='admin')
    client.headers['X-CSRF-Token']=(await login(client)).json()['csrf_token']
    response=await client.get('/api/v1/settings/retention')
    assert response.json()['policy']['article_detail']=='blocked_unaggregated_queries'
    assert response.json()['policy']['raw_payload']=='disabled'
    assert (await client.post('/api/v1/operations/retention',json={'article_days':1},headers={'Idempotency-Key':'bad-policy'})).status_code==422
    assert (await client.post('/api/v1/operations/retention',json={},headers={'Idempotency-Key':'disabled'})).status_code==503


@pytest.mark.asyncio
async def test_manual_retention_demoted_admin_cannot_execute_or_retry(auth_env,tmp_path):
    from app.models.access import users
    from app.models.articles import ingest_receipts
    from app.jobs.worker import Worker
    from app.jobs.runtime import registry
    from app.jobs.store import JobStore
    from app.jobs.handlers import JobKind
    from app.config import RetentionPolicy
    from app.auth.permissions import Principal
    from app.api.problems import Problem
    from sqlalchemy import update,text
    env=await configured(auth_env,tmp_path)
    importer,_=await queued(env)
    await Worker(importer,'import').run_once()
    env[0].state.settings.retention_policy=RetentionPolicy(raw_payload_days=1)
    store=JobStore(env[2],registry(env[0].state.settings,env[2],env[2],None))
    actor=Principal('owner','owner@example.test','admin')
    job=await store.enqueue(actor,JobKind.RETENTION,{},idempotency_key='manual-revoked',request_id='test')
    async with env[2]() as session,session.begin():
        await session.execute(update(users).where(users.c.id=='owner').values(role='operator'))
        await session.execute(update(ingest_receipts).values(received_at=text("now()-interval '10 days'")))
    await Worker(store,'retention').run_once()
    async with env[2]() as session:
        assert await session.scalar(select(ingest_receipts.c.payload_expired_at)) is None
    with pytest.raises(Problem) as failure:await store.retry(actor,job['id'],request_id='retry')
    assert failure.value.status==403
