"""Dedicated disposable Task18 fixture: no model loading or training."""
import asyncio
import json
from pathlib import Path
from datetime import datetime,timedelta,timezone
from alembic import command
from alembic.config import Config
from sqlalchemy import update
from sqlalchemy.ext.asyncio import async_sessionmaker
from app.config import Settings
from app.db import create_engine
from app.auth.local import hash_password
from app.models.access import users
from app.models.articles import inference_results
from app.repositories.articles import ArticleRepository
from app.domain.normalization import Transport
from app.cli.import_training import import_training,register_inventory
SHA='a'*64
TRAIN='b'*64

async def seed():
    settings=Settings()
    assert '@postgres:5432/analytics_test' in settings.database_url.get_secret_value()
    engine=create_engine(settings)
    async with async_sessionmaker(engine,expire_on_commit=False)() as session:
        for name,role in [('analyst','analyst'),('viewer','viewer')]:
            await session.execute(users.insert().values(id=name,subject='local:'+name,email=name+'@example.test',password_hash=hash_password('local-models-test-password'),role=role,disabled=False))
        await import_training(session,dict(schema_version=1,training_run_id='browser-training-run',kind='topic',artifact_sha256=TRAIN,artifact_format='training_checkpoint',labels=['Company','Artist'],dataset={'id':'DBpedia_14'},parameters={'seed':42},metrics={'accuracy':.9},series=[],completed_at='2026-11-04T12:00:00Z'),source='browser_fixture')
        await register_inventory(session,{'models':[dict(model_name='topic',model_version=SHA,tokenizer_version='c'*64,config_version='d'*64,preprocessing_version='e'*64,artifact_format='onnx-int8',loaded=True,training=None)]},source='browser_inventory_fixture',export_manifest={'artifact_sha256':SHA,'training_run_id':'browser-training-run','training_artifact_sha256':TRAIN,'dataset_id':'DBpedia_14'})
        await session.commit()
        repo=ArticleRepository(session)
        base=json.loads(Path('/workspace/contracts/analytics/v1/enriched-valid.json').read_text())
        now=datetime.now(timezone.utc).replace(microsecond=0)
        for i in range(60):
            value=dict(base);value.pop('_pipeline',None);value.pop('url_hash',None)
            when=now-timedelta(hours=1 if i<30 else 25)
            value.update(url=f'https://example.test/models/{i}',fingerprint=f'models-{i}',title=f'Model record {i}',text='Task18 disposable evidence',source='alpha',scraped_at=when.isoformat(),published_at=when.isoformat(),category_label='Company',category_score=.8,sentiment_label='positive',sentiment_score=.9,sentiment_error=None,category_error=None,llm_error=None)
            await repo.ingest(json.dumps(value).encode(),Transport('models-browser','enriched',0,i),received_at=when,origin='enriched')
        await session.execute(update(inference_results).values(model_version_ids={'topic':SHA,'sentiment':None}))
        await session.commit()
    await engine.dispose()

if __name__=='__main__':
    command.upgrade(Config('alembic.ini'),'head')
    asyncio.run(seed())
    import uvicorn
    uvicorn.run('app.main:create_app',factory=True,host='0.0.0.0',port=8000)
