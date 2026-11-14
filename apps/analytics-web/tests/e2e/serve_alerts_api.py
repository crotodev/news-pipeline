"""Task24's isolated real API, collector scrape and normal CLI scheduler/worker.

Deterministic article/event seeds are fixture context, not Kafka->Spark proof.
No public crawl or outbound notification destinations. Only the fixture model is stopped.
"""
import asyncio
import subprocess
import threading
import time
from alembic import command
from alembic.config import Config
from app.config import Settings
from serve_article_api import seed as seed_articles
from serve_operations_api import seed_operations

def ticks():
    while True:
        result = subprocess.run(["python", "-m", "app.jobs.main", "tick"], check=False)
        print("Task24 normal 30s scheduler tick exit", result.returncode, flush=True)
        time.sleep(30)

if __name__ == "__main__":
    settings = Settings()
    assert '@postgres:5432/analytics_test' in settings.database_url.get_secret_value()
    assert not settings.alert_destinations
    command.upgrade(Config("alembic.ini"), "head")
    asyncio.run(seed_articles())
    asyncio.run(seed_operations())
    worker = subprocess.Popen(["python", "-m", "app.jobs.main", "worker"])
    print("Task24 normal worker PID", worker.pid, flush=True)
    threading.Thread(target=ticks, daemon=True).start()
    import uvicorn
    uvicorn.run("app.main:create_app", factory=True, host="0.0.0.0", port=8000, access_log=False)
