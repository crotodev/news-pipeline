"""Operator-only bounded JSON import. Never load or execute a model artifact.

python -m app.cli.import_training training training-run.json --allow-root /imports --source local_import
python -m app.cli.import_training inventory inventory.json --allow-root /imports --source internal_inventory --export-manifest export_manifest.json
Inventory is a saved internal Task12 /models response; this CLI performs no HTTP requests.
"""
import argparse
import asyncio
import hashlib
import json
from pathlib import Path
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from pydantic import ValidationError
from app.schemas.models import TrainingManifest, Inventory, ExportManifest, Id
from pydantic import TypeAdapter
from app.models.operations import model_versions,training_runs

MAX_BYTES=65536

def read_document(path,allow_root):
    try:
        root=Path(allow_root).resolve(strict=True)
        file=Path(path)
        file=(file if file.is_absolute() else root/file).resolve(strict=True)
    except OSError:raise ValueError('Manifest must be an existing allowlisted local JSON file') from None
    if not root.is_dir() or not file.is_relative_to(root) or file.suffix!='.json' or not file.is_file():
        raise ValueError('Manifest must be an allowlisted local JSON file')
    with file.open('rb') as stream:raw=stream.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:raise ValueError('Manifest exceeds 65536 bytes')
    def unique(pairs):
        value={}
        for k,v in pairs:
            if k in value:raise ValueError('Duplicate JSON key')
            value[k]=v
        return value
    try:
        value=json.loads(raw,object_pairs_hook=unique,parse_constant=lambda _: (_ for _ in ()).throw(ValueError('Nonfinite JSON value')))
    except (RecursionError,UnicodeError,json.JSONDecodeError):raise ValueError('Invalid JSON manifest') from None
    if not isinstance(value,dict):raise ValueError('Manifest must be an object')
    return value


def validate(schema,document):
    try:
        raw=json.dumps(document,allow_nan=False).encode()
        if len(raw)>MAX_BYTES:raise ValueError('Manifest exceeds 65536 bytes')
        return schema.model_validate(document)
    except (ValidationError,TypeError,RecursionError):raise ValueError('Unsupported manifest fields') from None


async def import_training(session,document,*,source):
    TypeAdapter(Id).validate_python(source)
    data=validate(TrainingManifest,document)
    normalized=data.model_dump(mode='json')
    digest=hashlib.sha256(json.dumps(normalized,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    existing=(await session.execute(select(training_runs).where(training_runs.c.id==data.training_run_id))).mappings().one_or_none()
    if existing:
        if existing['provenance'].get('manifest_sha256')!=digest:raise ValueError('Training run identity already has different evidence')
        return data.training_run_id
    await session.execute(insert(model_versions).values(id=data.artifact_sha256,kind=data.kind,artifact_hash=data.artifact_sha256,labels=data.labels,dataset=data.dataset,metadata={'role':'training_checkpoint','source':source}).on_conflict_do_nothing())
    model=(await session.execute(select(model_versions).where(model_versions.c.id==data.artifact_sha256))).mappings().one()
    if model['artifact_hash']!=data.artifact_sha256 or model['kind']!=data.kind or model['labels']!=data.labels:
        raise ValueError('Checkpoint identity conflicts with registered model evidence')
    await session.execute(insert(training_runs).values(id=data.training_run_id,model_version_id=data.artifact_sha256,dataset=data.dataset,parameters=data.parameters,metrics=data.metrics,series=data.series,provenance={'source':source,'manifest_sha256':digest,'completed_at':normalized['completed_at'],'artifact_format':data.artifact_format}))
    return data.training_run_id


async def register_inventory(session,document,*,source,export_manifest=None):
    TypeAdapter(Id).validate_python(source)
    inventory=validate(Inventory,document)
    export=validate(ExportManifest,export_manifest) if export_manifest is not None else None
    for entry in inventory.models:
        if not entry.loaded:continue
        if not entry.model_version or not entry.artifact_format:raise ValueError('Loaded inventory requires actual serving identity')
        metadata={'role':'serving','source':source,'artifact_format':entry.artifact_format,'training_link_state':'unknown',**{k:getattr(entry,k) for k in ('tokenizer_version','config_version','preprocessing_version')}}
        labels=[];dataset={}
        if export and export.artifact_sha256==entry.model_version:
            run=(await session.execute(select(training_runs).where(training_runs.c.id==export.training_run_id))).mappings().one_or_none()
            if run and run['model_version_id']==export.training_artifact_sha256 and (not export.dataset_id or run['dataset'].get('id')==export.dataset_id):
                training=(await session.execute(select(model_versions).where(model_versions.c.id==run['model_version_id']))).mappings().one()
                if training['kind']!=entry.model_name:raise ValueError('Export model kind conflicts with training run')
                metadata.update(training_link_state='verified_export',training_run_id=run['id'],export_manifest=export.model_dump(mode='json'))
                labels=training['labels'];dataset=run['dataset']
        old=(await session.execute(select(model_versions).where(model_versions.c.id==entry.model_version))).mappings().one_or_none()
        if old and (old['kind']!=entry.model_name or old['artifact_hash'] not in (None,entry.model_version)):
            raise ValueError('Serving identity conflicts with registry')
        # Inventory can add serving evidence, never rewrite inference results or training runs.
        await session.execute(insert(model_versions).values(id=entry.model_version,kind=entry.model_name,artifact_hash=entry.model_version,labels=labels,dataset=dataset,metadata=metadata).on_conflict_do_update(index_elements=['id'],set_={'artifact_hash':entry.model_version,'metadata':metadata,'labels':labels,'dataset':dataset,'updated_at':func.clock_timestamp()}))


async def main_async(args):
    from app.config import Settings
    from app.db import create_engine
    from sqlalchemy.ext.asyncio import async_sessionmaker
    engine=create_engine(Settings())
    try:
        document=read_document(args.path,args.allow_root)
        async with async_sessionmaker(engine)() as session:
            if args.mode=='training':await import_training(session,document,source=args.source)
            else:await register_inventory(session,document,source=args.source,export_manifest=read_document(args.export_manifest,args.allow_root) if args.export_manifest else None)
            await session.commit()
    finally:await engine.dispose()

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=['training','inventory']);parser.add_argument('path')
    parser.add_argument('--allow-root',required=True);parser.add_argument('--source',required=True)
    parser.add_argument('--export-manifest')
    args=parser.parse_args()
    asyncio.run(main_async(args))
