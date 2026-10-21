"""Event receipt provenance and observed retention boundaries.

Revision ID: 0001b_event_receipts
Revises: 0001
"""
from alembic import op
import sqlalchemy as sa

revision = "0001b_event_receipts"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_constraint("ck_receipt_origin", "ingest_receipts", type_="check")
    op.create_check_constraint("ck_receipt_origin", "ingest_receipts", "origin IN ('raw','enriched','import','event')")
    op.add_column("consumer_coverage", sa.Column("observed_earliest", sa.BigInteger(), nullable=True))
    op.add_column("consumer_coverage", sa.Column("observed_highwater", sa.BigInteger(), nullable=True))
    op.execute("UPDATE consumer_coverage SET observed_earliest=initial_earliest, observed_highwater=initial_highwater")
    op.create_check_constraint("ck_coverage_observed", "consumer_coverage", "(observed_earliest IS NULL AND observed_highwater IS NULL) OR (observed_earliest IS NOT NULL AND observed_highwater IS NOT NULL AND observed_earliest >= 0 AND observed_highwater >= observed_earliest)")


def downgrade():
    # Refuse loss of receipt provenance; downgrading event rows requires an
    # explicit archive/removal decision. Never silently relabel retained events.
    op.drop_constraint("ck_coverage_observed", "consumer_coverage", type_="check")
    op.drop_column("consumer_coverage", "observed_highwater")
    op.drop_column("consumer_coverage", "observed_earliest")
    op.drop_constraint("ck_receipt_origin", "ingest_receipts", type_="check")
    op.create_check_constraint("ck_receipt_origin", "ingest_receipts", "origin IN ('raw','enriched','import')")
