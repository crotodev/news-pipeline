"""Seed isolated browser data and launch the normal worker beside the real API."""
import asyncio
import subprocess
import sys
from alembic import command
from alembic.config import Config
from serve_article_api import seed

if __name__=='__main__':
    command.upgrade(Config('alembic.ini'),'head')
    asyncio.run(seed())
    worker=subprocess.Popen([sys.executable,'-m','app.jobs.main','worker'])
    try:
        import uvicorn
        uvicorn.run('app.main:create_app',factory=True,host='0.0.0.0',port=8000,access_log=False)
    finally:
        worker.terminate();worker.wait(timeout=10)
