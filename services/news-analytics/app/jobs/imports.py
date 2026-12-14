"""Read-only operator catalogs; every chunk projects and checkpoints atomically."""
import asyncio
import hashlib
import json
import re
from datetime import date, datetime, timezone
from pathlib import Path, PurePosixPath, PureWindowsPath
from dataclasses import dataclass
from functools import partial
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select,update,func
from sqlalchemy.dialects.postgresql import insert
from app.domain.identity import stable_id
from app.domain.llm_analysis import decode_analysis_json
from app.domain.normalization import ImportTransport, timestamp, _object, _constant
from app.models.articles import import_manifests
from app.repositories.articles import ArticleRepository
from app.jobs.handlers import HandlerSpec, JobKind, RetryPolicy
from app.jobs.store import jobs

class ImportPayload(BaseModel):
    model_config=ConfigDict(extra='forbid')
    catalog_id: str=Field(min_length=1,max_length=128,pattern=r'^[A-Za-z0-9][A-Za-z0-9_.-]*$')
    config_hash: str=Field(pattern=r'^[a-f0-9]{64}$')


def catalog_hash(settings,entry):
    return stable_id('archive-catalog-v1',entry.model_dump(),settings.import_roots.get(entry.root))


def contained(root,relative):
    """Resolve and check every component, including Windows paths on Linux."""
    if not isinstance(relative,str) or '\\' in relative:
        raise ValueError('archive_path')
    rel=PurePosixPath(relative)
    if (rel.is_absolute() or PureWindowsPath(relative).drive or not rel.parts
            or any(part in ('.','..') for part in relative.split('/'))):
        raise ValueError('archive_path')
    base=Path(root)
    if not base.is_absolute() or base.is_symlink():raise ValueError('archive_root')
    base=base.resolve(strict=True)
    current=base
    for part in rel.parts:
        current=current/part
        if current.is_symlink():raise ValueError('archive_symlink')
    resolved=current.resolve(strict=True)
    if not resolved.is_relative_to(base) or not resolved.is_file():raise ValueError('archive_path')
    return resolved


def digest_file(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


@dataclass(frozen=True)
class ArchiveFile:
    relative: str
    sha256: str
    size: int
    rows: int


@dataclass(frozen=True)
class Archive:
    identity: str
    files: tuple[ArchiveFile,...]
    rows: int
    certification: str


def inspect_archive(settings,entry):
    import pyarrow.parquet as pq
    root=settings.import_roots.get(entry.root)
    if root is None:raise ValueError('archive_root')
    target=contained(root,entry.path)
    if entry.format=='legacy':
        if target.suffix!='.parquet':raise ValueError('archive_format')
        item=ArchiveFile(entry.path,digest_file(target),target.stat().st_size,pq.ParquetFile(target).metadata.num_rows)
        return Archive(stable_id('legacy-archive-v1',item.sha256), (item,),item.rows,'legacy_uncertified')
    prefix = PurePosixPath(entry.path).parent
    if target.name != '_COMMITTED.json' or len(prefix.parts) < 3:
        raise ValueError('archive_manifest')
    max_manifest_bytes = 1_048_576
    with target.open('rb') as stream:
        marker_bytes = stream.read(max_manifest_bytes + 1)
    if len(marker_bytes) > max_manifest_bytes:
        raise ValueError('archive_manifest')
    document = json.loads(marker_bytes, object_pairs_hook=_object, parse_constant=_constant)
    if not isinstance(document, dict):
        raise ValueError('archive_manifest')
    generation = document.get('checkpoint_generation')
    batch = document.get('batch_id')
    ingest_date = document.get('ingest_date')
    try:
        canonical_date = date.fromisoformat(ingest_date).isoformat()
    except (TypeError, ValueError):
        raise ValueError('archive_manifest') from None
    if (not isinstance(generation, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,128}', generation)
            or type(batch) is not int or batch < 0 or ingest_date != canonical_date
            or prefix.parts[-3:] != (f'checkpoint_generation={generation}', f'batch_id={batch}', f'ingest_date={ingest_date}')
            or type(document.get('schema_version')) is not int or document['schema_version'] != 1
            or type(document.get('rows')) is not int
            or document['rows']<0 or not isinstance(document.get('files'),list)
            or not 1<=len(document['files'])<=1024):raise ValueError('archive_manifest')
    files=[];names=set()
    for item in document['files']:
        if not isinstance(item,dict):raise ValueError('archive_inventory')
        name=item.get('path')
        path=contained(target.parent,name)
        if (name in names or path.suffix!='.parquet' or type(item.get('bytes')) is not int
                or item['bytes']<0 or path.stat().st_size!=item['bytes']
                or not isinstance(item.get('sha256'),str) or not re.fullmatch('[a-f0-9]{64}',item['sha256'])
                or digest_file(path)!=item['sha256']):raise ValueError('archive_integrity')
        names.add(name)
        files.append(ArchiveFile((prefix/name).as_posix(),item['sha256'],item['bytes'],pq.ParquetFile(path).metadata.num_rows))
    actual={p.relative_to(target.parent).as_posix() for p in target.parent.rglob('*.parquet')}
    if actual!=names or sum(f.rows for f in files)!=document['rows']:raise ValueError('archive_inventory')
    files.sort(key=lambda f:f.relative)
    marker_hash = hashlib.sha256(marker_bytes).hexdigest()
    return Archive(stable_id('committed-archive-v1',marker_hash,[(f.relative,f.sha256,f.size) for f in files]),tuple(files),document['rows'],'committed_manifest_verified')


def _json(value, *, assume_utc):
    if isinstance(value, datetime):
        # The committed producer sets spark.sql.session.timeZone to UTC.
        if assume_utc and value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.isoformat()
    raise ValueError('archive_column_type')


class ArchiveReader:
    """One sequential decoder per attempt; restart skips whole row groups.

    The source mount must be read-only. Each file is hashed before traversal and
    on completion; inode/size/mtime/ctime are checked around every chunk and
    before its fenced commit, detecting replacements and in-place mutations.
    """
    def __init__(self, settings, entry, archive):
        self.settings,self.entry,self.archive=settings,entry,archive
        self.stream=None
        self.iterator=None
        self.position=None
        self.file=None
        self.path=None
        self.signature=None

    @staticmethod
    def fingerprint(stat):
        return (stat.st_dev,stat.st_ino,stat.st_size,stat.st_mtime_ns,stat.st_ctime_ns)

    def verify(self):
        if self.stream is not None:
            import os
            path=contained(self.settings.import_roots[self.entry.root],self.file.relative)
            if (self.fingerprint(path.stat()) != self.signature
                    or self.fingerprint(os.fstat(self.stream.fileno())) != self.signature):
                raise ValueError('archive_content_changed')

    def close(self):
        if self.stream is not None:
            self.stream.close()
            self.stream=None
        self.iterator=None

    def open(self,file,offset,limit):
        import pyarrow.parquet as pq
        self.close()
        self.file=file
        self.path=contained(self.settings.import_roots[self.entry.root],file.relative)
        self.signature=self.fingerprint(self.path.stat())
        self.stream=self.path.open('rb')
        if self.signature[2]!=file.size or hashlib.file_digest(self.stream,'sha256').hexdigest()!=file.sha256:
            raise ValueError('archive_content_changed')
        self.verify()
        self.stream.seek(0)
        parquet=pq.ParquetFile(self.stream)
        skipped=0;groups=[]
        for group in range(parquet.metadata.num_row_groups):
            count=parquet.metadata.row_group(group).num_rows
            if skipped+count <= offset:
                skipped+=count
            else:
                groups=list(range(group,parquet.metadata.num_row_groups))
                break
        def rows():
            number=skipped
            for batch in parquet.iter_batches(batch_size=limit,row_groups=groups):
                for row in batch.to_pylist(maps_as_pydicts='strict'):
                    if number>=offset:yield number,row
                    number+=1
        self.iterator=iter(rows())

    def read(self,cursor,limit):
        start=0
        for file in self.archive.files:
            if cursor < start+file.rows:break
            start+=file.rows
        else:
            return []
        if self.position != cursor or self.file != file or self.iterator is None:
            self.open(file,cursor-start,limit)
        self.verify()
        json_datetime=partial(_json,assume_utc=self.entry.format=='committed')
        result=[]
        from itertools import islice
        for number,row in islice(self.iterator,limit):
            if isinstance(row.get('_pipeline'), str):
                try:
                    row['_pipeline'] = json.loads(row['_pipeline'])
                except ValueError:
                    pass  # Shared validation quarantines invalid source metadata.
            source_analysis = None
            if isinstance(row.get('llm_analysis'), str):
                try:
                    analysis = decode_analysis_json(row['llm_analysis'])
                except ValueError:
                    pass  # Keep invalid or over-limit optional output as text.
                else:
                    if isinstance(analysis, dict):
                        # Preserve the projection wire and keep the original for evidence.
                        source_analysis = row['llm_analysis']
                        row['llm_analysis'] = analysis
            wire=json.dumps(row,ensure_ascii=False,separators=(',',':'),allow_nan=False,default=json_datetime).encode()
            result.append((file,number,wire,json.loads(wire),source_analysis))
        self.position=cursor+len(result)
        self.verify()
        if self.position==start+file.rows:
            self.stream.seek(0)
            if hashlib.file_digest(self.stream,'sha256').hexdigest()!=file.sha256:
                raise ValueError('archive_content_changed')
            self.verify()
        return result


def read_chunk(settings,entry,archive,cursor,limit,reader=None):
    if reader is not None:return reader.read(cursor,limit)
    reader=ArchiveReader(settings,entry,archive)
    try:return reader.read(cursor,limit)
    finally:reader.close()


async def _locked(session,context,ident):
    # Different jobs importing one catalog serialize checkpoints, not only leases.
    await session.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(ident,27))))
    prior = (await session.execute(select(import_manifests).where(import_manifests.c.id==ident).with_for_update())).mappings().one_or_none()
    # Keep the heartbeat free to renew while this attempt waits for the catalog.
    await context.lock_effect(session)
    await context.store.authorize_effect(session, context.lease)
    return prior


async def _run_import(context,payload,settings,readers):
    entry=settings.import_catalog.get(payload.catalog_id)
    if entry is None or catalog_hash(settings,entry)!=payload.config_hash:raise ValueError('archive_catalog_changed')
    ident=stable_id('archive-manifest-v1',payload.catalog_id,payload.config_hash)
    factory=context.store.factory
    try:
        archive=await asyncio.to_thread(inspect_archive,settings,entry)
    except (OSError,ValueError,TypeError,KeyError):
        async with factory() as session,session.begin():
            prior=await _locked(session,context,ident)
            coverage={**(prior['coverage'] if prior else {}),'catalog_id':payload.catalog_id,'partial':True,'error_code':'archive_unavailable','complete_through':None}
            await session.execute(insert(import_manifests).values(id=ident,path_id=payload.catalog_id,file_hash='',status='failed',coverage=coverage)
                .on_conflict_do_update(index_elements=['id'],set_={'status':'failed','coverage':coverage,'updated_at':func.now()}))
        raise
    async with factory() as session,session.begin():
        prior=await _locked(session,context,ident)
        if prior and prior['file_hash'] and prior['file_hash']!=archive.identity:
            await session.execute(update(import_manifests).where(import_manifests.c.id==ident).values(status='failed',coverage={**prior['coverage'],'partial':True,'complete_through':None,'error_code':'archive_content_changed'},updated_at=func.now()))
            mismatch=True
        else:
            mismatch=False
            coverage = prior['coverage'] if prior else {}
            # Older attempts could bind the hash but leave placeholder coverage at row zero.
            if not prior or not prior['file_hash'] or (
                prior['row_cursor'] == 0 and not {'received_at', 'quarantined'} <= coverage.keys()
            ):
                coverage = {
                    'catalog_id': payload.catalog_id, 'certification': archive.certification,
                    'rows_total': archive.rows, 'quarantined': 0, 'earliest': None, 'latest': None,
                    'complete_through': None, 'complete_through_scope': 'catalog_files_only',
                    'received_at': datetime.now(timezone.utc).isoformat(), 'partial': True, 'error_code': None,
                }
            await session.execute(insert(import_manifests).values(id=ident,path_id=payload.catalog_id,file_hash=archive.identity,status='running',coverage=coverage)
                .on_conflict_do_update(index_elements=['id'],set_={'file_hash':archive.identity,'status':'running','coverage':coverage,'updated_at':func.now()}))
    if mismatch:raise ValueError('archive_content_changed')
    reader=ArchiveReader(settings,entry,archive)
    readers.append(reader)
    while True:
        await context.checkpoint()
        async with factory() as session:
            cursor=await session.scalar(select(import_manifests.c.row_cursor).where(import_manifests.c.id==ident))
        try:
            chunk=await asyncio.to_thread(read_chunk,settings,entry,archive,cursor,settings.import_chunk_rows,reader)
        except (OSError,ValueError,TypeError):
            async with factory() as session,session.begin():
                prior=await _locked(session,context,ident)
                await session.execute(update(import_manifests).where(import_manifests.c.id==ident).values(status='failed',coverage={**prior['coverage'],'partial':True,'complete_through':None,'error_code':'archive_read_failed'},updated_at=func.now()))
            raise
        async with factory() as session,session.begin():
            prior=await _locked(session,context,ident)
            if prior['file_hash']!=archive.identity:raise ValueError('archive_content_changed')
            if prior['row_cursor']!=cursor:continue
            reader.verify()
            coverage=dict(prior['coverage']);coverage['error_code']=None
            repo=ArticleRepository(session)
            for file,number,wire,row,source_analysis in chunk:
                provenance={'format':entry.format,'kind':entry.kind,'file_sha256':file.sha256,'row':number,'archive_identity':archive.identity,'source_pipeline':row.get('_pipeline') if isinstance(row.get('_pipeline'),dict) else None}
                result = await repo.project(
                    wire, ImportTransport(file.sha256, number, entry.kind, provenance),
                    received_at=datetime.fromisoformat(coverage['received_at']),
                    origin='import', import_kind=entry.kind, import_analysis_source=source_analysis,
                )
                coverage['quarantined']+=int(result.quarantined)
                clock=timestamp(row.get('scraped_at'),'scraped_at',[])
                if clock:
                    value=clock.isoformat()
                    coverage['earliest']=min(coverage['earliest'] or value,value)
                    coverage['latest']=max(coverage['latest'] or value,value)
                else:coverage['missing_clocks']=True
            cursor+=len(chunk)
            if not chunk and cursor!=archive.rows:raise ValueError('archive_short_read')
            done=cursor==archive.rows
            coverage['partial']=not done or bool(coverage['quarantined']) or coverage.get('missing_clocks',False)
            coverage['complete_through']=coverage['latest'] if not coverage['partial'] else None
            await session.execute(update(import_manifests).where(import_manifests.c.id==ident).values(row_cursor=cursor,status='completed' if done else 'running',coverage=coverage,updated_at=func.now()))
            await session.execute(update(jobs).where(jobs.c.id==context.lease.id).values(progress={'rows':cursor,'total':archive.rows,'partial':coverage['partial']},result={'manifest_id':ident},updated_at=func.now()))
            # The heartbeat cannot renew our locked job row during projection.
            # Roll back the receipts and checkpoint together if its lease elapsed.
            await context.lock_effect(session)
            reader.verify()
        if done:return None


async def run_import(context,payload,settings):
    readers=[]
    try:
        return await _run_import(context,payload,settings,readers)
    except Exception:
        ident=stable_id('archive-manifest-v1',payload.catalog_id,payload.config_hash)
        try:
            async with context.store.factory() as session,session.begin():
                prior=await _locked(session,context,ident)
                if prior is not None:
                    coverage={**prior['coverage'],'partial':True,'complete_through':None,
                        'error_code':prior['coverage'].get('error_code') or 'import_interrupted'}
                    await session.execute(update(import_manifests).where(import_manifests.c.id==ident)
                        .values(status='failed',coverage=coverage,updated_at=func.now()))
        except Exception:
            # Lost/cancelled leases or storage outages cannot publish a new state.
            pass
        raise
    finally:
        for reader in readers:reader.close()


def import_handler(settings):
    async def run(context,payload):return await run_import(context,payload,settings)
    return HandlerSpec(JobKind.IMPORT,ImportPayload,run,RetryPolicy.SAFE_REPEAT,3)
