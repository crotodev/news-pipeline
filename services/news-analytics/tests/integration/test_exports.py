"""Task22 export contracts, real PostgreSQL and authenticated owned downloads."""
import os
import csv
import io
import json
from datetime import datetime,timezone,timedelta
import pytest
from sqlalchemy import text
from test_auth import auth_env,add_user,login
from test_article_projection import article,ingest

pytestmark=[pytest.mark.integration,pytest.mark.skipif(os.getenv('ANALYTICS_INTEGRATION')!='1',reason='isolated PostgreSQL')]

async def configure(env,tmp_path):
    from app.jobs.runtime import registry
    from app.jobs.store import JobStore
    from app.storage.artifacts import ArtifactStorage
    app,client,factory=env
    settings=app.state.settings.model_copy(update={'artifact_root':str(tmp_path),'export_max_rows':10})
    app.state.settings=settings
    app.state.artifact_storage=ArtifactStorage(settings,factory)
    app.state.export_factory=factory
    app.state.job_registry=registry(settings,factory,factory,app.state.artifact_storage)
    await add_user(factory,id='owner')
    client.headers['X-CSRF-Token']=(await login(client,'owner@example.test')).json()['csrf_token']
    return app,client,factory,JobStore(factory,app.state.job_registry)

def spec(**extra):
    return {'filters':{'from':'2026-10-01T00:00:00Z','to':'2026-11-01T00:00:00Z'},'columns':['title'],'format':'csv','confirm_large':True,**extra}

@pytest.mark.asyncio
async def test_exports_registered_and_owned_downloads(auth_env,tmp_path,monkeypatch,capsys):
    app,client,factory,jobs=await configure(auth_env,tmp_path)
    from app.repositories.articles import ArticleRepository
    from app.jobs.worker import Worker
    async with factory() as session:
        payload=article();payload['title']=' \t\x01=SUM(1,1)'
        await ingest(ArticleRepository(session),payload)
    response=await client.post('/api/v1/exports',json=spec(),headers={'Idempotency-Key':'first'})
    assert response.status_code==200,response.text
    job=response.json()['item'];assert job['state']=='queued'
    assert await Worker(jobs,'export-test').run_once()
    done=(await client.get('/api/v1/jobs/'+job['id'])).json()['item']
    assert done['state']=='succeeded',done
    download='/api/v1/artifacts/'+done['artifact_id']+'/download'
    data=await client.get(download);assert data.status_code==200,data.text
    assert list(csv.reader(io.StringIO(data.text)))[1]==["' \t\x01=SUM(1,1)"]
    manifest=(await client.get('/api/v1/artifacts/'+done['artifact_id'])).json()['item']['metadata']
    assert manifest['columns']==['title'] and manifest['grain']=='latest_article'
    assert manifest['snapshot_started_at']!=manifest['accepted_at']
    assert manifest['row_count']==1 and manifest['coverage']['status']=='unknown'
    assert (await client.post('/api/v1/exports',json=spec(),headers={'Idempotency-Key':'first'})).json()['item']['id']==job['id']
    await add_user(factory,id='other')
    await login(client,'other@example.test')
    assert (await client.get(download)).status_code==404
    await login(client,'owner@example.test')
    async with factory() as session:
        await session.execute(text("UPDATE artifacts SET expires_at=clock_timestamp()-interval '1 second'"));await session.commit()
    assert (await client.get(download)).status_code==410
    # TTL denies download but does not grant permission to unlink retained bytes.
    from app.jobs import main as maintenance
    from types import SimpleNamespace
    monkeypatch.setattr(maintenance,'Settings',lambda:app.state.settings)
    monkeypatch.setattr(maintenance,'create_engine',lambda settings:factory.kw['bind'])
    await maintenance.run(SimpleNamespace(command='purge'))
    assert capsys.readouterr().out.strip()=='0'
    assert list(tmp_path.iterdir())
    from app.config import RetentionPolicy
    from app.models.access import integration_settings
    from app.jobs.retention import RETENTION_ID
    from sqlalchemy.dialects.postgresql import insert
    app.state.settings.retention_policy = RetentionPolicy(artifacts=True)
    async with factory() as session, session.begin():
        await session.execute(insert(integration_settings).values(id=RETENTION_ID, kind='retention', enabled=True,
            version=1, public_config={'raw_payload_days':None,'artifacts':False}).on_conflict_do_update(
                index_elements=['id'], set_={'enabled':True,'public_config':{'raw_payload_days':None,'artifacts':False}}))
    assert await app.state.artifact_storage.purge()==0
    async with factory() as session, session.begin():
        from sqlalchemy import update
        await session.execute(update(integration_settings).where(integration_settings.c.id==RETENTION_ID).values(public_config={'raw_payload_days':None,'artifacts':True}))
    await maintenance.run(SimpleNamespace(command='purge'))
    assert capsys.readouterr().out.strip()=='1'
    assert (await client.get(download)).status_code==410
    assert list(tmp_path.iterdir())==[]

@pytest.mark.asyncio
async def test_invalid_columns_and_explicit_selection(auth_env,tmp_path):
    app,client,factory,jobs=await configure(auth_env,tmp_path)
    assert (await client.post('/api/v1/exports',json=spec(columns=['text']),headers={'Idempotency-Key':'bad'})).status_code==422
    assert (await client.post('/api/v1/exports',json=spec(scope='selected'),headers={'Idempotency-Key':'bad2'})).status_code==422
    from app.jobs.worker import Worker
    response=await client.post('/api/v1/exports',json=spec(format='jsonl',scope='selected',row_ids=['latest_article:missing']),headers={'Idempotency-Key':'selected'})
    assert response.status_code==200,response.text
    await Worker(jobs,'selection').run_once()
    job=(await jobs.get(__import__('app.auth.permissions',fromlist=['Principal']).Principal('owner','owner@example.test','admin'),response.json()['item']['id']))
    assert job['state']=='succeeded'
    assert (await client.get('/api/v1/artifacts/'+job['artifact_id']+'/download')).content==b''

@pytest.mark.parametrize('value',['=1',' +1','\t-1','\x00@SUM(A1)','\r\n=1','\u200b=1'])
def test_formula_cells(value):
    from app.jobs.exports import csv_cell
    assert csv_cell(value)=="'"+value

def test_artifact_containment(tmp_path):
    from app.storage.artifacts import contained
    for key in ['../secret','/etc/passwd','C:\\secret','a/b','a\\b','..']:
        with pytest.raises(ValueError):contained(tmp_path,key)

@pytest.mark.asyncio
@pytest.mark.parametrize('format',['csv','jsonl','parquet'])
async def test_real_serializers_emit_only_selected_columns(auth_env,tmp_path,format):
    app,client,factory,jobs=await configure(auth_env,tmp_path)
    from app.repositories.articles import ArticleRepository
    from app.jobs.worker import Worker
    async with factory() as session:await ingest(ArticleRepository(session),article())
    accepted=await client.post('/api/v1/exports',json=spec(format=format,columns=['source','sentiment_score']),headers={'Idempotency-Key':format})
    assert accepted.status_code==200,accepted.text
    await Worker(jobs,'serializers').run_once()
    job=(await client.get('/api/v1/jobs/'+accepted.json()['item']['id'])).json()['item']
    assert job['state']=='succeeded',job
    data=await client.get('/api/v1/artifacts/'+job['artifact_id']+'/download')
    if format=='csv':assert list(csv.DictReader(io.StringIO(data.text)))[0].keys()=={'source','sentiment_score'}
    elif format=='jsonl':assert json.loads(data.text).keys()=={'source','sentiment_score'}
    else:
        import pyarrow.parquet as pq
        table=pq.read_table(io.BytesIO(data.content))
        assert table.column_names==['source','sentiment_score'] and table.num_rows==1

@pytest.mark.asyncio
async def test_snapshot_ingestion_and_api_pool_responsiveness(auth_env,tmp_path,monkeypatch,database):
    import asyncio
    from sqlalchemy.ext.asyncio import create_async_engine,async_sessionmaker
    from app.repositories.articles import ArticleRepository
    from app.jobs.worker import Worker
    from app.jobs.runtime import registry
    from app.queries.articles import dataset_state
    import app.jobs.exports as exports
    app,client,factory,jobs=await configure(auth_env,tmp_path)
    url,options=database
    # Dedicated dataset pool with one slot: a held export must not hold auth/API slots.
    engine=create_async_engine(url,connect_args=options,pool_size=1,max_overflow=0,pool_timeout=.5)
    separate=async_sessionmaker(engine,expire_on_commit=False)
    jobs.registry=registry(app.state.settings,factory,separate,app.state.artifact_storage)
    app.state.job_registry=jobs.registry
    async with factory() as session:await ingest(ArticleRepository(session),article())
    entered,release=asyncio.Event(),asyncio.Event()
    async def held(session):
        result=await dataset_state(session);entered.set();await release.wait();return result
    monkeypatch.setattr(exports,'dataset_state',held)
    response=await client.post('/api/v1/exports',json=spec(),headers={'Idempotency-Key':'snapshot'})
    task=asyncio.create_task(Worker(jobs,'snapshot').run_once())
    try:
        await asyncio.wait_for(entered.wait(),3)
        async with factory() as session:
            payload=article();payload['url']='https://example.test/concurrent';payload['fingerprint']='concurrent'
            payload.pop('_pipeline',None);payload.pop('url_hash',None)
            await ingest(ArticleRepository(session),payload,2)
        assert (await asyncio.wait_for(client.get('/api/v1/me'),1)).status_code==200
        release.set();await task
        job=(await client.get('/api/v1/jobs/'+response.json()['item']['id'])).json()['item']
        manifest=(await client.get('/api/v1/artifacts/'+job['artifact_id'])).json()['item']['metadata']
        assert manifest['row_count']==1
        async with factory() as session:assert await session.scalar(text('SELECT count(*) FROM article_latest'))==2
    finally:
        release.set();await task;await engine.dispose()

@pytest.mark.asyncio
async def test_cancellation_cleans_partial_artifact(auth_env,tmp_path,monkeypatch):
    import asyncio
    from app.jobs.worker import Worker
    import app.jobs.exports as exports
    app,client,factory,jobs=await configure(auth_env,tmp_path)
    entered=asyncio.Event()
    original=exports.dataset_state
    async def held(session):
        result=await original(session);entered.set();await asyncio.Event().wait();return result
    monkeypatch.setattr(exports,'dataset_state',held)
    response=await client.post('/api/v1/exports',json=spec(),headers={'Idempotency-Key':'cancel'})
    task=asyncio.create_task(Worker(jobs,'cancel',lease_seconds=.3).run_once())
    await asyncio.wait_for(entered.wait(),3)
    jobid=response.json()['item']['id']
    assert (await client.post('/api/v1/jobs/'+jobid+'/cancel',json={})).status_code==200
    await asyncio.wait_for(task,3)
    state=(await client.get('/api/v1/jobs/'+jobid)).json()['item']
    assert state['state']=='cancelled' and state['artifact_id'] is None
    assert list(tmp_path.iterdir())==[]
    async with factory() as session:assert await session.scalar(text('SELECT count(*) FROM artifacts'))==0

@pytest.mark.asyncio
@pytest.mark.parametrize('limit',['rows','bytes','quota','disk','queue'])
async def test_limits_fail_closed(auth_env,tmp_path,limit,monkeypatch):
    from app.repositories.articles import ArticleRepository
    from app.jobs.runtime import registry
    from app.jobs.worker import Worker
    app,client,factory,jobs=await configure(auth_env,tmp_path)
    settings=app.state.settings
    changes={'export_max_rows':1} if limit=='rows' else {'export_max_bytes':32} if limit=='bytes' else {'artifact_owner_quota_bytes':1} if limit=='quota' else {}
    settings=settings.model_copy(update=changes);app.state.settings=settings;app.state.artifact_storage.settings=settings
    app.state.job_registry=jobs.registry=registry(settings,factory,factory,app.state.artifact_storage)
    async with factory() as session:
        await ingest(ArticleRepository(session),article())
        payload=article();payload.update(url='https://example.test/second',fingerprint='second');payload.pop('_pipeline',None);payload.pop('url_hash',None)
        await ingest(ArticleRepository(session),payload,2)
    if limit=='disk':
        import shutil
        monkeypatch.setattr(shutil,'disk_usage',lambda path:__import__('collections').namedtuple('usage','total used free')(10,10,0))
    response=await client.post('/api/v1/exports',json=spec(),headers={'Idempotency-Key':limit})
    if limit=='queue':
        async with factory() as session:
            await session.execute(text("UPDATE jobs SET spec=jsonb_set(spec,'{accepted_at}',to_jsonb('2020-01-01T00:00:00Z'::text))"));await session.commit()
    await Worker(jobs,'limits').run_once()
    job=(await client.get('/api/v1/jobs/'+response.json()['item']['id'])).json()['item']
    assert job['state']=='failed' and job['artifact_id'] is None
    assert list(tmp_path.iterdir())==[]

@pytest.mark.asyncio
async def test_killed_export_worker_recovers_prepared_bytes(auth_env, tmp_path):
    import asyncio
    import sys
    from app.jobs.worker import Worker
    from app.repositories.articles import ArticleRepository

    _, client, factory, store = await configure(auth_env, tmp_path)
    async with factory() as session:
        await ingest(ArticleRepository(session), article())
        schema = await session.scalar(text("SELECT current_schema()"))
    queued = await client.post("/api/v1/exports", json=spec(), headers={"Idempotency-Key": "kill-export"})
    ident = queued.json()["item"]["id"]
    child = await asyncio.create_subprocess_exec(sys.executable, "tests/integration/export_crash_child.py",
        schema, str(tmp_path), env={**os.environ, "PYTHONPATH": "."}, stdout=asyncio.subprocess.PIPE)
    try:
        stdout, _ = await asyncio.wait_for(child.communicate(), 25)
    finally:
        if child.returncode is None:
            child.kill()
            await asyncio.wait_for(child.wait(), 5)
    assert child.returncode == -9
    artifact = stdout.decode().strip()
    prepared = (tmp_path / (artifact + ".csv")).read_bytes()
    assert (await client.get("/api/v1/artifacts/" + artifact + "/download")).status_code == 404
    await asyncio.sleep(2.1)
    assert await Worker(store, "replacement").run_once()
    recovered = (await client.get("/api/v1/jobs/" + ident)).json()["item"]
    assert recovered["state"] == "succeeded" and recovered["artifact_id"] == artifact
    download = await client.get("/api/v1/artifacts/" + artifact + "/download")
    assert download.status_code == 200 and download.content == prepared


@pytest.mark.asyncio
async def test_prepared_crash_recovery_reuses_identical_snapshot(auth_env,tmp_path):
    from app.jobs.worker import Worker,JobContext
    from app.repositories.articles import ArticleRepository
    app,client,factory,jobs=await configure(auth_env,tmp_path)
    async with factory() as session:await ingest(ArticleRepository(session),article())
    response=await client.post('/api/v1/exports',json=spec(),headers={'Idempotency-Key':'crash'})
    lease=await jobs.claim('old');handler=jobs.registry.require(lease.kind)
    await jobs.prepare_dispatch(lease,handler)
    ident=await handler.run(JobContext(jobs,lease,30),handler.validate_wire(lease.payload))
    assert (await client.get('/api/v1/artifacts/'+ident+'/download')).status_code==404
    before=(tmp_path/(ident+'.csv')).read_bytes()
    async with factory() as session:
        await session.execute(text("UPDATE jobs SET lease_until=clock_timestamp()-interval '1 second'"));await session.commit()
    await Worker(jobs,'recovery').run_once()
    job=(await client.get('/api/v1/jobs/'+response.json()['item']['id'])).json()['item']
    assert job['state']=='succeeded' and job['artifact_id']==ident
    assert (await client.get('/api/v1/artifacts/'+ident+'/download')).content==before
    assert await jobs.complete(lease,artifact_id=ident) is False


@pytest.mark.asyncio
@pytest.mark.parametrize('corrupt', ['extension', 'epoch', 'other_id'])
async def test_retry_validates_all_reserved_artifact_keys_before_unlink(auth_env, tmp_path, corrupt):
    from app.jobs.worker import JobContext
    from app.storage.artifacts import artifacts

    app, client, factory, jobs = await configure(auth_env, tmp_path)
    response = await client.post('/api/v1/exports', json=spec(), headers={'Idempotency-Key': 'reserve'})
    assert response.status_code == 200
    storage = app.state.artifact_storage
    lease = await jobs.claim('old')
    ident, final, temporary, _ = await storage.reserve(JobContext(jobs, lease, 30), 'csv')
    final.write_text('original final bytes')
    temporary.write_text('original temporary bytes')
    final_key, temporary_key = final.name, temporary.name
    if corrupt == 'extension':
        final_key = f'{ident}.json'
        unrelated = tmp_path / final_key
    elif corrupt == 'epoch':
        temporary_key = f'{ident}.{lease.epoch + 1}.tmp'
        unrelated = tmp_path / temporary_key
    else:
        temporary_key = 'f' * 32 + f'.{lease.epoch}.tmp'
        unrelated = tmp_path / temporary_key
    unrelated.write_text('unrelated bytes')
    async with factory() as session, session.begin():
        await session.execute(artifacts.update().values(path_key=final_key, metadata={
            'state': 'reserved', 'epoch': lease.epoch, 'temporary_key': temporary_key}))
        await session.execute(text("UPDATE jobs SET lease_until=clock_timestamp()-interval '1 second'"))
    recovered = await jobs.claim('new')
    assert recovered.epoch > lease.epoch
    with pytest.raises(ValueError, match='Artifact'):
        await storage.reserve(JobContext(jobs, recovered, 30), 'csv')
    assert final.read_text() == 'original final bytes'
    assert temporary.read_text() == 'original temporary bytes'
    assert unrelated.read_text() == 'unrelated bytes'


@pytest.mark.asyncio
async def test_prepared_crash_recovery_rejects_expired_artifact_before_and_after_purge(auth_env, tmp_path):
    from app.api.problems import Problem
    from app.jobs.worker import JobContext, Worker
    from app.storage.artifacts import artifacts

    app, client, factory, jobs = await configure(auth_env, tmp_path)
    response = await client.post('/api/v1/exports', json=spec(), headers={'Idempotency-Key': 'expired-crash'})
    job_id = response.json()['item']['id']
    storage = app.state.artifact_storage
    lease = await jobs.claim('old')
    handler = jobs.registry.require(lease.kind)
    assert await jobs.prepare_dispatch(lease, handler)
    ident = await handler.run(JobContext(jobs, lease, 30), handler.validate_wire(lease.payload))
    path = tmp_path / f'{ident}.csv'
    before = path.read_bytes()
    async with factory() as session, session.begin():
        await session.execute(artifacts.update().values(expires_at=text("clock_timestamp()-interval '1 second'")))
        await session.execute(text("UPDATE jobs SET lease_until=clock_timestamp()-interval '1 second'"))
    await Worker(jobs, 'expired-recovery').run_once()
    job = (await client.get(f'/api/v1/jobs/{job_id}')).json()['item']
    assert job['state'] == 'failed' and job['error_code'] == 'artifact_expired' and job['artifact_id'] is None
    assert path.read_bytes() == before
    from app.config import RetentionPolicy
    storage.settings.retention_policy = RetentionPolicy(artifacts=True)
    assert await storage.purge() == 1
    assert not path.exists()
    response = await client.post(f'/api/v1/jobs/{job_id}/retry', json={})
    assert response.status_code == 200, response.text
    recovered = await jobs.claim('after-purge')
    with pytest.raises(Problem) as expired:
        await storage.reserve(JobContext(jobs, recovered, 30), 'csv')
    assert expired.value.code == 'artifact_expired'


@pytest.mark.asyncio
@pytest.mark.parametrize('kind', ['export', 'report'])
async def test_recovered_artifact_expiring_during_checksum_is_not_attached(auth_env, database, tmp_path, monkeypatch, kind):
    import time
    from app.jobs.store import job_attempts
    from app.jobs.worker import JobContext, Worker
    from app.models.access import audit_events
    from app.storage import artifacts as artifact_storage
    from sqlalchemy import create_engine, func, select

    _, client, factory, jobs = await configure(auth_env, tmp_path)
    if kind == 'export':
        response = await client.post('/api/v1/exports', json=spec(), headers={'Idempotency-Key': 'checksum-expiry'})
    else:
        from test_schedules import DOCUMENT

        report = await client.post('/api/v1/reports', json={'title': 'Checksum expiry', 'document': DOCUMENT})
        assert report.status_code == 200, report.text
        report_id = report.json()['item']['id']
        response = await client.post(f'/api/v1/reports/{report_id}/run', headers={'Idempotency-Key': 'checksum-expiry'})
    assert response.status_code == 200, response.text
    job_id = response.json()['item']['id']
    lease = await jobs.claim('old')
    handler = jobs.registry.require(lease.kind)
    assert await jobs.prepare_dispatch(lease, handler)
    ident = await handler.run(JobContext(jobs, lease, 30), handler.validate_wire(lease.payload))
    table = artifact_storage.artifacts
    async with factory() as session, session.begin():
        await session.execute(text("UPDATE jobs SET lease_until=clock_timestamp()-interval '1 second'"))
        await session.execute(table.update().where(table.c.id == ident).values(
            expires_at=text("clock_timestamp()+interval '2 seconds'")))
        before = (await session.execute(select(table).where(table.c.id == ident))).mappings().one()

    path = tmp_path / before['path_key']
    original = path.read_bytes()
    real_checksum = artifact_storage.checksum
    calls = []
    observed_clocks = []
    url, options = database
    clock_engine = create_engine(url, connect_args=options)

    def slow_checksum(verified_path):
        calls.append(verified_path)
        with clock_engine.connect() as clock:
            expires_at = before['expires_at']
            started_at = clock.scalar(select(func.clock_timestamp()))
            assert started_at < expires_at
            actual_checksum = real_checksum(verified_path)
            wait_deadline = time.monotonic() + 10
            now = clock.scalar(select(func.clock_timestamp()))
            while now < expires_at and time.monotonic() < wait_deadline:
                seconds_remaining = (expires_at - now).total_seconds()
                clock.execute(select(func.pg_sleep(min(seconds_remaining + 0.05, 1))))
                now = clock.scalar(select(func.clock_timestamp()))
            observed_clocks.append((started_at, now))
            assert now >= expires_at
            return actual_checksum

    try:
        monkeypatch.setattr(artifact_storage, 'checksum', slow_checksum)
        assert await Worker(jobs, 'recovery').run_once()
    finally:
        clock_engine.dispose()
    assert calls == [path]
    job = (await client.get(f'/api/v1/jobs/{job_id}')).json()['item']
    assert job['state'] == 'failed' and job['error_code'] == 'artifact_expired' and job['artifact_id'] is None, (job, observed_clocks, before['expires_at'])
    assert (await client.get(f'/api/v1/artifacts/{ident}/download')).status_code == 404
    async with factory() as session:
        retained = (await session.execute(select(table).where(table.c.id == ident))).mappings().one()
        assert dict(retained) == dict(before)
        assert await session.scalar(select(job_attempts.c.outcome).where(
            job_attempts.c.job_id == job_id, job_attempts.c.worker == 'recovery')) == 'failed'
        assert await session.scalar(select(audit_events.c.reason).where(
            audit_events.c.target == f'job:{job_id}', audit_events.c.action == 'job.finish')) == 'artifact_expired'
    assert path.read_bytes() == original

def test_writer_never_exceeds_reserved_bytes(tmp_path):
    from app.storage.artifacts import BoundedFile
    path=tmp_path/'bounded'
    with path.open('xb') as raw:
        output=BoundedFile(raw,4);output.write(b'1234')
        with pytest.raises(Exception):output.write(b'5')
    assert path.read_bytes()==b'1234'

@pytest.mark.asyncio
async def test_export_execution_timeout_cleans_reservation(auth_env,tmp_path,monkeypatch):
    import asyncio
    import app.jobs.exports as exports
    from app.jobs.runtime import registry
    from app.jobs.worker import Worker
    app,client,factory,jobs=await configure(auth_env,tmp_path)
    app.state.settings=app.state.settings.model_copy(update={'export_timeout_ms':100})
    app.state.job_registry=jobs.registry=registry(app.state.settings,factory,factory,app.state.artifact_storage)
    original=exports.dataset_state
    async def held(session):
        result=await original(session);await asyncio.sleep(1);return result
    monkeypatch.setattr(exports,'dataset_state',held)
    response=await client.post('/api/v1/exports',json=spec(),headers={'Idempotency-Key':'timeout'})
    await Worker(jobs,'timeout').run_once()
    job=(await client.get('/api/v1/jobs/'+response.json()['item']['id'])).json()['item']
    assert job['state']=='failed' and not job['artifact_id']
    assert list(tmp_path.iterdir())==[]
