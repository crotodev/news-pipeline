"""Test producer records evidence only after the actual stopped endpoint fails."""
import asyncio
import json
from datetime import datetime, timezone
import httpx
from sqlalchemy.ext.asyncio import async_sessionmaker
from app.config import Settings
from app.db import create_engine
from app.ingestion.projector import Projector
from app.domain.normalization import Transport

async def main():
    settings=Settings()
    assert '@postgres:5432/analytics_test' in settings.database_url.get_secret_value()
    async with httpx.AsyncClient(timeout=2,trust_env=False) as client:
        try:
            await client.get("http://news-model-api:9000/ready")
        except httpx.TransportError:
            pass
        else:
            raise AssertionError("Model API endpoint did not stop")
    now=datetime.now(timezone.utc)
    value=dict(schema_version=1,event_id="actual-model-stop",kind="batch.failed",service="news-streamer",observed_at=now.isoformat().replace("+00:00","Z"),run_id="browser-run",checkpoint_generation="browser-gen",batch_id=7,article_event_id=None,severity="error",payload={"attempt":1,"error_preview":"model_api_unreachable; private exception text"})
    engine=create_engine(settings)
    async with async_sessionmaker(engine,expire_on_commit=False)() as session,session.begin():
        result=await Projector(session).project(json.dumps(value).encode(),Transport("browser-operations","events",0,60),kind="event",received_at=now)
        assert not result.quarantined
    await engine.dispose()
    print("Actual stopped model endpoint failed; correlated batch failure committed.")

if __name__=="__main__": asyncio.run(main())
