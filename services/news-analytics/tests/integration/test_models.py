import json
import os
from datetime import timedelta
import pytest
from sqlalchemy import select
from test_auth import auth_env, add_user, login
from test_quality import quality_env
from test_reviews import request_body

pytestmark=[pytest.mark.integration,pytest.mark.skipif(os.getenv('ANALYTICS_INTEGRATION')!='1',reason='isolated PostgreSQL required')]
SHA='a'*64
TRAIN='b'*64

def manifest():
    return dict(schema_version=1,training_run_id='run-1',kind='topic',artifact_sha256=TRAIN,artifact_format='training_checkpoint',labels=['Company','Artist'],dataset={'id':'DBpedia_14'},parameters={'seed':42},metrics={'accuracy':.9},series=[],completed_at='2026-11-04T12:00:00Z')

@pytest.mark.asyncio
async def test_routes_require_auth_and_explicit_evaluation_selection(auth_env):
    _,client,factory=auth_env
    for p in ['/models','/models/'+SHA,'/training-runs','/models/'+SHA+'/evaluation','/models/'+SHA+'/drift']:
        assert (await client.get('/api/v1'+p)).status_code==401
    await add_user(factory);await login(client)
    assert (await client.get('/api/v1/models/'+SHA+'/evaluation')).status_code==422

@pytest.mark.asyncio
async def test_import_catalog_verbatim_labels_hash_linkage_and_immutable_source(auth_env,tmp_path):
    from app.cli.import_training import import_training, register_inventory, read_document
    from app.models.operations import training_runs
    _,client,factory=auth_env
    root=tmp_path/'allowed';root.mkdir()
    f=root/'training-run.json';f.write_text(json.dumps(manifest()))
    with pytest.raises(ValueError): read_document(tmp_path/'outside.json',root)
    large=root/'large.json';large.write_bytes(b' '*65537)
    with pytest.raises(ValueError):read_document(large,root)
    f.write_text(json.dumps({**manifest(),'execute':'evil'}))
    async with factory() as s:
        with pytest.raises(ValueError):await import_training(s,read_document(f,root),source='local_fixture')
        f.write_text(json.dumps(manifest()))
        await import_training(s,read_document(f,root),source='local_fixture')
        inventory={'models':[dict(model_name='topic',model_version=SHA,tokenizer_version='c'*64,config_version='d'*64,preprocessing_version='e'*64,artifact_format='onnx-int8',training={'training_run_id':'run-1','training_artifact_sha256':TRAIN,'dataset_id':'DBpedia_14'},loaded=True)]}
        await register_inventory(s,inventory,source='local_inventory',export_manifest={'artifact_sha256':'f'*64,'training_run_id':'run-1','training_artifact_sha256':TRAIN})
        await s.commit()
    await add_user(factory);await login(client)
    detail=(await client.get('/api/v1/models/'+SHA)).json()
    assert detail['item']['training_link_state']=='unknown'
    async with factory() as s:
        await register_inventory(s,inventory,source='local_inventory',export_manifest={'artifact_sha256':SHA,'training_run_id':'run-1','training_artifact_sha256':TRAIN,'dataset_id':'DBpedia_14'})
        await s.commit()
    data=(await client.get('/api/v1/models/'+SHA)).json()
    assert data['observed_at'] > detail['observed_at']
    assert data['item']['labels']==['Company','Artist']
    assert data['item']['training_link_state']=='verified_export'
    assert data['item']['source']=='local_inventory'
    assert data['as_of'] and data['request_id'] and 'coverage' in data
    runs=(await client.get('/api/v1/training-runs')).json()['items']
    assert runs[0]['model_version_id']==TRAIN and runs[0]['metrics']=={'accuracy':.9}
    async with factory() as s:
        with pytest.raises(ValueError):await import_training(s,{**manifest(),'metrics':{'accuracy':.5}},source='different_source')
        assert (await s.scalar(select(training_runs.c.provenance)))['source']=='local_fixture'

@pytest.mark.asyncio
async def test_legacy_unknown_and_drift_never_infer_accuracy(quality_env):
    _,client,_,now,_,_=quality_env
    catalog=(await client.get('/api/v1/models')).json()
    assert any(x['version_state']=='legacy_unknown' for x in catalog['items'])
    r=await client.get('/api/v1/models/legacy:topic/drift',params={'from':(now-timedelta(hours=1)).isoformat(),'to':(now+timedelta(hours=1)).isoformat(),'time_basis':'received'})
    assert r.status_code==200,r.text
    assert r.json()['category']['state']=='unavailable' and 'accuracy' not in r.json()

@pytest.mark.asyncio
async def test_reviewed_matrix_selects_exact_history_version_and_context(quality_env):
    from app.models.operations import model_versions
    from app.models.articles import inference_results
    _,client,factory,_,outcomes,csrf=quality_env
    async with factory() as s:
        await s.execute(model_versions.insert().values(id=SHA,kind='sentiment',artifact_hash=SHA,labels=['negative','neutral','positive'],metadata={'role':'serving'}))
        await s.execute(inference_results.update().where(inference_results.c.revision_id==outcomes[0].revision_id).values(model_version_ids={'sentiment':SHA,'topic':None}))
        await s.commit()
    body=await request_body(quality_env)
    first=await client.post('/api/v1/reviews',json=body,headers={'X-CSRF-Token':csrf})
    assert first.status_code==200,first.text
    rid=first.json()['item']['id']
    second=await client.post('/api/v1/reviews',json={**body,'label':'positive','review_id':rid,'expected_version':1},headers={'X-CSRF-Token':csrf})
    assert second.status_code==200,second.text
    async def evaluation(version):
        return await client.get('/api/v1/models/'+SHA+'/evaluation',params={'selection':json.dumps([{'review_id':rid,'version':version}])})
    one=await evaluation(1);assert one.status_code==200,one.text
    data=one.json()
    assert data['sample_count']==1 and data['accuracy']==0
    assert data['matrix'][0]=={'actual':'negative','predicted':'positive','count':1}
    assert data['selection_policy']=='client_selected_no_probability_claim'
    assert data['selected'][0]['sample_provenance']['displayed_evidence_status']=='matched_at_review_time'
    assert (await evaluation(2)).json()['accuracy']==1
    duplicate_prediction=await client.get('/api/v1/models/'+SHA+'/evaluation',params={'selection':json.dumps([{'review_id':rid,'version':1},{'review_id':rid,'version':2}])})
    assert duplicate_prediction.status_code==422
    assert (await evaluation(999)).status_code==422
    assert (await client.get('/api/v1/models/'+TRAIN+'/evaluation',params={'selection':json.dumps([{'review_id':rid,'version':1}])})).status_code==404

@pytest.mark.asyncio
async def test_real_drift_exact_serving_model_previous_window_and_fixed_bins(auth_env):
    from datetime import datetime,timezone
    from app.repositories.articles import ArticleRepository
    from app.domain.normalization import Transport
    from app.models.operations import model_versions
    from app.models.articles import inference_results
    from test_article_projection import article
    _,client,factory=auth_env
    await add_user(factory);await login(client)
    now=datetime.now(timezone.utc).replace(microsecond=0)
    async with factory() as session:
        await session.execute(model_versions.insert().values(id=SHA,kind='topic',artifact_hash=SHA,labels=['Company','Artist'],metadata={'role':'serving','source':'fixture'}))
        await session.commit()
        repo=ArticleRepository(session)
        for i in range(60):
            value=article('enriched-valid.json');value.pop('_pipeline',None);value.pop('url_hash',None)
            when=now-timedelta(hours=1 if i<30 else 25)
            value.update(url=f'https://example.test/drift/{i}',fingerprint=f'drift-{i}',source='drift',scraped_at=when.isoformat(),published_at=when.isoformat(),category_label='Company',category_score=1 if i%2 else .1)
            await repo.ingest(json.dumps(value).encode(),Transport('models-drift','enriched',0,i),received_at=when,origin='enriched')
        await session.execute(inference_results.update().values(model_version_ids={'topic':SHA,'sentiment':None}))
        await session.commit()
    params={'from':(now-timedelta(hours=24)).isoformat(),'to':now.isoformat(),'time_basis':'received','grain':'revision','sources[]':'drift'}
    async def drift():
        r=await client.get('/api/v1/models/'+SHA+'/drift',params=params)
        assert r.status_code==200,r.text
        return r.json()
    data=await drift()
    assert data['current_rows']==data['baseline_rows']==30
    assert data['category']['divergence']==data['confidence']['divergence']==0
    assert data['category']['current_counts']==[30,0]
    assert data['confidence']['current_counts']==[0,15,0,0,0,0,0,0,0,15]
    assert data['baseline_filters']['to']==data['filters']['from']
    assert data['comparison_policy']=='same_model_previous_equal_window' and 'accuracy' not in data
    async with factory() as session:
        # Fixture inferred_at may describe enrichment rather than received clock: use immutable revision URLs instead.
        from app.models.articles import article_revisions
        ids=select(article_revisions.c.id).where(article_revisions.c.scraped_at<now-timedelta(hours=24))
        await session.execute(inference_results.update().where(inference_results.c.revision_id.in_(ids)).values(category_label='Artist'))
        await session.commit()
    assert (await drift())['category']['divergence']>0
    async with factory() as session:
        id=await session.scalar(select(inference_results.c.id).where(inference_results.c.category_label=='Company').limit(1))
        await session.execute(inference_results.update().where(inference_results.c.id==id).values(category_score=None))
        await session.commit()
    data=await drift()
    assert data['category']['state']=='ok' and data['confidence']['reason']=='insufficient_samples'
    assert data['excluded_confidence']==[1,0]
    async with factory() as session:
        await session.execute(inference_results.update().where(inference_results.c.id==id).values(category_label=None))
        await session.commit()
    data=await drift()
    assert data['category']['reason']=='insufficient_samples' and data['excluded_labels']==[1,0]
    async with factory() as session:
        await session.execute(inference_results.update().where(inference_results.c.id==id).values(category_label='editorial invention'))
        await session.commit()
    data=await drift()
    assert data['category']['reason']=='vocabulary_mismatch' and data['category']['divergence'] is None

@pytest.mark.asyncio
async def test_review_selection_excludes_wrong_model_full_map_and_old_unverified_evidence(quality_env):
    from app.models.operations import model_versions,review_label_history
    from app.models.articles import inference_results
    _,client,factory,_,outcomes,csrf=quality_env
    async with factory() as s:
        await s.execute(model_versions.insert().values(id=SHA,kind='sentiment',artifact_hash=SHA,labels=['negative','neutral','positive'],metadata={'role':'serving'}))
        await s.execute(model_versions.insert().values(id=TRAIN,kind='sentiment',artifact_hash=TRAIN,labels=['negative','neutral','positive'],metadata={'role':'serving'}))
        await s.execute(inference_results.update().where(inference_results.c.revision_id==outcomes[0].revision_id).values(model_version_ids={'sentiment':SHA,'topic':None}))
        await s.commit()
    body=await request_body(quality_env)
    first=(await client.post('/api/v1/reviews',json=body,headers={'X-CSRF-Token':csrf})).json()['item']
    async def evaluation(id=SHA,selection=None):
        return await client.get('/api/v1/models/'+id+'/evaluation',params={'selection':json.dumps(selection or [{'review_id':first['id'],'version':1}])})
    wrong=(await evaluation(TRAIN)).json()
    assert wrong['sample_count']==0 and wrong['accuracy'] is None and wrong['excluded'][0]['reason']=='model_context_mismatch'
    duplicate=await evaluation(selection=[{'review_id':first['id'],'version':1}]*2)
    assert duplicate.status_code==422
    async with factory() as s:
        # Corrupt only disposable evidence to prove full-map matching; no production mutation.
        provenance=dict(first['sample_provenance']);provenance['model_version_ids']={'sentiment':SHA,'topic':'different-topic'}
        await s.execute(review_label_history.update().where(review_label_history.c.review_label_id==first['id']).values(sample_provenance=provenance))
        await s.commit()
    data=(await evaluation()).json()
    assert data['sample_count']==0 and data['excluded'][0]['reason']=='prediction_context_mismatch'
    async with factory() as s:
        provenance=dict(first['sample_provenance']);provenance.pop('displayed_evidence_status')
        await s.execute(review_label_history.update().where(review_label_history.c.review_label_id==first['id']).values(sample_provenance=provenance))
        await s.commit()
    assert (await evaluation()).json()['excluded'][0]['reason']=='displayed_evidence_unverified'


def test_manifest_files_closed_bounds_duplicate_keys_and_symlink_escape(tmp_path):
    from app.cli.import_training import read_document,validate
    from app.schemas.models import TrainingManifest
    root=tmp_path/'allow';root.mkdir();outside=tmp_path/'outside.json';outside.write_text('{}')
    with pytest.raises(ValueError):read_document(outside,root)
    link=root/'link.json';link.symlink_to(outside)
    with pytest.raises(ValueError):read_document(link,root)
    repeated=root/'repeated.json';repeated.write_text('{"schema_version":1,"schema_version":2}')
    with pytest.raises(ValueError):read_document(repeated,root)
    for change in [{'labels':['x']*101},{'metrics':{'accuracy':float('nan')}},{'parameters':{'x':{'arbitrary':'nested'}}},{'labels':['Company','Company']},{'series':[{}]*501},{'artifact_format':'onnx'}]:
        with pytest.raises(ValueError):validate(TrainingManifest,{**manifest(),**change})

@pytest.mark.asyncio
async def test_legacy_null_fk_review_keeps_unknown_context_explicit(quality_env):
    _,client,_,_,_,csrf=quality_env
    body=await request_body(quality_env)
    item=(await client.post('/api/v1/reviews',json=body,headers={'X-CSRF-Token':csrf})).json()['item']
    detail=(await client.get('/api/v1/models/legacy:sentiment')).json()
    assert detail['item']['version_state']=='legacy_unknown'
    assert detail['review_choices'][0]['review_id']==item['id']
    response=await client.get('/api/v1/models/legacy:sentiment/evaluation',params={'selection':json.dumps([{'review_id':item['id'],'version':1}])})
    assert response.status_code==200,response.text
    data=response.json()
    assert data['sample_count']==1 and data['model_version_id']=='legacy:sentiment'
    assert data['selected'][0]['sample_provenance']['model_version_ids'].get('sentiment') is None
    assert data['selected'][0]['sample_provenance']['displayed_evidence']['model_version_ids'] == body['expected_evidence']['model_version_ids']
