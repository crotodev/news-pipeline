"""Allowlisted local artifacts. Reservations charge worst-case bytes before writing.

Only succeeded jobs expose prepared artifacts. An advisory lock serializes quota
accounting, while active lease epochs fence reservation and prepared metadata.
"""
import hashlib
import os
import re
from datetime import timedelta
from pathlib import Path
from uuid import uuid5,NAMESPACE_URL
from sqlalchemy import Table,Column,Text,BigInteger,DateTime,select,func,delete,update
from sqlalchemy.dialects.postgresql import JSONB
from app.models.articles import metadata
from app.jobs.handlers import JobKind
from app.jobs.store import jobs,fence
from app.jobs.worker import LeaseLost,JobCancelled
from app.api.problems import Problem

artifacts=Table('artifacts',metadata,Column('id',Text,primary_key=True),Column('job_id',Text),
    Column('owner_id',Text),Column('path_key',Text),Column('checksum',Text),Column('byte_count',BigInteger),
    Column('expires_at',DateTime(timezone=True)),Column('metadata',JSONB),
    Column('created_at',DateTime(timezone=True)),Column('updated_at',DateTime(timezone=True)))


def contained(root,key):
    if not isinstance(key,str) or not re.fullmatch(r'[a-f0-9]{32}(?:\.[a-z0-9]+){1,3}',key):
        raise ValueError('Invalid artifact key')
    base=Path(root).resolve(strict=True)
    path=base/key
    if path.is_symlink() or path.resolve().parent!=base:
        raise ValueError('Artifact path escapes root')
    return path


def artifact_id(job_id):
    return uuid5(NAMESPACE_URL, 'analytics-artifact:' + job_id).hex


def artifact_extension(kind, payload):
    if kind == JobKind.REPORT:
        return 'json'
    if kind == JobKind.EXPORT and isinstance(payload, dict):
        extension = payload.get('format')
        if extension in ('csv', 'jsonl', 'parquet'):
            return extension
    raise ValueError('Artifact job has no owned format')


def owned_paths(root, row, extension):
    """Resolve every reserved path before the caller performs any file effect."""
    ident = artifact_id(row['job_id'])
    final_key = f'{ident}.{extension}'
    if row['id'] != ident or row['path_key'] != final_key:
        raise ValueError('Artifact identity does not own its final path')
    final = contained(root, final_key)
    metadata = row['metadata']
    if metadata.get('state') == 'reserved':
        epoch = metadata.get('epoch')
        if type(epoch) is not int or epoch < 1 or metadata.get('temporary_key') != f'{ident}.{epoch}.tmp':
            raise ValueError('Artifact reservation does not own its temporary path')
        return final, contained(root, metadata['temporary_key'])
    if metadata.get('state') != 'prepared' or 'temporary_key' in metadata:
        raise ValueError('Artifact metadata does not describe owned files')
    return (final,)


def checksum(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


class BoundedFile:
    """A synchronous sink that refuses a write before exceeding its reservation."""
    def __init__(self,raw,limit):self.raw,self.limit=raw,limit
    @property
    def closed(self):return self.raw.closed
    def writable(self):return True
    def write(self,data):
        if self.raw.tell()+len(data)>self.limit:raise Problem(429,'artifact_size','Export exceeds byte limit')
        return self.raw.write(data)
    def tell(self):return self.raw.tell()
    def flush(self):return self.raw.flush()
    def fileno(self):return self.raw.fileno()


class ArtifactStorage:
    def __init__(self,settings,factory):
        self.settings,self.factory=settings,factory

    def root(self):
        if not self.settings.artifact_root or not Path(self.settings.artifact_root).is_absolute():
            raise Problem(503,'artifacts_unavailable','Configure an absolute local artifact root')
        root=Path(self.settings.artifact_root)
        if root.is_symlink():raise Problem(503,'artifacts_unavailable','Artifact root must be a real directory')
        root.mkdir(parents=True,exist_ok=True)
        return root.resolve(strict=True)

    async def locked_job(self,session,context):
        # Lock first, then re-evaluate the DB clock after any wait.
        await session.execute(select(jobs.c.id).where(jobs.c.id==context.lease.id).with_for_update())
        row=(await session.execute(select(jobs.c.owner_id,jobs.c.cancel_requested).where(*fence(context.lease)))).one_or_none()
        if row is None:raise LeaseLost()
        if row.cancel_requested:raise JobCancelled()
        return row.owner_id

    async def reserve(self,context,extension):
        if extension != artifact_extension(context.lease.kind, context.lease.payload):
            raise ValueError('Artifact extension does not match its job')
        root=self.root();ident=artifact_id(context.lease.id)
        key=ident+'.'+extension
        async with self.factory() as session,session.begin():
            await session.execute(select(func.pg_advisory_xact_lock(220022)))
            owner=await self.locked_job(session,context)
            old=(await session.execute(select(artifacts).where(artifacts.c.id==ident).with_for_update())).mappings().one_or_none()
            if old is not None:
                state = old['metadata'].get('state')
                if state == 'expired' or (state == 'prepared' and old['expires_at'] <= await session.scalar(select(func.clock_timestamp()))):
                    raise Problem(410, 'artifact_expired', 'Artifact has expired; create a new job')
                paths = owned_paths(root, old, extension)
                if state == 'prepared':
                    path, = paths
                    if path.exists() and checksum(path)==old['checksum']:
                        return ident,path,None,dict(old['metadata'])
                    raise Problem(503,'artifact_integrity','Stored artifact integrity unavailable')
                for path in paths:
                    path.unlink(missing_ok=True)
                await session.execute(delete(artifacts).where(artifacts.c.id==ident))
            total=await session.scalar(select(func.coalesce(func.sum(artifacts.c.byte_count),0)).where(artifacts.c.metadata["state"].as_string()!="expired"))
            own=await session.scalar(select(func.coalesce(func.sum(artifacts.c.byte_count),0)).where(artifacts.c.owner_id==owner,artifacts.c.metadata["state"].as_string()!="expired"))
            size=self.settings.export_max_bytes
            if total+size>self.settings.artifact_total_quota_bytes or own+size>self.settings.artifact_owner_quota_bytes:
                raise Problem(429,'artifact_quota','Artifact quota reached')
            if __import__('shutil').disk_usage(root).free<size:
                raise Problem(429,'artifact_disk','Insufficient artifact disk space')
            temporary=ident+'.'+str(context.lease.epoch)+'.tmp'
            await session.execute(artifacts.insert().values(id=ident,job_id=context.lease.id,owner_id=owner,
                path_key=key,checksum='',byte_count=size,expires_at=func.clock_timestamp()+timedelta(days=self.settings.retention_artifact_days),
                metadata={'state':'reserved','epoch':context.lease.epoch,'temporary_key':temporary}))
        return ident,contained(root,key),contained(root,temporary),None

    async def prepare(self,context,ident,path,temporary,manifest):
        size=temporary.stat().st_size
        if size>self.settings.export_max_bytes:raise Problem(429,'artifact_size','Export exceeds byte limit')
        digest=checksum(temporary)
        async with self.factory() as session,session.begin():
            await self.locked_job(session,context)
            # Atomic rename only after joining all writes; metadata remains invisible
            # to download until Worker.complete associates this artifact with success.
            os.replace(temporary,path)
            await session.execute(update(artifacts).where(artifacts.c.id==ident,
                artifacts.c.metadata['epoch'].as_integer()==context.lease.epoch).values(
                checksum=digest,byte_count=size,metadata={**manifest,'state':'prepared','epoch':context.lease.epoch,'checksum':digest},updated_at=func.clock_timestamp()))
        return ident

    async def discard(self,context,ident,path,temporary):
        # Delete only this attempt's reservation. A recovered epoch owns its files.
        async with self.factory() as session,session.begin():
            await session.execute(select(jobs.c.id).where(jobs.c.id==context.lease.id).with_for_update())
            row=(await session.execute(delete(artifacts).where(artifacts.c.id==ident,
                artifacts.c.metadata['epoch'].as_integer()==context.lease.epoch,
                artifacts.c.metadata['state'].as_string()=='reserved').returning(artifacts.c.id))).first()
            if row:
                temporary.unlink(missing_ok=True);path.unlink(missing_ok=True)

    async def owned(self,actor,ident):
        async with self.factory() as session:
            row=(await session.execute(select(artifacts).join(jobs,jobs.c.artifact_id==artifacts.c.id)
                .where(artifacts.c.id==ident,artifacts.c.owner_id==actor.id,jobs.c.owner_id==actor.id,
                    jobs.c.state=='succeeded'))).mappings().one_or_none()
            if row is None:raise Problem(404,'resource_not_found','Resource not found')
            expired=await session.scalar(select(artifacts.c.expires_at<=func.clock_timestamp()).where(artifacts.c.id==ident))
            if expired or row['metadata'].get('state')=='expired':raise Problem(410,'artifact_expired','Artifact has expired')
            item=dict(row)
        path=contained(self.root(),item['path_key'])
        if not path.exists() or path.stat().st_size!=item['byte_count'] or checksum(path)!=item['checksum']:
            raise Problem(503,'artifact_integrity','Stored artifact integrity unavailable')
        return item,path

    async def purge(self):
        """Periodic cleanup obeys locked effective policy; TTL only denies downloads."""
        from app.jobs.retention import expire_artifacts, effective_policy
        from app.auth.audit import record_audit
        async with self.factory() as session,session.begin():
            policy, version = await effective_policy(session, self.settings, lock=True)
            if not policy.artifacts:
                return 0
            await session.execute(select(func.pg_advisory_xact_lock(220022)))
            count=await expire_artifacts(session,self.root(),policy.chunk_rows)
            if count:
                await record_audit(session,actor_id=None,action='retention.expire_artifacts',target='artifacts',
                    request_id='operator-purge',after={'expired':count,'policy_version':version})
            return count
