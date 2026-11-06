"""Owned job HTTP access reuses session/Origin/CSRF and redacted audit."""
import os
import json
import pytest
import httpx
from sqlalchemy import select
from test_auth import auth_env,add_user,login
from test_job_leases import setup,enqueue

pytestmark=[pytest.mark.integration,pytest.mark.skipif(os.getenv('ANALYTICS_INTEGRATION')!='1',reason='requires isolated PostgreSQL')]

@pytest.mark.asyncio
async def test_job_api_owner_csrf_permissions_and_audit(auth_env):
    from app.models.access import audit_events
    app,client,factory=auth_env
    store,actor=await setup(factory)
    app.state.job_registry=store.registry
    job=await enqueue(store,actor,key='private-key-secret')
    path='/api/v1/jobs/'+job['id']
    assert (await client.get(path)).status_code==401
    client.headers['X-CSRF-Token']=(await login(client,'owner@example.test')).json()['csrf_token']
    response=await client.get(path)
    assert response.status_code==200,response.text
    assert response.json()['request_id']
    assert 'payload' not in response.json()['item']
    assert (await client.post(path+'/cancel',headers={'Origin':'https://evil.test'})).status_code==403
    assert (await client.post(path+'/cancel',headers={'X-CSRF-Token':'bad'})).status_code==403
    assert (await client.post(path+'/cancel',json={'reason':'secret-body'})).status_code==422
    assert (await client.post(path+'/cancel',json={})).status_code==200
    await add_user(factory,id='other',role='admin')
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://testserver',headers={'Origin':'http://testserver'}) as other:
        other.headers['X-CSRF-Token']=(await login(other,'other@example.test')).json()['csrf_token']
        assert (await other.get(path)).status_code==404
        assert (await other.post(path+'/cancel',json={})).status_code==404
    async with factory() as session:
        events=(await session.execute(select(audit_events).where(audit_events.c.action.like('job.%')))).mappings().all()
        assert {e['action'] for e in events}=={'job.enqueue','job.cancel'}
        assert all(e['actor_id']=='owner' and e['request_id'] for e in events)
        wire=json.dumps([dict(e) for e in events],default=str)
        assert 'private-key-secret' not in wire and 'payload' not in wire and 'value' not in wire

@pytest.mark.asyncio
async def test_job_api_role_downgrade_and_retry_ack_are_explicit(auth_env):
    from app.jobs.store import jobs
    from app.models.access import users
    from sqlalchemy import update
    app,client,factory=auth_env
    store,actor=await setup(factory,safe=False)
    app.state.job_registry=store.registry
    job=await enqueue(store,actor)
    path='/api/v1/jobs/'+job['id']
    client.headers['X-CSRF-Token']=(await login(client,'owner@example.test')).json()['csrf_token']
    assert (await client.post(path+'/retry',json={})).status_code==409
    async with factory() as session:
        await session.execute(update(jobs).where(jobs.c.id==job['id']).values(state='interrupted'))
        await session.commit()
    assert (await client.post(path+'/retry',json={})).status_code==409
    assert (await client.post(path+'/retry',json={'acknowledge_side_effects':'yes'})).status_code==422
    assert (await client.post(path+'/retry',json={'acknowledge_side_effects':True})).status_code==200
    async with factory() as session:
        await session.execute(update(users).where(users.c.id==actor.id).values(role='viewer'))
        await session.commit()
    assert (await client.get(path)).status_code==200
    assert (await client.post(path+'/cancel',json={})).status_code==403
    assert (await client.post(path+'/retry',json={'acknowledge_side_effects':True})).status_code==403
