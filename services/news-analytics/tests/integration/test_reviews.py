"""Atomic review CAS/history/audit against real PostgreSQL and session auth."""

import asyncio
import json
import os
import pytest
from sqlalchemy import select, text
from test_quality import quality_env
from test_auth import auth_env

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.getenv("ANALYTICS_INTEGRATION") != "1", reason="requires Compose PostgreSQL"
    ),
]


async def request_body(env):
    _, client, _, _, outcomes, _ = env
    data = (
        await client.get(
            "/api/v1/quality", params={"grain": "revision", "time_basis": "received"}
        )
    ).json()
    detail = (
        await client.get("/api/v1/articles/revision:" + outcomes[0].revision_id)
    ).json()["item"]
    return dict(
        article_id="revision:" + outcomes[0].revision_id,
        expected_evidence={
            k: detail[k] for k in ("revision_id", "result_id", "model_version_ids")
        },
        dimension="sentiment",
        label="negative",
        model_version_id=None,
        expected_version=0,
        sample={
            "filters": data["filters"],
            "watermark": data["watermark"],
            "rule_version": 1,
        },
    )


@pytest.mark.asyncio
async def test_review_requires_both_sample_bounds(quality_env):
    _, client, _, _, _, csrf = quality_env
    body = await request_body(quality_env)
    body["sample"]["filters"]["from"] = "2000-01-01T00:00:00Z"
    body["sample"]["filters"].pop("to")
    response = await client.post("/api/v1/reviews", json=body, headers={"X-CSRF-Token": csrf})
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_review_create_update_preserves_actor_model_sample_and_predictions(
    quality_env,
):
    from app.models.operations import review_labels, review_label_history
    from app.models.articles import inference_results
    from app.models.access import audit_events

    _, client, factory, _, _, csrf = quality_env
    body = await request_body(quality_env)
    async with factory() as session:
        predictions = (
            (await session.execute(select(inference_results))).mappings().all()
        )
    first = await client.post(
        "/api/v1/reviews", json=body, headers={"X-CSRF-Token": csrf}
    )
    assert first.status_code == 200, first.text
    item = first.json()["item"]
    assert item["reviewer_id"] == "admin" and item["version"] == 1
    second = await client.post(
        "/api/v1/reviews",
        json={
            **body,
            "review_id": item["id"],
            "expected_version": 1,
            "label": "neutral",
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert second.status_code == 200, second.text
    assert second.json()["item"]["version"] == 2
    stale = await client.post(
        "/api/v1/reviews",
        json={**body, "review_id": item["id"], "expected_version": 1},
        headers={"X-CSRF-Token": csrf},
    )
    assert stale.status_code == 409
    history = await client.get(
        "/api/v1/reviews", params={"revision_id": item["revision_id"]}
    )
    assert history.status_code == 200
    assert [x["label"] for x in history.json()["history"]] == ["neutral", "negative"]
    async with factory() as session:
        assert (
            await session.execute(select(inference_results))
        ).mappings().all() == predictions
        rows = (
            (
                await session.execute(
                    select(review_label_history).order_by(
                        review_label_history.c.version
                    )
                )
            )
            .mappings()
            .all()
        )
        assert [r["version"] for r in rows] == [1, 2]
        assert all(
            r["sample_provenance"]["article_id"] == body["article_id"] for r in rows
        )
        assert rows[0]["sample_provenance"]["filters"]["grain"] == "revision"
        assert rows[0]["sample_provenance"]["result_id"]
        assert (
            rows[0]["sample_provenance"]["selection_policy"]
            == "client_selected_no_probability_claim"
        )
        assert (
            rows[0]["sample_provenance"]["watermark_status"]
            == "client_reported_not_verified"
        )
        assert (
            rows[0]["sample_provenance"]["filter_membership"]
            == "verified_at_review_time"
        )
        events = (
            (
                await session.execute(
                    select(audit_events).where(audit_events.c.action.like("review.%"))
                )
            )
            .mappings()
            .all()
        )
        assert len(events) == 2 and all(
            e["actor_id"] == "admin" and e["request_id"] for e in events
        )


@pytest.mark.asyncio
async def test_two_real_concurrent_cas_updates_have_one_winner(quality_env):
    from app.models.operations import review_label_history

    _, client, factory, _, _, csrf = quality_env
    body = await request_body(quality_env)
    first = (
        await client.post("/api/v1/reviews", json=body, headers={"X-CSRF-Token": csrf})
    ).json()["item"]

    async def update(label):
        return await client.post(
            "/api/v1/reviews",
            json={
                **body,
                "review_id": first["id"],
                "expected_version": 1,
                "label": label,
            },
            headers={"X-CSRF-Token": csrf},
        )

    result = await asyncio.gather(update("neutral"), update("positive"))
    assert sorted(r.status_code for r in result) == [200, 409]
    async with factory() as session:
        assert len((await session.execute(select(review_label_history))).all()) == 2


@pytest.mark.asyncio
@pytest.mark.parametrize("failing_table", ["audit_events", "review_label_history"])
async def test_review_history_and_audit_failure_roll_back_entire_update(
    quality_env, failing_table
):
    from app.models.operations import review_labels, review_label_history
    from app.models.access import audit_events

    _, client, factory, _, _, csrf = quality_env
    body = await request_body(quality_env)
    first = (
        await client.post("/api/v1/reviews", json=body, headers={"X-CSRF-Token": csrf})
    ).json()["item"]
    async with factory() as session:
        await session.execute(
            text(
                "CREATE FUNCTION reject_review_write() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'isolated test failure'; END $$"
            )
        )
        await session.execute(
            text(
                f"CREATE TRIGGER reject_review_write BEFORE INSERT ON {failing_table} FOR EACH ROW EXECUTE FUNCTION reject_review_write()"
            )
        )
        await session.commit()
    response = await client.post(
        "/api/v1/reviews",
        json={
            **body,
            "review_id": first["id"],
            "expected_version": 1,
            "label": "neutral",
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert response.status_code == 503, response.text
    async with factory() as session:
        current = (await session.execute(select(review_labels))).mappings().one()
        assert current["version"] == 1 and current["label"] == "negative"
        assert len((await session.execute(select(review_label_history))).all()) == 1
        assert (
            len(
                (
                    await session.execute(
                        select(audit_events).where(
                            audit_events.c.action.like("review.%")
                        )
                    )
                ).all()
            )
            == 1
        )


@pytest.mark.asyncio
async def test_review_permissions_csrf_and_server_validation(quality_env):
    from test_auth import add_user, login

    _, client, factory, _, _, csrf = quality_env
    body = await request_body(quality_env)
    assert (await client.post("/api/v1/reviews", json=body)).status_code == 403
    assert (
        await client.post(
            "/api/v1/reviews",
            json=body,
            headers={"X-CSRF-Token": csrf, "Origin": "https://evil.test"},
        )
    ).status_code == 403
    for patch in [
        {"reviewer_id": "spoof"},
        {"expected_version": -1},
        {"article_id": "revision:missing"},
        {"model_version_id": "missing-model"},
        {
            "sample": {
                **body["sample"],
                "filters": {**body["sample"]["filters"], "sources": ["absent"]},
            }
        },
    ]:
        response = await client.post(
            "/api/v1/reviews", json={**body, **patch}, headers={"X-CSRF-Token": csrf}
        )
        assert response.status_code in (404, 422), response.text
    await add_user(factory, id="viewer", role="viewer")
    token = (await login(client, "viewer@example.test")).json()["csrf_token"]
    assert (
        await client.post("/api/v1/reviews", json=body, headers={"X-CSRF-Token": token})
    ).status_code == 403


@pytest.mark.asyncio
async def test_review_binds_registered_model_and_preserves_each_actor_snapshot(
    quality_env,
):
    from sqlalchemy import update
    from app.models.operations import model_versions
    from app.models.articles import inference_results
    from test_auth import add_user, login

    _, client, factory, _, outcomes, csrf = quality_env
    async with factory() as session:
        await session.execute(
            model_versions.insert().values(
                id="review-model",
                kind="sentiment",
                labels=["negative", "neutral", "positive"],
            )
        )
        await session.execute(
            update(inference_results)
            .where(inference_results.c.revision_id == outcomes[0].revision_id)
            .values(model_version_ids={"sentiment": "review-model"})
        )
        await session.commit()
    body = await request_body(quality_env)
    first = await client.post(
        "/api/v1/reviews", json=body, headers={"X-CSRF-Token": csrf}
    )
    assert first.status_code == 200, first.text
    item = first.json()["item"]
    assert item["model_version_id"] == "review-model"
    await add_user(factory, id="analyst2", role="analyst")
    csrf2 = (await login(client, "analyst2@example.test")).json()["csrf_token"]
    second = await client.post(
        "/api/v1/reviews",
        json={
            **body,
            "review_id": item["id"],
            "expected_version": 1,
            "label": "neutral",
        },
        headers={"X-CSRF-Token": csrf2},
    )
    assert second.status_code == 200, second.text
    history = (
        await client.get(
            "/api/v1/reviews", params={"revision_id": outcomes[0].revision_id}
        )
    ).json()["history"]
    assert [r["reviewer_id"] for r in history] == ["analyst2", "admin"]
    assert all(r["model_version_id"] == "review-model" for r in history)
    assert all(
        r["sample_provenance"]["model_version_ids"]["sentiment"] == "review-model"
        for r in history
    )


@pytest.mark.asyncio
async def test_review_version_integer_range_rejects_before_database_write(quality_env):
    _, client, _, _, _, csrf = quality_env
    body = await request_body(quality_env)
    first = (
        await client.post("/api/v1/reviews", json=body, headers={"X-CSRF-Token": csrf})
    ).json()["item"]
    for invalid in [2147483647, 10**80, True, "1"]:
        response = await client.post(
            "/api/v1/reviews",
            json={**body, "review_id": first["id"], "expected_version": invalid},
            headers={"X-CSRF-Token": csrf},
        )
        assert response.status_code == 422, response.text


@pytest.mark.asyncio
@pytest.mark.parametrize("replacement", ["latest_revision", "canonical_prediction"])
async def test_review_rejects_unseen_replacement_evidence_without_writes(
    quality_env, replacement
):
    from datetime import timedelta
    from app.models.operations import review_labels, review_label_history
    from app.models.access import audit_events
    from app.repositories.articles import ArticleRepository
    from app.domain.normalization import Transport
    from test_article_projection import article

    _, client, factory, now, outcomes, csrf = quality_env
    body = await request_body(quality_env)
    detail = (await client.get("/api/v1/articles/" + body["article_id"])).json()["item"]
    if replacement == "latest_revision":
        body["article_id"] = "latest_article:" + detail["url_hash"]
        body["sample"]["filters"]["grain"] = "latest_article"
        detail = (await client.get("/api/v1/articles/" + body["article_id"])).json()[
            "item"
        ]
    body["expected_evidence"] = {
        k: detail[k] for k in ("revision_id", "result_id", "model_version_ids")
    }
    value = article("enriched-valid.json")
    value.pop("_pipeline", None)
    value.pop("url_hash", None)
    value.update(
        url="https://example.test/quality/0",
        fingerprint="replacement" if replacement == "latest_revision" else "shared",
        source="alpha",
        title=(
            "Unseen article"
            if replacement == "latest_revision"
            else "Quality article 0"
        ),
        text=(
            "unseen body" if replacement == "latest_revision" else "private-body-secret"
        ),
        scraped_at=(now + timedelta(seconds=20)).isoformat(),
        published_at=None,
        sentiment_label="neutral",
        sentiment_score=0.9,
        category_label="politics",
        category_score=0.8,
        sentiment_error=None,
        category_error=None,
        llm_error=None,
        sentiment_inferred_at=(now + timedelta(seconds=20)).isoformat(),
        category_inferred_at=(now + timedelta(seconds=20)).isoformat(),
    )
    async with factory() as session:
        await ArticleRepository(session).ingest(
            json.dumps(value).encode(),
            Transport("quality-replacement", "enriched", 0, 0),
            received_at=now + timedelta(seconds=20),
            origin="enriched",
        )
    current = (await client.get("/api/v1/articles/" + body["article_id"])).json()[
        "item"
    ]
    assert current["result_id"] != detail["result_id"]
    assert (current["revision_id"] != detail["revision_id"]) == (
        replacement == "latest_revision"
    )
    response = await client.post(
        "/api/v1/reviews", json=body, headers={"X-CSRF-Token": csrf}
    )
    assert response.status_code == 409, response.text
    assert (
        response.json()["type"] == "urn:news-analytics:problem:review_evidence_changed"
    )
    async with factory() as session:
        assert not (await session.execute(select(review_labels))).all()
        assert not (await session.execute(select(review_label_history))).all()
        assert not (
            await session.execute(
                select(audit_events).where(audit_events.c.action.like("review.%"))
            )
        ).all()


@pytest.mark.asyncio
async def test_expected_evidence_is_required_and_null_unknown_values_are_not_wildcards(
    quality_env,
):
    from app.models.operations import review_labels, review_label_history
    from app.models.access import audit_events

    _, client, factory, _, _, csrf = quality_env
    body = await request_body(quality_env)
    for missing in ["expected_evidence", "result_id", "model_version_ids"]:
        candidate = {**body, "expected_evidence": dict(body["expected_evidence"])}
        if missing == "expected_evidence":
            candidate.pop(missing)
        else:
            candidate["expected_evidence"].pop(missing)
        response = await client.post(
            "/api/v1/reviews", json=candidate, headers={"X-CSRF-Token": csrf}
        )
        assert response.status_code == 422, response.text
    for mismatch in [
        {"result_id": None},
        {"model_version_ids": {}},
        {"model_version_ids": {"sentiment": "forged"}},
    ]:
        response = await client.post(
            "/api/v1/reviews",
            json={
                **body,
                "expected_evidence": {**body["expected_evidence"], **mismatch},
            },
            headers={"X-CSRF-Token": csrf},
        )
        assert response.status_code == 409, response.text
        assert response.json()["type"].endswith(":review_evidence_changed")
    async with factory() as session:
        assert not (await session.execute(select(review_labels))).all()
        assert not (await session.execute(select(review_label_history))).all()
        assert not (
            await session.execute(
                select(audit_events).where(audit_events.c.action.like("review.%"))
            )
        ).all()


@pytest.mark.asyncio
async def test_explicit_null_prediction_and_model_context_can_be_reviewed(quality_env):
    from app.repositories.articles import ArticleRepository
    from app.domain.normalization import Transport
    from test_article_projection import article

    _, client, factory, now, _, csrf = quality_env
    body = await request_body(quality_env)
    value = article("raw-valid.json")
    value.pop("_pipeline", None)
    value.pop("url_hash", None)
    value.update(
        url="https://example.test/raw-review",
        fingerprint="raw-review",
        source="alpha",
        scraped_at=now.isoformat(),
        published_at=None,
    )
    async with factory() as session:
        outcome = await ArticleRepository(session).ingest(
            json.dumps(value).encode(),
            Transport("raw-review", "raw", 0, 0),
            received_at=now,
            origin="raw",
        )
    body.update(
        article_id="revision:" + outcome.revision_id,
        expected_evidence={
            "revision_id": outcome.revision_id,
            "result_id": None,
            "model_version_ids": None,
        },
    )
    response = await client.post(
        "/api/v1/reviews", json=body, headers={"X-CSRF-Token": csrf}
    )
    assert response.status_code == 200, response.text
    assert (
        response.json()["item"]["sample_provenance"]["displayed_evidence"]
        == body["expected_evidence"]
    )


@pytest.mark.asyncio
async def test_null_fk_legacy_review_cannot_be_updated_as_another_actual_model(
    quality_env,
):
    from app.models.articles import inference_results
    from app.models.operations import review_label_history
    from sqlalchemy import update

    _, client, factory, _, outcomes, csrf = quality_env
    async with factory() as session:
        await session.execute(
            update(inference_results)
            .where(inference_results.c.revision_id == outcomes[0].revision_id)
            .values(model_version_ids={"sentiment": "legacy-A"})
        )
        await session.commit()
    body = await request_body(quality_env)
    first = (
        await client.post("/api/v1/reviews", json=body, headers={"X-CSRF-Token": csrf})
    ).json()["item"]
    async with factory() as session:
        await session.execute(
            update(inference_results)
            .where(inference_results.c.revision_id == outcomes[0].revision_id)
            .values(model_version_ids={"sentiment": "legacy-B"})
        )
        await session.commit()
    body = await request_body(quality_env)
    response = await client.post(
        "/api/v1/reviews",
        json={**body, "review_id": first["id"], "expected_version": 1},
        headers={"X-CSRF-Token": csrf},
    )
    assert response.status_code == 422, response.text
    second = await client.post(
        "/api/v1/reviews", json=body, headers={"X-CSRF-Token": csrf}
    )
    assert second.status_code == 200, second.text
    assert second.json()["item"]["id"] != first["id"]
    async with factory() as session:
        versions = (
            (await session.execute(select(review_label_history))).mappings().all()
        )
        assert len(versions) == 2 and all(r["version"] == 1 for r in versions)
        assert {
            r["sample_provenance"]["model_version_ids"]["sentiment"] for r in versions
        } == {"legacy-A", "legacy-B"}
