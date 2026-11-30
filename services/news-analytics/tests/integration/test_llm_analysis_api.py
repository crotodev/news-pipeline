"""Authenticated detail uses one retained analysis receipt per article selection."""

import hashlib
import json
import os
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select, update

from test_article_projection import article
from test_auth import add_user, auth_env, login

from app.domain.identity import stable_id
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
@pytest.mark.parametrize("fixture", ["formatted", "escaped_nul", "too_deep", "historical_quarantine"])
async def test_archive_job_preserves_exact_analysis_source_and_linkage(auth_env, tmp_path, fixture):
    from app.jobs.worker import Worker
    from test_history_import import configured, queued

    archive_row = article("llm-enabled.json")
    archive_row.pop("_pipeline")
    analysis = json.loads(archive_row["llm_analysis"])
    has_escaped_nul = fixture in {"escaped_nul", "historical_quarantine"}
    analysis["summary"] = "Résumé" + ("\x00 remains escaped on the wire" if has_escaped_nul else "")
    source = "  " + json.dumps(dict(reversed(list(analysis.items()))), ensure_ascii=True, indent=2) + "\n "
    if fixture == "too_deep":
        source = "[" * 2048 + "0" + "]" * 2048
    archive_row["llm_analysis"] = source
    env = await configured(auth_env, tmp_path, [archive_row])
    _, client, factory = env
    file_sha = hashlib.sha256((tmp_path / "legacy.parquet").read_bytes()).hexdigest()
    # Use the former object-based archive format for the projection fingerprint.
    projected = {**archive_row, "llm_analysis": json.loads(source) if fixture != "too_deep" else source}
    projection_wire = json.dumps(
        projected, ensure_ascii=False, separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")
    digest = hashlib.sha256(projection_wire).hexdigest()

    if fixture == "historical_quarantine":
        async with factory() as session:
            historical = await ArticleRepository(session).ingest(
                projection_wire, ImportTransport(file_sha, 0, "enriched", {"format": "legacy"}),
                received_at=datetime.now(timezone.utc), origin="import", import_kind="enriched",
            )
        assert historical.quarantined

    store, job_id = await queued(env)
    await Worker(store, "analysis-archive-fixture").run_once()
    job = await client.get("/api/v1/jobs/" + job_id)
    assert job.json()["item"]["state"] == "succeeded"
    async with factory() as session:
        receipt = (await session.execute(
            select(ingest_receipts).where(ingest_receipts.c.origin == "import")
        )).mappings().one()

    item = await detail(client, "receipt", receipt["id"])
    assert receipt["payload_hash"] == digest
    if fixture == "historical_quarantine":
        assert receipt["id"] == historical.receipt_id
        assert item["receipt_status"] == "quarantined"
        assert item["llm_analysis"]["status"] == "unavailable"
        return
    assert item["receipt_status"] == "linked"
    assert item["transport"] is None
    assert item["text"] == archive_row["text"]
    assert receipt["payload_json"]["llm_analysis"] == source
    retained = item["llm_analysis"]
    assert retained["evidence"]["receipt_id"] == receipt["id"]
    if fixture == "too_deep":
        assert retained["status"] == "malformed"
        assert retained["raw_analysis"] is None
        return
    assert retained["status"] == "available"
    assert retained["raw_analysis"] == source
    assert retained["analysis"] == analysis

    assert receipt["import_provenance"]["file_sha256"] == file_sha
    assert item["result_id"] == stable_id("legacy-processing-v1", digest)
    async with factory() as session:
        assert await session.scalar(select(inference_results.c.llm_json).where(
            inference_results.c.id == item["result_id"],
        )) == (source if fixture == "escaped_nul" else analysis)

    if fixture == "formatted":
        # A separate catalog for this exact Parquet file re-enters projection
        # through the same archive receipt and normalized wire identity.
        settings = env[0].state.settings
        settings.import_catalog["repeat"] = settings.import_catalog["legacy"]
        repeat = await client.post(
            "/api/v1/operations/imports", json={"catalog_id": "repeat"},
            headers={"Idempotency-Key": "repeat-analysis-archive"},
        )
        assert repeat.status_code == 200, repeat.text
        await Worker(store, "repeat-analysis-archive").run_once()
        job = await client.get("/api/v1/jobs/" + repeat.json()["item"]["id"])
        assert job.json()["item"]["state"] == "succeeded"
        async with factory() as session:
            repeated = (await session.execute(
                select(ingest_receipts).where(ingest_receipts.c.origin == "import")
            )).mappings().one()
        assert repeated["id"] == receipt["id"]
        assert repeated["payload_hash"] == digest
        assert repeated["payload_json"]["llm_analysis"] == source
        canonical = await detail(client, "revision", item["revision_id"])
        assert canonical["result_id"] == item["result_id"]
        assert canonical["llm_analysis"]["evidence"] == retained["evidence"]
        assert canonical["llm_analysis"]["raw_analysis"] == source
