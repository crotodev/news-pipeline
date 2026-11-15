"""Replay preview lifecycle; frozen items reference retained receipts, never bodies."""
from alembic import op
import sqlalchemy as sa
revision='0006_replay_previews'
down_revision='0005_alerts_and_rollups'
branch_labels=None
depends_on=None


def upgrade():
    op.drop_constraint('ck_job_state','jobs',type_='check')
    op.create_check_constraint('ck_job_state','jobs',"state IN ('preview','queued','running','succeeded','failed','cancelled','interrupted')")
    op.create_check_constraint('ck_job_preview','jobs',"state <> 'preview' OR (type='replay' AND lease_owner IS NULL AND lease_until IS NULL AND attempts=0)")
    for name in ('payload_checksum','source_checksum','replay_id'):
        op.add_column('job_items',sa.Column(name,sa.Text(),nullable=True))
        op.create_check_constraint('ck_replay_'+name,'job_items',name+' IS NULL OR length('+name+')=64')
    op.create_unique_constraint('uq_replay_item_identity','job_items',['replay_id'])


def downgrade():
    # Disallow silently converting unconfirmed intent into executable jobs.
    op.execute("UPDATE jobs SET state='cancelled',cancel_requested=true WHERE state='preview'")
    op.drop_constraint('uq_replay_item_identity','job_items',type_='unique')
    for name in ('payload_checksum','source_checksum','replay_id'):
        op.drop_constraint('ck_replay_'+name,'job_items',type_='check')
        op.drop_column('job_items',name)
    op.drop_constraint('ck_job_preview','jobs',type_='check')
    op.drop_constraint('ck_job_state','jobs',type_='check')
    op.create_check_constraint('ck_job_state','jobs',"state IN ('queued','running','succeeded','failed','cancelled','interrupted')")
