"""Daily IANA fire times: skip gaps, first fold, coalesce downtime."""
from datetime import datetime,timezone
import pytest

@pytest.mark.parametrize('after,expected',[
 ('2026-03-08T05:00:00+00:00','2026-03-09T06:30:00+00:00'),
 ('2026-11-01T04:00:00+00:00','2026-11-01T05:30:00+00:00'),
 ('2026-11-01T05:31:00+00:00','2026-11-02T06:30:00+00:00')])
def test_dst(after,expected):
    from app.jobs.schedules import next_fire
    hour=2 if '03-08' in after else 1
    assert next_fire(datetime.fromisoformat(after),'America/New_York',hour,30).isoformat()==expected

def test_invalid_timezone():
    from app.jobs.schedules import DailySchedule
    with pytest.raises(ValueError):DailySchedule(timezone='../../x',hour=8,minute=0)

import os
from sqlalchemy import text
from test_auth import auth_env
from test_exports import configure

DOCUMENT={'widgets':[{'id':'source','title':'Source counts','query':{'metric':'count','dimension':'source','filters':{'from':'2026-10-01T00:00:00Z','to':'2026-11-01T00:00:00Z'}}}]}

@pytest.mark.asyncio
@pytest.mark.skipif(os.getenv('ANALYTICS_INTEGRATION')!='1',reason='isolated PostgreSQL')
async def test_atomic_duplicate_ticks_and_immutable_report(auth_env,tmp_path):
    import asyncio
    from app.jobs.schedules import tick
    from app.jobs.worker import Worker
    from app.repositories.articles import ArticleRepository
    from test_article_projection import article,ingest
    app,client,factory,jobs=await configure(auth_env,tmp_path)
    report=await client.post('/api/v1/reports',json={'title':'Frozen source counts','document':DOCUMENT})
    assert report.status_code==200,report.text
    ident=report.json()['item']['id']
    scheduled=await client.post('/api/v1/schedules',json={'report_id':ident,'timezone':'America/New_York','hour':9,'minute':0})
    assert scheduled.status_code==200,scheduled.text
    async with factory() as session:
        await session.execute(text("UPDATE schedules SET next_run_at='2026-10-01T13:00:00Z'"));await session.commit()
        await ingest(ArticleRepository(session),article())
    now=datetime(2026,11,6,16,tzinfo=timezone.utc)
    counts=await asyncio.gather(tick(factory,jobs.registry,now=now),tick(factory,jobs.registry,now=now))
    assert sum(counts)==1
    async with factory() as session:
        rows=(await session.execute(text('SELECT schedule_id,scheduled_for FROM jobs'))).all()
        assert len(rows)==1 and rows[0].scheduled_for==datetime(2026,11,6,14,tzinfo=timezone.utc)
    # Acceptance for this test must use the real clock to remain within queue TTL.
    async with factory() as session:
        await session.execute(text("UPDATE jobs SET spec=jsonb_set(spec,'{accepted_at}',to_jsonb(clock_timestamp()))"));await session.commit()
    assert await Worker(jobs,'reports').run_once()
    listed=(await client.get('/api/v1/reports/jobs')).json()
    job=listed['items'][0];assert job['state']=='succeeded',job
    snapshot=(await client.get('/api/v1/reports/snapshots/'+job['artifact_id'])).json()['item']
    assert snapshot['widgets'][0]['data']['periods'][0]['sample_count']==1
    assert snapshot['widgets'][0]['definition']['denominator']
    async with factory() as session:
        await session.execute(text('DELETE FROM article_latest'));await session.commit()
    again=(await client.get('/api/v1/reports/snapshots/'+job['artifact_id'])).json()['item']
    assert snapshot==again
    assert (await client.get('/api/v1/schedules')).json()['items'][0]['paused'] is False
    assert (await client.patch('/api/v1/schedules/'+scheduled.json()['item']['id'],json={'paused':True})).status_code==200

@pytest.mark.asyncio
@pytest.mark.skipif(os.getenv('ANALYTICS_INTEGRATION')!='1',reason='isolated PostgreSQL')
async def test_published_revision_is_pinned_after_mutable_dashboard_edit(auth_env,tmp_path):
    from app.jobs.worker import Worker
    app,client,factory,jobs=await configure(auth_env,tmp_path)
    created=await client.post('/api/v1/dashboards',json={'title':'Source dashboard','document':DOCUMENT})
    assert created.status_code==200,created.text
    dashboard=created.json()['item']
    unpublished=await client.post('/api/v1/reports',json={'title':'Premature','dashboard_revision_id':dashboard['draft_revision_id']})
    assert unpublished.status_code==404
    published=await client.post('/api/v1/dashboards/'+dashboard['id']+'/publish',headers={'If-Match':'"'+str(dashboard['version'])+'"'})
    assert published.status_code==200,published.text
    report=await client.post('/api/v1/reports',json={'title':'Pinned','dashboard_revision_id':dashboard['draft_revision_id']})
    assert report.status_code==200,report.text
    changed={'widgets':[{'id':'new','title':'Mutable latest title','query':{'metric':'count','dimension':'none'}}]}
    edited=await client.put('/api/v1/dashboards/'+dashboard['id'],headers={'If-Match':'"'+str(published.json()['item']['version'])+'"'},json={'title':'Changed','document':changed})
    assert edited.status_code==200,edited.text
    run=await client.post('/api/v1/reports/'+report.json()['item']['id']+'/run',headers={'Idempotency-Key':'pinned'})
    assert run.status_code==200,run.text
    duplicate=await client.post('/api/v1/reports/'+report.json()['item']['id']+'/run',headers={'Idempotency-Key':'pinned'})
    assert duplicate.json()['item']['id']==run.json()['item']['id']
    await Worker(jobs,'pinned').run_once()
    done=(await client.get('/api/v1/jobs/'+run.json()['item']['id'])).json()['item']
    assert done['state']=='succeeded',done
    saved=(await client.get('/api/v1/reports/snapshots/'+done['artifact_id'])).json()['item']
    assert saved['dashboard_revision_id']==dashboard['draft_revision_id']
    assert saved['widgets'][0]['widget']['title']=='Source counts'
    assert 'Mutable latest title' not in str(saved)

def oversized_document():
    return {'widgets': [
        {'id': f'widget-{i}', 'title': f'Widget {i}', 'query': {
            'metric': 'count', 'filters': {'sources': [f'{n:03d}' + 'x' * 125 for n in range(100)]},
        }} for i in range(6)
    ]}


@pytest.mark.asyncio
@pytest.mark.skipif(os.getenv('ANALYTICS_INTEGRATION') != '1', reason='isolated PostgreSQL')
async def test_oversized_report_and_legacy_schedule_are_rejected(auth_env, tmp_path):
    import json
    _, client, factory, _ = await configure(auth_env, tmp_path)
    document = oversized_document()
    rejected = await client.post('/api/v1/reports', json={'title': 'Oversized', 'document': document})
    assert rejected.status_code == 422
    assert rejected.headers['content-type'] == 'application/problem+json'
    assert rejected.json()['type'].endswith(':job_specification')
    async with factory() as session, session.begin():
        await session.execute(text("""
            INSERT INTO report_definitions (id, owner_id, title, query_spec)
            VALUES ('legacy-large', 'owner', 'Oversized', CAST(:document AS jsonb))
        """), {'document': json.dumps(document)})
    rejected = await client.post('/api/v1/schedules', json={
        'report_id': 'legacy-large', 'timezone': 'UTC', 'hour': 9, 'minute': 0,
    })
    assert rejected.status_code == 422
    assert rejected.json()['type'].endswith(':job_specification')
    assert not (await client.get('/api/v1/schedules')).json()['items']


@pytest.mark.asyncio
@pytest.mark.skipif(os.getenv('ANALYTICS_INTEGRATION') != '1', reason='isolated PostgreSQL')
async def test_tick_isolates_formerly_valid_schedule_and_concurrent_fires(auth_env, tmp_path, monkeypatch):
    import asyncio
    from datetime import timedelta
    from app.jobs.schedules import tick
    from test_auth import add_user, login

    _, client, factory, jobs = await configure(auth_env, tmp_path)
    now = datetime.now(timezone.utc)
    relative = {'widgets': [{'id': 'window', 'title': 'Relative', 'query': {
        'metric': 'count', 'filters': {'from': (now - timedelta(days=364)).isoformat()},
    }}]}
    schedule_ids = []
    for owner, document in [('owner', DOCUMENT), ('expired', relative), ('after', DOCUMENT)]:
        if owner != 'owner':
            await add_user(factory, id=owner, role='analyst')
            client.headers['X-CSRF-Token'] = (await login(client, owner + '@example.test')).json()['csrf_token']
        saved = await client.post('/api/v1/reports', json={'title': owner, 'document': document})
        assert saved.status_code == 200, saved.text
        schedule = await client.post('/api/v1/schedules', json={
            'report_id': saved.json()['item']['id'], 'timezone': 'UTC', 'hour': 9, 'minute': 0,
        })
        assert schedule.status_code == 200, schedule.text
        schedule_ids.append(schedule.json()['item']['id'])
    future = now + timedelta(days=3)
    async with factory() as session, session.begin():
        for offset, ident in enumerate(schedule_ids):
            await session.execute(text('UPDATE schedules SET next_run_at=:due WHERE id=:id'),
                                  {'id': ident, 'due': now + timedelta(seconds=offset)})
    assert await tick(factory, jobs.registry, now=future) == 2
    assert await tick(factory, jobs.registry, now=future) == 0
    counts = await asyncio.gather(*(tick(factory, jobs.registry, now=future + timedelta(days=1)) for _ in range(3)))
    assert sum(counts) == 2
    async with factory() as session:
        fired = (await session.execute(text('SELECT schedule_id, scheduled_for FROM jobs'))).all()
        assert len(set(fired)) == len(fired) == 4
        assert {row.schedule_id for row in fired} == {schedule_ids[0], schedule_ids[2]}
        failed = (await session.execute(text("""
            SELECT actor_id, reason, after_redacted FROM audit_events WHERE action='schedule.fail'
        """))).mappings().one()
        assert failed['actor_id'] == 'expired'
        assert failed['reason'] == 'report_query'
        assert failed['after_redacted'] == {'state': 'paused', 'error_code': 'report_query'}
        advanced = (await session.execute(text('SELECT id, next_run_at FROM schedules WHERE NOT paused'))).all()
        assert all(row.next_run_at > future + timedelta(days=1) for row in advanced)
    client.headers['X-CSRF-Token'] = (await login(client, 'expired@example.test')).json()['csrf_token']
    item = (await client.get('/api/v1/schedules')).json()['items'][0]
    assert item['id'] == schedule_ids[1] and item['paused'] and item['error_code'] == 'report_query'
    assert datetime.fromisoformat(item['next_run_at']) == now + timedelta(seconds=1)
    from app.api import reports as reports_api

    class FutureDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return future.astimezone(tz)

    monkeypatch.setattr(reports_api, 'datetime', FutureDateTime)
    resumed = await client.patch('/api/v1/schedules/' + item['id'], json={'paused': False})
    assert resumed.status_code == 422, resumed.text
    assert (await client.get('/api/v1/schedules')).json()['items'][0]['error_code'] == 'report_query'


@pytest.mark.asyncio
@pytest.mark.skipif(os.getenv('ANALYTICS_INTEGRATION') != '1', reason='isolated PostgreSQL')
async def test_report_collections_page_to_old_owned_download_and_active_schedule(auth_env, tmp_path, monkeypatch):
    from app.jobs.worker import Worker
    from types import SimpleNamespace
    from app.queries import cursors
    from test_auth import add_user, login
    from test_exports import spec

    _, client, factory, jobs = await configure(auth_env, tmp_path)
    report = (await client.post('/api/v1/reports', json={'title': 'Old report', 'document': DOCUMENT})).json()['item']
    schedule = (await client.post('/api/v1/schedules', json={
        'report_id': report['id'], 'timezone': 'UTC', 'hour': 9, 'minute': 0,
    })).json()['item']
    exported = (await client.post('/api/v1/exports', json=spec(), headers={'Idempotency-Key': 'old-export'})).json()['item']
    assert await Worker(jobs, 'retained-export').run_once()
    async with factory() as session, session.begin():
        await session.execute(text("""
            INSERT INTO report_definitions (id, owner_id, title)
            SELECT 'report-' || i, 'owner', 'New report' FROM generate_series(1, 50) AS i
        """))
        await session.execute(text("""
            INSERT INTO schedules (id, owner_id, report_id, job_type, timezone, schedule, paused)
            SELECT 'schedule-' || i, 'owner', :report, 'report', 'UTC', jsonb_build_object('hour',9,'minute',0), true
            FROM generate_series(1, 50) AS i
        """), {'report': report['id']})
        await session.execute(text("""
            INSERT INTO jobs (id, owner_id, type, state, spec, payload_hash, idempotency_key,
                              request_id, retry_policy, max_attempts)
            SELECT 'job-' || i, 'owner', 'report', 'cancelled', '{}', repeat('a',64), lpad(i::text,64,'0'),
                   'pagination', 'safe_repeat', 3 FROM generate_series(1, 50) AS i
        """))
    paths = ['/api/v1/reports', '/api/v1/reports/jobs', '/api/v1/schedules']
    tokens = {}
    for path, expected in zip(paths, [report, exported, schedule]):
        first = (await client.get(path)).json()
        assert len(first['items']) == 50 and first['has_more'] and not first['refresh_required']
        assert expected['id'] not in {item['id'] for item in first['items']}
        assert [item['id'] for item in first['items']] == sorted(
            (item['id'] for item in first['items']), reverse=True
        )
        tokens[path] = first['next_cursor']
        second = (await client.get(path, params={'cursor': first['next_cursor']})).json()
        assert [item['id'] for item in second['items']] == [expected['id']]
        assert not second['has_more'] and not second['next_cursor'] and not second['refresh_required']
        assert (await client.get(path, params={'limit': 201})).status_code == 422
        assert (await client.get(path, params={'cursor': 'broken'})).status_code == 422
        assert (await client.get(path, params={'cursor': first['next_cursor'], 'limit': 51})).status_code == 422
        if path.endswith('/jobs'):
            assert (await client.get('/api/v1/artifacts/' + second['items'][0]['artifact_id'] + '/download')).status_code == 200
        if path.endswith('/schedules'):
            assert second['items'][0]['paused'] is False
    assert (await client.get(paths[1], params={'cursor': tokens[paths[0]]})).status_code == 422
    assert (await client.patch('/api/v1/schedules/' + schedule['id'], json={'paused': True})).status_code == 200
    stale = (await client.get(paths[2], params={'cursor': tokens[paths[2]]})).json()
    assert stale['refresh_required']
    assert not (await client.get(paths[2])).json()['refresh_required']
    real_time = cursors.time.time
    with monkeypatch.context() as expired:
        expired.setattr(cursors, 'time', SimpleNamespace(time=lambda: real_time() + 100000))
        assert (await client.get(paths[0], params={'cursor': tokens[paths[0]]})).json()['type'].endswith(':invalid_cursor')
    await add_user(factory, id='other', role='analyst')
    await login(client, 'other@example.test')
    for path in paths:
        assert (await client.get(path, params={'cursor': tokens[path]})).status_code == 422
        assert not (await client.get(path)).json()['items']



@pytest.mark.asyncio
@pytest.mark.skipif(os.getenv('ANALYTICS_INTEGRATION') != '1', reason='isolated PostgreSQL')
async def test_tick_propagates_database_errors_and_rolls_back_only_current_schedule(auth_env, tmp_path, monkeypatch):
    from datetime import timedelta
    from sqlalchemy.exc import SQLAlchemyError
    from app.jobs import schedules as scheduler

    _, client, factory, jobs = await configure(auth_env, tmp_path)
    report = (await client.post('/api/v1/reports', json={'title': 'Report', 'document': DOCUMENT})).json()['item']
    ids = []
    for _ in range(3):
        response = await client.post('/api/v1/schedules', json={
            'report_id': report['id'], 'timezone': 'UTC', 'hour': 9, 'minute': 0,
        })
        assert response.status_code == 200, response.text
        ids.append(response.json()['item']['id'])
    now = datetime.now(timezone.utc)
    async with factory() as session, session.begin():
        for offset, ident in enumerate(ids):
            await session.execute(text('UPDATE schedules SET next_run_at=:due WHERE id=:id'), {
                'id': ident, 'due': now - timedelta(days=1, seconds=3-offset),
            })
    original_audit = scheduler.record_audit

    async def unavailable_audit(session, **kwargs):
        if kwargs['target'] == ids[1]:
            raise SQLAlchemyError('test database fault after enqueue')
        await original_audit(session, **kwargs)

    with monkeypatch.context() as fault:
        fault.setattr(scheduler, 'record_audit', unavailable_audit)
        with pytest.raises(SQLAlchemyError, match='test database fault'):
            await scheduler.tick(factory, jobs.registry, now=now)
    async with factory() as session:
        assert (await session.execute(text('SELECT schedule_id FROM jobs'))).scalars().all() == [ids[0]]
        assert not (await session.execute(text('SELECT id FROM schedules WHERE paused'))).all()
    assert await scheduler.tick(factory, jobs.registry, now=now) == 2
    assert await scheduler.tick(factory, jobs.registry, now=now) == 0


@pytest.mark.asyncio
@pytest.mark.skipif(os.getenv('ANALYTICS_INTEGRATION')!='1',reason='isolated PostgreSQL')
async def test_packaged_tick_queues_due_report_without_optional_monitoring(auth_env,tmp_path,monkeypatch):
    from app.jobs import main as maintenance
    from app.queries.prometheus import read_metrics
    from types import SimpleNamespace
    app,client,factory,store=await configure(auth_env,tmp_path)
    report=await client.post('/api/v1/reports',json={'title':'Monitoring-independent','document':DOCUMENT})
    assert report.status_code==200
    schedule=await client.post('/api/v1/schedules',json={'report_id':report.json()['item']['id'],'timezone':'UTC','hour':0,'minute':0})
    assert schedule.status_code==200
    async with factory() as session,session.begin():
        await session.execute(text("UPDATE schedules SET next_run_at=date_trunc('day',clock_timestamp())-interval '1 day'"))
    monkeypatch.setattr(maintenance,'Settings',lambda:app.state.settings)
    monkeypatch.setattr(maintenance,'create_engine',lambda settings:factory.kw['bind'])
    await maintenance.run(SimpleNamespace(command='tick'))
    async with factory() as session:
        assert await session.scalar(text("SELECT count(*) FROM jobs WHERE type='report' AND state='queued'"))==1
    observation=await read_metrics(None,'model_serving')
    assert observation.state=='unavailable' and not observation.series
