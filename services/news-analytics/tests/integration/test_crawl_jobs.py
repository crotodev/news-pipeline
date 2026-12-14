"""Local PostgreSQL/HTTP managed crawl authorization, leases and launch schedules."""
import asyncio
from datetime import datetime,timedelta,timezone
import os
import pytest
from sqlalchemy import select,update,func
from test_auth import auth_env,add_user,login

pytestmark=[pytest.mark.integration,pytest.mark.skipif(os.getenv('ANALYTICS_INTEGRATION')!='1',reason='requires isolated PostgreSQL')]


async def configured(env):
    from app.config import CrawlWorkerCredential
    from app.jobs.runtime import registry
    from app.jobs.store import JobStore
    app,client,factory=env
    app.state.settings=app.state.settings.model_copy(update={'crawl_workers':{'fixture':CrawlWorkerCredential(token='local-fixture-worker-credential-32-characters',spiders=['cnn','bbc'])}})
    app.state.job_registry=registry(app.state.settings,factory,factory,None)
    await add_user(factory,id='owner',role='operator')
    client.headers['X-CSRF-Token']=(await login(client,'owner@example.test')).json()['csrf_token']
    return app,client,factory,JobStore(factory,app.state.job_registry)


def worker_headers():return {'Authorization':'Bearer local-fixture-worker-credential-32-characters'}


async def submit(client,spider='cnn',key='crawl-one',**extra):
    return await client.post('/api/v1/operations/crawls',json={'spider':spider,**extra},headers={'Idempotency-Key':key})


async def claim(client,**extra):
    return await client.post('/internal/v1/crawl-jobs/claim',json={'worker_id':'fixture',**extra},headers=worker_headers())


async def beat(client,lease,**extra):
    return await client.post('/internal/v1/crawl-jobs/'+lease['id']+'/heartbeat',json={'worker_id':'fixture','epoch':lease['epoch'],**extra},headers=worker_headers())


async def complete(client,lease,**extra):
    return await client.post('/internal/v1/crawl-jobs/'+lease['id']+'/complete',json={'worker_id':'fixture','epoch':lease['epoch'],'outcome':'succeeded',**extra},headers=worker_headers())


@pytest.mark.asyncio
async def test_maximum_configured_worker_id_can_claim_and_finish(auth_env):
    app, client, _, _ = await configured(auth_env)
    worker_id = 'w' * 128
    app.state.settings.crawl_workers[worker_id] = app.state.settings.crawl_workers.pop('fixture')
    assert (await submit(client)).status_code == 200
    response = await claim(client, worker_id=worker_id)
    assert response.status_code == 200
    lease = response.json()['item']
    assert (await beat(client, lease, worker_id=worker_id)).status_code == 200
    assert (await complete(client, lease, worker_id=worker_id)).status_code == 200


@pytest.mark.asyncio
async def test_validation_auth_scope_capabilities_and_redacted_audit(auth_env):
    from app.models.access import audit_events
    app,client,factory=auth_env
    await add_user(factory,id='admin')
    client.headers['X-CSRF-Token']=(await login(client)).json()['csrf_token']
    assert not (await client.get('/api/v1/operations/crawls/capabilities')).json()['configured']
    assert (await submit(client)).status_code==503
    app,client,factory,store=await configured(auth_env)
    for body in [{'spider':'arbitrary'},{'spider':'cnn;echo bad'},{'spider':'cnn','command':'echo bad'},{'spider':'cnn','url':'http://example.test'},{'spider':'cnn','concurrency':'2'},{'spider':'cnn','max_runtime_seconds':3601}]:
        assert (await client.post('/api/v1/operations/crawls',json=body,headers={'Idempotency-Key':'invalid'})).status_code==422
    assert (await submit(client,headers='wrong')).status_code==422
    assert (await client.post('/api/v1/operations/crawls',json={'spider':'cnn'},headers={'X-CSRF-Token':'bad','Idempotency-Key':'bad-csrf'})).status_code==403
    assert (await client.post('/internal/v1/crawl-jobs/claim',json={'worker_id':'fixture'})).status_code==401
    assert (await client.post('/internal/v1/crawl-jobs/claim',json={'worker_id':'other'},headers=worker_headers())).status_code==401
    first=await submit(client); assert first.status_code==200,first.text
    assert (await submit(client)).json()['item']['id']==first.json()['item']['id']
    assert (await submit(client,spider='bbc')).status_code==409
    # Worker credentials grant no browser session authority.
    client.cookies.clear()
    assert (await client.get('/api/v1/operations/crawls',headers=worker_headers())).status_code==401
    async with factory() as session:
        events=(await session.execute(select(audit_events))).mappings().all()
        assert 'local-fixture-worker-credential' not in str(events)


@pytest.mark.asyncio
async def test_duplicate_claim_stale_epoch_cancel_and_normal_worker_isolation(auth_env):
    from app.jobs.worker import Worker
    app,client,factory,store=await configured(auth_env)
    job=(await submit(client)).json()['item']
    await submit(client,key='same-source-second')
    assert not await Worker(store,'normal-worker').run_once()
    responses=await asyncio.gather(claim(client),claim(client))
    leases=[r.json()['item'] for r in responses if r.json()['item']]
    assert len(leases)==1
    lease=leases[0]
    assert (await beat(client,{**lease,'epoch':lease['epoch']+1})).status_code==409
    assert (await complete(client,{**lease,'epoch':lease['epoch']+1})).status_code==409
    assert (await client.post('/api/v1/jobs/'+job['id']+'/cancel',json={})).status_code==200
    assert (await beat(client,lease)).json()['cancel_requested']
    assert (await complete(client,lease,outcome='cancelled')).status_code==200
    assert (await client.get('/api/v1/jobs/'+job['id'])).json()['item']['state']=='cancelled'
    assert (await complete(client,lease)).status_code==409


@pytest.mark.asyncio
async def test_expired_source_blocks_all_owners_and_requires_acknowledged_retry(auth_env):
    from app.jobs.store import jobs
    app,client,factory,store=await configured(auth_env)
    first=(await submit(client)).json()['item']; lease=(await claim(client)).json()['item']
    await add_user(factory,id='other',role='operator')
    client.headers['X-CSRF-Token']=(await login(client,'other@example.test')).json()['csrf_token']
    second=(await submit(client,key='other-owner')).json()['item']
    await submit(client,'bbc',key='other-source')
    async with factory() as session,session.begin():
        await session.execute(update(jobs).where(jobs.c.id==first['id']).values(lease_expires_at=func.clock_timestamp()-timedelta(seconds=1)))
    next_lease=(await claim(client)).json()['item']
    assert next_lease['payload']['spider']=='bbc'
    assert (await complete(client,lease)).status_code==409
    assert (await complete(client,next_lease)).status_code==200
    assert (await claim(client)).json()['item'] is None
    client.headers['X-CSRF-Token']=(await login(client,'owner@example.test')).json()['csrf_token']
    assert (await client.get('/api/v1/jobs/'+first['id'])).json()['item']['state']=='interrupted'
    assert (await client.post('/api/v1/jobs/'+first['id']+'/retry',json={})).status_code==409
    assert (await client.post('/api/v1/jobs/'+first['id']+'/retry',json={'acknowledge_side_effects':True})).status_code==200
    fresh=(await claim(client)).json()['item']
    assert fresh['id']==first['id'] and fresh['epoch']>lease['epoch'] and fresh['run_id']!=lease['run_id']


@pytest.mark.asyncio
async def test_launch_rechecks_current_owner_permission_and_worker_source_scope(auth_env):
    from app.models.access import users
    app,client,factory,store=await configured(auth_env)
    from app.config import CrawlWorkerCredential
    app.state.settings.crawl_workers['other-worker']=CrawlWorkerCredential(token='other-local-fixture-worker-credential-32-chars',spiders=['reuters'])
    from app.jobs.runtime import registry
    app.state.job_registry=registry(app.state.settings,factory,factory,None)
    await submit(client,'reuters',key='scope')
    assert (await claim(client)).json()['item'] is None
    first=(await submit(client)).json()['item']
    async with factory() as session,session.begin():
        await session.execute(update(users).where(users.c.id=='owner').values(role='viewer'))
    assert (await claim(client)).json()['item'] is None
    async with factory() as session:
        from app.jobs.store import jobs
        assert await session.scalar(select(jobs.c.state).where(jobs.c.id==first['id']))=='failed'
        assert await session.scalar(select(jobs.c.epoch).where(jobs.c.id==first['id']))==0
    await add_user(factory,id='authorized',role='operator')
    client.headers['X-CSRF-Token']=(await login(client,'authorized@example.test')).json()['csrf_token']
    replacement=(await submit(client,key='authorized-source')).json()['item']
    assert (await claim(client)).json()['item']['id']==replacement['id']


@pytest.mark.asyncio
async def test_schedule_dedup_pause_resume_failure_isolation_and_expectations_distinct(auth_env):
    from app.jobs.schedules import schedules,tick
    from app.models.access import source_settings
    app,client,factory,store=await configured(auth_env)
    path='/api/v1/operations/crawls/schedules'
    request={'spider':'cnn','timezone':'America/New_York','hour':9,'minute':15}
    invalid=await client.post(path,json={**request,'expected_schedule':{'timezone':'UTC','paused':True,'intervals':[]}})
    assert invalid.status_code==422
    response=await client.post(path,json=request); assert response.status_code==200,response.text
    row=response.json()['item']; due=datetime(2026,11,14,14,16,tzinfo=timezone.utc)
    async with factory() as session,session.begin():
        await session.execute(update(schedules).where(schedules.c.id==row['id']).values(next_run_at=due-timedelta(minutes=1)))
        await session.execute(schedules.insert().values(id='invalid',owner_id='owner',job_type='crawl',spec={'spider':'bad'},timezone='UTC',schedule={'hour':0,'minute':0},next_run_at=due-timedelta(hours=1),paused=False))
    assert sum(await asyncio.gather(tick(factory,store.registry,now=due),tick(factory,store.registry,now=due)))==1
    assert await tick(factory,store.registry,now=due)==0
    async with factory() as session:
        from app.jobs.store import jobs
        assert await session.scalar(select(func.count()).select_from(jobs).where(jobs.c.schedule_id==row['id']))==1
        assert await session.scalar(select(schedules.c.paused).where(schedules.c.id=='invalid'))
        assert await session.scalar(select(func.count()).select_from(source_settings))==0
    assert (await client.patch('/api/v1/schedules/'+row['id'],json={'paused':True})).status_code==404
    assert not any(item['id']==row['id'] for item in (await client.get('/api/v1/schedules')).json()['items'])
    assert (await client.patch(path+'/'+row['id'],json={'paused':True})).status_code==200
    assert (await client.patch(path+'/'+row['id'],json={'paused':False})).status_code==200
    listing=await client.get(path); assert listing.status_code==200,listing.text
    listed={item['id']:item for item in listing.json()['items']}
    assert listed[row['id']]['spec']['spider']=='cnn'
    assert listed['invalid']['spec'] is None and not listed['invalid']['spec_valid']


@pytest.mark.asyncio
@pytest.mark.parametrize('outcome',['runtime_limit','failed','succeeded'])
async def test_fenced_worker_outcome_progress_and_source_block(auth_env,outcome):
    app,client,factory,store=await configured(auth_env)
    first=(await submit(client)).json()['item']; lease=(await claim(client)).json()['item']
    assert (await beat(client,lease,elapsed_seconds=3)).status_code==200
    assert (await complete(client,lease,outcome=outcome)).status_code==200
    page=await client.get('/api/v1/operations/crawls'); assert page.status_code==200,page.text
    row=page.json()['items'][0]
    assert row['worker_outcome']==outcome and row['elapsed_seconds']==3
    assert row['source_id']=='cnn.com' and row['run_id']==lease['run_id']
    assert row['state']==('succeeded' if outcome=='succeeded' else 'interrupted')
    await submit(client,key='next')
    assert ((await claim(client)).json()['item'] is None)==(outcome!='succeeded')


@pytest.mark.asyncio
async def test_browser_ownership_role_and_wrong_worker_fence(auth_env):
    from app.config import CrawlWorkerCredential
    app,client,factory,store=await configured(auth_env)
    row=(await submit(client)).json()['item']; lease=(await claim(client)).json()['item']
    schedule=(await client.post('/api/v1/operations/crawls/schedules',json={'spider':'cnn','timezone':'UTC','hour':1,'minute':0})).json()['item']
    app.state.settings.crawl_workers['other-worker']=CrawlWorkerCredential(token='different-local-fixture-credential-32-characters',spiders=['cnn'])
    wrong=await client.post('/internal/v1/crawl-jobs/'+lease['id']+'/heartbeat',json={'worker_id':'other-worker','epoch':lease['epoch']},headers={'Authorization':'Bearer different-local-fixture-credential-32-characters'})
    assert wrong.status_code==409
    await add_user(factory,id='other',role='admin')
    client.headers['X-CSRF-Token']=(await login(client,'other@example.test')).json()['csrf_token']
    assert (await client.get('/api/v1/operations/crawls')).json()['items']==[]
    assert (await client.get('/api/v1/operations/crawls/schedules')).json()['items']==[]
    assert (await client.patch('/api/v1/operations/crawls/schedules/'+schedule['id'],json={'paused':True})).status_code==404
    assert (await client.post('/api/v1/jobs/'+row['id']+'/cancel',json={})).status_code==404
    await add_user(factory,id='analyst',role='analyst')
    client.headers['X-CSRF-Token']=(await login(client,'analyst@example.test')).json()['csrf_token']
    assert (await submit(client,key='forbidden')).status_code==403


@pytest.mark.asyncio
async def test_running_owner_authorization_loss_remains_uncertain_source_block(auth_env):
    from app.jobs.store import jobs
    from app.models.access import users
    app,client,factory,store=await configured(auth_env)
    first=(await submit(client)).json()['item']; lease=(await claim(client)).json()['item']
    async with factory() as session,session.begin():
        await session.execute(update(users).where(users.c.id=='owner').values(role='viewer'))
    assert (await beat(client,lease)).status_code==409
    await add_user(factory,id='authorized',role='operator')
    client.headers['X-CSRF-Token']=(await login(client,'authorized@example.test')).json()['csrf_token']
    await submit(client,key='cannot-bypass')
    async with factory() as session,session.begin():
        await session.execute(update(jobs).where(jobs.c.id==first['id']).values(lease_expires_at=func.clock_timestamp()-timedelta(seconds=1)))
    assert (await claim(client)).json()['item'] is None
    async with factory() as session:
        assert await session.scalar(select(jobs.c.state).where(jobs.c.id==first['id']))=='interrupted'


@pytest.mark.asyncio
@pytest.mark.parametrize('invalid',['missing_next','invalid_payload'])
async def test_invalid_saved_crawl_schedule_can_pause_but_cannot_resume(auth_env,invalid):
    from app.jobs.schedules import schedules
    app,client,factory,store=await configured(auth_env)
    path='/api/v1/operations/crawls/schedules'
    row=(await client.post(path,json={'spider':'cnn','timezone':'UTC','hour':1,'minute':0})).json()['item']
    values={'next_run_at':None} if invalid=='missing_next' else {'spec':{'spider':'bad'}}
    async with factory() as session,session.begin():
        await session.execute(update(schedules).where(schedules.c.id==row['id']).values(**values))
    paused=await client.patch(path+'/'+row['id'],json={'paused':True})
    assert paused.status_code==200,paused.text
    if invalid=='invalid_payload': assert paused.json()['item']['spec'] is None
    resumed=await client.patch(path+'/'+row['id'],json={'paused':False})
    assert resumed.status_code==422,resumed.text


@pytest.mark.asyncio
async def test_schedule_confirmation_retries_create_once_per_owner(auth_env):
    from app.models.access import audit_events
    _, client, factory, _ = await configured(auth_env)
    path = "/api/v1/operations/crawls/schedules"
    headers = {"Idempotency-Key": "same-confirmation"}
    spec = dict(spider="cnn", timezone="UTC", hour=2, minute=30)
    first, retry = await asyncio.gather(*(client.post(path, json=spec, headers=headers) for _ in range(2)))
    assert first.status_code == retry.status_code == 200
    ident = first.json()["item"]["id"]
    assert retry.json()["item"]["id"] == ident
    assert (await client.post(path, json={**spec, "hour": 3}, headers=headers)).status_code == 409
    await add_user(factory, id="second", role="operator")
    client.headers["X-CSRF-Token"] = (await login(client, "second@example.test")).json()["csrf_token"]
    assert (await client.post(path, json=spec, headers=headers)).json()["item"]["id"] != ident
    async with factory() as session:
        assert await session.scalar(select(func.count()).select_from(audit_events).where(
            audit_events.c.action == "schedule.create", audit_events.c.target == ident)) == 1


@pytest.mark.asyncio
async def test_admin_resolves_revoked_owner_only_after_verified_shutdown(auth_env):
    from app.jobs.store import jobs, job_attempts
    from app.models.access import users, audit_events
    app,client,factory,store=await configured(auth_env)
    first=(await submit(client)).json()['item']
    lease=(await claim(client)).json()['item']
    endpoint='/api/v1/operations/crawls/'+first['id']+'/resolve-interrupted'
    body={'expected_epoch':lease['epoch'],'verified_shutdown':True,
          'reason':'Departed operator','shutdown_evidence':'Verified fixture container stopped and child reaped'}
    assert (await client.post(endpoint,json=body)).status_code==403
    await add_user(factory,id='admin',role='admin')
    client.headers['X-CSRF-Token']=(await login(client)).json()['csrf_token']
    assert (await client.post(endpoint,json=body)).status_code==409
    async with factory() as session,session.begin():
        await session.execute(update(users).where(users.c.id=='owner').values(disabled=True))
        await session.execute(update(jobs).where(jobs.c.id==first['id']).values(lease_expires_at=func.clock_timestamp()-timedelta(seconds=1)))
    await store.claim('recovery')
    for bad in ({**body,'verified_shutdown':False},{**body,'shutdown_evidence':' '},{**body,'verified_shutdown':'true'}):
        assert (await client.post(endpoint,json=bad)).status_code==422
    assert (await client.post(endpoint,json={**body,'expected_epoch':lease['epoch']+1})).status_code==409
    responses=await asyncio.gather(client.post(endpoint,json=body),client.post(endpoint,json=body))
    assert sorted(r.status_code for r in responses)==[200,409]
    async with factory() as session:
        row=(await session.execute(select(jobs).where(jobs.c.id==first['id']))).mappings().one()
        assert row['owner_id']=='owner' and row['result'].get('worker_outcome') is None
        assert row['state']=='failed' and row['result']['resolution']['method']=='operator_attested_shutdown'
        assert await session.scalar(select(func.count()).select_from(audit_events).where(audit_events.c.action=='crawl.resolve_interrupted'))==1
    second=(await submit(client,key='new-owner')).json()['item']
    next_lease=(await claim(client)).json()['item']
    assert next_lease['id']==second['id'] and next_lease['id']!=first['id']
