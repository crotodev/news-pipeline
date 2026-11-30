"""Migration gates run on real PostgreSQL, including upgrade of populated state."""
import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, inspect, text, select
from sqlalchemy.exc import IntegrityError
from test_auth import auth_env, add_user, login

pytestmark = [pytest.mark.integration, pytest.mark.skipif(
    os.getenv("ANALYTICS_INTEGRATION") != "1", reason="requires Compose PostgreSQL")]


def test_migration_files_are_available():
    from pathlib import Path
    assert Path("migrations/versions/0001_article_projection.py").exists(), "article migration is missing"


@pytest.mark.asyncio
async def test_populated_0006_import_receipt_upgrade_preserves_readable_recorded_evidence(auth_env):
    import hashlib
    import json
    from alembic import command
    from alembic.config import Config
    from app.domain.identity import transport_id

    _, client, factory = auth_env
    ident = transport_id('recorded-generation', 'legacy-import', 2, 42)
    payload = {'title': 'Archived article', 'text': 'Original body',
               'url': 'https://example.test', 'source': 'example.test'}
    wire = json.dumps(payload)
    digest = hashlib.sha256(wire.encode()).hexdigest()
    config = Config('alembic.ini')

    def migrate(connection, operation, revision):
        config.attributes['connection'] = connection
        operation(config, revision)

    async with factory() as session, session.begin():
        connection = await session.connection()
        await connection.run_sync(migrate, command.downgrade, '0006_replay_previews')
        await session.execute(text("""
            INSERT INTO article_revisions(id,url_hash,fingerprint,title,text,url,source,origin,provenance)
            VALUES ('old-revision','url-hash','body-hash','Archived article','Original body',
                    'https://example.test','example.test','import','{"original":"revision evidence"}')
        """))
        await session.execute(text("""
            INSERT INTO article_observations(event_id,revision_id,received_at,transport_order,ordering_key,quality_flags)
            VALUES ('old-observation','old-revision','2026-10-17T12:00:00Z',
                    '["recorded-generation","legacy-import",2,42]','[]','["source_transport_fallback"]')
        """))
        await session.execute(text("""
            INSERT INTO ingest_receipts(id,cluster_generation,topic,partition,"offset",kafka_timestamp,
                                        received_at,payload_hash,payload_json,origin,revision_id,observation_id)
            VALUES (:id,'recorded-generation','legacy-import',2,42,'2026-10-17T11:00:00Z',
                    '2026-10-17T12:00:00Z',:digest,CAST(:wire AS jsonb),
                    'import','old-revision','old-observation')
        """), {'id': ident, 'digest': digest, 'wire': wire})
        await session.execute(text("UPDATE article_observations SET raw_receipt_id=:id"), {'id': ident})

    async with factory() as session, session.begin():
        connection = await session.connection()
        await connection.run_sync(migrate, command.upgrade, 'head')
        row = (await session.execute(text('SELECT * FROM ingest_receipts'))).mappings().one()
        assert row['id'] == ident and row['payload_hash'] == digest and row['origin'] == 'import'
        assert row['revision_id'] == 'old-revision' and row['observation_id'] == 'old-observation'
        assert row['payload_json'] == payload
        assert all(row[key] is None for key in ('cluster_generation', 'topic', 'partition', 'offset', 'kafka_timestamp'))
        evidence = row['import_provenance']['pre_0007_receipt']
        assert set(evidence) == {'recorded_transport'}
        assert evidence['recorded_transport'] == {'cluster_generation': 'recorded-generation',
            'topic': 'legacy-import', 'partition': 2, 'offset': 42, 'kafka_timestamp': '2026-10-17T11:00:00+00:00'}
        assert await session.scalar(text('SELECT raw_receipt_id FROM article_observations')) == ident
        with pytest.raises(IntegrityError):
            async with session.begin_nested():
                await session.execute(text("UPDATE ingest_receipts SET topic='new-physical-topic'"))

    await add_user(factory, id='reader', role='viewer')
    await login(client, 'reader@example.test')
    response = await client.get(f'/api/v1/articles/receipt:{ident}')
    assert response.status_code == 200, response.text
    item = response.json()['item']
    assert item['receipt_id'] == ident and item['receipt_status'] == 'linked' and item['transport'] is None
    assert item['provenance']['original'] == 'revision evidence'
    assert item['provenance']['pre_0007_receipt'] == evidence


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
                    "article_latest", "quarantine_records", "import_manifests",
                    "jobs", "job_attempts", "job_items", "artifacts", "report_definitions", "schedules",
                    "alert_rules", "alert_evaluations", "incidents", "incident_events", "silences",
                    "notification_outbox", "analytics_rollups"} <= tables
            indexes = {row[0] for row in connection.execute(text("SELECT indexname FROM pg_indexes WHERE schemaname = current_schema()"))}
            assert {"ix_article_scraped", "ix_article_source_scraped", "ix_article_fingerprint", "ix_article_search",
                    "ix_result_category_time", "ix_result_sentiment_time", "ix_result_input"} <= indexes
            connection.execute(text("INSERT INTO article_revisions(id,url_hash,fingerprint,title,text,url,source,origin,provenance) VALUES ('r','url-hash','body-hash','Fixture','Preserved Unicode café','https://example.test','example.test','raw','{}')"))
            connection.execute(text("INSERT INTO import_manifests(id,path_id,file_hash,row_cursor,status,coverage) VALUES ('fixture','path','hash',7,'pending','{}')"))
            command.downgrade(config, "0004b_job_attempt_policy")
            connection.execute(text("INSERT INTO users(id,subject,email,role) VALUES ('legacy','local:legacy','legacy@example.test','analyst')"))
            connection.execute(text("INSERT INTO report_definitions(id,owner_id,title) VALUES ('report','legacy','Legacy report')"))
            connection.execute(text("""
                INSERT INTO schedules(id,owner_id,report_id,job_type,timezone,paused,next_run_at)
                VALUES ('schedule','legacy','report','report','UTC',false,'2026-11-01T09:00:00Z')
            """))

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
            assert connection.scalar(text("SELECT version_num FROM alembic_version")) == "0007_history_retention"
            row = connection.execute(text("SELECT paused, error_code FROM schedules WHERE id='schedule'")).one()
            assert row == (False, None)
            with pytest.raises(IntegrityError):
                with connection.begin_nested():
                    connection.execute(text("UPDATE schedules SET error_code='report_query' WHERE id='schedule'"))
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


def test_receipt_links_upgrade_preserves_populated_0002_state(database):
    from alembic import command
    from alembic.config import Config
    from app.domain.normalization import normalize,Transport
    from app.models.articles import ingest_receipts, article_revisions, article_observations
    from test_article_projection import article, RECEIVED
    import hashlib, json

    url, options = database
    engine = create_engine(url, connect_args=options)
    try:
        with engine.begin() as connection:
            config = Config("alembic.ini")
            config.attributes["connection"] = connection
            command.downgrade(config, "0002")
            payload = article()
            transport = Transport("migration", "raw", 0, 1)
            digest = hashlib.sha256(json.dumps(payload).encode()).hexdigest()
            normalized = normalize(payload, transport, RECEIVED, "raw", digest)
            connection.execute(
                ingest_receipts.insert().values(
                    id=transport.receipt_id,
                    cluster_generation="migration",
                    topic="raw",
                    partition=0,
                    offset=1,
                    received_at=RECEIVED,
                    payload_hash=digest,
                    payload_json=payload,
                    origin="raw",
                )
            )
            connection.execute(article_revisions.insert().values(**normalized.revision))
            connection.execute(article_observations.insert().values(**normalized.observation))
            command.upgrade(config, "head")
            row = connection.execute(select(ingest_receipts)).mappings().one()
            assert row["payload_json"] == payload and row["revision_id"] is None and row["observation_id"] is None
            assert connection.scalar(text("SELECT count(*) FROM article_observations")) == 1
            indexes = {index["name"] for index in inspect(connection).get_indexes("ingest_receipts")}
            assert {"ix_receipt_received", "ix_receipt_revision", "ix_ingest_receipts_updated"} <= indexes
    finally:
        engine.dispose()


def test_topic_identity_migration_preserves_legacy_rows_without_backfill(database):
    from alembic import command
    from alembic.config import Config
    url,options=database
    engine=create_engine(url,connect_args=options)
    try:
        with engine.begin() as connection:
            config=Config("alembic.ini"); config.attributes["connection"]=connection
            command.downgrade(config,"0003")
            connection.execute(text("INSERT INTO consumer_offsets(group_name,cluster_generation,topic,partition,next_offset,owner_epoch) VALUES ('g','c','topic',0,7,3)"))
            connection.execute(text("INSERT INTO consumer_coverage(group_name,cluster_generation,topic,partition,initial_earliest,initial_highwater,next_offset,complete_through,gaps,status) VALUES ('g','c','topic',0,0,10,7,6,'[]','catching_up')"))
            command.upgrade(config,"head")
            assert connection.execute(text("SELECT next_offset,owner_epoch,topic_id FROM consumer_offsets")).one()==(7,3,None)
            assert connection.execute(text("SELECT initial_earliest,initial_highwater,next_offset,complete_through,topic_id FROM consumer_coverage")).one()==(0,10,7,6,None)
            command.downgrade(config,"0003")
            assert connection.scalar(text("SELECT next_offset FROM consumer_offsets"))==7
            command.upgrade(config,"head")
    finally:
        engine.dispose()
