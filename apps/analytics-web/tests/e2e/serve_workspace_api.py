"""Real authenticated API with deterministic, isolated article data. No public network."""
import asyncio
import json
from pathlib import Path
from datetime import datetime, timedelta, timezone
from alembic import command
from alembic.config import Config
from sqlalchemy.ext.asyncio import async_sessionmaker
from app.config import Settings
from app.db import create_engine
from app.auth.local import hash_password
from app.models.access import users
from app.repositories.articles import ArticleRepository
from app.domain.normalization import Transport

async def seed():
    settings = Settings()
    # Safety boundary: this script only seeds the named isolated Compose test DB.
    assert '@postgres:5432/analytics_test' in settings.database_url.get_secret_value()
    engine = create_engine(settings)
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        for name in ['browser', 'other']:
            await session.execute(users.insert().values(id=name, subject='local:'+name, email=name+'@example.test', password_hash=hash_password('browser-test-password-123'), role='analyst', disabled=False))
        await session.commit()
        repo = ArticleRepository(session)
        base = json.loads(Path('/workspace/contracts/analytics/v1/enriched-valid.json').read_text())
        now = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(minutes=5)
        for index in range(56):
            value = dict(base)
            value.pop('_pipeline', None)
            value.pop('url_hash', None)
            # A legacy URL has two versions and repeated observed receipts.
            logical = 0 if index >= 54 else index
            value.update(url=f'https://example.test/article/{logical}', fingerprint=f'content-{index}', title=f'Climate policy {logical:02}', text='<script>window.injected = true</script>\nBody kept as plain text.', source='alpha' if index % 2 == 0 else 'beta', scraped_at=(now + timedelta(seconds=index)).isoformat(), published_at=now.isoformat(), category_label='politics')
            await repo.ingest(json.dumps(value).encode(), Transport('web-test', 'enriched', 0, index), received_at=now + timedelta(seconds=index), origin='enriched')
        await repo.ingest(b'invalid-json', Transport('web-test', 'raw', 0, 57), received_at=now, origin='raw')
    await engine.dispose()

if __name__ == '__main__':
    command.upgrade(Config('alembic.ini'), 'head')
    asyncio.run(seed())
    import uvicorn
    uvicorn.run('app.main:create_app', factory=True, host='0.0.0.0', port=8000)
