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
    listed=(await client.get('/api/v1/reports')).json()
    job=listed['jobs'][0];assert job['state']=='succeeded',job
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
