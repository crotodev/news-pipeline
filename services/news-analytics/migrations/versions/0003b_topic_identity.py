"""Bind Kafka UUID evidence without guessing legacy cursor provenance."""
from alembic import op
import sqlalchemy as sa
revision="0003b_topic_identity"
down_revision="0003"
branch_labels=None
depends_on=None


def upgrade():
    for table in ("consumer_offsets","consumer_coverage"):
        op.add_column(table,sa.Column("topic_id",sa.Text(),nullable=True))


def downgrade():
    for table in ("consumer_coverage","consumer_offsets"):
        op.drop_column(table,"topic_id")
