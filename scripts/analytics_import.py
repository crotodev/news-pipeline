"""Queue an allowlisted historical import using normal analytics configuration.

python scripts/analytics_import.py catalog
python scripts/analytics_import.py enqueue DATASET --owner-id OPERATOR --idempotency-key KEY
Run the shared worker separately: python -m app.jobs.main worker --once
"""
import argparse
import asyncio
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'services'/'news-analytics'))

async def run(args):
    from app.config import Settings
    settings=Settings()
    if args.command=='catalog':
        for name,entry in sorted(settings.import_catalog.items()):print(name,entry.format,entry.kind)
        return
    from app.api.problems import Problem
    from app.auth.permissions import Principal
    from app.db import create_engine
    from app.jobs.runtime import registry
    from app.jobs.store import JobStore
    from app.jobs.handlers import JobKind
    from app.jobs.imports import catalog_hash
    from sqlalchemy.ext.asyncio import async_sessionmaker
    entry=settings.import_catalog.get(args.dataset)
    if entry is None:raise ValueError('Unknown catalog ID')
    engine=create_engine(settings);factory=async_sessionmaker(engine,expire_on_commit=False)
    try:
        handlers=registry(settings,factory,factory,None)
        # JobStore loads the actual current role/disabled state from the database.
        job=await JobStore(factory,handlers).enqueue(Principal(args.owner_id,'','operator'),JobKind.IMPORT,
            {'catalog_id':args.dataset,'config_hash':catalog_hash(settings,entry)},
            idempotency_key=args.idempotency_key,request_id='operator-import-cli')
        print(job['id'],job['state'])
    finally:await engine.dispose()

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    commands=parser.add_subparsers(dest='command',required=True)
    commands.add_parser('catalog')
    enqueue=commands.add_parser('enqueue');enqueue.add_argument('dataset')
    enqueue.add_argument('--owner-id',required=True);enqueue.add_argument('--idempotency-key',required=True)
    asyncio.run(run(parser.parse_args()))

if __name__=='__main__':main()
