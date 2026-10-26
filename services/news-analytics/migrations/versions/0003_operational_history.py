"""Frozen operational history schema, preserving prior migration groups."""
from alembic import op
revision = "0003"
down_revision = "0002b_receipt_links"
branch_labels = None
depends_on = None
"""Operational evidence mappings. Migrations own schema creation."""
from sqlalchemy import Table, Column, Text, BigInteger, Integer, Float, DateTime, ForeignKey, CheckConstraint, UniqueConstraint, Index, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy import MetaData
from sqlalchemy import func

def timestamps():
    return [Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
            Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now())]
metadata = MetaData()
# References are existing tables; only operational tables are created below.
for name, column in (("ingest_receipts", "id"), ("article_revisions", "id"), ("users", "id")):
    Table(name, metadata, Column(column, Text, primary_key=True))


def field(name, **kw):
    return Column(name, Text, **kw)


def document(name, default="{}"):
    return Column(name, JSONB, nullable=False, server_default=text("'"+default+"'::jsonb"))


pipeline_events = Table("pipeline_events", metadata,
    field("event_id", primary_key=True), field("kind", nullable=False), field("service", nullable=False),
    Column("observed_at", DateTime(timezone=True), nullable=False), field("run_id"), field("checkpoint_generation"),
    Column("batch_id", BigInteger), field("article_event_id"), field("severity", nullable=False), document("payload"),
    Column("receipt_id", Text, ForeignKey("ingest_receipts.id"), nullable=False), *timestamps(),
    CheckConstraint("batch_id IS NULL OR batch_id >= 0", name="ck_pipeline_event_batch"),
    CheckConstraint("severity IN ('debug','info','warning','error','critical')", name="ck_pipeline_event_severity"))
Index("ix_pipeline_event_observed", pipeline_events.c.observed_at.desc(), pipeline_events.c.event_id)
Index("ix_pipeline_event_batch", pipeline_events.c.checkpoint_generation, pipeline_events.c.batch_id)

crawl_runs = Table("crawl_runs", metadata, field("run_id", primary_key=True), field("source"),
    Column("started_at", DateTime(timezone=True)), Column("finished_at", DateTime(timezone=True)),
    field("status", nullable=False), document("counters"), Column("last_heartbeat", DateTime(timezone=True)),
    document("projection_order", "[]"), *timestamps(),
    CheckConstraint("status IN ('running','completed','failed','unknown')", name="ck_crawl_status"))

stream_batches = Table("stream_batches", metadata, field("checkpoint_generation", primary_key=True),
    Column("batch_id", BigInteger, primary_key=True), field("status", nullable=False, server_default="unknown"),
    document("source_offsets", "[]"), document("timing"), document("counters"),
    document("projection_order", "[]"), document("progress_order", "[]"), *timestamps(),
    CheckConstraint("batch_id >= 0", name="ck_stream_batch_id"),
    CheckConstraint("status IN ('running','completed','failed','unknown')", name="ck_stream_batch_status"))

sink_deliveries = Table("sink_deliveries", metadata,
    field("checkpoint_generation", primary_key=True), Column("batch_id", BigInteger, primary_key=True),
    field("sink", primary_key=True), Column("attempt", BigInteger, primary_key=True),
    field("status", nullable=False), Column("rows", BigInteger), Column("completed_at", DateTime(timezone=True)),
    field("error_code"), document("projection_order", "[]"), *timestamps(),
    CheckConstraint("batch_id >= 0 AND attempt >= 0 AND (rows IS NULL OR rows >= 0)", name="ck_sink_counters"),
    CheckConstraint("status IN ('completed','failed','unknown')", name="ck_sink_status"))

service_observations = Table("service_observations", metadata,
    Column("event_id", Text, ForeignKey("pipeline_events.event_id"), primary_key=True),
    field("service", nullable=False), Column("observed_at", DateTime(timezone=True), nullable=False),
    field("state", nullable=False), Column("latency_ms", Float), document("details"), *timestamps(),
    CheckConstraint("latency_ms IS NULL OR (latency_ms >= 0 AND latency_ms < 'Infinity'::float8)", name="ck_service_latency"))
Index("ix_service_observed", service_observations.c.service, service_observations.c.observed_at.desc())

model_versions = Table("model_versions", metadata, field("id", primary_key=True), field("kind", nullable=False),
    field("artifact_hash"), document("labels", "[]"), document("dataset"), document("metadata"), *timestamps())
training_runs = Table("training_runs", metadata, field("id", primary_key=True),
    Column("model_version_id", Text, ForeignKey("model_versions.id"), nullable=False),
    document("dataset"), document("parameters"), document("metrics"), document("series", "[]"), document("provenance"), *timestamps())

review_labels = Table("review_labels", metadata, field("id", primary_key=True),
    Column("revision_id", Text, ForeignKey("article_revisions.id"), nullable=False),
    Column("model_version_id", Text, ForeignKey("model_versions.id")),
    Column("reviewer_id", Text, ForeignKey("users.id"), nullable=False), field("dimension", nullable=False),
    field("label", nullable=False), Column("reviewed_at", DateTime(timezone=True), nullable=False),
    Column("version", Integer, nullable=False, server_default="1"), document("sample_provenance"), *timestamps(),
    CheckConstraint("version > 0", name="ck_review_label_version"))
Index("ix_review_revision", review_labels.c.revision_id, review_labels.c.dimension)
review_label_history = Table("review_label_history", metadata,
    Column("review_label_id", Text, ForeignKey("review_labels.id"), primary_key=True),
    Column("version", Integer, primary_key=True),
    Column("revision_id", Text, ForeignKey("article_revisions.id"), nullable=False),
    Column("model_version_id", Text, ForeignKey("model_versions.id")),
    Column("reviewer_id", Text, ForeignKey("users.id"), nullable=False), field("dimension", nullable=False),
    field("label", nullable=False), Column("reviewed_at", DateTime(timezone=True), nullable=False),
    document("sample_provenance"), *timestamps(), CheckConstraint("version > 0", name="ck_review_history_version"))

TABLES = [pipeline_events, crawl_runs, stream_batches, sink_deliveries, service_observations,
          model_versions, training_runs, review_labels, review_label_history]

def upgrade():
    for table in TABLES:
        table.create(op.get_bind())

def downgrade():
    for table in reversed(TABLES):
        table.drop(op.get_bind())
