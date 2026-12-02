"""Frozen replay preview lifecycle and per-item at-least-once delivery evidence."""
import asyncio
from datetime import datetime,timedelta
from typing import Literal
from uuid import uuid4
from pydantic import BaseModel,ConfigDict,Field,model_validator,field_validator
from sqlalchemy import Table,Column,Text,DateTime,select,update,func
from sqlalchemy.dialects.postgresql import JSONB
from app.api.problems import Problem
from app.auth.audit import record_audit
from app.auth.permissions import Principal
from app.domain.action_preview import digest,sign,verify,canonical
from app.domain.identity import stable_id
from app.domain.normalization import decode
from app.jobs.handlers import HandlerSpec,JobKind,RetryPolicy
from app.jobs.store import jobs,fence,public
from app.jobs.worker import LeaseLost,JobCancelled
from app.models.articles import metadata,ingest_receipts

job_items=Table('job_items',metadata,
    Column('job_id',Text,primary_key=True),Column('item_id',Text,primary_key=True),Column('input_ref',Text,nullable=False),
    Column('state',Text,nullable=False),Column('outcome',JSONB,nullable=False),
    Column('payload_checksum',Text),Column('source_checksum',Text),Column('replay_id',Text),
    Column('created_at',DateTime(timezone=True)),Column('updated_at',DateTime(timezone=True)))
REASONS=Literal['investigation','recovery','model_validation']
ARTICLE_FIELDS=('title','author','text','summary','url','source','published_at','scraped_at','url_hash','fingerprint')


class ReplayQuery(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True)
    receipt_ids:list[str] | None=Field(default=None,min_length=1,max_length=1000)
    received_from:datetime | None=Field(default=None,strict=False)
    received_to:datetime | None=Field(default=None,strict=False)
    sources:list[str]=Field(default_factory=list,max_length=32)
    origin:Literal['raw','enriched']='raw'

    @field_validator('received_from','received_to',mode='before')
    @classmethod
    def timestamp_type(cls,value):
        if value is not None and not isinstance(value,(str,datetime)):
            raise ValueError('Timestamp must be an ISO datetime')
        return value

    @model_validator(mode='after')
    def bounded(self):
        if self.receipt_ids is not None:
            if self.received_from or self.received_to or self.sources or len(set(self.receipt_ids))!=len(self.receipt_ids) or any(not 1<=len(v)<=128 for v in self.receipt_ids):
                raise ValueError('Invalid explicit receipt selection')
        elif (self.received_from is None or self.received_to is None or self.received_from.tzinfo is None or self.received_to.tzinfo is None
              or not timedelta(0)<self.received_to-self.received_from<=timedelta(days=31)):
            raise ValueError('Replay requires explicit receipts or an aware window of at most 31 days')
        if any(not 1<=len(v)<=256 for v in self.sources):
            raise ValueError('Invalid source')
        return self

    def fingerprint(self):
        value=self.model_dump(mode='json')
        if value['receipt_ids']:value['receipt_ids']=sorted(value['receipt_ids'])
        value['sources']=sorted(value['sources'])
        return digest(value)


class PreviewRequest(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True)
    query:ReplayQuery
    rate_per_second:int=Field(default=10,ge=1,le=100)


class ReplayPayload(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True)
    query_digest:str=Field(pattern='^[a-f0-9]{64}$')
    selection_digest:str=Field(pattern='^[a-f0-9]{64}$')
    count:int=Field(ge=1,le=1000)
    expires_at:str
    rate_per_second:int=Field(ge=1,le=100)
    reason_policy:Literal['reason-code-v1']='reason-code-v1'
    reason:REASONS | None=None


class ConfirmRequest(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True)
    preview_id:str=Field(min_length=1,max_length=64)
    preview_token:str=Field(min_length=1,max_length=4096)
    query:ReplayQuery
    confirm:Literal[True]
    reason:REASONS

    @field_validator('confirm',mode='before')
    @classmethod
    def explicit_boolean(cls,value):
        if value is not True:raise ValueError('Explicit confirmation required')
        return value


def binding(id,actor,payload):
    return {'action':'article-replay-v1','principal':actor.id,'preview_id':id,**payload.model_dump(exclude={'reason'})}


def selection(items):
    return digest([[i['item_id'],i['input_ref'],i['payload_checksum'],i['source_checksum'],i['replay_id']] for i in items])


def article_payload(value,replay_id,replay_of):
    decode(canonical(value))
    meta={key:None for key in ('event_id','cluster_generation','topic','partition','offset','revision_id','processing_id','model_versions','checkpoint_generation','batch_id')}
    meta.update(schema_version=1,replay_id=replay_id,replay_of=replay_of)
    result={**{k:value[k] for k in ARTICLE_FIELDS if k in value},'_pipeline':meta}
    decode(canonical(result))
    return result


async def materialize(store,actor,spec,key,request_id,settings):
    import hashlib
    async with store.factory() as session,session.begin():
        await store._actor(session,actor,'operate')
        await session.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(actor.id+':'+key,26))))
        prior=(await session.execute(select(jobs).where(jobs.c.owner_id==actor.id,jobs.c.idempotency_hash==hashlib.sha256(key.encode()).hexdigest()))).mappings().one_or_none()
        if prior:
            if prior['kind']!='replay' or prior['payload']['query_digest']!=spec.query.fingerprint() or prior['payload']['rate_per_second']!=spec.rate_per_second:
                raise Problem(409,'job_idempotency_conflict','Idempotency key already used for another specification')
            id=prior['id'];payload=ReplayPayload.model_validate(prior['payload'])
        else:
            stmt=select(ingest_receipts).where(ingest_receipts.c.origin==spec.query.origin)
            if spec.query.receipt_ids is not None:
                stmt=stmt.where(ingest_receipts.c.id.in_(spec.query.receipt_ids))
            else:
                stmt=stmt.where(ingest_receipts.c.received_at>=spec.query.received_from,ingest_receipts.c.received_at<spec.query.received_to)
                if spec.query.sources:stmt=stmt.where(ingest_receipts.c.payload_json['source'].astext.in_(spec.query.sources))
            receipts=(await session.execute(stmt.order_by(ingest_receipts.c.id).limit(settings.replay_max+1))).mappings().all()
            ids=sorted(spec.query.receipt_ids) if spec.query.receipt_ids else [r['id'] for r in receipts]
            if len(ids)>settings.replay_max or len(receipts)>settings.replay_max:
                raise Problem(422,'replay_limit','Selection exceeds replay maximum; narrow the query')
            if not ids:raise Problem(422,'replay_empty','No receipts selected')
            id=uuid4().hex
            by_id={r['id']:r for r in receipts}
            items=[]
            for receipt_id in ids:
                source=by_id.get(receipt_id)
                value=source['payload_json'] if source else None
                items.append({'job_id':id,'item_id':receipt_id,'input_ref':receipt_id,'payload_checksum':digest(value) if value else None,
                    'source_checksum':source['payload_hash'] if source else None,'replay_id':stable_id('replay-item-v1',id,receipt_id),
                    'state':'queued','outcome':{}})
            now=await session.scalar(select(func.clock_timestamp()))
            payload=ReplayPayload(query_digest=spec.query.fingerprint(),selection_digest=selection(items),count=len(items),
                expires_at=(now+timedelta(minutes=5)).isoformat(),rate_per_second=spec.rate_per_second)
            # Enqueue + demote + freeze occur in one transaction: no worker sees queued intent.
            row=await store.enqueue(actor,JobKind.REPLAY,payload.model_dump(),idempotency_key=key,request_id=request_id,session=session)
            actual_id=row['id']
            if actual_id!=id:
                items=[{**i,'job_id':actual_id,'replay_id':stable_id('replay-item-v1',actual_id,i['item_id'])} for i in items]
                id=actual_id;payload=payload.model_copy(update={'selection_digest':selection(items)})
            await session.execute(update(jobs).where(jobs.c.id==id).values(state='preview',payload=payload.model_dump(),payload_hash=digest(payload.model_dump())))
            await session.execute(job_items.insert(),items)
            await record_audit(session,actor_id=actor.id,action='replay.preview',target=id,request_id=request_id,reason='selection_preview',after={'count':len(items),'state':'preview'})
        items=(await session.execute(select(job_items).where(job_items.c.job_id==id).order_by(job_items.c.item_id))).mappings().all()
        now=await session.scalar(select(func.clock_timestamp()))
        return {'request_id':request_id,'preview_id':id,'preview_token':sign(binding(id,actor,payload),settings.session_secret.get_secret_value()),
            'count':payload.count,'retained_count':sum(i['payload_checksum'] is not None for i in items),
            'unavailable_count':sum(i['payload_checksum'] is None for i in items),'examples':[{'receipt_id':i['input_ref'],'retained':i['payload_checksum'] is not None} for i in items[:5]],
            'limits':{'max_selection':settings.replay_max,'rate_per_second':payload.rate_per_second,'preview_ttl_seconds':300},
            'expires_at':payload.expires_at,'expired':datetime.fromisoformat(payload.expires_at)<=now,'state':prior['state'] if prior else 'preview'}


async def confirm(store,actor,spec,request_id,settings):
    async with store.factory() as session,session.begin():
        row=await store._owned(session,actor,spec.preview_id)
        await store._actor(session,actor,'operate')
        if row['kind']!='replay':raise Problem(409,'replay_preview_invalid','Replay preview required')
        payload=ReplayPayload.model_validate(row['payload'])
        verify(spec.preview_token,binding(row['id'],actor,payload),settings.session_secret.get_secret_value())
        now=await session.scalar(select(func.clock_timestamp()))
        if payload.query_digest!=spec.query.fingerprint() or datetime.fromisoformat(payload.expires_at)<=now:
            raise Problem(409,'replay_preview_expired','Preview expired or query changed; create a new preview')
        items=(await session.execute(select(job_items).where(job_items.c.job_id==row['id']).order_by(job_items.c.item_id))).mappings().all()
        if len(items)!=payload.count or selection(items)!=payload.selection_digest:
            raise Problem(409,'replay_selection_changed','Frozen selection changed')
        if row['state']=='preview':
            payload=payload.model_copy(update={'reason':spec.reason})
            row=(await session.execute(update(jobs).where(jobs.c.id==row['id'],jobs.c.state=='preview').values(state='queued',payload=payload.model_dump(),payload_hash=digest(payload.model_dump()),updated_at=now).returning(*(c.label(c.key) for c in jobs.c)))).mappings().one()
            await record_audit(session,actor_id=actor.id,action='replay.confirm',target=row['id'],request_id=request_id,reason=spec.reason,after={'count':len(items),'state':'queued'})
        elif row['state']=='cancelled' or payload.reason!=spec.reason:
            raise Problem(409,'replay_confirmation_conflict','Preview cancelled or confirmation changed')
        return public(row)


class KafkaPublisher:
    def __init__(self,settings):
        from confluent_kafka import Producer
        self.producer=Producer({'bootstrap.servers':settings.kafka_bootstrap_servers,'acks':'all','enable.idempotence':True,'message.timeout.ms':10000})
        self.topic=settings.raw_topic

    async def send(self,payload,key):
        def publish():
            outcomes=[]
            self.producer.produce(self.topic,key=key,value=canonical(payload),on_delivery=lambda error,message:outcomes.append(error))
            pending=self.producer.flush(12)
            return 'acknowledged' if not pending and outcomes and outcomes[0] is None else 'uncertain'
        # A cancellation joins the active producer before confirming quiescence.
        task=asyncio.create_task(asyncio.to_thread(publish))
        try:return await asyncio.shield(task)
        except asyncio.CancelledError:
            await task
            raise


async def _run_replay(context,payload,settings,publisher=None):
    if payload.reason is None:raise Problem(409,'replay_unconfirmed','Confirmation required')
    publisher=publisher or KafkaPublisher(settings)
    async with context.store.factory() as session:
        items=(await session.execute(select(job_items).where(job_items.c.job_id==context.lease.id).order_by(job_items.c.item_id))).mappings().all()
    if len(items)!=payload.count or selection(items)!=payload.selection_digest:raise Problem(409,'replay_selection_changed','Frozen selection changed')
    for item in items:
        if item['state'] in ('succeeded','failed'):continue
        await context.checkpoint()
        async with context.store.factory() as session,session.begin():
            await context.lock_effect(session)
            row=(await session.execute(select(jobs.c.owner_id).where(*fence(context.lease)))).one()
            await context.store._actor(session,Principal(row[0],'','operator'),'operate')
            source=(await session.execute(select(ingest_receipts).where(ingest_receipts.c.id==item['input_ref']))).mappings().one_or_none()
            value=source['payload_json'] if source else None
            valid=bool(value and item['payload_checksum'] and source['payload_hash']==item['source_checksum'] and digest(value)==item['payload_checksum'])
            try:
                if valid:wire=article_payload(value,item['replay_id'],item['input_ref'])
            except Exception:
                # Validation errors are unavailable inputs; no private exception is stored.
                valid=False
            evidence=dict(item['outcome'])
            if not valid:
                evidence.update(status='unavailable',unavailable=True)
                await session.execute(update(job_items).where(job_items.c.job_id==context.lease.id,job_items.c.item_id==item['item_id']).values(state='failed',outcome=evidence,updated_at=func.clock_timestamp()))
                continue
            evidence.update(status='uncertain',send_attempts=evidence.get('send_attempts',0)+1,uncertain=evidence.get('uncertain',0)+1)
            await session.execute(update(job_items).where(job_items.c.job_id==context.lease.id,job_items.c.item_id==item['item_id']).values(state='running',outcome=evidence,updated_at=func.clock_timestamp()))
            await record_audit(session,actor_id=None,action='replay.send_intent',target=context.lease.id,request_id='replay-worker',after={'status':'uncertain'})
        # Persist uncertainty BEFORE the irreversible send. A lease cannot unsend.
        try:status=await publisher.send(wire,item['replay_id'])
        except asyncio.CancelledError:raise
        except Exception:status='uncertain'
        async with context.store.factory() as session,session.begin():
            await session.execute(select(jobs.c.id).where(jobs.c.id==context.lease.id).with_for_update())
            if await session.scalar(select(jobs.c.id).where(*fence(context.lease))) is None:raise LeaseLost()
            evidence['status']=status
            if status=='acknowledged':
                evidence['acknowledged']=evidence.get('acknowledged',0)+1
                evidence['uncertain']-=1
            await session.execute(update(job_items).where(job_items.c.job_id==context.lease.id,job_items.c.item_id==item['item_id']).values(state='succeeded' if status=='acknowledged' else 'running',outcome=evidence,updated_at=func.clock_timestamp()))
            await record_audit(session,actor_id=None,action='replay.delivery',target=context.lease.id,request_id='replay-worker',after={'status':status})
        if status!='acknowledged':raise RuntimeError('replay_acknowledgement_uncertain')
        await asyncio.sleep(1/payload.rate_per_second)


async def run_replay(context,payload,settings,publisher=None):
    try:
        return await _run_replay(context,payload,settings,publisher)
    except asyncio.CancelledError:
        # KafkaPublisher joins its in-flight thread before unwinding; unsent work stays queued.
        raise JobCancelled() from None


def replay_handler(settings,factory):
    async def run(context,payload):return await run_replay(context,payload,settings)
    return HandlerSpec(JobKind.REPLAY,ReplayPayload,run,RetryPolicy.OPERATOR_ONLY,1)
