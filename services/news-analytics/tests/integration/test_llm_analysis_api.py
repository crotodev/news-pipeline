"""Authenticated detail uses one retained analysis receipt per article selection."""

import json
import os
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select, update

from test_article_projection import article
from test_auth import add_user, auth_env, login

from app.domain.normalization import ImportTransport, Transport
from app.models.articles import inference_results, ingest_receipts
from app.repositories.articles import ArticleRepository

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(os.getenv("ANALYTICS_INTEGRATION") != "1", reason="requires Compose PostgreSQL"),
]


def wire(value):
    return json.dumps(value, ensure_ascii=False).encode("utf-8")


async def detail(client, grain, key):
    response = await client.get(f"/api/v1/articles/{grain}:{key}")
    assert response.status_code == 200, response.text
    return response.json()["item"]


@pytest.mark.asyncio
async def test_optional_analysis_is_only_exposed_by_authenticated_detail(auth_env):
    _, client, factory = auth_env
    enabled = article("llm-enabled.json")
    disabled = article("llm-disabled.json")
    key = enabled["_pipeline"]["revision_id"]
    path = f"/api/v1/articles/revision:{key}"
    assert (await client.get(path)).status_code == 401
    assert (await client.get("/api/v1/capabilities")).status_code == 401

    await add_user(factory)
    await login(client)
    capabilities = (await client.get("/api/v1/capabilities")).json()
    assert capabilities["llm_analysis"] == "retained_article_detail"
    assert "ollama" not in capabilities["integrations"]
    now = datetime.now(timezone.utc)
    async with factory() as session:
        repo = ArticleRepository(session)
        enabled_receipt = await repo.ingest(
            wire(enabled), Transport("analysis-test", "enriched", 0, 1),
            received_at=now, origin="enriched",
        )
        disabled_receipt = await repo.ingest(
            wire(disabled), Transport("analysis-test", "enriched", 0, 2),
            received_at=now, origin="enriched",
        )
    result = (await detail(client, "receipt", enabled_receipt.receipt_id))["llm_analysis"]
    assert result["status"] == "available"
    assert result["analysis"] == json.loads(enabled["llm_analysis"])
    assert result["raw_analysis"] == enabled["llm_analysis"]
    assert result["model"] == enabled["llm_model"]
    assert result["inferred_at"] == enabled["llm_inferred_at"]
    assert (await detail(client, "receipt", disabled_receipt.receipt_id))["llm_analysis"]["status"] == "disabled"
    for route in ("/api/v1/articles", path + "/lineage", path + "/revisions"):
        response = await client.get(route, params={"grain": "receipt", "time_basis": "received"})
        assert response.status_code == 200, response.text
        assert "llm_analysis" not in response.text
        assert enabled["llm_analysis"] not in response.text


@pytest.mark.asyncio
async def test_same_processing_attempts_import_expiry_and_revisions_stay_distinct(auth_env):
    _, client, factory = auth_env
    await add_user(factory)
    await login(client)
    now = datetime.now(timezone.utc)
    enabled = article("llm-enabled.json")
    processed = json.loads(enabled["llm_analysis"])
    previous = enabled | {
        "llm_analysis": None,
        "llm_inferred_at": "2026-10-17T12:00:01Z",
        "llm_error": "Recorded failure from attempt one",
    }
    imported = enabled | {"llm_analysis": processed | {"summary": "Imported selected analysis"}}
    archive = ImportTransport(
        "1" * 64, 0, "enriched", {"kind": "enriched", "format": "committed"},
    )
    distinct_revision = article("llm-disabled.json")
    distinct_revision.pop("_pipeline")
    distinct_revision.update(fingerprint="revision-two", scraped_at=now.isoformat())
    async with factory() as session:
        repo = ArticleRepository(session)
        failure = await repo.ingest(
            wire(previous), Transport("analysis-test", "enriched", 0, 1),
            received_at=now, origin="enriched",
        )
        winner = await repo.ingest(
            wire(imported), archive, received_at=now + timedelta(seconds=1),
            origin="import", import_kind="enriched",
        )
        repeat = await repo.ingest(
            wire(imported), ImportTransport("2" * 64, 1, "enriched", archive.provenance),
            received_at=now + timedelta(seconds=2), origin="import", import_kind="enriched",
        )
        raw = await repo.ingest(
            wire(article()), Transport("analysis-test", "raw", 0, 1), received_at=now, origin="raw",
        )
        newer_revision = await repo.ingest(
            wire(distinct_revision), Transport("analysis-test", "enriched", 0, 2),
            received_at=now, origin="enriched",
        )

    assert failure.processing_id == winner.processing_id == repeat.processing_id
    first = await detail(client, "receipt", failure.receipt_id)
    assert first["result_id"] == winner.processing_id
    assert first["llm_analysis"]["status"] == "error"
    assert first["llm_analysis"]["error"] == previous["llm_error"]
    assert first["llm_analysis"]["inferred_at"] == previous["llm_inferred_at"]
    assert first["llm_analysis"]["evidence"]["receipt_id"] == failure.receipt_id
    selected = await detail(client, "receipt", winner.receipt_id)
    assert selected["transport"] is None and selected["origin"] == "import"
    expected_evidence = {
        "revision_id": winner.revision_id,
        "processing_id": winner.processing_id,
        "receipt_id": winner.receipt_id,
        "origin": "import",
    }
    assert selected["llm_analysis"]["evidence"] == expected_evidence
    assert json.loads(selected["llm_analysis"]["raw_analysis"]) == imported["llm_analysis"]
    canonical = await detail(client, "revision", winner.revision_id)
    assert canonical["llm_analysis"]["evidence"] == expected_evidence
    assert canonical["llm_analysis"]["analysis"]["summary"] == "Imported selected analysis"
    assert (await detail(client, "receipt", raw.receipt_id))["llm_analysis"]["status"] == "unavailable"
    latest = await detail(client, "latest_article", enabled["url_hash"])
    assert latest["revision_id"] == newer_revision.revision_id
    assert latest["llm_analysis"]["status"] == "disabled"

    async with factory() as session, session.begin():
        await session.execute(update(ingest_receipts).where(ingest_receipts.c.id == winner.receipt_id).values(
            payload_json=None, payload_expired_at=now,
        ))
    for grain, key in (("receipt", winner.receipt_id), ("revision", winner.revision_id)):
        expired = await detail(client, grain, key)
        assert expired["text"] and expired["result_id"] == winner.processing_id
        assert expired["llm_analysis"]["status"] == "expired"
        assert expired["llm_analysis"]["evidence"] == expected_evidence
        assert expired["llm_analysis"]["raw_analysis"] is None
    assert (await detail(client, "receipt", repeat.receipt_id))["llm_analysis"]["status"] == "available"

    # Data stored before receipt pinning can only match an unambiguous exact attempt.
    async with factory() as session, session.begin():
        await session.execute(update(inference_results).where(inference_results.c.id == winner.processing_id).values(
            provenance=inference_results.c.provenance.op("-")("result_receipt_id"),
        ))
    assert (await detail(client, "revision", winner.revision_id))["llm_analysis"]["status"] == "unavailable"


@pytest.mark.asyncio
async def test_unpinned_unique_historical_evidence_and_database_byte_limit(auth_env):
    _, client, factory = auth_env
    await add_user(factory)
    await login(client)
    value = article("llm-enabled.json")
    value["llm_analysis"] = "é" * (32 * 1024)
    now = datetime.now(timezone.utc)
    async with factory() as session:
        result = await ArticleRepository(session).ingest(
            wire(value), Transport("analysis-test", "enriched", 0, 1), received_at=now, origin="enriched",
        )
        async with session.begin():
            await session.execute(update(inference_results).where(inference_results.c.id == result.processing_id).values(
                provenance=inference_results.c.provenance.op("-")("result_receipt_id"),
            ))
    for grain, key in (("receipt", result.receipt_id), ("revision", result.revision_id)):
        retained = (await detail(client, grain, key))["llm_analysis"]
        assert retained["status"] == "too_large"
        assert retained["evidence"]["receipt_id"] == result.receipt_id
        assert retained["raw_analysis"] is None



@pytest.mark.asyncio
async def test_archive_job_preserves_bounded_analysis_and_keeps_overdepth_optional_text(auth_env, tmp_path):
    from app.jobs.worker import Worker
    from test_history_import import configured, queued

    enabled = article("llm-enabled.json")
    enabled.pop("_pipeline")
    too_deep = "[" * 2048 + "0" + "]" * 2048
    malformed = {**enabled, "fingerprint": "malformed-archive-analysis",
                 "llm_analysis": too_deep}
    env = await configured(auth_env, tmp_path, [enabled, malformed])
    store, _ = await queued(env)
    await Worker(store, "analysis-archive-fixture").run_once()
    _, client, factory = env
    async with factory() as session:
        receipts = (await session.execute(
            select(ingest_receipts.c.id, ingest_receipts.c.payload_json).where(ingest_receipts.c.origin == "import")
        )).all()
    assert len(receipts) == 2
    for receipt in receipts:
        item = await detail(client, "receipt", receipt.id)
        analysis = item["llm_analysis"]
        assert item["transport"] is None
        assert item["receipt_status"] == "linked"
        assert analysis["evidence"]["receipt_id"] == receipt.id
        if isinstance(receipt.payload_json["llm_analysis"], dict):
            assert analysis["status"] == "available"
            assert analysis["analysis"] == json.loads(enabled["llm_analysis"])
        else:
            assert item["text"] == malformed["text"]
            assert receipt.payload_json["llm_analysis"] == too_deep
            assert analysis["status"] == "malformed"
            assert analysis["raw_analysis"] is None
