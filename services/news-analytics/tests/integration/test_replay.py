"""Frozen replay selections and real local Kafka/PG crash recovery."""
import asyncio
import json
import os
from datetime import datetime, timezone

import pytest
from sqlalchemy import select, update, text, func
from test_auth import auth_env, add_user, login
from test_article_projection import article

pytestmark = [pytest.mark.integration, pytest.mark.skipif(os.getenv('ANALYTICS_INTEGRATION') != '1', reason='isolated PostgreSQL/Kafka')]


async def prepare(env, count=2):
    app, client, factory = env
    from app.jobs.replay import replay_handler
    from app.jobs.handlers import HandlerRegistry
    app.state.job_registry=HandlerRegistry([replay_handler(app.state.settings,factory)])
    await add_user(factory, id='owner', role='operator')
    client.headers['X-CSRF-Token'] = (await login(client, 'owner@example.test')).json()['csrf_token']
    from app.models.articles import ingest_receipts
    from app.domain.identity import stable_id
    async with factory() as session, session.begin():
        for n in range(count):
            await session.execute(ingest_receipts.insert().values(id='receipt-'+str(n), cluster_generation='fixture', topic='raw_news', partition=0, offset=n,
                received_at=datetime.now(timezone.utc), payload_hash=stable_id('fixture',n), payload_json=article(), origin='raw'))
    return {'receipt_ids':['receipt-'+str(n) for n in range(count)]}


async def preview(client, query, key='preview-a'):
    return await client.post('/api/v1/operations/replay-preview',json={'query':query},headers={'Idempotency-Key':key})


def confirmation(body, query, **extra):
    return {'preview_id':body['preview_id'],'preview_token':body['preview_token'],'query':query,'confirm':True,'reason':'investigation',**extra}


@pytest.mark.asyncio
async def test_preview_is_frozen_bounded_and_explicit_confirmation(auth_env):
    app,client,factory=auth_env
    query=await prepare(auth_env)
    response=await preview(client,query)
    assert response.status_code==200,response.text
    body=response.json()
    assert body['count']==2 and body['limits']['max_selection']==1000 and len(body['examples'])==2
    from app.jobs.store import JobStore
    store=JobStore(factory,app.state.job_registry)
    assert await store.claim('before-confirm') is None
    assert (await client.post('/api/v1/operations/replays',json=confirmation(body,query,confirm=False))).status_code==422
    assert (await client.post('/api/v1/operations/replays',json=confirmation(body,{'receipt_ids':['receipt-0']}))).status_code==409
    accepted=await client.post('/api/v1/operations/replays',json=confirmation(body,query))
    assert accepted.status_code==200,accepted.text
    duplicate=await client.post('/api/v1/operations/replays',json=confirmation(body,query))
    assert duplicate.json()['item']['id']==accepted.json()['item']['id']
    assert (await preview(client,{'receipt_ids':['x'+str(i) for i in range(1001)]})).status_code==422
    assert (await preview(client,query)).json()['preview_id']==body['preview_id']
    newer=(await preview(client,query,'preview-b')).json()
    assert newer['preview_id']!=body['preview_id']


@pytest.mark.asyncio
async def test_expiry_roles_token_principal_and_cancel(auth_env):
    app,client,factory=auth_env
    query=await prepare(auth_env)
    body=(await preview(client,query)).json()
    from app.jobs.store import jobs
    async with factory() as session,session.begin():
        await session.execute(update(jobs).where(jobs.c.id==body['preview_id']).values(payload=jobs.c.payload.op('||')({'expires_at':'2020-01-01T00:00:00Z'})))
    assert (await client.post('/api/v1/operations/replays',json=confirmation(body,query))).status_code==409
    body=(await preview(client,query,'cancel')).json()
    assert (await client.post('/api/v1/jobs/'+body['preview_id']+'/retry',json={'acknowledge_side_effects':True})).status_code==409
    assert (await client.post('/api/v1/jobs/'+body['preview_id']+'/cancel',json={})).json()['item']['state']=='cancelled'
    assert (await client.post('/api/v1/operations/replays',json=confirmation(body,query))).status_code==409
    body=(await preview(client,query,'role')).json()
    from app.models.access import users
    async with factory() as session,session.begin():
        await session.execute(update(users).where(users.c.id=='owner').values(role='viewer'))
    assert (await client.post('/api/v1/operations/replays',json=confirmation(body,query))).status_code==403
    assert (await preview(client,query,'denied')).status_code==403

async def accepted(env, query=None, key='worker'):
    app,client,factory=env
    query=query or await prepare(env)
    response=await preview(client,query,key)
    assert response.status_code==200,response.text
    body=response.json()
    response=await client.post('/api/v1/operations/replays',json=confirmation(body,query))
    assert response.status_code==200,response.text
    from app.jobs.store import JobStore
    return JobStore(factory,app.state.job_registry),body['preview_id'],body,query


@pytest.mark.asyncio
async def test_original_payload_checksums_and_unavailable_are_not_latest_articles(auth_env):
    app,client,factory=auth_env
    query=await prepare(auth_env,3)
    store,id,body,query=await accepted(auth_env,query)
    from app.models.articles import ingest_receipts
    from app.jobs.replay import job_items,run_replay
    from app.jobs.worker import JobContext
    from app.jobs.replay import ReplayPayload
    async with factory() as session,session.begin():
        await session.execute(update(ingest_receipts).where(ingest_receipts.c.id=='receipt-1').values(payload_json=None))
        changed=article();changed['text']='mutated after preview'
        await session.execute(update(ingest_receipts).where(ingest_receipts.c.id=='receipt-2').values(payload_json=changed))
    lease=await store.claim('payload-worker')
    class Publisher:
        values=[]
        async def send(self,value,key):
            self.values.append(value)
            return 'acknowledged'
    publisher=Publisher()
    await run_replay(JobContext(store,lease,30),ReplayPayload.model_validate(lease.payload),app.state.settings,publisher)
    assert len(publisher.values)==1
    value=publisher.values[0]
    assert value['text']==article()['text']
    assert value['_pipeline']['replay_of']=='receipt-0'
    assert 'sentiment_label' not in value and value['_pipeline']['event_id'] is None
    from app.domain.contracts import validate_article
    validate_article(value)
    report=(await client.get('/api/v1/operations/replays/'+id+'/items')).json()
    assert report['counts']['acknowledged']==1 and report['counts']['unavailable']==2
    assert report['counts']['uncertain']==0
    async with factory() as session:
        items=(await session.execute(select(job_items).where(job_items.c.job_id==id))).mappings().all()
        assert all(i['payload_checksum'] and i['source_checksum'] for i in items)


@pytest.mark.asyncio
async def test_uncertain_retry_identity_and_explicit_new_replay(auth_env):
    app,client,factory=auth_env
    query=await prepare(auth_env,1)
    store,id,body,query=await accepted(auth_env,query)
    from app.jobs.replay import ReplayPayload,run_replay,job_items
    from app.jobs.worker import JobContext
    class Publisher:
        keys=[]
        async def send(self,value,key):
            self.keys.append(key)
            return 'uncertain' if len(self.keys)==1 else 'acknowledged'
    publisher=Publisher()
    lease=await store.claim('uncertain-worker')
    with pytest.raises(RuntimeError,match='uncertain'):
        await run_replay(JobContext(store,lease,30),ReplayPayload.model_validate(lease.payload),app.state.settings,publisher)
    await store.fail(lease)
    assert (await client.post('/api/v1/jobs/'+id+'/retry',json={})).status_code==409
    assert (await client.post('/api/v1/jobs/'+id+'/retry',json={'acknowledge_side_effects':True})).status_code==200
    retry=await store.claim('retry-worker')
    await run_replay(JobContext(store,retry,30),ReplayPayload.model_validate(retry.payload),app.state.settings,publisher)
    assert len(set(publisher.keys))==1
    report=(await client.get('/api/v1/operations/replays/'+id+'/items')).json()
    assert report['counts']['uncertain']==1 and report['counts']['acknowledged']==1
    new=(await preview(client,query,'explicit-new')).json()
    async with factory() as session:
        new_id=await session.scalar(select(job_items.c.replay_id).where(job_items.c.job_id==new['preview_id']))
    assert new_id!=publisher.keys[0]


@pytest.mark.asyncio
async def test_cancel_stops_unsent_and_stale_lease_cannot_persist_ack(auth_env):
    app,client,factory=auth_env
    query=await prepare(auth_env,2)
    store,id,body,query=await accepted(auth_env,query)
    from app.jobs.replay import ReplayPayload,run_replay,job_items
    from app.jobs.worker import JobContext,JobCancelled,LeaseLost
    from app.jobs.store import jobs
    lease=await store.claim('cancel-worker')
    class Publisher:
        sent=0
        async def send(self,value,key):
            self.sent+=1
            await client.post('/api/v1/jobs/'+id+'/cancel',json={})
            return 'acknowledged'
    publisher=Publisher()
    with pytest.raises(JobCancelled):
        await run_replay(JobContext(store,lease,30),ReplayPayload.model_validate(lease.payload),app.state.settings,publisher)
    assert publisher.sent==1
    report=(await client.get('/api/v1/operations/replays/'+id+'/items')).json()
    assert report['counts']['acknowledged']==1 and report['counts']['unsent']==1
    # New explicit job, then lose the fence after its external send.
    store,id,body,query=await accepted(auth_env,query,'stale')
    async with factory() as session,session.begin():
        await session.execute(update(jobs).where(jobs.c.id==lease.id).values(state='cancelled',lease_owner=None,lease_expires_at=None))
    stale=await store.claim('stale-worker')
    class StalePublisher:
        async def send(self,value,key):
            async with factory() as session,session.begin():
                await session.execute(update(jobs).where(jobs.c.id==id).values(lease_expires_at=datetime(2020,1,1,tzinfo=timezone.utc)))
            return 'acknowledged'
    with pytest.raises(LeaseLost):
        await run_replay(JobContext(store,stale,30),ReplayPayload.model_validate(stale.payload),app.state.settings,StalePublisher())
    report=(await client.get('/api/v1/operations/replays/'+id+'/items')).json()
    assert report['counts']['acknowledged']==0 and report['counts']['uncertain']==1


@pytest.mark.asyncio
async def test_filter_overflow_database_invariants_and_frozen_later_arrivals(auth_env):
    from datetime import timedelta
    from sqlalchemy.exc import IntegrityError
    app,client,factory=auth_env
    query=await prepare(auth_env,3)
    now=datetime.now(timezone.utc)
    window={'received_from':(now-timedelta(days=1)).isoformat(),'received_to':(now+timedelta(days=1)).isoformat()}
    app.state.settings=app.state.settings.model_copy(update={'replay_max':2})
    assert (await preview(client,window,'overflow')).status_code==422
    app.state.settings=app.state.settings.model_copy(update={'replay_max':1000})
    body=(await preview(client,window,'window')).json()
    assert body['count']==3
    from app.models.articles import ingest_receipts
    async with factory() as session,session.begin():
        await session.execute(ingest_receipts.insert().values(id='later',cluster_generation='fixture',topic='raw_news',partition=0,offset=99,received_at=now,payload_hash='f'*64,payload_json=article(),origin='raw'))
    assert (await client.post('/api/v1/operations/replays',json=confirmation(body,window))).status_code==200
    from app.jobs.replay import job_items
    from app.jobs.store import jobs
    async with factory() as session:
        assert await session.scalar(select(func.count()).select_from(job_items).where(job_items.c.job_id==body['preview_id']))==3
        with pytest.raises(IntegrityError):
            async with session.begin_nested():
                await session.execute(update(jobs).where(jobs.c.id==body['preview_id']).values(state='preview',kind='export'))
        with pytest.raises(IntegrityError):
            async with session.begin_nested():
                await session.execute(update(job_items).where(job_items.c.job_id==body['preview_id']).values(replay_id='bad'))


@pytest.mark.asyncio
async def test_current_role_rechecked_before_each_external_send(auth_env):
    app,client,factory=auth_env
    query=await prepare(auth_env,2)
    store,id,body,query=await accepted(auth_env,query)
    from app.jobs.replay import run_replay,ReplayPayload
    from app.jobs.worker import JobContext
    from app.models.access import users
    from app.api.problems import Problem
    lease=await store.claim('role-worker')
    class Publisher:
        sent=0
        async def send(self,value,key):
            self.sent+=1
            async with factory() as session,session.begin():
                await session.execute(update(users).where(users.c.id=='owner').values(role='viewer'))
            return 'acknowledged'
    publisher=Publisher()
    with pytest.raises(Problem) as error:
        await run_replay(JobContext(store,lease,30),ReplayPayload.model_validate(lease.payload),app.state.settings,publisher)
    assert error.value.status==403 and publisher.sent==1

@pytest.mark.asyncio
async def test_real_kafka_send_before_outcome_process_death_keeps_one_logical_result(auth_env,broker,tmp_path):
    import sys
    from uuid import uuid4
    from confluent_kafka import Consumer,TopicPartition
    app,client,factory=auth_env
    config,topics,create,produce=broker
    topic=create()
    app.state.settings=app.state.settings.model_copy(update={'raw_topic':topic})
    query=await prepare(auth_env,1)
    store,id,body,query=await accepted(auth_env,query)
    async with factory() as session:
        schema=await session.scalar(select(func.current_schema()))
    child=await asyncio.create_subprocess_exec(sys.executable,'tests/integration/replay_crash_child.py',schema,topic,stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.PIPE,env={**os.environ,'PYTHONPATH':os.getcwd()})
    try:
        stdout,stderr=await asyncio.wait_for(child.communicate(),30)
    finally:
        if child.returncode is None:
            child.kill();await child.wait()
    assert child.returncode==-9,(stdout,stderr)
    assert b'ACKED_BEFORE_OUTCOME' in stdout
    report=(await client.get('/api/v1/operations/replays/'+id+'/items')).json()
    assert report['counts']['uncertain']==1 and report['counts']['acknowledged']==0
    await asyncio.sleep(2.1)
    assert await store.claim('recover-dead-child') is None
    assert (await client.get('/api/v1/jobs/'+id)).json()['item']['state']=='interrupted'
    assert (await client.post('/api/v1/jobs/'+id+'/retry',json={})).status_code==409
    assert (await client.post('/api/v1/jobs/'+id+'/retry',json={'acknowledge_side_effects':True})).status_code==200
    from app.jobs.replay import replay_handler
    from app.jobs.handlers import HandlerRegistry
    store.registry=HandlerRegistry([replay_handler(app.state.settings,factory)])
    from app.jobs.worker import Worker
    assert await Worker(store,'real-kafka-retry').run_once()
    assert (await client.get('/api/v1/jobs/'+id)).json()['item']['state']=='succeeded'
    report=(await client.get('/api/v1/operations/replays/'+id+'/items')).json()
    assert report['counts']['uncertain']==1 and report['counts']['acknowledged']==1
    consumer=Consumer({**config,'group.id':'task26-'+uuid4().hex,'enable.auto.commit':False})
    consumer.assign([TopicPartition(topic,0,0)])
    def read():
        messages=[]
        import time
        end=time.monotonic()+10
        while len(messages)<2 and time.monotonic()<end:
            message=consumer.poll(.5)
            if message is not None and not message.error():messages.append(message)
        return messages
    try:messages=await asyncio.to_thread(read)
    finally:consumer.close()
    assert len(messages)==2
    wires=[json.loads(m.value()) for m in messages]
    assert wires[0]==wires[1]
    assert wires[0]['_pipeline']['replay_of']=='receipt-0'
    assert len({m.offset() for m in messages})==2
    # Exercise the actual durable enriched projection: repeated physical inputs,
    # same replay processing identity, one logical result and two observations.
    from app.domain.identity import processing_id,transport_id
    from app.domain.normalization import Transport
    from app.repositories.articles import ArticleRepository
    from app.models.articles import inference_results,inference_attempts,article_observations
    async with factory() as session,session.begin():
        for message,value in zip(messages,wires):
            meta=value['_pipeline']
            meta.update(event_id=transport_id('crash-fixture',topic,0,message.offset()),cluster_generation='crash-fixture',topic=topic,partition=0,offset=message.offset(),pipeline_version='fixture-v1',preprocessing_version='fixture-v1',model_versions={'sentiment':'fixture','topic':'fixture'})
            meta['processing_id']=processing_id(meta['event_id'],'fixture-v1','fixture-v1',meta['model_versions'],meta['replay_id'])
            value.update(sentiment_label='positive',sentiment_score=.8,category_label='science',category_score=.9)
            outcome=await ArticleRepository(session).project(json.dumps(value).encode(),Transport('enriched-fixture','enriched_news',0,message.offset()),received_at=datetime.now(timezone.utc),origin='enriched')
            assert not outcome.quarantined
        assert await session.scalar(select(func.count()).select_from(inference_results))==1
        assert await session.scalar(select(func.count()).select_from(inference_attempts))==2
        assert await session.scalar(select(func.count()).select_from(article_observations))==2
    print('ACTUAL_KAFKA_PG_CRASH: physical=2 logical_results=1 retained_uncertainty=1')

@pytest.mark.asyncio
async def test_confirmation_boolean_token_owner_and_reason_are_strict(auth_env):
    import httpx
    app,client,factory=auth_env
    query=await prepare(auth_env,1)
    body=(await preview(client,query)).json()
    assert (await client.post('/api/v1/operations/replays',json=confirmation(body,query,confirm=1))).status_code==422
    assert (await client.post('/api/v1/operations/replays',json=confirmation(body,query,reason='private arbitrary text'))).status_code==422
    assert (await client.post('/api/v1/operations/replays',json=confirmation(body,query,preview_token='é'))).status_code==409
    assert (await client.post('/api/v1/operations/replays',json=confirmation(body,query,preview_token=body['preview_token']+'x'))).status_code==409
    await add_user(factory,id='other',role='admin')
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://testserver',headers={'Origin':'http://testserver'}) as other:
        other.headers['X-CSRF-Token']=(await login(other,'other@example.test')).json()['csrf_token']
        assert (await other.post('/api/v1/operations/replays',json=confirmation(body,query))).status_code==404
        assert (await other.get('/api/v1/operations/replays/'+body['preview_id']+'/items')).status_code==404
    assert (await preview(client,{'received_from':0,'received_to':10},'numeric-time')).status_code==422

@pytest.mark.asyncio
async def test_projection_replay_identity_keeps_first_result_and_rejects_revision_conflict(ingestion_db):
    import copy
    from app.domain.identity import processing_id
    from app.domain.normalization import Transport
    from app.repositories.articles import ArticleRepository
    from app.models.articles import inference_results,inference_attempts,ingest_receipts,article_observations
    factory,engine=ingestion_db
    value=article('enriched-valid.json')
    meta=value['_pipeline']
    meta.update(replay_id='explicit-a',replay_of='receipt-original',event_id='physical-a')
    meta['processing_id']=processing_id(meta['event_id'],meta.get('pipeline_version'),meta.get('preprocessing_version'),meta['model_versions'],meta['replay_id'])
    async def put(value,offset):
        async with factory() as session,session.begin():
            return await ArticleRepository(session).project(json.dumps(value).encode(),Transport('replay-projection','enriched',0,offset),received_at=datetime.now(timezone.utc),origin='enriched')
    assert not (await put(value,1)).quarantined
    repeated=copy.deepcopy(value);repeated['_pipeline']['event_id']='physical-b'
    repeated['sentiment_score']=.1
    repeated['sentiment_inferred_at']=repeated['category_inferred_at']='2026-11-15T12:00:00Z'
    assert not (await put(repeated,2)).quarantined
    async with factory() as session:
        result=(await session.execute(select(inference_results))).mappings().one()
        assert result['input_event_id']=='physical-a' and result['sentiment_score']==value['sentiment_score']
        assert await session.scalar(select(func.count()).select_from(inference_attempts))==2
        assert await session.scalar(select(func.count()).select_from(ingest_receipts))==2
        assert await session.scalar(select(func.count()).select_from(article_observations))==2
    changed=copy.deepcopy(repeated);changed['fingerprint']='different-revision';changed['_pipeline']['revision_id']=None;changed['_pipeline']['event_id']='physical-c'
    with pytest.raises(ValueError,match='processing_revision_conflict'):await put(changed,3)
    forged=copy.deepcopy(repeated);forged['_pipeline']['replay_id']='different-item'
    assert (await put(forged,4)).quarantined
    new=copy.deepcopy(repeated);new['_pipeline'].update(event_id='physical-new',replay_id='explicit-b',processing_id=None)
    assert not (await put(new,5)).quarantined
    async with factory() as session:
        assert await session.scalar(select(func.count()).select_from(inference_results))==2
        assert await session.scalar(select(func.count()).select_from(inference_attempts))==3
        assert await session.scalar(select(func.count()).select_from(ingest_receipts))==4
        assert await session.scalar(select(func.count()).select_from(article_observations))==3

@pytest.mark.asyncio
async def test_replay_rate_bound_and_worker_cancellation_preserve_uncertainty(auth_env):
    import time
    from app.jobs.replay import run_replay,ReplayPayload
    from app.jobs.handlers import HandlerRegistry,HandlerSpec,JobKind,RetryPolicy
    from app.jobs.worker import Worker
    app,client,factory=auth_env
    query=await prepare(auth_env,3)
    store,id,body,query=await accepted(auth_env,query)
    timestamps=[]
    class Publisher:
        async def send(self,value,key):
            timestamps.append(time.monotonic())
            return 'acknowledged'
    async def run(context,payload):
        await run_replay(context,payload,app.state.settings,Publisher())
    store.registry=HandlerRegistry([HandlerSpec(JobKind.REPLAY,ReplayPayload,run,RetryPolicy.OPERATOR_ONLY)])
    assert await Worker(store,'rate-worker').run_once()
    assert len(timestamps)==3 and timestamps[-1]-timestamps[0]>=.19
    store,id,body,query=await accepted(auth_env,query,'cancel-active')
    active=asyncio.Event()
    joined=asyncio.Event()
    class ActivePublisher:
        async def send(self,value,key):
            active.set()
            try:await asyncio.sleep(30)
            finally:joined.set()
    async def run_active(context,payload):
        await run_replay(context,payload,app.state.settings,ActivePublisher())
    store.registry=HandlerRegistry([HandlerSpec(JobKind.REPLAY,ReplayPayload,run_active,RetryPolicy.OPERATOR_ONLY)])
    task=asyncio.create_task(Worker(store,'cancel-active-worker',lease_seconds=.3).run_once())
    try:
        await asyncio.wait_for(active.wait(),5)
        await client.post('/api/v1/jobs/'+id+'/cancel',json={})
        assert await asyncio.wait_for(task,5)
    finally:
        if not task.done():task.cancel()
    assert joined.is_set()
    assert (await client.get('/api/v1/jobs/'+id)).json()['item']['state']=='cancelled'
    report=(await client.get('/api/v1/operations/replays/'+id+'/items')).json()
    assert report['counts']['uncertain']==1 and report['counts']['unsent']==2
    assert report['counts']['sent']==0 and report['counts']['send_attempts']==1

@pytest.mark.asyncio
async def test_unconfirmed_previews_cannot_escape_via_retry_states(auth_env):
    app,client,factory=auth_env
    query=await prepare(auth_env,1)
    from app.jobs.store import jobs
    for state in ('preview','failed','interrupted','cancelled'):
        body=(await preview(client,query,'escape-'+state)).json()
        async with factory() as session,session.begin():
            await session.execute(update(jobs).where(jobs.c.id==body['preview_id']).values(state=state))
        response=await client.post('/api/v1/jobs/'+body['preview_id']+'/retry',json={'acknowledge_side_effects':True})
        assert response.status_code==409,(state,response.text)
        assert (await client.get('/api/v1/jobs/'+body['preview_id'])).json()['item']['state']==state
    body=(await preview(client,query,'expired-escape')).json()
    async with factory() as session,session.begin():
        await session.execute(update(jobs).where(jobs.c.id==body['preview_id']).values(payload=jobs.c.payload.op('||')({'expires_at':'2020-01-01T00:00:00Z'})))
    assert (await preview(client,query,'expired-escape')).json()['expired'] is True
    assert (await client.post('/api/v1/jobs/'+body['preview_id']+'/retry',json={'acknowledge_side_effects':True})).status_code==409
    assert (await client.post('/api/v1/operations/replays',json=confirmation(body,query))).status_code==409


@pytest.mark.asyncio
async def test_exact_maximum_and_duplicate_preview_are_frozen_once(auth_env):
    app,client,factory=auth_env
    await prepare(auth_env,1)
    query={'receipt_ids':['unavailable-'+str(n) for n in range(1000)]}
    first,second=await asyncio.gather(preview(client,query,'exact-bound'),preview(client,query,'exact-bound'))
    assert first.status_code==second.status_code==200,(first.text,second.text)
    body=first.json()
    assert body['preview_id']==second.json()['preview_id']
    assert body['count']==1000 and body['retained_count']==0 and body['unavailable_count']==1000
    from app.jobs.replay import job_items
    async with factory() as session:
        assert await session.scalar(select(func.count()).select_from(job_items).where(job_items.c.job_id==body['preview_id']))==1000
    assert (await client.post('/api/v1/operations/replays',json=confirmation(body,query))).status_code==200
