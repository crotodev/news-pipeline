"""Real PostgreSQL projection behavior; every test owns an isolated schema."""
import copy
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import pytest
import pytest_asyncio
from sqlalchemy import create_engine, text
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

pytestmark = [pytest.mark.integration, pytest.mark.skipif(
    os.getenv("ANALYTICS_INTEGRATION") != "1", reason="requires Compose PostgreSQL")]
UTC = timezone.utc
RECEIVED = datetime(2026, 10, 18, tzinfo=UTC)


@pytest.fixture
def database():
    from alembic import command
    from alembic.config import Config

    schema = "projection_" + uuid4().hex
    url = os.environ["ANALYTICS_DATABASE_URL"]
    admin = create_engine(url)
    with admin.begin() as connection:
        connection.execute(text(f'CREATE SCHEMA "{schema}"'))
    options = {"options": f"-c search_path={schema}"}
    migration_engine = create_engine(url, connect_args=options)
    with migration_engine.begin() as connection:
        config = Config("alembic.ini")
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
    yield url, options
    migration_engine.dispose()
    with admin.begin() as connection:
        connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
    admin.dispose()


@pytest_asyncio.fixture
async def repository(database):
    from app.repositories.articles import ArticleRepository

    url, options = database
    engine = create_async_engine(url, connect_args=options)
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        yield ArticleRepository(session), session
    await engine.dispose()


def article(name="raw-valid.json"):
    from app.domain.contracts import CONTRACT_DIRECTORY
    return json.loads((CONTRACT_DIRECTORY / name).read_text())


async def ingest(repo, payload, offset=1, *, origin="raw", received=RECEIVED):
    from app.domain.normalization import Transport
    wire = payload if isinstance(payload, bytes) else json.dumps(payload, ensure_ascii=False).encode()
    return await repo.ingest(wire, Transport("test-cluster", origin + "-news", 0, offset),
                             received_at=received, origin=origin)


async def rows(session, table):
    result = await session.execute(text(f"SELECT * FROM {table}"))
    values = [dict(row) for row in result.mappings()]
    await session.rollback()
    return values


def test_projection_repository_is_available():
    assert Path("app/repositories/articles.py").exists(), "article projection repository is missing"


@pytest.mark.asyncio
@pytest.mark.parametrize('archive_first', [False, True])
async def test_physical_raw_is_authoritative_over_archive_for_same_event(repository, archive_first):
    from datetime import timedelta
    from app.domain.normalization import ImportTransport, Transport

    repo, session = repository
    data = article()
    event_id = data['_pipeline']['event_id']
    data['_pipeline'].update(cluster_generation=None, topic=None, partition=None, offset=None)
    wire = json.dumps(data).encode()
    live = Transport('physical-generation', 'raw_news', 1, 29, RECEIVED)
    archive = next(transport for n in range(100) if (transport := ImportTransport(f'{n:064x}', 0, 'raw', {'format': 'legacy'})).receipt_id < live.receipt_id)

    async def deliver_live():
        return await repo.ingest(wire, live, received_at=RECEIVED, origin='raw')

    async def deliver_archive():
        return await repo.ingest(wire, archive, received_at=RECEIVED + timedelta(hours=1), origin='import', import_kind='raw')

    sequence = (deliver_archive, deliver_live) if archive_first else (deliver_live, deliver_archive)
    for deliver in sequence:
        result = await deliver()
        assert not result.quarantined and result.event_id == event_id

    observation = (await rows(session, 'article_observations'))[0]
    assert observation['raw_receipt_id'] == live.receipt_id
    assert observation['transport_order'] == live.order and observation['received_at'] == RECEIVED
    assert 'archive_import' not in observation['quality_flags']
    latest = (await rows(session, 'article_latest'))[0]
    assert latest['observation_id'] == event_id and latest['ordering_key'] == observation['ordering_key']
    receipts = {row['id']: row for row in await rows(session, 'ingest_receipts')}
    assert set(receipts) == {live.receipt_id, archive.receipt_id}
    assert all(row['observation_id'] == event_id for row in receipts.values())
    assert receipts[live.receipt_id]['kafka_timestamp'] == RECEIVED
    assert receipts[archive.receipt_id]['import_provenance'] == {'format': 'legacy'}


@pytest.mark.asyncio
async def test_duplicate_receipt_is_idempotent_but_distinct_receipts_are_retained(repository):
    repo, session = repository
    first = await ingest(repo, article())
    duplicate = await ingest(repo, article())
    await ingest(repo, article(), 2)
    assert first.receipt_id == duplicate.receipt_id
    assert duplicate.duplicate is True
    assert len(await rows(session, "ingest_receipts")) == 2
    assert len(await rows(session, "article_revisions")) == 1
    assert len(await rows(session, "article_observations")) == 1


@pytest.mark.asyncio
async def test_same_url_two_revisions_and_late_event_cannot_replace_newer(repository):
    repo, session = repository
    newer = article()
    newer.update(text="Second body", fingerprint="second-fingerprint", scraped_at="2026-10-17T13:00:00Z")
    newer.pop("_pipeline")
    await ingest(repo, newer, 2)
    await ingest(repo, article(), 1)
    revisions = await rows(session, "article_revisions")
    latest = (await rows(session, "article_latest"))[0]
    assert len(revisions) == 2
    assert next(r for r in revisions if r["id"] == latest["revision_id"])["text"] == "Second body"


@pytest.mark.asyncio
@pytest.mark.parametrize("enriched_first", [True, False])
async def test_raw_and_enriched_reconcile_either_order_and_preserve_results(repository, enriched_first):
    repo, session = repository
    sequence = [(article("enriched-valid.json"), "enriched"), (article(), "raw")]
    if not enriched_first:
        sequence.reverse()
    first = await ingest(repo, sequence[0][0], origin=sequence[0][1])
    if enriched_first:
        observation = (await rows(session, "article_observations"))[0]
        assert observation["raw_receipt_id"] is None
    await ingest(repo, sequence[1][0], origin=sequence[1][1])
    await ingest(repo, article(), 3)
    observation = (await rows(session, "article_observations"))[0]
    result = (await rows(session, "inference_results"))[0]
    latest = (await rows(session, "article_latest"))[0]
    assert observation["raw_receipt_id"] is not None
    assert result["input_event_id"] == article()["_pipeline"]["event_id"]
    assert result["sentiment_score"] == 0.9
    assert latest["result_id"] == result["id"]
    assert len(await rows(session, "inference_attempts")) == 1


@pytest.mark.asyncio
async def test_attempt_outcome_time_and_success_choose_result_not_receipt_time(repository):
    repo, session = repository
    newer = article("enriched-valid.json")
    older = copy.deepcopy(newer)
    older.update(sentiment_score=0.1, sentiment_inferred_at="2026-10-17T12:00:01Z",
                 category_inferred_at="2026-10-17T12:00:01Z")
    failed = copy.deepcopy(newer)
    failed.update(sentiment_label=None, sentiment_score=None, sentiment_error="unavailable",
                  category_label=None, category_score=None, category_error="unavailable",
                  sentiment_inferred_at="2026-10-17T14:00:00Z", category_inferred_at="2026-10-17T14:00:00Z")
    for offset, value in enumerate([newer, failed, older], 1):
        await ingest(repo, value, offset, origin="enriched")
    result = (await rows(session, "inference_results"))[0]
    assert result["sentiment_score"] == 0.9
    assert len(await rows(session, "inference_attempts")) == 3


@pytest.mark.asyncio
async def test_distinct_processing_versions_and_replay_ids_are_separate(repository):
    from app.domain.identity import processing_id
    repo, session = repository
    for index in range(3):
        value = article("enriched-valid.json")
        metadata = value["_pipeline"]
        if index == 1:
            metadata["model_versions"]["sentiment"] = "sentiment-2"
        if index == 2:
            metadata["replay_id"] = "replay-1"
        metadata["processing_id"] = processing_id(metadata["event_id"], metadata["pipeline_version"],
            metadata["preprocessing_version"], metadata["model_versions"], metadata.get("replay_id"))
        await ingest(repo, value, index, origin="enriched")
    assert len(await rows(session, "inference_results")) == 3


@pytest.mark.asyncio
@pytest.mark.parametrize("score", [-0.1, 1.1, "bad", True, 10 ** 400], ids=["negative", "above-one", "text", "boolean", "huge-integer"])
async def test_invalid_optional_confidence_keeps_article_with_quality_flag(repository, score):
    repo, session = repository
    value = article("enriched-valid.json")
    value["sentiment_score"] = score
    await ingest(repo, value, origin="enriched")
    result = (await rows(session, "inference_results"))[0]
    assert result["sentiment_score"] is None
    assert "invalid_sentiment_score" in result["provenance"]["quality_flags"]
    assert len(await rows(session, "article_revisions")) == 1


@pytest.mark.asyncio
async def test_null_publication_and_invalid_scrape_use_explicit_received_fallback(repository):
    repo, session = repository
    value = article()
    value.update(published_at=None, scraped_at="invalid")
    await ingest(repo, value)
    revision = (await rows(session, "article_revisions"))[0]
    observation = (await rows(session, "article_observations"))[0]
    assert revision["published_at"] is None
    assert observation["scraped_at"] is None
    assert "received_at_fallback" in observation["quality_flags"]
    assert (await rows(session, "article_latest"))[0]["ordering_key"][0] == "2026-10-18T00:00:00.000000Z"


@pytest.mark.asyncio
async def test_legacy_identity_uses_stripped_body_and_preserves_hash_with_unknown_linkage(repository):
    import hashlib
    repo, session = repository
    await ingest(repo, article("enriched-legacy.json"), origin="enriched")
    revision = (await rows(session, "article_revisions"))[0]
    result = (await rows(session, "inference_results"))[0]
    assert revision["url_hash"] == "supplied-canonical-url-hash"
    assert revision["fingerprint"] == hashlib.sha256(b"Legacy body.").hexdigest()
    assert result["input_event_id"] is None
    assert result["model_version_ids"] is None
    assert "legacy_ambiguous_order" in result["provenance"]["quality_flags"]


@pytest.mark.asyncio
@pytest.mark.parametrize("wire", [b"\xffinvalid", b'{"title":', b'{"text": "x", "url":"u", "source":"s", "_pipeline":{}}',
    b'{"sentiment_score":NaN}', b"x" * (2 * 1024 * 1024 + 1)], ids=["bad-utf8", "bad-json", "bad-schema", "nonfinite", "oversized"])
async def test_bad_payload_is_durably_quarantined_with_bounded_preview(repository, wire):
    import hashlib
    repo, session = repository
    outcome = await ingest(repo, wire)
    assert outcome.quarantined
    receipts = await rows(session, "ingest_receipts")
    quarantine = (await rows(session, "quarantine_records"))[0]
    assert receipts[0]["payload_hash"] == hashlib.sha256(wire).hexdigest()
    assert len(quarantine["preview"].encode()) <= 4096
    assert len(await rows(session, "article_revisions")) == 0


@pytest.mark.asyncio
async def test_unicode_search_vector_and_parameterized_search(repository):
    repo, session = repository
    value = article()
    value.update(title="Café science", text="Unicode naïve research", published_at="broken")
    await ingest(repo, value)
    result = await session.scalar(text("SELECT count(*) FROM article_revisions WHERE search_vector @@ websearch_to_tsquery('simple', :query)"), {"query": "naïve"})
    assert result == 1
    await session.rollback()
    assert "invalid_published_at" in (await rows(session, "article_revisions"))[0]["provenance"]["quality_flags"]


@pytest.mark.asyncio
async def test_immutable_transport_conflict_does_not_mutate_projection(repository):
    repo, session = repository
    await ingest(repo, article())
    changed = article()
    changed["text"] = "conflicting payload"
    with pytest.raises(ValueError, match="transport_payload_conflict"):
        await ingest(repo, changed)
    assert (await rows(session, "article_revisions"))[0]["text"] == "Body version one."


@pytest.mark.asyncio
async def test_source_transport_order_breaks_equal_scrape_time_ties(repository):
    repo, session = repository
    low = article()
    high = article()
    high["text"] = "higher source offset"
    high["fingerprint"] = "higher-source"
    high["_pipeline"].update(event_id="source-high", revision_id=None, offset=43)
    low["_pipeline"].update(event_id="source-low", revision_id=None, offset=42)
    await ingest(repo, high, 1)
    await ingest(repo, low, 99)
    latest = (await rows(session, "article_latest"))[0]
    assert latest["observation_id"] == "source-high"


@pytest.mark.asyncio
async def test_equal_source_order_uses_immutable_event_id(repository):
    repo, session = repository
    for offset, event in enumerate(["event-z", "event-a"]):
        value = article()
        value["_pipeline"]["event_id"] = event
        await ingest(repo, value, offset)
    assert (await rows(session, "article_latest"))[0]["observation_id"] == "event-z"


@pytest.mark.asyncio
async def test_latest_revision_does_not_borrow_older_revision_result(repository):
    repo, session = repository
    await ingest(repo, article("enriched-valid.json"), origin="enriched")
    value = article()
    value.update(text="new unprocessed revision", fingerprint="not-inferred", scraped_at="2026-10-17T15:00:00Z")
    value.pop("_pipeline")
    await ingest(repo, value, 2)
    assert (await rows(session, "article_latest"))[0]["result_id"] is None


@pytest.mark.asyncio
async def test_result_ties_are_arrival_independent_and_no_receipt_time_selects_newest(repository):
    repo, session = repository
    low = article("enriched-valid.json")
    high = copy.deepcopy(low)
    low["sentiment_inferred_at"] = low["category_inferred_at"] = None
    high["sentiment_inferred_at"] = high["category_inferred_at"] = None
    low["sentiment_score"] = 0.2
    high["sentiment_score"] = 0.7
    await ingest(repo, low, 1, origin="enriched")
    await ingest(repo, high, 2, origin="enriched")
    first = (await rows(session, "inference_results"))[0]
    # New transport receipts in reversed order cannot change the canonical tie.
    await ingest(repo, high, 3, origin="enriched", received=datetime(2026, 10, 19, tzinfo=UTC))
    await ingest(repo, low, 4, origin="enriched", received=datetime(2026, 10, 20, tzinfo=UTC))
    final = (await rows(session, "inference_results"))[0]
    assert first["sentiment_score"] == final["sentiment_score"]
    assert "legacy_ambiguous_order" in final["provenance"]["quality_flags"]
    assert len(await rows(session, "inference_attempts")) == 4


@pytest.mark.asyncio
async def test_projection_and_offsets_share_caller_transaction_rollback(repository):
    from app.domain.normalization import Transport
    repo, session = repository
    wire = json.dumps(article()).encode()
    with pytest.raises(RuntimeError, match="abort-test"):
        async with session.begin():
            await repo.project(wire, Transport("cluster", "raw", 0, 1), received_at=RECEIVED)
            await session.execute(text("INSERT INTO consumer_offsets(group_name,cluster_generation,topic,partition,next_offset,owner_epoch) VALUES ('g','cluster','raw',0,2,1)"))
            raise RuntimeError("abort-test")
    assert await rows(session, "ingest_receipts") == []
    assert await rows(session, "article_latest") == []
    assert await rows(session, "consumer_offsets") == []


@pytest.mark.asyncio
async def test_coverage_state_retains_explicit_gaps_and_does_not_advance_implicitly(repository):
    repo, session = repository
    async with session.begin():
        await session.execute(text("INSERT INTO consumer_coverage(group_name,cluster_generation,topic,partition,initial_earliest,initial_highwater,next_offset,complete_through,gaps,status) VALUES ('g','cluster','raw',0,5,20,8,7,'[[8,10]]','gapped')"))
    await ingest(repo, article(), 100)
    coverage = (await rows(session, "consumer_coverage"))[0]
    assert coverage["gaps"] == [[8, 10]]
    assert coverage["complete_through"] == 7
    assert coverage["next_offset"] == 8
    assert coverage["initial_highwater"] == 20


@pytest.mark.asyncio
@pytest.mark.parametrize("bad_field", ["source", "title", "text", "url"])
async def test_invalid_required_article_fields_are_quarantined(repository, bad_field):
    repo, session = repository
    value = article()
    value[bad_field] = {"invalid": "type"}
    result = await ingest(repo, value)
    assert result.quarantined
    assert len(await rows(session, "quarantine_records")) == 1


@pytest.mark.asyncio
async def test_nul_in_json_is_quarantined_instead_of_failing_database_write(repository):
    repo, session = repository
    value = article()
    value["text"] = "nul\x00body"
    result = await ingest(repo, value)
    assert result.quarantined
    assert len(await rows(session, "quarantine_records")) == 1


@pytest.mark.asyncio
async def test_unknown_url_hash_fallback_is_named_and_naive_timestamps_flagged(repository):
    repo, session = repository
    value = article()
    value.pop("url_hash")
    value.pop("_pipeline")
    value["scraped_at"] = "2026-10-17T12:00:00"
    await ingest(repo, value)
    revision = (await rows(session, "article_revisions"))[0]
    assert "url_hash_fallback_sha256_exact_url" in revision["provenance"]["quality_flags"]
    assert "invalid_scraped_at" in revision["provenance"]["quality_flags"]


@pytest.mark.asyncio
async def test_duplicate_quarantine_is_idempotent(repository):
    repo, session = repository
    await ingest(repo, b"invalid")
    second = await ingest(repo, b"invalid")
    assert second.duplicate and second.quarantined
    assert len(await rows(session, "quarantine_records")) == 1


@pytest.mark.asyncio
async def test_binary_nul_preview_is_bounded_after_replacement(repository):
    repo, session = repository
    result = await ingest(repo, b"\x00" * 5000)
    assert result.quarantined
    record = (await rows(session, "quarantine_records"))[0]
    assert len(record["preview"].encode()) <= 4096


@pytest.mark.asyncio
async def test_raw_source_fields_replace_enriched_placeholder_preserving_result(repository):
    repo, session = repository
    enriched = article("enriched-valid.json")
    enriched["title"] = "derived placeholder title"
    await ingest(repo, enriched, origin="enriched")
    await ingest(repo, article(), origin="raw")
    revision = (await rows(session, "article_revisions"))[0]
    assert revision["title"] == "A science update"
    assert revision["origin"] == "raw"
    assert (await rows(session, "article_latest"))[0]["result_id"] is not None


@pytest.mark.asyncio
async def test_concurrent_different_revisions_keep_newest_projection(database):
    import asyncio
    from app.repositories.articles import ArticleRepository
    url, options = database
    engine = create_async_engine(url, connect_args=options)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async def send(offset):
        value = article()
        value.pop("_pipeline")
        value.update(text=f"concurrent body {offset}", fingerprint=f"concurrent-{offset}",
                     scraped_at=f"2026-10-17T12:00:0{offset}Z")
        async with factory() as session:
            await ingest(ArticleRepository(session), value, offset)
    try:
        await asyncio.gather(*(send(i) for i in [3, 1, 2]))
        async with factory() as session:
            latest = (await rows(session, "article_latest"))[0]
            revisions = await rows(session, "article_revisions")
            assert len(revisions) == 3
            assert next(r for r in revisions if r["id"] == latest["revision_id"])["text"] == "concurrent body 3"
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_source_offsets_keep_full_kafka_64_bit_range(repository):
    repo, session = repository
    value = article()
    value["_pipeline"]["offset"] = 2 ** 40
    await ingest(repo, value, 2 ** 40)
    assert (await rows(session, "article_latest"))[0]["ordering_key"][4] == 2 ** 40


@pytest.mark.asyncio
@pytest.mark.parametrize("scraped_at", [None, "invalid"])
async def test_enriched_placeholder_fallback_is_arrival_independent_and_raw_stays_authoritative(repository, scraped_at):
    repo, session = repository
    value = article("enriched-valid.json")
    value["scraped_at"] = scraped_at
    event_id = value["_pipeline"]["event_id"]
    competitor = article()
    competitor.update(text="competing revision", fingerprint="competing-revision",
                      scraped_at="2026-10-17T14:00:00Z")
    competitor["_pipeline"].update(event_id="competitor", revision_id=None)

    async def snapshot():
        observation = next(row for row in await rows(session, "article_observations")
                           if row["event_id"] == event_id)
        latest = (await rows(session, "article_latest"))[0]
        return tuple({key: val for key, val in row.items()
                      if key not in ("created_at", "updated_at")} for row in (observation, latest))

    snapshots = []
    for receipt_order in ([(1, 13), (2, 15)], [(2, 15), (1, 13)]):
        async with session.begin():
            await session.execute(text("TRUNCATE ingest_receipts, article_revisions CASCADE"))
        await ingest(repo, competitor, 10)
        for offset, hour in receipt_order:
            await ingest(repo, value, offset, origin="enriched",
                         received=datetime(2026, 10, 17, hour, tzinfo=UTC))
        snapshots.append(await snapshot())

        # Raw source metadata overrides either placeholder winner, even when older.
        raw = await ingest(repo, article(), 11)
        authoritative = await snapshot()
        await ingest(repo, value, 3, origin="enriched",
                     received=datetime(2026, 10, 17, 17, tzinfo=UTC))
        assert await snapshot() == authoritative
        assert authoritative[0]["raw_receipt_id"] == raw.receipt_id
        assert authoritative[1]["observation_id"] == "competitor"

    assert snapshots[0] == snapshots[1]
    assert snapshots[0][0]["received_at"] == datetime(2026, 10, 17, 15, tzinfo=UTC)
    assert snapshots[0][0]["raw_receipt_id"] is None
    assert snapshots[0][1]["observation_id"] == event_id
    assert snapshots[0][1]["ordering_key"][0] == "2026-10-17T15:00:00.000000Z"


@pytest.mark.asyncio
async def test_enriched_placeholder_equal_source_and_receipt_times_use_stable_metadata_tie(repository):
    repo, session = repository
    snapshots = []
    for receipts in ([(1, "replay-a"), (2, "replay-z")], [(2, "replay-z"), (1, "replay-a")]):
        async with session.begin():
            await session.execute(text("TRUNCATE ingest_receipts, article_revisions CASCADE"))
        for offset, replay_id in receipts:
            value = article("enriched-valid.json")
            value["_pipeline"].update(replay_id=replay_id, processing_id=None)
            await ingest(repo, value, offset, origin="enriched")
        observation = (await rows(session, "article_observations"))[0]
        latest = (await rows(session, "article_latest"))[0]
        snapshots.append(tuple({key: val for key, val in row.items()
                                if key not in ("created_at", "updated_at")}
                               for row in (observation, latest)))

    assert snapshots[0] == snapshots[1]
    assert snapshots[0][0]["replay_id"] == "replay-z"


@pytest.mark.asyncio
@pytest.mark.parametrize("lineage", ["absent", None, ""], ids=["absent", "null", "empty"])
async def test_replay_without_original_lineage_cannot_merge_different_physical_inputs(repository, lineage):
    from app.domain.identity import processing_id

    repo, session = repository
    value = article("enriched-valid.json")
    metadata = value["_pipeline"]
    metadata.update(replay_id="explicit-replay", event_id="physical-first")
    if lineage == "absent":
        metadata.pop("replay_of", None)
    else:
        metadata["replay_of"] = lineage
    metadata["processing_id"] = processing_id(
        metadata["event_id"], metadata.get("pipeline_version"),
        metadata.get("preprocessing_version"), metadata["model_versions"], metadata["replay_id"])

    if lineage == "":
        # The existing schema rejects empty strings before projection.
        assert (await ingest(repo, value, 1, origin="enriched")).quarantined
        value["_pipeline"]["event_id"] = "physical-second"
        assert (await ingest(repo, value, 2, origin="enriched")).quarantined
        assert len(await rows(session, "quarantine_records")) == 2
        assert await rows(session, "inference_results") == []
        assert await rows(session, "inference_attempts") == []
        return

    # Incomplete lineage still follows the existing same-input behavior.
    assert not (await ingest(repo, value, 1, origin="enriched")).quarantined
    assert not (await ingest(repo, value, 2, origin="enriched")).quarantined
    different = copy.deepcopy(value)
    different["_pipeline"]["event_id"] = "physical-second"
    different["sentiment_score"] = 0.1
    with pytest.raises(ValueError, match="processing_revision_conflict"):
        await ingest(repo, different, 3, origin="enriched")

    result = (await rows(session, "inference_results"))[0]
    assert result["input_event_id"] == "physical-first"
    assert result["sentiment_score"] == value["sentiment_score"]
    assert len(await rows(session, "ingest_receipts")) == 2
    assert len(await rows(session, "article_observations")) == 1
    assert len(await rows(session, "inference_attempts")) == 2
