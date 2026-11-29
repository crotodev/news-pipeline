"""SQLAlchemy Core article projection tables (PostgreSQL only)."""
from sqlalchemy import (MetaData, Table, Column, Text, BigInteger, Integer, Float,
                        DateTime, ForeignKey, CheckConstraint, UniqueConstraint, Index,
                        Computed, text, func)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR

metadata = MetaData()


def timestamps():
    return [Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
            Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now())]


def identifier(name="id", **kwargs):
    return Column(name, Text, **kwargs)


ingest_receipts = Table("ingest_receipts", metadata,
    identifier(primary_key=True), identifier("cluster_generation"),
    identifier("topic"), Column("partition", Integer),
    Column("offset", BigInteger), Column("kafka_timestamp", DateTime(timezone=True)),
    Column("received_at", DateTime(timezone=True), nullable=False), identifier("payload_hash", nullable=False),
    Column("payload_json", JSONB), Column("payload_expired_at", DateTime(timezone=True)),
    Column("import_provenance", JSONB), identifier("origin", nullable=False),
    Column("revision_id", Text, ForeignKey("article_revisions.id")),
    Column("observation_id", Text, ForeignKey("article_observations.event_id")), *timestamps(),
    UniqueConstraint("cluster_generation", "topic", "partition", "offset", name="uq_receipt_transport"),
    CheckConstraint('partition >= 0 AND "offset" >= 0', name="ck_receipt_coordinates"),
    CheckConstraint("origin IN ('raw','enriched','import','event')", name="ck_receipt_origin"))

consumer_offsets = Table("consumer_offsets", metadata,
    Column("topic_id", Text),
    identifier("group_name", primary_key=True), identifier("cluster_generation", primary_key=True),
    identifier("topic", primary_key=True), Column("partition", Integer, primary_key=True),
    Column("next_offset", BigInteger, nullable=False), Column("owner_epoch", BigInteger, nullable=False),
    *timestamps(), CheckConstraint("partition >= 0 AND next_offset >= 0 AND owner_epoch >= 0", name="ck_consumer_offsets"))

consumer_leases = Table("consumer_leases", metadata,
    identifier("partition_key", primary_key=True), identifier("owner", nullable=False),
    Column("epoch", BigInteger, nullable=False), Column("expires_at", DateTime(timezone=True), nullable=False),
    *timestamps(), CheckConstraint("epoch >= 0", name="ck_consumer_lease_epoch"))

consumer_coverage = Table("consumer_coverage", metadata,
    Column("topic_id", Text),
    identifier("group_name", primary_key=True), identifier("cluster_generation", primary_key=True),
    identifier("topic", primary_key=True), Column("partition", Integer, primary_key=True),
    Column("initial_earliest", BigInteger, nullable=False), Column("initial_highwater", BigInteger, nullable=False),
    Column("next_offset", BigInteger, nullable=False), Column("complete_through", BigInteger),
    Column("observed_earliest", BigInteger), Column("observed_highwater", BigInteger),
    Column("gaps", JSONB, nullable=False, server_default=text("'[]'::jsonb")),
    identifier("status", nullable=False, server_default="catching_up"), *timestamps(),
    CheckConstraint("partition >= 0 AND initial_earliest >= 0 AND initial_highwater >= initial_earliest AND next_offset >= initial_earliest AND (complete_through IS NULL OR (complete_through >= initial_earliest AND complete_through < next_offset))", name="ck_coverage_offsets"),
    CheckConstraint("(observed_earliest IS NULL AND observed_highwater IS NULL) OR (observed_earliest IS NOT NULL AND observed_highwater IS NOT NULL AND observed_earliest >= 0 AND observed_highwater >= observed_earliest)", name="ck_coverage_observed"),
    CheckConstraint("jsonb_typeof(gaps) = 'array'", name="ck_coverage_gaps"),
    CheckConstraint("status IN ('catching_up','complete','gapped','unavailable')", name="ck_coverage_status"))

article_revisions = Table("article_revisions", metadata,
    identifier(primary_key=True), identifier("url_hash", nullable=False), identifier("fingerprint", nullable=False),
    identifier("title", nullable=False), identifier("author"), identifier("text", nullable=False),
    identifier("summary"), identifier("url", nullable=False), identifier("source", nullable=False),
    Column("published_at", DateTime(timezone=True)), Column("scraped_at", DateTime(timezone=True)),
    Column("search_vector", TSVECTOR, Computed("to_tsvector('simple'::regconfig, coalesce(title, '') || ' ' || coalesce(text, ''))", persisted=True)),
    identifier("origin", nullable=False), Column("provenance", JSONB, nullable=False), *timestamps(),
    UniqueConstraint("url_hash", "fingerprint", name="uq_article_revision"),
    CheckConstraint("origin IN ('raw','enriched','import')", name="ck_revision_origin"))
Index("ix_article_scraped", article_revisions.c.scraped_at.desc(), article_revisions.c.id.desc())
Index("ix_article_source_scraped", article_revisions.c.source, article_revisions.c.scraped_at.desc(), article_revisions.c.id.desc())
Index("ix_article_fingerprint", article_revisions.c.fingerprint)
Index("ix_article_search", article_revisions.c.search_vector, postgresql_using="gin")

article_observations = Table("article_observations", metadata,
    identifier("event_id", primary_key=True), Column("revision_id", Text, ForeignKey("article_revisions.id"), nullable=False),
    Column("raw_receipt_id", Text, ForeignKey("ingest_receipts.id")),
    Column("received_at", DateTime(timezone=True), nullable=False), Column("scraped_at", DateTime(timezone=True)),
    Column("transport_order", JSONB, nullable=False), Column("ordering_key", JSONB, nullable=False),
    identifier("replay_id"), Column("quality_flags", JSONB, nullable=False), *timestamps())
Index("ix_observation_revision", article_observations.c.revision_id)

inference_results = Table("inference_results", metadata,
    identifier(primary_key=True), Column("input_event_id", Text, ForeignKey("article_observations.event_id")),
    Column("revision_id", Text, ForeignKey("article_revisions.id"), nullable=False),
    Column("model_version_ids", JSONB), identifier("sentiment_label"), Column("sentiment_score", Float),
    identifier("category_label"), Column("category_score", Float), Column("inferred_at", DateTime(timezone=True)),
    Column("errors", JSONB, nullable=False), Column("llm_json", JSONB), Column("provenance", JSONB, nullable=False),
    Column("result_order", JSONB, nullable=False), *timestamps(),
    CheckConstraint("sentiment_score IS NULL OR (sentiment_score >= 0 AND sentiment_score <= 1)", name="ck_result_sentiment_score"),
    CheckConstraint("category_score IS NULL OR (category_score >= 0 AND category_score <= 1)", name="ck_result_category_score"))
Index("ix_result_input", inference_results.c.input_event_id, inference_results.c.id)
Index("ix_result_category_time", inference_results.c.category_label, inference_results.c.inferred_at.desc(), inference_results.c.id.desc())
Index("ix_result_sentiment_time", inference_results.c.sentiment_label, inference_results.c.inferred_at.desc(), inference_results.c.id.desc())
Index("ix_result_revision_order", inference_results.c.revision_id)

inference_attempts = Table("inference_attempts", metadata,
    Column("id", Text, ForeignKey("ingest_receipts.id"), primary_key=True),
    Column("processing_id", Text, ForeignKey("inference_results.id"), nullable=False),
    identifier("outcome", nullable=False), Column("inferred_at", DateTime(timezone=True)),
    Column("result_order", JSONB, nullable=False), Column("quality_flags", JSONB, nullable=False), *timestamps(),
    CheckConstraint("outcome IN ('success','partial','failed')", name="ck_attempt_outcome"))
Index("ix_attempt_processing", inference_attempts.c.processing_id)

article_latest = Table("article_latest", metadata,
    identifier("url_hash", primary_key=True), Column("observation_id", Text, ForeignKey("article_observations.event_id"), nullable=False),
    Column("revision_id", Text, ForeignKey("article_revisions.id"), nullable=False),
    Column("result_id", Text, ForeignKey("inference_results.id")), Column("ordering_key", JSONB, nullable=False), *timestamps())

quarantine_records = Table("quarantine_records", metadata,
    Column("receipt_id", Text, ForeignKey("ingest_receipts.id"), primary_key=True), identifier("reason", nullable=False),
    identifier("preview", nullable=False), identifier("payload_hash", nullable=False),
    identifier("retry_status", nullable=False, server_default="pending"), *timestamps(),
    CheckConstraint("octet_length(preview) <= 4096", name="ck_quarantine_preview"),
    CheckConstraint("retry_status IN ('pending','retrying','resolved','discarded')", name="ck_quarantine_status"))

import_manifests = Table("import_manifests", metadata,
    identifier(primary_key=True), identifier("path_id", nullable=False), identifier("file_hash", nullable=False),
    Column("row_cursor", BigInteger, nullable=False, server_default="0"),
    identifier("status", nullable=False, server_default="pending"), Column("coverage", JSONB, nullable=False), *timestamps(),
    UniqueConstraint("path_id", "file_hash", name="uq_import_file"),
    CheckConstraint("row_cursor >= 0", name="ck_import_cursor"),
    CheckConstraint("status IN ('pending','running','completed','failed','cancelled')", name="ck_import_status"))

# Bounded watermark probes and receipt continuation/history access paths.
for table in (ingest_receipts, article_revisions, article_latest, inference_results, consumer_coverage):
    Index("ix_"+table.name+"_updated", table.c.updated_at.desc())
Index("ix_receipt_received", ingest_receipts.c.received_at.desc(), ingest_receipts.c.id.desc())
Index("ix_receipt_revision", ingest_receipts.c.revision_id, ingest_receipts.c.id)
Index("ix_revision_url", article_revisions.c.url_hash, article_revisions.c.id)
Index("ix_article_published", article_revisions.c.published_at.desc(), article_revisions.c.id.desc())
