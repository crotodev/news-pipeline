"""Archive provenance, payload expiry markers and retained count snapshot indexes."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
revision='0007_history_retention'
down_revision='0006_replay_previews'
branch_labels=None
depends_on=None

def upgrade():
    for name,typ in [('cluster_generation',sa.Text()),('topic',sa.Text()),('partition',sa.Integer()),('offset',sa.BigInteger())]:
        op.alter_column('ingest_receipts',name,existing_type=typ,nullable=True)
    op.add_column('ingest_receipts',sa.Column('import_provenance',postgresql.JSONB()))
    op.execute('''
        UPDATE ingest_receipts
        SET import_provenance = COALESCE(import_provenance, '{}'::jsonb) || jsonb_build_object(
                'pre_0007_receipt', jsonb_build_object('recorded_transport', jsonb_build_object(
                    'cluster_generation', cluster_generation, 'topic', topic, 'partition', partition,
                    'offset', "offset", 'kafka_timestamp', kafka_timestamp))),
            cluster_generation = NULL, topic = NULL, partition = NULL, "offset" = NULL, kafka_timestamp = NULL
        WHERE origin = 'import'
    ''')
    op.create_check_constraint('ck_receipt_physical_transport','ingest_receipts',"(origin='import' AND cluster_generation IS NULL AND topic IS NULL AND partition IS NULL AND \"offset\" IS NULL AND kafka_timestamp IS NULL) OR (origin<>'import' AND cluster_generation IS NOT NULL AND topic IS NOT NULL AND partition IS NOT NULL AND \"offset\" IS NOT NULL)")
    op.add_column('ingest_receipts',sa.Column('payload_expired_at',sa.DateTime(timezone=True)))
    op.create_index('ix_receipt_payload_retention','ingest_receipts',['received_at','id'],postgresql_where=sa.text("payload_json IS NOT NULL AND payload_expired_at IS NULL"))
    op.create_index('ix_receipt_payload_expired','ingest_receipts',['received_at'],postgresql_where=sa.text('payload_expired_at IS NOT NULL'))
    op.create_index('ix_import_updated','import_manifests',['updated_at'])
    op.create_index('ix_import_path','import_manifests',['path_id','updated_at'])
    op.create_index('ix_rollup_history','analytics_rollups',['definition_version','time_bucket','grain'])

def downgrade():
    op.execute("DO $$ BEGIN IF EXISTS(SELECT 1 FROM ingest_receipts WHERE origin='import' OR payload_expired_at IS NOT NULL) THEN RAISE EXCEPTION 'Retained import/expiry evidence prevents downgrade'; END IF; END $$")
    op.drop_index('ix_rollup_history','analytics_rollups')
    op.drop_index('ix_receipt_payload_expired','ingest_receipts')
    op.drop_index('ix_import_updated','import_manifests')
    op.drop_index('ix_import_path','import_manifests')
    op.drop_index('ix_receipt_payload_retention','ingest_receipts')
    op.drop_column('ingest_receipts','payload_expired_at')
    op.drop_column('ingest_receipts','import_provenance')
    op.drop_constraint('ck_receipt_physical_transport','ingest_receipts',type_='check')
    for name,typ in [('cluster_generation',sa.Text()),('topic',sa.Text()),('partition',sa.Integer()),('offset',sa.BigInteger())]:
        op.alter_column('ingest_receipts',name,existing_type=typ,nullable=False)
