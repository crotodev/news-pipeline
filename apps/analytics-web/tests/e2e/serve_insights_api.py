"""Deterministic local rows through the real repository, auth API and PostgreSQL."""
import asyncio
import os
import json
import subprocess
import sys
from pathlib import Path
from datetime import datetime, timedelta, timezone
from alembic import command
from alembic.config import Config
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import async_sessionmaker
from app.config import Settings
from app.db import create_engine
from app.auth.local import hash_password
from app.models.access import users,source_settings
from app.models.articles import inference_results
from app.repositories.articles import ArticleRepository
from app.domain.normalization import Transport

async def seed():
    settings = Settings()
    assert '@postgres:5432/analytics_test' in settings.database_url.get_secret_value()
    engine = create_engine(settings)
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        digest = hash_password('local-insights-test-password')
        await session.execute(users.insert(), [
            dict(id='insights-reader', subject='local:insights-reader',
                 email='analyst@example.test', password_hash=digest, role='viewer', disabled=False),
            dict(id='insights-exporter', subject='local:insights-exporter',
                 email='exporter@example.test', password_hash=digest, role='analyst', disabled=False),
        ])
        await session.execute(source_settings.insert().values(source_id='configured-idle',expected_schedule={},freshness_threshold=3600,crawl_limits={},version=1))
        await session.commit()
        repo = ArticleRepository(session)
        base = json.loads(Path('/workspace/contracts/analytics/v1/enriched-valid.json').read_text())
        sources = ['alpha'] * 4 + ['beta'] * 3 + ['Other'] + [f'source-{i:02}' for i in range(10)]
        now = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(minutes=10)
        for index, source in enumerate(sources + ['alpha']):
            at = now - (timedelta(hours=25) if index == len(sources) else timedelta(seconds=index))
            value = dict(base)
            value.pop('_pipeline', None)
            value.pop('url_hash', None)
            value.update(url=f'https://example.test/insights/{index}', fingerprint=f'insights-{index}', title=f'Climate policy {index:02}', text='Local fixture body.', source=source, scraped_at=at.isoformat(), published_at=at.isoformat(), category_label=None if index % 5 == 0 else 'politics' if index % 2 else 'science', sentiment_score=[0,.5,1,None,.8][index % 5], sentiment_inferred_at=(at+timedelta(seconds=2)).isoformat(), category_inferred_at=(at+timedelta(seconds=2)).isoformat())
            if index == len(sources):
                # The prior window has a row with the same category as the exported point.
                value['category_label'] = 'politics'
            outcome = await repo.ingest(json.dumps(value).encode(), Transport('insights-browser', 'enriched', 0, index), received_at=at, origin='enriched')
        from app.ingestion.projector import Projector
        for n,ref in enumerate((outcome.event_id,None)):
            operational={'schema_version':1,'event_id':f'final-browser-event-{n}','kind':'sink.failed','service':'news-streamer',
                'observed_at':now.isoformat().replace('+00:00','Z'),'run_id':None,'checkpoint_generation':'fixture','batch_id':n,
                'article_event_id':ref,'severity':'error','payload':{'sink':'parquet','attempt':1,'error_code':'TimeoutError','error_preview':'Private diagnostic excluded from routine views'}}
            async with session.begin():
                projected = await Projector(session).project(json.dumps(operational).encode(),Transport('insights-browser','events',0,n),kind='event',received_at=now)
                assert not projected.quarantined
        # Explicit version provenance makes missing versus known model cohorts inspectable.
        rows = (await session.execute(select(inference_results.c.id, inference_results.c.sentiment_score))).all()
        for row in rows:
            await session.execute(update(inference_results).where(inference_results.c.id == row.id).values(model_version_ids={'sentiment': None if row.sentiment_score is None else 'sentiment-v1' if row.sentiment_score < .5 else 'sentiment-v2', 'topic':'topic-v1'}))
        await session.commit()
    await engine.dispose()
    if os.getenv('ANALYTICS_SERVING_FIXTURE')=='1':
        import httpx
        from app.queries.prometheus import read_metrics
        async with httpx.AsyncClient() as http:
            for _ in range(30):
                observation=await read_metrics(settings.prometheus_url,'model_serving',client=http)
                if observation.observed_at:break
                await asyncio.sleep(1)
            await asyncio.sleep(4)  # baseline scrape before counters advance
            before=await read_metrics(settings.prometheus_url,'model_serving',client=http)
            assert before.state=='empty',before
            response=await http.post('http://news-model-api:9000/api/sentiment/batch',json={'items':[{'url_hash':'fixture','text':'local fixture'},{'url_hash':'invalid','text':''}]},timeout=10)
            assert response.status_code==200,response.text
            await asyncio.sleep(4)  # establish the dynamically-created counter series
            for _ in range(12):
                response=await http.post('http://news-model-api:9000/api/sentiment/batch',json={'items':[{'url_hash':'fixture','text':'local fixture'},{'url_hash':'invalid','text':''}]},timeout=10)
                assert response.status_code==200,response.text
            for _ in range(20):
                observation=await read_metrics(settings.prometheus_url,'model_serving',client=http)
                if observation.state=='ok':break
                await asyncio.sleep(1)
            assert observation.state=='ok',observation
            assert any(p.name=='serving_samples' and p.value and p.value>0 for p in observation.series)
            assert any(p.name=='serving_errors' and p.labels.get('scope')=='item' and p.value and p.value>0 for p in observation.series)
            print('SERVING FIXTURE: real two-worker model, idle baseline, sampled inference, item failures and fixed PromQL passed',flush=True)

if __name__ == '__main__':
    command.upgrade(Config('alembic.ini'), 'head')
    asyncio.run(seed())
    import uvicorn
    worker = subprocess.Popen([sys.executable, '-m', 'app.jobs.main', 'worker'])
    try:
        uvicorn.run('app.main:create_app', factory=True, host='0.0.0.0', port=8000)
    finally:
        worker.terminate()
        worker.wait(timeout=10)
