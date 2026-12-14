"""Disposable archive fixtures; imports share the transactional projection."""
import json
import os
from datetime import datetime, timezone
from pathlib import Path
import pytest
import pyarrow as pa
import pyarrow.parquet as pq
from sqlalchemy import select, func
from test_auth import auth_env, add_user, login
from test_article_projection import article

pytestmark=[pytest.mark.integration,pytest.mark.skipif(os.getenv('ANALYTICS_INTEGRATION')!='1',reason='isolated PostgreSQL')]

async def configured(env,tmp_path,rows=None,kind='enriched'):
    from app.config import ImportEntry
    from app.jobs.runtime import registry
    app,client,factory=env
    await add_user(factory,id='owner',role='operator')
    client.headers['X-CSRF-Token']=(await login(client,'owner@example.test')).json()['csrf_token']
    pq.write_table(pa.Table.from_pylist(rows or [article('enriched-legacy.json')]),tmp_path/'legacy.parquet')
    app.state.settings.import_roots={'archive':str(tmp_path)}
    app.state.settings.import_catalog={'legacy':ImportEntry(root='archive',path='legacy.parquet',format='legacy',kind=kind)}
    app.state.settings.import_chunk_rows=1
    app.state.job_registry=registry(app.state.settings,factory,factory,None)
    return app,client,factory

async def queued(env,key='import-a'):
    from app.jobs.store import JobStore
    app,client,factory=env
    response=await client.post('/api/v1/operations/imports',json={'catalog_id':'legacy'},headers={'Idempotency-Key':key})
    assert response.status_code==200,response.text
    return JobStore(factory,app.state.job_registry),response.json()['item']['id']

@pytest.mark.asyncio
async def test_legacy_reimport_preserves_null_coordinates_and_results(auth_env,tmp_path):
    from app.models.articles import ingest_receipts,inference_results,consumer_offsets
    from app.jobs.worker import Worker
    env=await configured(auth_env,tmp_path)
    store,_=await queued(env)
    await Worker(store,'first').run_once()
    await queued(env,'again')
    await Worker(store,'second').run_once()
    async with env[2]() as session:
        receipts=(await session.execute(select(ingest_receipts))).mappings().all()
        assert len(receipts)==1 and receipts[0]['origin']=='import'
        assert all(receipts[0][k] is None for k in ('cluster_generation','topic','partition','offset'))
        assert receipts[0]['import_provenance']['format']=='legacy'
        result=(await session.execute(select(inference_results))).mappings().one()
        assert result['model_version_ids'] is None and result['sentiment_label']
        assert await session.scalar(select(func.count()).select_from(consumer_offsets))==0
    coverage=(await env[1].get('/api/v1/imports/coverage')).json()
    assert coverage['items'][0]['status']=='completed'
    assert coverage['items'][0]['coverage']['certification']=='legacy_uncertified'

@pytest.mark.asyncio
async def test_resume_checkpoint_content_fence(auth_env,tmp_path):
    from app.jobs.imports import run_import,ImportPayload
    from app.jobs.worker import JobContext
    from app.models.articles import import_manifests,ingest_receipts
    env=await configured(auth_env,tmp_path,[article(),{**article(),'text':'next content','fingerprint':'next'}],kind='raw')
    store,_=await queued(env)
    lease=await store.claim('first')
    context=JobContext(store,lease,30)
    calls=0
    async def crash():
        nonlocal calls
        calls+=1
        if calls==2: raise RuntimeError('simulated crash after durable chunk')
    from unittest.mock import patch
    with patch.object(JobContext,'checkpoint',side_effect=crash):
        with pytest.raises(RuntimeError):await run_import(context,ImportPayload.model_validate(lease.payload),env[0].state.settings)
    async with env[2]() as session:
        assert await session.scalar(select(import_manifests.c.row_cursor))==1
    await run_import(context,ImportPayload.model_validate(lease.payload),env[0].state.settings)
    async with env[2]() as session:
        assert await session.scalar(select(func.count()).select_from(ingest_receipts))==2
    pq.write_table(pa.Table.from_pylist([{**article(),'text':'tampered'}]),tmp_path/'legacy.parquet')
    with pytest.raises(ValueError):await run_import(context,ImportPayload.model_validate(lease.payload),env[0].state.settings)

@pytest.mark.asyncio
async def test_missing_file_and_caller_path_are_visible(auth_env,tmp_path):
    from app.jobs.worker import Worker
    env=await configured(auth_env,tmp_path)
    (tmp_path/'legacy.parquet').unlink()
    store,_=await queued(env)
    await Worker(store,'missing').run_once()
    response=await env[1].get('/api/v1/imports/coverage')
    assert response.json()['items'][0]['coverage']['error_code']=='archive_unavailable'
    assert (await env[1].post('/api/v1/operations/imports',json={'catalog_id':'legacy','path':'/etc/passwd'},headers={'Idempotency-Key':'escape'})).status_code==422

@pytest.mark.asyncio
async def test_committed_manifest_checksum_inventory_and_escape(auth_env,tmp_path):
    from app.jobs.imports import inspect_archive
    from app.config import ImportEntry
    import hashlib
    env=await configured(auth_env,tmp_path)
    directory=tmp_path/'checkpoint_generation=g'/'batch_id=1'/'ingest_date=2026-10-17'
    directory.mkdir(parents=True)
    target=directory/'part.parquet';target.write_bytes((tmp_path/'legacy.parquet').read_bytes())
    item={'path':'part.parquet','bytes':target.stat().st_size,'sha256':hashlib.sha256(target.read_bytes()).hexdigest()}
    manifest={'schema_version':1,'checkpoint_generation':'g','batch_id':1,'ingest_date':'2026-10-17','rows':1,'files':[item]}
    marker=directory/'_COMMITTED.json';marker.write_text(json.dumps(manifest))
    entry=ImportEntry(root='archive',path=marker.relative_to(tmp_path).as_posix(),format='committed',kind='enriched')
    inspect_archive(env[0].state.settings,entry)
    target.write_bytes(target.read_bytes()+b'tamper')
    with pytest.raises(ValueError):inspect_archive(env[0].state.settings,entry)
    item['path']='../../../../outside.parquet';marker.write_text(json.dumps(manifest))
    with pytest.raises(ValueError):inspect_archive(env[0].state.settings,entry)


@pytest.mark.parametrize(
    ("generation", "batch", "ingest_date"),
    [("", "1", "2026-10-17"), ("g", "01", "2026-10-17"), ("g", "1", "2026-1-7")],
)
def test_committed_manifest_requires_canonical_streamer_frame(tmp_path, generation, batch, ingest_date):
    from hashlib import file_digest
    from types import SimpleNamespace

    from app.config import ImportEntry
    from app.jobs.imports import inspect_archive

    directory = tmp_path / f"checkpoint_generation={generation}" / f"batch_id={batch}" / f"ingest_date={ingest_date}"
    directory.mkdir(parents=True)
    part = directory / "part.parquet"
    pq.write_table(pa.table({"title": ["fixture"]}), part)
    with part.open("rb") as stream:
        sha256 = file_digest(stream, "sha256").hexdigest()
    marker = directory / "_COMMITTED.json"
    marker.write_text(json.dumps({
        "schema_version": 1,
        "checkpoint_generation": generation,
        "batch_id": int(batch),
        "ingest_date": ingest_date,
        "rows": 1,
        "files": [{"path": part.name, "bytes": part.stat().st_size, "sha256": sha256}],
    }))
    entry = ImportEntry(root="archive", path=marker.relative_to(tmp_path).as_posix(), format="committed", kind="enriched")
    with pytest.raises(ValueError, match="archive_manifest"):
        inspect_archive(SimpleNamespace(import_roots={"archive": str(tmp_path)}), entry)


@pytest.mark.asyncio
async def test_evolving_columns_quarantine_and_raw_enriched_reconcile(auth_env,tmp_path):
    from app.config import ImportEntry
    from app.jobs.worker import Worker
    from app.models.articles import ingest_receipts,inference_results,article_revisions,article_observations
    from app.repositories.articles import ArticleRepository
    from app.domain.normalization import Transport
    enriched=article('enriched-valid.json');enriched['future_column']={'value':'preserved'}
    env=await configured(auth_env,tmp_path,[enriched])
    store,_=await queued(env)
    await Worker(store,'enriched').run_once()
    async with env[2]() as session:
        receipt=(await session.execute(select(ingest_receipts))).mappings().one()
        assert receipt['payload_json']['future_column']=={'value':'preserved'}
        assert receipt['payload_json']['_pipeline']==enriched['_pipeline']
        await session.rollback()
        await ArticleRepository(session).ingest(json.dumps(article()).encode(),Transport('live','raw_news',0,9),received_at=datetime.now(timezone.utc))
        assert await session.scalar(select(func.count()).select_from(article_revisions))==1
        assert await session.scalar(select(func.count()).select_from(inference_results))==1
        assert await session.scalar(select(func.count()).select_from(article_observations))==1
    # A new file with removed optional columns remains accepted; invalid core rows
    # are quarantined and complete-through must remain unknown.
    pq.write_table(pa.Table.from_pylist([{'title':'invalid','text':'body','url':'https://example.test','source':''}]),tmp_path/'bad.parquet')
    env[0].state.settings.import_catalog['bad']=ImportEntry(root='archive',path='bad.parquet',format='legacy',kind='raw')
    response=await env[1].post('/api/v1/operations/imports',json={'catalog_id':'bad'},headers={'Idempotency-Key':'bad'})
    assert response.status_code==200
    await Worker(store,'bad').run_once()
    page=(await env[1].get('/api/v1/imports/coverage')).json()
    bad=next(r for r in page['items'] if r['path_id']=='bad')
    assert bad['coverage']['quarantined']==1 and bad['coverage']['complete_through'] is None
    assert bad['coverage']['partial']

@pytest.mark.asyncio
async def test_catalog_roles_csrf_signed_paging_and_receipt_query(auth_env,tmp_path):
    from app.jobs.worker import Worker
    env=await configured(auth_env,tmp_path)
    store,_=await queued(env)
    await Worker(store,'import').run_once()
    response=await env[1].get('/api/v1/articles',params={'grain':'receipt','time_basis':'received','from':'2020-01-01T00:00:00Z','to':'2030-01-01T00:00:00Z'})
    # Bounded windows apply to normal query routes; use current day.
    from datetime import timedelta
    now=datetime.now(timezone.utc)
    response=await env[1].get('/api/v1/articles',params={'grain':'receipt','time_basis':'received','from':(now-timedelta(days=1)).isoformat(),'to':(now+timedelta(days=1)).isoformat()})
    assert response.status_code==200,response.text
    assert response.json()['items'][0]['transport'] is None
    assert response.json()['coverage']['imports']
    assert (await env[1].get('/api/v1/imports/coverage',params={'cursor':'tampered'})).status_code==422
    await add_user(env[2],id='viewer',role='viewer')
    env[1].headers['X-CSRF-Token']=(await login(env[1],'viewer@example.test')).json()['csrf_token']
    assert (await env[1].post('/api/v1/operations/imports',json={'catalog_id':'legacy'},headers={'Idempotency-Key':'denied'})).status_code==403
    env[1].headers['X-CSRF-Token']=(await login(env[1],'owner@example.test')).json()['csrf_token']
    del env[1].headers['X-CSRF-Token']
    assert (await env[1].post('/api/v1/operations/imports',json={'catalog_id':'legacy'},headers={'Idempotency-Key':'csrf'})).status_code==403

@pytest.mark.asyncio
async def test_committed_import_and_exact_unlisted_inventory(auth_env,tmp_path):
    import hashlib
    from app.jobs.imports import inspect_archive
    from app.config import ImportEntry
    from app.jobs.worker import Worker
    env=await configured(auth_env,tmp_path)
    directory=tmp_path/'checkpoint_generation=g'/'batch_id=2'/'ingest_date=2026-10-17';directory.mkdir(parents=True)
    target=directory/'part.parquet';target.write_bytes((tmp_path/'legacy.parquet').read_bytes())
    manifest={'schema_version':1,'checkpoint_generation':'g','batch_id':2,'ingest_date':'2026-10-17','rows':1,
        'files':[{'path':'part.parquet','bytes':target.stat().st_size,'sha256':hashlib.sha256(target.read_bytes()).hexdigest()}]}
    marker=directory/'_COMMITTED.json';marker.write_text(json.dumps(manifest))
    entry=ImportEntry(root='archive',path=marker.relative_to(tmp_path).as_posix(),format='committed',kind='enriched')
    env[0].state.settings.import_catalog['legacy']=entry
    store,_=await queued(env)
    await Worker(store,'committed').run_once()
    page=(await env[1].get('/api/v1/imports/coverage')).json()
    assert page['items'][0]['coverage']['certification']=='committed_manifest_verified'
    extra=directory/'extra.parquet';extra.write_bytes(target.read_bytes())
    with pytest.raises(ValueError):inspect_archive(env[0].state.settings,entry)
    extra.unlink()
    original=target.read_bytes();changed=bytearray(original);changed[10]^=1;target.write_bytes(changed)
    with pytest.raises(ValueError):inspect_archive(env[0].state.settings,entry)
    target.write_bytes(original)
    outside=tmp_path.parent/'outside.parquet';outside.write_bytes(original)
    target.unlink();target.symlink_to(outside)
    with pytest.raises(ValueError):inspect_archive(env[0].state.settings,entry)

@pytest.mark.asyncio
async def test_stale_import_lease_cannot_advance_checkpoint(auth_env,tmp_path):
    from app.jobs.imports import run_import,ImportPayload
    from app.jobs.worker import JobContext,LeaseLost
    from app.jobs.store import jobs
    from sqlalchemy import update,text
    env=await configured(auth_env,tmp_path)
    store,_=await queued(env)
    old=await store.claim('old')
    async with env[2]() as session,session.begin():
        await session.execute(update(jobs).where(jobs.c.id==old.id).values(lease_expires_at=text("clock_timestamp()-interval '1 second'")))
    newer=await store.claim('new')
    assert newer.epoch>old.epoch
    with pytest.raises(LeaseLost):await run_import(JobContext(store,old,30),ImportPayload.model_validate(old.payload),env[0].state.settings)

@pytest.mark.asyncio
async def test_import_backfill_uses_archive_identity(auth_env,tmp_path):
    from app.jobs.worker import Worker
    from app.repositories.articles import backfill_receipt_links
    from app.models.articles import ingest_receipts
    from sqlalchemy import update
    env=await configured(auth_env,tmp_path)
    store,_=await queued(env)
    await Worker(store,'import').run_once()
    async with env[2]() as session,session.begin():
        await session.execute(update(ingest_receipts).values(revision_id=None,observation_id=None))
        result=await backfill_receipt_links(session)
        assert result['linked']==1

@pytest.mark.asyncio
async def test_arrow_timestamp_coverage_matches_normalized_clock(auth_env,tmp_path):
    from app.jobs.worker import Worker
    data=article('enriched-legacy.json')
    data['scraped_at']=datetime(2026,10,17,12,tzinfo=timezone.utc)
    env=await configured(auth_env,tmp_path,[data])
    store,_=await queued(env)
    await Worker(store,'arrow-clock').run_once()
    coverage=(await env[1].get('/api/v1/imports/coverage')).json()['items'][0]['coverage']
    assert coverage['earliest']=='2026-10-17T12:00:00+00:00'
    assert coverage['complete_through']==coverage['latest']
    assert not coverage['partial']


@pytest.mark.asyncio
@pytest.mark.parametrize('duplicate_key', [False, True])
async def test_committed_spark_map_and_utc_timestamps(auth_env, tmp_path, duplicate_key):
    from hashlib import file_digest
    from app.config import ImportEntry
    from app.domain.identity import processing_id
    from app.jobs.worker import Worker
    from app.models.articles import article_observations, article_revisions, inference_results, ingest_receipts, quarantine_records

    data = article('enriched-valid.json')
    scraped = datetime(2026, 10, 17, 12)
    published = datetime(2026, 10, 17, 11)
    data.update(scraped_at=scraped, published_at=published)
    pipeline = data['_pipeline']
    versions = {**pipeline['model_versions'], 'llm': None}
    expected_id = processing_id(pipeline['event_id'], pipeline['pipeline_version'], pipeline['preprocessing_version'], versions, pipeline.get('replay_id'))
    pipeline.update(model_versions=versions, processing_id=expected_id)
    table = pa.Table.from_pylist([data])
    index = table.schema.get_field_index('_pipeline')
    pipeline_type = pa.struct([pa.field(field.name, pa.map_(pa.string(), pa.string())) if field.name == 'model_versions' else field for field in table.schema.field(index).type])
    pairs = list(versions.items())
    if duplicate_key:
        pairs.append(pairs[0])
    table = table.set_column(index, '_pipeline', pa.array([{**pipeline, 'model_versions': pairs}], type=pipeline_type))
    env = await configured(auth_env, tmp_path)
    directory = tmp_path / 'checkpoint_generation=g' / 'batch_id=3' / 'ingest_date=2026-10-17'
    directory.mkdir(parents=True)
    path = directory / 'part.parquet'
    pq.write_table(table, path)
    with path.open('rb') as stream:
        digest = file_digest(stream, 'sha256').hexdigest()
    marker = directory / '_COMMITTED.json'
    marker.write_text(json.dumps({'schema_version': 1, 'checkpoint_generation': 'g', 'batch_id': 3,
        'ingest_date': '2026-10-17', 'rows': 1, 'files': [{'path': path.name, 'bytes': path.stat().st_size, 'sha256': digest}]}))
    env[0].state.settings.import_catalog['legacy'] = ImportEntry(root='archive', path=marker.relative_to(tmp_path).as_posix(), format='committed', kind='enriched')
    store, _ = await queued(env)
    await Worker(store, 'spark-map').run_once()
    item = (await env[1].get('/api/v1/imports/coverage')).json()['items'][0]
    async with env[2]() as session:
        if duplicate_key:
            assert item['status'] == 'failed' and item['coverage']['error_code'] == 'archive_read_failed'
            assert await session.scalar(select(func.count()).select_from(ingest_receipts)) == 0
        else:
            result = (await session.execute(select(inference_results))).mappings().one()
            assert result['id'] == expected_id and result['model_version_ids'] == versions
            assert await session.scalar(select(article_revisions.c.published_at)) == published.replace(tzinfo=timezone.utc)
            assert await session.scalar(select(article_observations.c.scraped_at)) == scraped.replace(tzinfo=timezone.utc)
            assert await session.scalar(select(func.count()).select_from(quarantine_records)) == 0
            assert item['status'] == 'completed' and item['coverage']['quarantined'] == 0
            assert item['coverage']['complete_through'] == '2026-10-17T12:00:00+00:00'


@pytest.mark.asyncio
@pytest.mark.parametrize(('empty', 'previously_bound'), [(False, False), (True, False), (False, True)])
async def test_restore_missing_archive_under_same_catalog(auth_env, tmp_path, empty, previously_bound):
    from app.jobs.imports import inspect_archive
    from app.jobs.worker import Worker
    from app.models.articles import import_manifests, ingest_receipts

    env = await configured(auth_env, tmp_path)
    path = tmp_path / 'legacy.parquet'
    original = path.read_bytes()
    path.unlink()
    store, _ = await queued(env, 'missing')
    await Worker(store, 'missing').run_once()
    unavailable = (await env[1].get('/api/v1/imports/coverage')).json()['items'][0]
    assert unavailable['status'] == 'failed' and unavailable['coverage']['error_code'] == 'archive_unavailable'
    if empty:
        pq.write_table(pa.table({'title': pa.array([], type=pa.string())}), path)
    else:
        path.write_bytes(original)
    if previously_bound:
        # A retry with the old upsert could bind the hash but retain placeholder coverage.
        settings = env[0].state.settings
        archive = inspect_archive(settings, settings.import_catalog['legacy'])
        async with env[2]() as session, session.begin():
            await session.execute(import_manifests.update().values(file_hash=archive.identity))
    for key in ('restored', 'repeat'):
        await queued(env, key)
        await Worker(store, key).run_once()
        async with env[2]() as session:
            checkpoint = (await session.execute(select(import_manifests))).mappings().one()
            assert checkpoint['status'] == 'completed'
            assert checkpoint['file_hash'] and checkpoint['row_cursor'] == int(not empty)
            assert checkpoint['coverage']['quarantined'] == 0 and not checkpoint['coverage']['partial']
            assert checkpoint['coverage']['error_code'] is None
            assert await session.scalar(select(func.count()).select_from(ingest_receipts)) == int(not empty)


@pytest.mark.asyncio
async def test_expiry_during_projection_rolls_back_chunk_and_reclaims(auth_env, tmp_path, monkeypatch):
    from app.jobs.imports import ImportPayload, run_import
    from app.jobs.store import jobs
    from app.jobs.worker import JobContext, LeaseLost, Worker
    from app.models.articles import import_manifests, ingest_receipts
    from app.repositories.articles import ArticleRepository

    env = await configured(auth_env, tmp_path, [article()], kind='raw')
    store, job_id = await queued(env)
    lease = await store.claim('old', lease_seconds=2)
    handler = store.registry.require(lease.kind)
    assert await store.prepare_dispatch(lease, handler)
    real_project = ArticleRepository.project
    projections = []

    async def slow_projection(repo, *args, **kwargs):
        projected = await real_project(repo, *args, **kwargs)
        projections.append(projected.receipt_id)
        await repo.session.execute(select(func.pg_sleep(2.1)))
        return projected

    with monkeypatch.context() as patch:
        patch.setattr(ArticleRepository, 'project', slow_projection)
        with pytest.raises(LeaseLost):
            await run_import(JobContext(store, lease, 2), ImportPayload.model_validate(lease.payload), env[0].state.settings)
    assert len(projections) == 1
    async with env[2]() as session:
        assert await session.scalar(select(import_manifests.c.row_cursor)) == 0
        assert await session.scalar(select(func.count()).select_from(ingest_receipts)) == 0
        assert await session.scalar(select(jobs.c.progress).where(jobs.c.id == job_id)) == {}
    assert await Worker(store, 'reclaimed').run_once()
    async with env[2]() as session:
        assert await session.scalar(select(import_manifests.c.row_cursor)) == 1
        assert (await session.execute(select(ingest_receipts.c.id))).scalars().all() == projections
        assert await session.scalar(select(jobs.c.state).where(jobs.c.id == job_id)) == 'succeeded'


@pytest.mark.asyncio
@pytest.mark.parametrize('between_chunks',[False,True])
async def test_revoked_import_owner_cannot_mutate_or_retry(auth_env,tmp_path,between_chunks,monkeypatch):
    from app.jobs.worker import Worker,JobContext
    from app.models.access import users
    from app.models.articles import ingest_receipts
    from app.auth.permissions import Principal
    from app.api.problems import Problem
    from sqlalchemy import update
    env=await configured(auth_env,tmp_path,[article(),{**article(),'text':'next','fingerprint':'next'}],kind='raw')
    store,ident=await queued(env)
    async def revoke():
        async with env[2]() as session,session.begin():
            await session.execute(update(users).where(users.c.id=='owner').values(role='viewer'))
    if between_chunks:
        original=JobContext.checkpoint
        calls=0
        async def checkpoint(self):
            nonlocal calls
            calls+=1
            if calls==3:await revoke()
            return await original(self)
        monkeypatch.setattr(JobContext,'checkpoint',checkpoint)
    else:await revoke()
    await Worker(store,'revocation').run_once()
    async with env[2]() as session:
        assert await session.scalar(select(func.count()).select_from(ingest_receipts))==int(between_chunks)
    with pytest.raises(Problem) as failure:
        await store.retry(Principal('owner','owner@example.test','operator'),ident,request_id='retry')
    assert failure.value.status==403


@pytest.mark.asyncio
async def test_import_sequential_traversal_and_mutation_fence(auth_env,tmp_path,monkeypatch):
    from app.jobs.imports import ArchiveReader
    from app.jobs.worker import Worker
    rows=[{**article(),'fingerprint':str(i),'text':str(i)} for i in range(12)]
    env=await configured(auth_env,tmp_path,rows,kind='raw')
    store,_=await queued(env)
    opened=0
    original=ArchiveReader.open
    def opened_once(self,*args):
        nonlocal opened
        opened+=1
        return original(self,*args)
    monkeypatch.setattr(ArchiveReader,'open',opened_once)
    await Worker(store,'sequential').run_once()
    assert opened==1


@pytest.mark.asyncio
async def test_sequential_reader_rejects_same_length_mutation_between_chunks(auth_env,tmp_path):
    import os
    from app.jobs.imports import ArchiveReader,inspect_archive
    env=await configured(auth_env,tmp_path,[article(),article()],kind='raw')
    settings=env[0].state.settings;entry=settings.import_catalog['legacy']
    archive=inspect_archive(settings,entry)
    reader=ArchiveReader(settings,entry,archive)
    try:
        assert len(reader.read(0,1))==1
        path=tmp_path/'legacy.parquet';stat=path.stat();data=bytearray(path.read_bytes());data[10]^=1
        path.write_bytes(data);os.utime(path,ns=(stat.st_atime_ns,stat.st_mtime_ns))
        with pytest.raises(ValueError,match='archive_content_changed'):reader.read(1,1)
    finally:reader.close()
