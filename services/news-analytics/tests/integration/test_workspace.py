"""Real PostgreSQL ownership, CAS, immutable revisions and bounded workspace contracts."""
import asyncio
import os
import httpx
import pytest
import pytest_asyncio
from sqlalchemy import select, delete, update
from sqlalchemy.exc import IntegrityError
from test_auth import auth_env, add_user, login

pytestmark = [pytest.mark.integration, pytest.mark.skipif(os.getenv('ANALYTICS_INTEGRATION') != '1', reason='requires isolated PostgreSQL')]

VIEW = {'title':'Morning desk','visibility':'private','filter_spec':{'from':'2026-10-01T00:00:00Z','to':'2026-10-08T00:00:00Z','grain':'revision','sources':['alpha'],'sort':'title','limit':25,'cohort':[{'kind':'quality_rule','rule':'missing_publication','version':1},{'kind':'confidence','field':'category_score','lower':0.2,'upper':0.4,'upper_inclusive':False,'missing':False}]},'column_spec':[{'id':'title','visible':True,'width':360},{'id':'source','visible':False,'width':170}]}
DOC = {'schema_version':1,'widgets':[{'id':'volume','schema_version':1,'kind':'chart','title':'Volume','query_schema_version':1,'query':{'metric':'count','dimension':'source'},'layout':{'x':0,'y':0,'width':6,'height':4},'config':{'chart':'bar','show_table':True}}]}
DASH = {'title':'Desk dashboard','visibility':'shared','document':DOC}

@pytest_asyncio.fixture
async def workspace(auth_env):
    app, owner, factory = auth_env
    clients = [owner]
    for name, role in [('owner','analyst'),('other','admin'),('viewer','viewer')]:
        await add_user(factory,id=name,role=role)
        if name == 'owner': client = owner
        else:
            client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://testserver',headers={'Origin':'http://testserver'})
            clients.append(client)
        response = await login(client,name+'@example.test')
        assert response.status_code == 200
        client.headers['X-CSRF-Token'] = response.json()['csrf_token']
    yield app, clients, factory
    for client in clients[1:]: await client.aclose()

async def create(client, route='/views', data=None):
    response = await client.post('/api/v1'+route,json=data or VIEW)
    assert response.status_code == 200, response.text
    assert response.headers['etag'] == '"1"'
    assert response.json()['request_id']
    return response.json()['item']

@pytest.mark.asyncio
async def test_saved_filter_columns_roundtrip_private_guess_and_shared_owner_only(workspace):
    _, (owner, other, viewer), _ = workspace
    item = await create(owner)
    path = '/api/v1/views/'+item['id']
    assert item['filter_spec']['cohort'] == VIEW['filter_spec']['cohort']
    assert item['filter_spec']['sort'] == 'title' and item['column_spec'] == VIEW['column_spec']
    guessed = await other.get(path)
    missing = await other.get('/api/v1/views/not-found')
    assert guessed.status_code == missing.status_code == 404
    assert guessed.json()['detail'] == missing.json()['detail']
    assert (await other.get('/api/v1/views?limit=1')).json()['items'] == []
    shared = await owner.put(path,json={**VIEW,'visibility':'shared'},headers={'If-Match':'"1"'})
    assert shared.status_code == 200
    assert (await other.get(path)).status_code == 200
    assert (await other.put(path,json=VIEW,headers={'If-Match':'"2"'})).status_code == 404
    assert (await viewer.post('/api/v1/views',json=VIEW)).status_code == 403
    assert (await other.get('/api/v1/views?limit=1')).json()['items'][0]['id'] == item['id']
    anonymous = httpx.AsyncClient(transport=owner._transport,base_url='http://testserver')
    async with anonymous: assert (await anonymous.get(path)).status_code == 401

@pytest.mark.asyncio
async def test_two_sessions_cas_and_missing_precondition(workspace):
    app, (owner, _, _), _ = workspace
    item = await create(owner)
    path = '/api/v1/views/'+item['id']
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://testserver',headers={'Origin':'http://testserver'}) as second:
        second.headers['X-CSRF-Token'] = (await login(second,'owner@example.test')).json()['csrf_token']
        results = await asyncio.gather(owner.put(path,json={**VIEW,'title':'First'},headers={'If-Match':'"1"'}),second.put(path,json={**VIEW,'title':'Second'},headers={'If-Match':'"1"'}))
    assert sorted(r.status_code for r in results) == [200,409]
    assert (await owner.put(path,json=VIEW)).status_code == 422
    assert (await owner.get(path)).json()['item']['version'] == 2

@pytest.mark.asyncio
@pytest.mark.parametrize('patch',[{'filter_spec':{'sql':'select 1'}},{'filter_spec':{'cursor':'old'}},{'column_spec':[{'id':'text','width':170,'visible':True}]},{'column_spec':[{'id':'title','width':651,'visible':True}]},{'column_spec':[{'id':'title','width':170,'visible':False}]}])
async def test_view_rejects_unbounded_or_unknown_preferences(workspace,patch):
    _, (owner, _, _), _ = workspace
    assert (await owner.post('/api/v1/views',json={**VIEW,**patch})).status_code == 422

@pytest.mark.asyncio
async def test_dashboard_cas_publish_clone_immutable_history_and_private(workspace):
    _, (owner, other, _), factory = workspace
    item = await create(owner,'/dashboards',DASH)
    path = '/api/v1/dashboards/'+item['id']
    first = item['draft_revision_id']
    published = await owner.post(path+'/publish',headers={'If-Match':'"1"'})
    assert published.status_code == 200, published.text
    assert published.json()['item']['published_revision_id'] == first
    edited = await owner.put(path,json={**DASH,'title':'Private draft title','document':{**DOC,'widgets':[]}},headers={'If-Match':'"2"'})
    assert edited.status_code == 200
    assert edited.json()['item']['published_revision_id'] == first
    assert edited.json()['item']['document']['widgets'] == []
    stale = await owner.post(path+'/publish',headers={'If-Match':'"2"'})
    assert stale.status_code == 409
    history = (await owner.get(path+'/revisions')).json()['items']
    assert len(history) == 2
    assert next(r for r in history if r['id'] == first)['document']['widgets'][0]['id'] == 'volume'
    clone = await other.post(path+'/clone',headers={'If-Match':'"3"'})
    assert clone.status_code == 200, clone.text
    copied = clone.json()['item']
    assert copied['owner_id'] == 'other' and copied['visibility'] == 'private' and copied['published_revision_id'] is None
    assert copied['document']['widgets'][0]['id'] == 'volume' # clone published snapshot, not draft
    assert (await owner.get('/api/v1/dashboards/'+copied['id'])).status_code == 404
    assert (await other.put(path,json=DASH,headers={'If-Match':'"3"'})).status_code == 404
    shared_item = (await other.get(path)).json()['item']
    assert shared_item['document']['widgets'][0]['id'] == 'volume'
    assert shared_item['title'] == DASH['title']
    assert len((await other.get(path+'/revisions')).json()['items']) == 1
    assert (await owner.patch(path+'/revisions/'+first,json={'document':DOC})).status_code == 404

@pytest.mark.asyncio
@pytest.mark.parametrize('document',[{'schema_version':2,'widgets':[]},{'schema_version':1,'widgets':DOC['widgets']*25},{'schema_version':1,'widgets':[{**DOC['widgets'][0],'query':{'metric':'sql'}}]},{'schema_version':1,'widgets':[{**DOC['widgets'][0],'config':{'script':'alert(1)'}}]},{'schema_version':1,'widgets':[{**DOC['widgets'][0],'query_schema_version':2}]}])
async def test_dashboard_documents_closed_and_bounded(workspace,document):
    _, (owner, _, _), _ = workspace
    assert (await owner.post('/api/v1/dashboards',json={**DASH,'document':document})).status_code == 422

@pytest.mark.asyncio
async def test_annotation_text_target_window_owner_and_conflict(workspace):
    _, (owner, other, _), factory = workspace
    from app.models.operations import crawl_runs
    async with factory() as session:
        await session.execute(crawl_runs.insert().values(run_id='run-test',source='alpha',status='completed'))
        await session.commit()
    spec = {'target_type':'run','target_id':'run-test','body':'<script>alert(1)</script>**plain**'}
    item = await create(owner,'/annotations',spec)
    path = '/api/v1/annotations/'+item['id']
    assert item['body'] == spec['body']
    assert (await other.get(path)).status_code == 404
    assert (await other.get('/api/v1/annotations?target_type=run&target_id=run-test')).json()['items'] == []
    assert (await owner.put(path,json={**spec,'body':'Updated'},headers={'If-Match':'"1"'})).status_code == 200
    assert (await owner.put(path,json=spec,headers={'If-Match':'"1"'})).status_code == 409
    assert (await owner.post('/api/v1/annotations',json={**spec,'target_id':'absent'})).status_code == 404
    assert (await owner.post('/api/v1/annotations',json={**spec,'target_type':'article','target_id':'revision:absent'})).status_code == 404
    assert (await owner.post('/api/v1/annotations',json={**spec,'target_type':'incident'})).status_code == 422
    window={'target_type':'time_window','target_id':'window','time_range':{'from':'2026-10-01T00:00:00Z','to':'2026-10-02T00:00:00Z'},'body':'Window note'}
    assert (await owner.post('/api/v1/annotations',json=window)).status_code == 200
    exact = '/api/v1/annotations?target_type=time_window&target_id=window&window_from=2026-10-01T00:00:00Z&window_to=2026-10-02T00:00:00Z'
    assert len((await owner.get(exact)).json()['items']) == 1
    assert (await owner.get(exact.replace('2026-10-02','2026-10-03'))).json()['items'] == []
    for bounds in [{'from':'2026-10-02T00:00:00Z','to':'2026-10-01T00:00:00Z'},{'from':'2024-01-01T00:00:00Z','to':'2026-10-01T00:00:00Z'}]:
        assert (await owner.post('/api/v1/annotations',json={**window,'time_range':bounds})).status_code == 422
    from app.models.access import audit_events
    async with factory() as session:
        events = (await session.execute(select(audit_events).where(audit_events.c.action.like('workspace.%')))).mappings().all()
        assert 'script' not in str(events) and '**plain**' not in str(events)

@pytest.mark.asyncio
async def test_owner_delete_restricted_and_mutation_audit_rollback(workspace,monkeypatch):
    _, (owner, _, _), factory = workspace
    from app.models.access import users,saved_views,audit_events,dashboard_revisions,dashboards
    item = await create(owner)
    async with factory() as session:
        with pytest.raises(IntegrityError):
            await session.execute(delete(users).where(users.c.id=='owner'))
        await session.rollback()
        assert await session.scalar(select(saved_views.c.id).where(saved_views.c.id==item['id'])) == item['id']
    import app.repositories.workspace as repo
    async def fail(*args,**kwargs): raise RuntimeError('test transaction rollback')
    monkeypatch.setattr(repo,'record_audit',fail)
    failed = await owner.post('/api/v1/dashboards',json=DASH)
    assert failed.status_code == 500
    async with factory() as session:
        assert not (await session.execute(select(dashboards))).all()
        assert not (await session.execute(select(dashboard_revisions))).all()
    monkeypatch.undo()
    assert (await owner.delete('/api/v1/views/'+item['id'],headers={'If-Match':'"1"'})).status_code == 200
    assert (await owner.get('/api/v1/views/'+item['id'])).status_code == 404


async def pagination_seed(owner, kind):
    if kind == 'revisions':
        item = await create(owner, '/dashboards', DASH)
        for version in (1, 2):
            response = await owner.put('/api/v1/dashboards/'+item['id'], json={**DASH,'title':'Revision '+str(version)}, headers={'If-Match':'"'+str(version)+'"'})
            assert response.status_code == 200
        return '/api/v1/dashboards/'+item['id']+'/revisions', item
    spec = VIEW if kind == 'views' else DASH if kind == 'dashboards' else {'target_type':'time_window','target_id':'window','body':'Note','time_range':{'from':'2026-10-01T00:00:00Z','to':'2026-10-02T00:00:00Z'}}
    for _ in range(3):
        item = await create(owner, '/'+kind, spec)
    return '/api/v1/'+kind, spec

@pytest.mark.asyncio
@pytest.mark.parametrize('kind',['views','dashboards','annotations','revisions'])
async def test_workspace_signed_keyset_scope_expiry_and_mutations(workspace,kind):
    app,(owner,other,_),_=workspace
    route,spec=await pagination_seed(owner,kind)
    original=(await owner.get(route)).json()['items']
    first=(await owner.get(route,params={'limit':1})).json()
    assert first['next_cursor'] and not first['refresh_required']
    assert first['watermark'] and first['has_more']
    token=first['next_cursor']
    for path,params in [(route,{'limit':1,'cursor':token+'x'}),(route,{'limit':2,'cursor':token}),('/api/v1/views' if kind!='views' else '/api/v1/dashboards',{'limit':1,'cursor':token})]:
        assert (await owner.get(path,params=params)).status_code == 422
    if kind != 'revisions':
        assert (await other.get(route,params={'limit':1,'cursor':token})).status_code == 422
    else:
        second = await create(owner,'/dashboards',DASH)
        assert (await owner.get('/api/v1/dashboards/'+second['id']+'/revisions',params={'limit':1,'cursor':token})).status_code == 422
    if kind == 'annotations':
        assert (await owner.get(route,params={'limit':1,'cursor':token,'target_type':'time_window','target_id':'window'})).status_code == 422
        scoped={'limit':1,'target_type':'time_window','target_id':'window','window_from':'2026-10-01T00:00:00Z','window_to':'2026-10-02T00:00:00Z'}
        filtered=(await owner.get(route,params=scoped)).json()
        follow={**scoped,'cursor':filtered['next_cursor']}
        assert (await owner.get(route,params={**follow,'window_to':'2026-10-03T00:00:00Z'})).status_code == 422
        assert (await owner.get(route,params={**follow,'target_id':'other'})).status_code == 422
        normalized=await owner.get(route,params={**follow,'window_from':'2026-09-30T20:00:00-04:00'})
        assert normalized.status_code == 200 and not normalized.json()['refresh_required']
    import base64,json
    from app.queries.cursors import CursorCodec
    payload=json.loads(base64.urlsafe_b64decode(token.split('.')[0]+'==='))
    codec=CursorCodec(app.state.settings.session_secret.get_secret_value(),app.state.settings.cursor_ttl_seconds)
    expired=codec.encode(filter_hash=payload['filter_hash'],sort=payload['sort'],last=payload['last'],watermark=payload['watermark'],window=payload['window'],now=1)
    assert (await owner.get(route,params={'limit':1,'cursor':expired})).status_code == 422
    if kind == 'revisions':
        assert (await owner.put('/api/v1/dashboards/'+spec['id'],json=DASH,headers={'If-Match':'"3"'})).status_code == 200
    else:
        await create(owner,'/'+kind,spec)
        assert (await owner.delete('/api/v1/'+kind+'/'+first['items'][0]['id'],headers={'If-Match':'"1"'})).status_code == 200
    seen=[first['items'][0]['id']]
    while token:
        response=await owner.get(route,params={'limit':1,'cursor':token})
        assert response.status_code == 200,response.text
        page=response.json()
        assert page['refresh_required'] and 'workspace_changed' in page['warnings']
        seen.extend(item['id'] for item in page['items'])
        token=page['next_cursor']
    assert seen == [item['id'] for item in original]
    fresh=(await owner.get(route)).json()
    assert not fresh['refresh_required'] and fresh['watermark']!=first['watermark']
    assert (await owner.get(route,params={'offset':1})).status_code == 422

@pytest.mark.asyncio
async def test_workspace_cursor_late_commit_and_in_page_change(workspace,monkeypatch):
    app,(owner,_,_),factory=workspace
    from app.models.access import saved_views
    from datetime import datetime,timezone
    route,_=await pagination_seed(owner,'views')
    # A pending transaction has an older timestamp than the current maximum.
    async with factory() as pending:
        await pending.execute(saved_views.insert().values(id='late',owner_id='owner',title='Late commit',filter_spec=VIEW['filter_spec'],column_spec=VIEW['column_spec'],created_at=datetime(2020,1,1,tzinfo=timezone.utc),updated_at=datetime(2020,1,1,tzinfo=timezone.utc)))
        first=(await owner.get(route,params={'limit':1})).json()
        assert first['next_cursor']
        await pending.commit()
    later=(await owner.get(route,params={'limit':1,'cursor':first['next_cursor']})).json()
    assert later['refresh_required'] and later['watermark']!=first['watermark']
    # Commit between the pre-read snapshot and the post-presentation snapshot.
    from app.repositories.workspace import WorkspaceRepository
    original=WorkspaceRepository.present
    changed=False
    async def change_during_read(repo,kind,row):
        nonlocal changed
        value=await original(repo,kind,row)
        if not changed:
            changed=True
            async with factory() as concurrent:
                await concurrent.execute(saved_views.insert().values(id='during',owner_id='owner',title='During read',filter_spec=VIEW['filter_spec'],column_spec=VIEW['column_spec']))
                await concurrent.commit()
        return value
    monkeypatch.setattr(WorkspaceRepository,'present',change_during_read)
    mixed=(await owner.get(route,params={'limit':1})).json()
    assert mixed['refresh_required'] and 'workspace_changed' in mixed['warnings']
