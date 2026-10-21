"""Migration gates run on real PostgreSQL, including upgrade of populated state."""
import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError

pytestmark = [pytest.mark.integration, pytest.mark.skipif(
    os.getenv("ANALYTICS_INTEGRATION") != "1", reason="requires Compose PostgreSQL")]


def test_migration_files_are_available():
    from pathlib import Path
    assert Path("migrations/versions/0001_article_projection.py").exists(), "article migration is missing"


def test_empty_database_upgrade_indexes_constraints_and_populated_upgrade():
    from alembic import command
    from alembic.config import Config
    schema = "migration_" + uuid4().hex
    admin = create_engine(os.environ["ANALYTICS_DATABASE_URL"])
    with admin.begin() as connection:
        connection.execute(text(f'CREATE SCHEMA "{schema}"'))
    engine = create_engine(os.environ["ANALYTICS_DATABASE_URL"], connect_args={"options": f"-c search_path={schema}"})
    try:
        config = Config("alembic.ini")
        with engine.begin() as connection:
            config.attributes["connection"] = connection
            command.upgrade(config, "head")
            tables = set(inspect(connection).get_table_names())
            assert {"ingest_receipts", "consumer_offsets", "consumer_leases", "consumer_coverage",
                    "article_revisions", "article_observations", "inference_results", "inference_attempts",
                    "article_latest", "quarantine_records", "import_manifests"} <= tables
            indexes = {row[0] for row in connection.execute(text("SELECT indexname FROM pg_indexes WHERE schemaname = current_schema()"))}
            assert {"ix_article_scraped", "ix_article_source_scraped", "ix_article_fingerprint", "ix_article_search",
                    "ix_result_category_time", "ix_result_sentiment_time", "ix_result_input"} <= indexes
            connection.execute(text("INSERT INTO article_revisions(id,url_hash,fingerprint,title,text,url,source,origin,provenance) VALUES ('r','url-hash','body-hash','Fixture','Preserved Unicode café','https://example.test','example.test','raw','{}')"))
            connection.execute(text("INSERT INTO import_manifests(id,path_id,file_hash,row_cursor,status,coverage) VALUES ('fixture','path','hash',7,'pending','{}')"))
        # Re-enter migration runner against an existing fixture database. No startup DDL.
        with engine.begin() as connection:
            config.attributes["connection"] = connection
            command.upgrade(config, "head")
            assert connection.scalar(text("SELECT text FROM article_revisions WHERE id='r'")) == "Preserved Unicode café"
            for invalid_score in (-0.1, 1.1, float("nan"), float("inf"), float("-inf")):
                with pytest.raises(IntegrityError):
                    with connection.begin_nested():
                        connection.execute(text("INSERT INTO inference_results(id,revision_id,sentiment_score,errors,provenance,result_order) VALUES ('invalid','r',:score,'{}','{}','[]')"), {"score": invalid_score})
            with pytest.raises(IntegrityError):
                with connection.begin_nested():
                    connection.execute(text("INSERT INTO consumer_coverage(group_name,cluster_generation,topic,partition,initial_earliest,initial_highwater,next_offset,complete_through,gaps,status) VALUES ('g','c','t',0,5,20,8,8,'[]','gapped')"))
            assert connection.scalar(text("SELECT row_cursor FROM import_manifests WHERE id='fixture'")) == 7
            assert connection.scalar(text("SELECT version_num FROM alembic_version")) == "0001b_event_receipts"
            checks = inspect(connection).get_check_constraints("inference_results")
            assert {"ck_result_sentiment_score", "ck_result_category_score"} <= {c["name"] for c in checks}
            command.downgrade(config, "base")
            assert "article_revisions" not in inspect(connection).get_table_names()
    finally:
        engine.dispose()
        with admin.begin() as connection:
            connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        admin.dispose()


def test_event_migration_preserves_provenance_and_backfills_observed_bounds(database):
    from alembic import command
    from alembic.config import Config

    url, options = database
    engine = create_engine(url, connect_args=options)
    try:
        config = Config("alembic.ini")
        with engine.begin() as connection:
            config.attributes["connection"] = connection
            command.downgrade(config, "0001")
            connection.execute(text("INSERT INTO consumer_coverage(group_name,cluster_generation,topic,partition,initial_earliest,initial_highwater,next_offset,complete_through,gaps,status) VALUES ('g','c','t',0,0,5,2,1,'[]','catching_up')"))
            command.upgrade(config, "head")
            row = connection.execute(text("SELECT observed_earliest,observed_highwater,next_offset FROM consumer_coverage")).one()
            assert tuple(row) == (0, 5, 2)
            connection.execute(text("INSERT INTO ingest_receipts(id,cluster_generation,topic,partition,\"offset\",received_at,payload_hash,origin) VALUES ('event','c','pipeline_events',0,0,'2026-10-17T00:00:00Z','digest','event')"))
            with pytest.raises(IntegrityError):
                with connection.begin_nested():
                    # Downgrade must not silently discard or relabel event history.
                    command.downgrade(config, "0001")
            assert connection.scalar(text("SELECT origin FROM ingest_receipts WHERE id='event'")) == "event"
            assert connection.scalar(text("SELECT observed_highwater FROM consumer_coverage")) == 5
    finally:
        engine.dispose()
