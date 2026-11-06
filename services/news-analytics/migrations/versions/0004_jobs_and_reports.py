"""Jobs and the shared storage contracts for later report/operation tasks.

No production handlers, schedulers, or filesystem writers are installed here.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = '0004_jobs_and_reports'
down_revision = '0003c_workspace_versions'
branch_labels = None
depends_on = None
KINDS = "('export','report','crawl','replay','import','retention')"
STATES = "('queued','running','succeeded','failed','cancelled','interrupted')"


def timestamps():
    return [sa.Column('created_at',sa.DateTime(timezone=True),nullable=False,server_default=sa.func.now()),
            sa.Column('updated_at',sa.DateTime(timezone=True),nullable=False,server_default=sa.func.now())]


def obj(name):
    return sa.Column(name,JSONB(),nullable=False,server_default=sa.text("'{}'::jsonb"))


def upgrade():
    op.create_table('report_definitions',
        sa.Column('id',sa.Text(),primary_key=True),
        sa.Column('owner_id',sa.Text(),sa.ForeignKey('users.id'),nullable=False),
        sa.Column('visibility',sa.Text(),nullable=False,server_default='private'),
        sa.Column('title',sa.Text(),nullable=False),
        sa.Column('dashboard_revision_id',sa.Text(),sa.ForeignKey('dashboard_revisions.id')),
        obj('query_spec'),sa.Column('version',sa.Integer(),nullable=False,server_default='1'),*timestamps(),
        sa.UniqueConstraint('id','owner_id',name='uq_report_owner'),
        sa.CheckConstraint("visibility IN ('private','shared') AND version > 0",name='ck_report_state'))
    op.create_index('ix_report_owner','report_definitions',['owner_id'])
    op.create_table('schedules',
        sa.Column('id',sa.Text(),primary_key=True),
        sa.Column('owner_id',sa.Text(),sa.ForeignKey('users.id'),nullable=False),
        sa.Column('report_id',sa.Text()),sa.Column('job_type',sa.Text(),nullable=False),obj('spec'),
        sa.Column('timezone',sa.Text(),nullable=False),obj('schedule'),
        sa.Column('next_run_at',sa.DateTime(timezone=True)),
        sa.Column('paused',sa.Boolean(),nullable=False,server_default=sa.true()),*timestamps(),
        sa.UniqueConstraint('id','owner_id',name='uq_schedule_owner'),
        sa.ForeignKeyConstraint(['report_id','owner_id'],['report_definitions.id','report_definitions.owner_id'],name='fk_schedule_report_owner'),
        sa.CheckConstraint('job_type IN '+KINDS,name='ck_schedule_kind'))
    op.create_index('ix_schedule_due','schedules',['next_run_at'],postgresql_where=sa.text('paused=false'))
    op.create_table('jobs',
        sa.Column('id',sa.Text(),primary_key=True),
        sa.Column('owner_id',sa.Text(),sa.ForeignKey('users.id'),nullable=False),
        sa.Column('type',sa.Text(),nullable=False),
        sa.Column('state',sa.Text(),nullable=False,server_default='queued'),
        sa.Column('spec',JSONB(),nullable=False),
        sa.Column('payload_hash',sa.Text(),nullable=False),
        # Digest of the caller's key; raw keys may contain private text.
        sa.Column('idempotency_key',sa.Text(),nullable=False),
        sa.Column('request_id',sa.Text(),nullable=False),
        sa.Column('retry_policy',sa.Text(),nullable=False),
        sa.Column('max_attempts',sa.Integer(),nullable=False),
        sa.Column('attempts',sa.Integer(),nullable=False,server_default='0'),
        sa.Column('lease_epoch',sa.BigInteger(),nullable=False,server_default='0'),
        sa.Column('lease_owner',sa.Text()),sa.Column('lease_until',sa.DateTime(timezone=True)),
        sa.Column('cancel_requested',sa.Boolean(),nullable=False,server_default=sa.false()),
        obj('progress'),obj('result'),sa.Column('error',sa.Text()),sa.Column('artifact_id',sa.Text()),
        sa.Column('schedule_id',sa.Text()),sa.Column('scheduled_for',sa.DateTime(timezone=True)),*timestamps(),
        sa.UniqueConstraint('owner_id','idempotency_key',name='uq_job_idempotency'),
        sa.UniqueConstraint('id','owner_id',name='uq_job_owner'),
        sa.UniqueConstraint('schedule_id','scheduled_for',name='uq_job_schedule_due'),
        sa.ForeignKeyConstraint(['schedule_id','owner_id'],['schedules.id','schedules.owner_id'],name='fk_job_schedule_owner'),
        sa.CheckConstraint('type IN '+KINDS,name='ck_job_kind'),
        sa.CheckConstraint('state IN '+STATES,name='ck_job_state'),
        sa.CheckConstraint("retry_policy IN ('safe_repeat','operator_only')",name='ck_job_retry_policy'),
        sa.CheckConstraint('max_attempts BETWEEN 1 AND 10 AND attempts >= 0 AND lease_epoch >= 0',name='ck_job_attempts'),
        sa.CheckConstraint("jsonb_typeof(spec)='object' AND length(payload_hash)=64 AND length(idempotency_key)=64",name='ck_job_payload'),
        sa.CheckConstraint('(schedule_id IS NULL) = (scheduled_for IS NULL)',name='ck_job_schedule_due'),
        sa.CheckConstraint("(state='running' AND lease_owner IS NOT NULL AND lease_until IS NOT NULL) OR (state<>'running' AND lease_owner IS NULL AND lease_until IS NULL)",name='ck_job_lease'))
    op.create_index('ix_jobs_queue','jobs',['state','created_at','id'])
    op.create_index('ix_jobs_owner','jobs',['owner_id','created_at'])
    op.create_index('ix_jobs_expiry','jobs',['lease_until'],postgresql_where=sa.text("state='running'"))
    op.create_table('job_attempts',
        sa.Column('job_id',sa.Text(),sa.ForeignKey('jobs.id'),primary_key=True),
        sa.Column('attempt',sa.BigInteger(),primary_key=True),sa.Column('worker',sa.Text(),nullable=False),
        sa.Column('started_at',sa.DateTime(timezone=True),nullable=False,server_default=sa.func.now()),
        sa.Column('finished_at',sa.DateTime(timezone=True)),sa.Column('outcome',sa.Text(),nullable=False),
        sa.CheckConstraint("attempt > 0 AND outcome IN ('running','succeeded','failed','cancelled','interrupted')",name='ck_job_attempt_state'),
        sa.CheckConstraint("(outcome='running') = (finished_at IS NULL)",name='ck_job_attempt_finished'))
    op.create_table('job_items',
        sa.Column('job_id',sa.Text(),sa.ForeignKey('jobs.id'),primary_key=True),
        sa.Column('item_id',sa.Text(),primary_key=True),sa.Column('input_ref',sa.Text(),nullable=False),
        sa.Column('state',sa.Text(),nullable=False,server_default='queued'),obj('outcome'),*timestamps(),
        sa.CheckConstraint('state IN '+STATES,name='ck_job_item_state'))
    op.create_table('artifacts',
        sa.Column('id',sa.Text(),primary_key=True),sa.Column('job_id',sa.Text(),nullable=False),
        sa.Column('owner_id',sa.Text(),sa.ForeignKey('users.id'),nullable=False),
        sa.Column('path_key',sa.Text(),nullable=False,unique=True),sa.Column('checksum',sa.Text(),nullable=False),
        sa.Column('byte_count',sa.BigInteger(),nullable=False),sa.Column('expires_at',sa.DateTime(timezone=True),nullable=False),
        obj('metadata'),*timestamps(),
        sa.UniqueConstraint('id','job_id','owner_id',name='uq_artifact_job_owner'),
        sa.ForeignKeyConstraint(['job_id','owner_id'],['jobs.id','jobs.owner_id'],name='fk_artifact_job_owner'),
        sa.CheckConstraint('byte_count >= 0',name='ck_artifact_bytes'))
    op.create_index('ix_artifact_owner','artifacts',['owner_id','expires_at'])
    op.create_foreign_key('fk_job_artifact_owner','jobs','artifacts',['artifact_id','id','owner_id'],['id','job_id','owner_id'])


def downgrade():
    op.drop_constraint('fk_job_artifact_owner','jobs',type_='foreignkey')
    for table in ('artifacts','job_items','job_attempts','jobs','schedules','report_definitions'):
        op.drop_table(table)
