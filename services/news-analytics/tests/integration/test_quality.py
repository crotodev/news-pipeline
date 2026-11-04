"""Quality rules share exact cohorts across aggregate and article read models."""

import json
import os
from datetime import datetime, timedelta, timezone
import pytest
import pytest_asyncio
from sqlalchemy import select
from test_auth import auth_env, add_user, login
from test_article_projection import article

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.getenv("ANALYTICS_INTEGRATION") != "1", reason="requires Compose PostgreSQL"
    ),
]
RULES = [
    "missing_publication",
    "invalid_timestamp",
    "invalid_confidence",
    "partial_enrichment",
    "cross_url_fingerprint",
    "same_url_revisions",
    "repeated_receipt",
    "quarantined_receipt",
]


@pytest_asyncio.fixture
async def quality_env(auth_env):
    from app.repositories.articles import ArticleRepository
    from app.domain.normalization import Transport

    app, client, factory = auth_env
    await add_user(factory)
    csrf = (await login(client)).json()["csrf_token"]
    now = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(minutes=1)
    outcomes = []
    wires = []
    async with factory() as session:
        repo = ArticleRepository(session)
        for i in range(7):
            value = article("enriched-valid.json")
            value.pop("_pipeline", None)
            value.pop("url_hash", None)
            value.update(
                url=f"https://example.test/quality/{0 if i == 2 else i}",
                fingerprint="shared" if i in (0, 1) else f"fp-{i}",
                source="alpha",
                title=f"Quality article {i}",
                text="private-body-secret",
                scraped_at=now.isoformat(),
                published_at=now.isoformat(),
                sentiment_label="positive",
                sentiment_score=0.8,
                category_label="politics",
                category_score=0.7,
                sentiment_error=None,
                category_error=None,
                llm_error=None,
            )
            if i == 0:
                value["published_at"] = None
            if i == 3:
                value.update(
                    published_at="invalid-date",
                    scraped_at="broken",
                    sentiment_score=4,
                    category_label=None,
                )
            if i == 4:
                value["text"] = ""
            if i == 5:
                value.update(text="", api_key="private-token-secret", other="x" * 8000)
            if i == 6:
                value = dict(json.loads(wires[0]))
            wire = json.dumps(value).encode()
            wires.append(wire)
            outcomes.append(
                await repo.ingest(
                    wire,
                    Transport("quality-test", "enriched", 0, i),
                    received_at=now,
                    origin="enriched",
                )
            )
    yield app, client, factory, now, outcomes, csrf


@pytest.mark.asyncio
async def test_quality_and_quarantine_auth(auth_env):
    _, client, _ = auth_env
    for path in [
        "/quality",
        "/quality/quarantine/receipt:missing",
        "/reviews?revision_id=missing",
    ]:
        assert (await client.get("/api/v1" + path)).status_code == 401


@pytest.mark.asyncio
@pytest.mark.parametrize("grain", ["latest_article", "revision", "receipt"])
async def test_quality_rules_have_exact_filtered_drilldowns_and_denominators(
    quality_env, grain
):
    _, client, _, now, _, _ = quality_env
    params = {
        "grain": grain,
        "time_basis": "received",
        "from": (now - timedelta(hours=1)).isoformat(),
        "to": (now + timedelta(hours=1)).isoformat(),
        "sources[]": "alpha",
        "q": "Quality",
        "cohort": json.dumps(
            [{"kind": "labels", "field": "source", "values": ["alpha"]}]
        ),
    }
    response = await client.get("/api/v1/quality", params=params)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["rule_version"] == 1
    assert "private-body-secret" not in response.text
    assert body["sample_count"] > 0
    for rule in body["findings"]:
        assert rule["eligible_count"] <= body["sample_count"]
        if rule["state"] == "unavailable":
            assert grain != "receipt" and rule["rule"] in [
                "repeated_receipt",
                "quarantined_receipt",
            ]
            assert rule["sample_count"] is None and rule["drilldown"] is None
            continue
        assert rule["drilldown"]["sources"] == ["alpha"]
        assert rule["drilldown"]["q"] == "Quality"
        query = {
            k: v
            for k, v in rule["drilldown"].items()
            if v is not None and not isinstance(v, list)
        }
        for k, v in rule["drilldown"].items():
            if isinstance(v, list) and k != "cohort":
                query[k + "[]"] = v
        query["cohort"] = json.dumps(rule["drilldown"]["cohort"])
        exact = await client.get("/api/v1/articles", params=query)
        assert exact.status_code == 200, exact.text
        assert len(exact.json()["items"]) == rule["sample_count"], rule["rule"]
        assert rule["sample_count"] <= rule["eligible_count"]
    assert {r["rule"] for r in body["findings"]} == set(RULES)
    assert body["sources"][0]["source"] == "alpha"


@pytest.mark.asyncio
async def test_missing_publication_keeps_article_and_retained_history_evidence_is_not_windowed(
    quality_env,
):
    _, client, _, now, outcomes, _ = quality_env
    response = await client.get(
        "/api/v1/quality", params={"grain": "revision", "time_basis": "received"}
    )
    findings = {r["rule"]: r for r in response.json()["findings"]}
    assert findings["missing_publication"]["sample_count"] == 2
    assert findings["invalid_timestamp"]["sample_count"] == 1
    assert findings["invalid_confidence"]["sample_count"] == 1
    assert findings["partial_enrichment"]["sample_count"] == 1
    assert findings["cross_url_fingerprint"]["sample_count"] == 2
    assert findings["same_url_revisions"]["sample_count"] == 2
    assert findings["cross_url_fingerprint"]["evidence_scope"] == "retained_history"
    detail = await client.get("/api/v1/articles/revision:" + outcomes[0].revision_id)
    assert detail.json()["item"]["text"] == "private-body-secret"
    assert detail.json()["item"]["published_at"] is None
    exact = await client.get(
        "/api/v1/quality",
        params={
            "grain": "revision",
            "time_basis": "received",
            "q": '"Quality article 0"',
        },
    )
    assert (
        next(
            r for r in exact.json()["findings"] if r["rule"] == "cross_url_fingerprint"
        )["sample_count"]
        == 1
    )


@pytest.mark.asyncio
async def test_quarantined_required_fields_remain_inspectable_with_redacted_bounded_preview(
    quality_env,
):
    _, client, _, _, outcomes, _ = quality_env
    response = await client.get("/api/v1/quality", params={"grain": "receipt"})
    assert response.status_code == 200, response.text
    body = response.json()
    findings = {r["rule"]: r for r in body["findings"]}
    assert findings["quarantined_receipt"]["sample_count"] == 2
    assert findings["repeated_receipt"]["sample_count"] == 2
    records = await client.get(
        "/api/v1/articles",
        params={"grain": "receipt", "quality_flags[]": "quarantined_receipt"},
    )
    assert len(records.json()["items"]) == 2
    for outcome in outcomes[4:6]:
        preview = await client.get(
            "/api/v1/quality/quarantine/receipt:" + outcome.receipt_id
        )
        assert preview.status_code == 200, preview.text
        item = preview.json()["item"]
        assert item["payload_hash"] and item["reason"]
        assert len(item["preview"].encode()) <= 4096
        assert "private-token-secret" not in preview.text
        assert "private-body-secret" not in preview.text
        assert item["preview_policy"] == "structure_only_v1"
    assert (
        await client.get("/api/v1/quality/quarantine/receipt:absent")
    ).status_code == 404


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "predicate",
    [
        {"kind": "quality_rule", "rule": "drop table users", "version": 1},
        {"kind": "quality_rule", "rule": "missing_publication", "version": 2},
        {"kind": "quality_rule", "rule": "missing_publication", "version": "1"},
        {"kind": "quality_rule", "rule": "missing_publication", "version": True},
        {
            "kind": "quality_rule",
            "rule": "missing_publication",
            "version": 1,
            "sql": "true",
        },
    ],
)
async def test_quality_cohort_is_strict_and_versioned(quality_env, predicate):
    _, client, _, _, _, _ = quality_env
    for route in ["articles", "quality"]:
        response = await client.get(
            "/api/v1/" + route, params={"cohort": json.dumps([predicate])}
        )
        assert response.status_code == 422, response.text


@pytest.mark.asyncio
@pytest.mark.parametrize("grain", ["latest_article", "revision", "receipt"])
async def test_quality_exact_cohort_under_combined_model_score_error_and_label_filters(
    quality_env, grain
):
    from sqlalchemy import update
    from app.models.articles import inference_results

    _, client, factory, now, _, _ = quality_env
    async with factory() as session:
        await session.execute(
            update(inference_results).values(
                model_version_ids={
                    "sentiment": "quality-model",
                    "topic": "quality-topic",
                }
            )
        )
        await session.commit()
    params = {
        "grain": grain,
        "time_basis": "received",
        "from": (now - timedelta(hours=1)).isoformat(),
        "to": (now + timedelta(hours=1)).isoformat(),
        "sources[]": "alpha",
        "sentiment_labels[]": "positive",
        "model_version_ids[]": "quality-model",
        "sentiment_score_min": 0.7,
        "sentiment_score_max": 1,
        "has_error": "false",
        "q": "Quality",
        "cohort": json.dumps(
            [
                {
                    "kind": "model_version",
                    "model_kind": "topic",
                    "version": "quality-topic",
                }
            ]
        ),
    }
    body = (await client.get("/api/v1/quality", params=params)).json()
    assert body["sample_count"] > 0
    for finding in body["findings"]:
        if finding["state"] == "unavailable":
            continue
        query = {
            k: v
            for k, v in finding["drilldown"].items()
            if v is not None and not isinstance(v, list)
        }
        for k, v in finding["drilldown"].items():
            if isinstance(v, list) and k != "cohort":
                query[k + "[]"] = v
        query["cohort"] = json.dumps(finding["drilldown"]["cohort"])
        exact = await client.get("/api/v1/articles", params=query)
        assert exact.status_code == 200, exact.text
        assert len(exact.json()["items"]) == finding["sample_count"], finding["rule"]


@pytest.mark.asyncio
async def test_invalid_inference_timestamp_is_a_drillable_timestamp_finding(
    quality_env,
):
    from app.models.articles import inference_results
    from sqlalchemy import update

    _, client, factory, _, outcomes, _ = quality_env
    async with factory() as session:
        await session.execute(
            update(inference_results)
            .where(inference_results.c.revision_id == outcomes[1].revision_id)
            .values(provenance={"quality_flags": ["invalid_sentiment_inferred_at"]})
        )
        await session.commit()
    response = await client.get(
        "/api/v1/quality",
        params={
            "grain": "revision",
            "time_basis": "received",
            "q": '"Quality article 1"',
        },
    )
    finding = next(
        r for r in response.json()["findings"] if r["rule"] == "invalid_timestamp"
    )
    assert finding["sample_count"] == 1


@pytest.mark.asyncio
async def test_duplicate_evidence_outside_parent_source_model_and_window_is_retained(
    quality_env,
):
    from sqlalchemy import update
    from app.models.articles import (
        article_observations,
        article_revisions,
        inference_results,
    )

    _, client, factory, now, outcomes, _ = quality_env
    async with factory() as session:
        await session.execute(
            update(inference_results).values(
                model_version_ids={"sentiment": "selected-model"}
            )
        )
        await session.execute(
            update(inference_results)
            .where(inference_results.c.revision_id == outcomes[1].revision_id)
            .values(model_version_ids={"sentiment": "history-model"})
        )
        await session.execute(
            update(article_revisions)
            .where(article_revisions.c.id == outcomes[1].revision_id)
            .values(source="historical-source")
        )
        await session.execute(
            update(article_observations)
            .where(article_observations.c.revision_id == outcomes[1].revision_id)
            .values(received_at=now - timedelta(days=10))
        )
        await session.commit()
    params = {
        "grain": "revision",
        "time_basis": "received",
        "from": (now - timedelta(hours=1)).isoformat(),
        "to": (now + timedelta(hours=1)).isoformat(),
        "sources[]": "alpha",
        "model_version_ids[]": "selected-model",
    }
    body = (await client.get("/api/v1/quality", params=params)).json()
    finding = next(r for r in body["findings"] if r["rule"] == "cross_url_fingerprint")
    assert finding["sample_count"] == 1
    assert finding["evidence_scope"] == "retained_history"
    exact = await client.get(
        "/api/v1/articles",
        params={**params, "cohort": json.dumps(finding["drilldown"]["cohort"])},
    )
    assert [r["revision_id"] for r in exact.json()["items"]] == [
        outcomes[0].revision_id
    ]
