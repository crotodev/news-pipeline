"""Owned workspace persistence; caller commits data and redacted audit together."""
from datetime import datetime, timezone
from uuid import uuid4
from sqlalchemy import select,update,delete,and_,or_
from app.models.access import saved_views,dashboards,dashboard_revisions,annotations
from app.models.operations import crawl_runs
from app.auth.permissions import ownership_clause,enforce_permission
from app.auth.audit import record_audit
from app.api.problems import Problem
from app.queries.articles import article_detail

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

    async def listing(self,kind,limit,offset,*,target_type=None,target_id=None,time_range=None):
        table=TABLES[kind]
        statement=select(table).where(self.readable(kind))
        if kind=='annotations':
            if target_type is not None: statement=statement.where(table.c.target_type==target_type)
            if target_id is not None: statement=statement.where(table.c.target_id==target_id)
            if time_range is not None: statement=statement.where(table.c.time_range==time_range)
        rows=(await self.session.execute(statement.order_by(table.c.created_at.desc(),table.c.id.desc()).offset(offset).limit(limit+1))).mappings().all()
        return [await self.present(kind,row) for row in rows[:limit]],len(rows)>limit

    async def audit(self,kind,id,action,version):
        await record_audit(self.session,actor_id=self.principal.id,action='workspace.'+kind+'.'+action,target=id,request_id=self.request_id,after={'version':version})

    async def validate_target(self,spec):
        if spec.target_type=='article':
            if await article_detail(self.session,spec.target_id,self.settings,body=False) is None: raise Problem(404,'resource_not_found','Resource not found')
        elif spec.target_type=='run':
            if not await self.session.scalar(select(crawl_runs.c.run_id).where(crawl_runs.c.run_id==spec.target_id)): raise Problem(404,'resource_not_found','Resource not found')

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

    async def history(self,id,limit,offset):
        row=await self.get('dashboards',id)
        statement=select(dashboard_revisions).where(dashboard_revisions.c.dashboard_id==id)
        if row['owner_id']!=self.principal.id: statement=statement.where(dashboard_revisions.c.id==row['published_revision_id'])
        rows=(await self.session.execute(statement.order_by(dashboard_revisions.c.spec['version'].as_integer().desc(),dashboard_revisions.c.id.desc()).offset(offset).limit(limit+1))).mappings().all()
        return [dict(id=r['id'],dashboard_id=id,created_by=r['created_by'],created_at=r['created_at'],version=r['spec']['version'],document=r['spec']['document'],is_current_published=r['id']==row['published_revision_id']) for r in rows[:limit]],len(rows)>limit

    async def remove(self,kind,id,version):
        await self.cas(kind,id,version,{'published_revision_id':None} if kind=='dashboards' else {})
        if kind=='dashboards': await self.session.execute(delete(dashboard_revisions).where(dashboard_revisions.c.dashboard_id==id))
        await self.session.execute(delete(TABLES[kind]).where(TABLES[kind].c.id==id))
        await self.audit(kind,id,'delete',version+1)
