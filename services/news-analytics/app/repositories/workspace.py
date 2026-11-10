"""Owned workspace persistence; caller commits data and redacted audit together."""
from datetime import datetime, timezone
from uuid import uuid4
import hashlib
import json
from sqlalchemy import select,update,delete,and_,or_,func,cast,Text,tuple_
from app.models.access import saved_views,dashboards,dashboard_revisions,annotations
from app.models.operations import crawl_runs
from app.alerts.tables import incidents
from app.auth.permissions import ownership_clause,enforce_permission
from app.auth.audit import record_audit
from app.api.problems import Problem
from app.queries.articles import article_detail
from app.queries.cursors import CursorCodec, InvalidCursor

TABLES={'views':saved_views,'dashboards':dashboards,'annotations':annotations}

class WorkspaceRepository:
    def __init__(self,session,principal,request_id,settings):
        self.session,self.principal,self.request_id,self.settings=session,principal,request_id,settings

    def readable(self,kind):
        table=TABLES[kind]
        clause=ownership_clause(table,self.principal)
        if kind=='dashboards':
            clause=and_(clause,or_(table.c.owner_id==self.principal.id,table.c.published_revision_id.is_not(None)))
        return clause

    async def get(self,kind,id,*,write=False,lock=False):
        table=TABLES[kind]
        enforce_permission(self.principal,'analyze' if write else 'read')
        statement=select(table).where(table.c.id==id,ownership_clause(table,self.principal,write=True) if write else self.readable(kind))
        if lock: statement=statement.with_for_update()
        row=(await self.session.execute(statement)).mappings().one_or_none()
        if row is None: raise Problem(404,'resource_not_found','Resource not found')
        return row

    async def present(self,kind,row):
        if kind!='dashboards': return dict(row)
        own=row['owner_id']==self.principal.id
        statement=select(dashboard_revisions).where(dashboard_revisions.c.dashboard_id==row['id'])
        if own: statement=statement.order_by(dashboard_revisions.c.spec['version'].as_integer().desc(),dashboard_revisions.c.id.desc()).limit(1)
        else: statement=statement.where(dashboard_revisions.c.id==row['published_revision_id'])
        revision=(await self.session.execute(statement)).mappings().one()
        return {**row,'title':row['title'] if own else revision['spec']['title'],'document':revision['spec']['document'],'draft_revision_id':revision['id'],'document_state':'draft' if own else 'published'}

    async def snapshot(self,statement):
        scoped=statement.subquery('workspace_scope')
        row=(await self.session.execute(select(
            cast(func.pg_current_snapshot(),Text),
            select(func.max(scoped.c.updated_at)).scalar_subquery(),
        ))).one()
        # PostgreSQL visibility detects deletes and late commits, including old timestamps.
        return hashlib.sha256(row[0].encode()).hexdigest(),row[1]

    async def page(self,statement,table,limit,cursor,scope,*,column=None,sort='-created_at',present=None):
        enforce_permission(self.principal,'read')
        codec=CursorCodec(self.settings.session_secret.get_secret_value(),self.settings.cursor_ttl_seconds)
        digest=hashlib.sha256(json.dumps({'workspace':scope,'principal':self.principal.id,'role':self.principal.role,'limit':limit},sort_keys=True,separators=(',',':')).encode()).hexdigest()
        column=table.c.created_at if column is None else column
        try:
            state=codec.decode(cursor,filter_hash=digest,sort=sort) if cursor else None
            if state:
                value,identity=state['last']
                if sort=='-revision_version':
                    if type(value) is not int or value<1: raise InvalidCursor('Invalid revision ordering')
                else:
                    value=datetime.fromisoformat(value)
                    if value.tzinfo is None: raise InvalidCursor('Invalid timestamp ordering')
                if not identity: raise InvalidCursor('Invalid identity')
        except (InvalidCursor,ValueError,TypeError,OverflowError):
            raise Problem(422,'invalid_cursor','Cursor is invalid, expired or belongs to a different query') from None
        before,observed=await self.snapshot(statement)
        query=statement
        if state: query=query.where(tuple_(column,table.c.id)<tuple_(value,identity))
        rows=(await self.session.execute(query.order_by(column.desc(),table.c.id.desc()).limit(limit+1))).mappings().all()
        more=len(rows)>limit
        rows=rows[:limit]
        items=[await present(row) for row in rows] if present else [dict(row) for row in rows]
        after,_=await self.snapshot(statement)
        # Carry the traversal's original watermark so a changed result cannot silently
        # become a snapshot on the next continuation. Refresh starts a new traversal.
        origin=state['watermark'] if state else before
        refresh=origin!=after or before!=after
        next_cursor=None
        if more:
            last=rows[-1]
            ordering=last['spec']['version'] if sort=='-revision_version' else last['created_at'].isoformat()
            next_cursor=codec.encode(filter_hash=digest,sort=sort,last=[ordering,last['id']],watermark=origin,window=[None,None])
        return {'items':items,'has_more':more,'next_cursor':next_cursor,'refresh_required':refresh,
                'watermark':after,'watermark_scope':'database','as_of':datetime.now(timezone.utc),
                'observed_at':observed,'warnings':['workspace_changed'] if refresh else []}

    async def listing(self,kind,limit,cursor,*,target_type=None,target_id=None,time_range=None):
        table=TABLES[kind]
        statement=select(table).where(self.readable(kind))
        if kind=='annotations':
            if target_type is not None: statement=statement.where(table.c.target_type==target_type)
            if target_id is not None: statement=statement.where(table.c.target_id==target_id)
            if time_range is not None: statement=statement.where(table.c.time_range==time_range)
        async def present(row): return await self.present(kind,row)
        return await self.page(statement,table,limit,cursor,{'kind':kind,'target_type':target_type,'target_id':target_id,'time_range':time_range},present=present)

    async def audit(self,kind,id,action,version):
        await record_audit(self.session,actor_id=self.principal.id,action='workspace.'+kind+'.'+action,target=id,request_id=self.request_id,after={'version':version})

    async def validate_target(self,spec):
        if spec.target_type=='article':
            if await article_detail(self.session,spec.target_id,self.settings,body=False) is None: raise Problem(404,'resource_not_found','Resource not found')
        elif spec.target_type=='run':
            if not await self.session.scalar(select(crawl_runs.c.run_id).where(crawl_runs.c.run_id==spec.target_id)): raise Problem(404,'resource_not_found','Resource not found')

        elif spec.target_type=='incident':
            if not await self.session.scalar(select(incidents.c.id).where(incidents.c.id==spec.target_id)): raise Problem(404,'resource_not_found','Resource not found')

    async def revision(self,id,document,version,title):
        revision_id=uuid4().hex
        await self.session.execute(dashboard_revisions.insert().values(id=revision_id,dashboard_id=id,created_by=self.principal.id,spec={'version':version,'document':document,'title':title}))
        return revision_id

    async def create(self,kind,spec):
        enforce_permission(self.principal,'analyze')
        if kind=='annotations': await self.validate_target(spec)
        data=spec.model_dump(mode='json',by_alias=True)
        document=data.pop('document',None)
        id=uuid4().hex
        row=(await self.session.execute(TABLES[kind].insert().values(id=id,owner_id=self.principal.id,**data).returning(TABLES[kind]))).mappings().one()
        if kind=='dashboards': await self.revision(id,document,1,data['title'])
        await self.audit(kind,id,'create',1)
        return await self.present(kind,row)

    async def cas(self,kind,id,version,values):
        await self.get(kind,id,write=True)
        table=TABLES[kind]
        result=await self.session.execute(update(table).where(table.c.id==id,table.c.owner_id==self.principal.id,table.c.version==version).values(**values,version=version+1,updated_at=datetime.now(timezone.utc)).returning(table))
        row=result.mappings().one_or_none()
        if row is None: raise Problem(409,'workspace_conflict','Resource changed; reload its current version before saving')
        return row

    async def edit(self,kind,id,spec,version):
        await self.get(kind,id,write=True)
        if kind=='annotations': await self.validate_target(spec)
        data=spec.model_dump(mode='json',by_alias=True)
        document=data.pop('document',None)
        row=await self.cas(kind,id,version,data)
        if kind=='dashboards': await self.revision(id,document,version+1,data['title'])
        await self.audit(kind,id,'update',version+1)
        return await self.present(kind,row)

    async def publish(self,id,version):
        row=await self.get('dashboards',id,write=True,lock=True)
        if row['version']!=version: raise Problem(409,'workspace_conflict','Resource changed; reload its current version before publishing')
        draft=await self.present('dashboards',row)
        row=await self.cas('dashboards',id,version,{'published_revision_id':draft['draft_revision_id']})
        await self.audit('dashboards',id,'publish',version+1)
        return await self.present('dashboards',row)

    async def clone(self,id,version):
        enforce_permission(self.principal,'analyze')
        row=await self.get('dashboards',id,lock=True)
        if row['version']!=version: raise Problem(409,'workspace_conflict','Resource changed; reload before cloning')
        source=await self.present('dashboards',row)
        from app.schemas.dashboard import DashboardWrite
        return await self.create('dashboards',DashboardWrite(title=source['title'][:115]+' copy',visibility='private',document=source['document']))

    async def history(self,id,limit,cursor):
        row=await self.get('dashboards',id)
        statement=select(dashboard_revisions).join(dashboards,dashboard_revisions.c.dashboard_id==dashboards.c.id).where(
            dashboards.c.id==id,self.readable('dashboards'),
            or_(dashboards.c.owner_id==self.principal.id,dashboard_revisions.c.id==dashboards.c.published_revision_id))
        async def present(revision):
            return dict(id=revision['id'],dashboard_id=id,created_by=revision['created_by'],created_at=revision['created_at'],version=revision['spec']['version'],document=revision['spec']['document'],is_current_published=revision['id']==row['published_revision_id'])
        return await self.page(statement,dashboard_revisions,limit,cursor,{'kind':'revisions','dashboard_id':id},column=dashboard_revisions.c.spec['version'].as_integer(),sort='-revision_version',present=present)

    async def remove(self,kind,id,version):
        await self.cas(kind,id,version,{'published_revision_id':None} if kind=='dashboards' else {})
        if kind=='dashboards': await self.session.execute(delete(dashboard_revisions).where(dashboard_revisions.c.dashboard_id==id))
        await self.session.execute(delete(TABLES[kind]).where(TABLES[kind].c.id==id))
        await self.audit(kind,id,'delete',version+1)
