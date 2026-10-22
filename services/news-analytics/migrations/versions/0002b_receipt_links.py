"""Durable receipt lineage links and bounded article query indexes."""

from alembic import op
import sqlalchemy as sa

revision = "0002b_receipt_links"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("ingest_receipts", sa.Column("revision_id", sa.Text(), nullable=True))
    op.add_column("ingest_receipts", sa.Column("observation_id", sa.Text(), nullable=True))
    op.create_foreign_key("fk_receipt_revision", "ingest_receipts", "article_revisions", ["revision_id"], ["id"])
    op.create_foreign_key(
        "fk_receipt_observation", "ingest_receipts", "article_observations", ["observation_id"], ["event_id"]
    )
    for table in ("ingest_receipts", "article_revisions", "article_latest", "inference_results", "consumer_coverage"):
        op.create_index("ix_" + table + "_updated", table, [sa.text("updated_at DESC")])
    op.create_index("ix_receipt_received", "ingest_receipts", [sa.text("received_at DESC"), sa.text("id DESC")])
    op.create_index("ix_receipt_revision", "ingest_receipts", ["revision_id", "id"])
    op.create_index("ix_revision_url", "article_revisions", ["url_hash", "id"])
    op.create_index("ix_article_published", "article_revisions", [sa.text("published_at DESC"), sa.text("id DESC")])


def downgrade():
    op.drop_index("ix_article_published", "article_revisions")
    op.drop_index("ix_revision_url", "article_revisions")
    op.drop_index("ix_receipt_revision", "ingest_receipts")
    op.drop_index("ix_receipt_received", "ingest_receipts")
    for table in ("ingest_receipts", "article_revisions", "article_latest", "inference_results", "consumer_coverage"):
        op.drop_index("ix_" + table + "_updated", table)
    op.drop_constraint("fk_receipt_observation", "ingest_receipts", type_="foreignkey")
    op.drop_constraint("fk_receipt_revision", "ingest_receipts", type_="foreignkey")
    op.drop_column("ingest_receipts", "observation_id")
    op.drop_column("ingest_receipts", "revision_id")
