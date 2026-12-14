"""Real PostgreSQL article filtering, grain and keyset API behavior."""

import os
from datetime import datetime, timedelta, timezone
import pytest
import pytest_asyncio
from sqlalchemy import select, update, text
from test_auth import auth_env, add_user, login
from test_article_projection import article

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(os.getenv("ANALYTICS_INTEGRATION") != "1", reason="requires Compose PostgreSQL"),
]


@pytest_asyncio.fixture
async def article_env(auth_env):
    from app.repositories.articles import ArticleRepository
    from app.domain.normalization import Transport
    import json

    app, client, factory = auth_env
    await add_user(factory)
    await login(client)
    now = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(minutes=1)
    outcomes = []
    async with factory() as session:
        repo = ArticleRepository(session)
        for i in range(5):
            value = article("enriched-valid.json")
            value.pop("_pipeline", None)
            value.pop("url_hash", None)
            value.update(
                url=f"https://example.test/{i}",
                fingerprint=f"fp-{i}",
                title="Climate policy" if i % 2 == 0 else "Markets report",
                text="body-only-secret",
                source="alpha" if i % 2 == 0 else "beta",
                scraped_at=now.isoformat(),
                published_at=now.isoformat(),
                sentiment_label="positive",
                sentiment_score=0.8,
                category_label="politics",
                category_score=0.7,
            )
            outcome = await repo.ingest(
                json.dumps(value).encode(),
                Transport("query-test", "enriched", 0, i),
                received_at=now,
                origin="enriched",
            )
            outcomes.append(outcome)
    yield app, client, factory, now, outcomes


@pytest.mark.asyncio
async def test_list_auth_and_capabilities(auth_env):
    app, client, factory = auth_env
    assert (await client.get("/api/v1/articles")).status_code == 401
    await add_user(factory)
    await login(client)
    cap = (await client.get("/api/v1/capabilities")).json()
    assert "q" in cap["supported_fields"]
    assert cap["article_grains"] == ["latest_article", "revision", "receipt"]
    assert cap["unavailable_features"]
    assert {"model_registry", "operational_events"}.isdisjoint(cap["unavailable_features"])
    assert {"oidc_login", "prometheus"} <= set(cap["unavailable_features"])
    app.state.settings.prometheus_url = "http://fixture.invalid"
    configured = (await client.get("/api/v1/capabilities")).json()
    assert "prometheus" in configured["integrations"]
    assert "prometheus" not in configured["unavailable_features"]


@pytest.mark.asyncio
async def test_search_envelope_and_body_only_on_detail(article_env):
    _, client, _, _, _ = article_env
    response = await client.get("/api/v1/articles", params={"q": "Climate"})
    assert response.status_code == 200, response.text
    body = response.json()
    assert len(body["items"]) == 3
    assert "body-only-secret" not in response.text
    assert body["count"] == {"type": "unavailable", "value": None}
    assert all(k in body for k in ("request_id", "as_of", "observed_at", "coverage", "warnings", "watermark"))
    detail = await client.get("/api/v1/articles/" + body["items"][0]["id"])
    assert detail.status_code == 200 and detail.json()["item"]["text"] == "body-only-secret"
    assert (await client.get("/api/v1/articles/revision:missing")).status_code == 404


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "params,expected",
    [
        ({"sources[]": "alpha"}, 3),
        ({"category_labels[]": "politics"}, 5),
        ({"sentiment_labels[]": "negative"}, 0),
        ({"sentiment_score_min": 0.9}, 0),
        ({"category_score_max": 0.6}, 0),
        ({"has_error": "false"}, 5),
        ({"has_error": "true"}, 0),
        ({"quality_flags[]": "never"}, 0),
        ({"model_version_ids[]": "never"}, 0),
        ({"q": "' OR 1=1; --"}, 0),
        ({"sources[]": "alpha' OR 1=1 --"}, 0),
    ],
)
async def test_filters_and_injection_are_parameters(article_env, params, expected):
    _, client, _, _, _ = article_env
    response = await client.get("/api/v1/articles", params=params)
    assert response.status_code == 200, response.text
    assert len(response.json()["items"]) == expected


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "params",
    [
        {"limit": 201},
        {"limit": 0},
        {"q[]": "Climate"},
        {"to": "0001-01-01T00:00:00Z"},
        {"has_error[]": "true"},
        {"sort": "text; DROP TABLE users"},
        {"source__contains": "x"},
        {"grain": "bad"},
        {"sentiment_score_min": 2},
        {"q": "x" * 257},
        {"from": "2020-01-01T00:00:00Z"},
        {"time_basis": "bad"},
        {"sources[]": ["x"] * 101},
    ],
)
async def test_invalid_specs_rejected(article_env, params):
    _, client, _, _, _ = article_env
    response = await client.get("/api/v1/articles", params=params)
    assert response.status_code == 422, response.text
    assert response.json()["request_id"]


@pytest.mark.asyncio
@pytest.mark.parametrize("grain", ["latest_article", "revision", "receipt"])
@pytest.mark.parametrize(
    "sort",
    [
        direction + field
        for field in (
            "scraped_at",
            "published_at",
            "received_at",
            "title",
            "source",
            "sentiment_score",
            "category_score",
        )
        for direction in ("", "-")
    ],
)
async def test_keyset_pages_are_unique_stable_with_nulls(article_env, grain, sort):
    from app.models.articles import article_revisions, article_observations, inference_results

    _, client, factory, _, outcomes = article_env
    async with factory() as session:
        await session.execute(
            update(article_revisions)
            .where(article_revisions.c.url.endswith("/4"))
            .values(scraped_at=None, published_at=None)
        )
        await session.execute(
            update(article_observations)
            .where(article_observations.c.revision_id == outcomes[4].revision_id)
            .values(scraped_at=None)
        )
        await session.execute(
            update(inference_results)
            .where(inference_results.c.id == outcomes[4].processing_id)
            .values(sentiment_score=None, category_score=None)
        )
        await session.commit()
    params = {"grain": grain, "sort": sort, "limit": 2, "time_basis": "received"}
    ids = []
    items = []
    for _ in range(4):
        response = await client.get("/api/v1/articles", params=params)
        assert response.status_code == 200, response.text
        page = response.json()
        assert page["refresh_required"] is False
        ids.extend(x["id"] for x in page["items"])
        items.extend(page["items"])
        if not page["next_cursor"]:
            break
        params["cursor"] = page["next_cursor"]
    assert len(ids) == len(set(ids)) == 5
    assert all(id.startswith(grain + ":") for id in ids)
    field = sort.lstrip("-")
    expected = sorted(
        (item for item in items if item[field] is not None),
        key=lambda item: (item[field], item["id"]),
        reverse=sort.startswith("-"),
    )
    expected += sorted(
        (item for item in items if item[field] is None), key=lambda item: item["id"], reverse=sort.startswith("-")
    )
    assert ids == [item["id"] for item in expected]


@pytest.mark.asyncio
async def test_cursor_tamper_filter_change_and_live_refresh(article_env):
    from app.models.articles import article_latest

    _, client, factory, _, _ = article_env
    page = (await client.get("/api/v1/articles", params={"limit": 2})).json()
    cursor = page["next_cursor"]
    for params in ({"cursor": cursor + "x"}, {"cursor": cursor, "q": "Climate"}, {"cursor": cursor, "sort": "title"}):
        assert (await client.get("/api/v1/articles", params=params)).status_code == 422
    async with factory() as session:
        await session.execute(
            update(article_latest).values(updated_at=datetime.now(timezone.utc) + timedelta(seconds=1))
        )
        await session.commit()
    next_page = (await client.get("/api/v1/articles", params={"cursor": cursor})).json()
    assert next_page["refresh_required"] is True
    assert "dataset_changed" in next_page["warnings"]


@pytest.mark.asyncio
async def test_duplicate_and_unresolved_receipts_remain_visible_and_history_bounded(article_env):
    import json
    from app.repositories.articles import ArticleRepository
    from app.domain.normalization import Transport

    _, client, factory, now, _ = article_env
    async with factory() as session:
        repo = ArticleRepository(session)
        value = article()
        # Keep the raw revision inside the default seven-day history window.
        value["scraped_at"] = now.isoformat()
        for i in (20, 21):
            await repo.ingest(json.dumps(value).encode(), Transport("query-test", "raw", 0, i), received_at=now)
        await repo.ingest(b"invalid", Transport("query-test", "raw", 0, 22), received_at=now)
    response = await client.get("/api/v1/articles", params={"grain": "receipt", "time_basis": "received", "limit": 200})
    assert response.status_code == 200, response.text
    items = response.json()["items"]
    assert len(items) == 8
    assert sum(x["revision_id"] is None for x in items) == 1
    unresolved = next(x for x in items if x["revision_id"] is None)
    assert "unresolved_receipt" in unresolved["quality_flags"]
    assert "quarantined_receipt" in unresolved["quality_flags"]
    assert unresolved["receipt_status"] == "quarantined" and unresolved["has_error"] is True
    assert unresolved["transport"]["offset"] == 22
    linked = [x for x in items if x["origin"] == "raw" and x["revision_id"]]
    assert len(linked) == 2 and linked[0]["revision_id"] == linked[1]["revision_id"]
    lineage = await client.get("/api/v1/articles/" + linked[0]["id"] + "/lineage", params={"limit": 1})
    assert lineage.status_code == 200, lineage.text
    assert len(lineage.json()["items"]) == 1 and lineage.json()["next_cursor"]
    assert "body-only-secret" not in lineage.text
    revisions = await client.get("/api/v1/articles/" + linked[0]["id"] + "/revisions", params={"limit": 1})
    assert revisions.status_code == 200
    assert "text" not in revisions.json()["items"][0]


@pytest.mark.asyncio
async def test_receipt_backfill_is_bounded_idempotent_and_preserves_unknowns(article_env):
    from app.models.articles import ingest_receipts
    from app.repositories.articles import backfill_receipt_links

    _, _, factory, _, _ = article_env
    async with factory() as session:
        await session.execute(update(ingest_receipts).values(revision_id=None, observation_id=None))
        await session.commit()
        first = await backfill_receipt_links(session, limit=2)
        await session.commit()
        assert first["processed"] == 2 and first["linked"] == 2 and first["next_after"]
        second = await backfill_receipt_links(session, limit=200, after=first["next_after"])
        await session.commit()
        assert second["linked"] == 3
        repeat = await backfill_receipt_links(session, limit=200)
        assert repeat["processed"] == 0
        with pytest.raises(ValueError):
            await backfill_receipt_links(session, limit=1001)


@pytest.mark.asyncio
async def test_shared_filtered_relation_executes_fulltext(article_env):
    from app.queries.articles import filtered_rows
    from app.schemas.queries import ArticleFilters

    _, _, factory, now, _ = article_env
    async with factory() as session:
        rows = (
            (
                await session.execute(
                    filtered_rows(
                        ArticleFilters(q="Climate"), (now - timedelta(days=1), now + timedelta(days=1))
                    ).limit(50)
                )
            )
            .mappings()
            .all()
        )
        assert len(rows) == 3


@pytest.mark.asyncio
async def test_positive_quality_model_and_error_filters_and_time_bases(article_env):
    from app.models.articles import inference_results, article_revisions

    _, client, factory, now, outcomes = article_env
    async with factory() as session:
        await session.execute(
            update(inference_results)
            .where(inference_results.c.id == outcomes[0].processing_id)
            .values(
                model_version_ids={"sentiment": "model-A", "topic": "model-B"},
                errors={"sentiment": "redacted"},
                provenance={"quality_flags": ["special"]},
            )
        )
        await session.execute(
            update(article_revisions)
            .where(article_revisions.c.id == outcomes[1].revision_id)
            .values(published_at=now - timedelta(days=20))
        )
        await session.commit()
    for params in (
        {"quality_flags[]": "special"},
        {"model_version_ids[]": "model-A"},
        {"has_error": "true"},
        {
            "sources[]": "alpha",
            "category_labels[]": "politics",
            "sentiment_labels[]": "positive",
            "sentiment_score_min": 0.8,
            "sentiment_score_max": 0.8,
            "category_score_min": 0.7,
            "category_score_max": 0.7,
            "model_version_ids[]": "model-B",
        },
    ):
        response = await client.get("/api/v1/articles", params=params)
        assert response.status_code == 200, response.text
        assert len(response.json()["items"]) == 1
    published = await client.get("/api/v1/articles", params={"time_basis": "published"})
    assert len(published.json()["items"]) == 4
    received = await client.get(
        "/api/v1/articles",
        params={
            "time_basis": "received",
            "from": (now - timedelta(seconds=1)).isoformat(),
            "to": (now + timedelta(seconds=1)).isoformat(),
        },
    )
    assert len(received.json()["items"]) == 5
    excluded = await client.get("/api/v1/articles", params={"to": (now - timedelta(seconds=1)).isoformat()})
    assert excluded.json()["items"] == []


@pytest.mark.asyncio
async def test_cursor_expiry_configured_page_limit_and_timeouts(article_env):
    from app.queries.cursors import CursorCodec
    from app.queries.articles import query_articles, set_query_timeout
    from app.schemas.queries import ArticleFilters, ArticlePage

    _, client, factory, _, _ = article_env
    app = article_env[0]
    app.state.settings.page_max = 2
    assert (await client.get("/api/v1/articles", params={"limit": 3})).status_code == 422
    app.state.settings.page_default = 2
    assert len((await client.get("/api/v1/articles")).json()["items"]) == 2
    async with factory() as session:
        result = await query_articles(
            session,
            ArticleFilters(),
            ArticlePage(limit=2),
            CursorCodec(app.state.settings.session_secret.get_secret_value(), ttl_seconds=-1),
            app.state.settings,
        )
    assert (await client.get("/api/v1/articles", params={"cursor": result["next_cursor"]})).status_code == 422
    async with factory() as session:
        await set_query_timeout(session, app.state.settings.export_timeout_ms)
        assert (await session.execute(text("SHOW statement_timeout"))).scalar_one() == "15s"
        await set_query_timeout(session, app.state.settings.fulltext_timeout_ms)
        assert (await session.execute(text("SHOW statement_timeout"))).scalar_one() == "1500ms"


@pytest.mark.asyncio
async def test_indexed_fulltext_explain_has_bounded_plan(ingestion_db):
    from app.queries.articles import filtered_rows
    from app.schemas.queries import ArticleFilters

    factory, _ = ingestion_db
    async with factory() as session:
        await session.execute(text("""INSERT INTO article_revisions
            (id,url_hash,fingerprint,title,text,url,source,scraped_at,origin,provenance)
            SELECT 'r'||n,'u'||n,'f'||n,CASE WHEN n%1000=0 THEN 'rarekeyword' ELSE 'ordinary news' END,
                'fixture body','https://fixture.test/'||n,'fixture',now(),'raw','{}'::jsonb
            FROM generate_series(1,10000) n"""))
        await session.execute(text("""INSERT INTO article_observations
            (event_id,revision_id,received_at,scraped_at,transport_order,ordering_key,quality_flags)
            SELECT 'e'||n,'r'||n,now(),now(),'[]'::jsonb,'[]'::jsonb,'[]'::jsonb FROM generate_series(1,10000) n"""))
        await session.execute(text("""INSERT INTO article_latest (url_hash,observation_id,revision_id,ordering_key)
            SELECT 'u'||n,'e'||n,'r'||n,'[]'::jsonb FROM generate_series(1,10000) n"""))
        for table in ("article_revisions", "article_observations", "article_latest"):
            await session.execute(text("ANALYZE " + table))
        now = datetime.now(timezone.utc)
        query = filtered_rows(
            ArticleFilters(q="rarekeyword"), (now - timedelta(days=7), now + timedelta(seconds=1))
        ).limit(51)
        # Parameters remain parameters in EXPLAIN; fixture SQL alone is fixed above.
        from sqlalchemy.sql.expression import Executable, ClauseElement
        from sqlalchemy.ext.compiler import compiles

        class Explain(Executable, ClauseElement):
            inherit_cache = False

            def __init__(self, statement):
                self.statement = statement

        @compiles(Explain)
        def compile_explain(element, compiler, **kwargs):
            return "EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + compiler.process(element.statement, **kwargs)

        plan = (await session.execute(Explain(query))).scalar_one()[0]

        def nodes(node):
            yield node
            for child in node.get("Plans", []):
                yield from nodes(child)

        indexes = {node.get("Index Name") for node in nodes(plan["Plan"]) if node.get("Index Name")}
        assert "ix_article_search" in indexes
        assert plan["Plan"]["Node Type"] == "Limit" and plan["Plan"]["Actual Rows"] == 10
        print(
            "EXPLAIN fixture_rows=10000 actual_rows=10 execution_ms="
            + str(plan["Execution Time"])
            + " indexes="
            + ",".join(sorted(indexes))
        )


@pytest.mark.asyncio
async def test_failed_dataset_query_is_typed_unavailable_and_stale(article_env):
    _, client, factory, _, _ = article_env
    async with factory() as session:
        await session.execute(text("DROP TABLE article_latest"))
        await session.commit()
    response = await client.get("/api/v1/articles")
    assert response.status_code == 503, response.text
    assert response.json()["stale"] is True
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["request_id"] and "items" not in response.json()


@pytest.mark.asyncio
async def test_backfill_keeps_unusable_or_unprovable_payload_unresolved(article_env):
    from app.models.articles import ingest_receipts
    from app.repositories.articles import backfill_receipt_links

    _, _, factory, _, outcomes = article_env
    async with factory() as session:
        await session.execute(
            update(ingest_receipts)
            .where(ingest_receipts.c.id == outcomes[0].receipt_id)
            .values(revision_id=None, observation_id=None, payload_json=["unusable"])
        )
        value = article()
        value.pop("_pipeline")
        value.update(url_hash="unknown-url", fingerprint="unknown-fingerprint")
        await session.execute(
            update(ingest_receipts)
            .where(ingest_receipts.c.id == outcomes[1].receipt_id)
            .values(revision_id=None, observation_id=None, payload_json=value)
        )
        result = await backfill_receipt_links(session, limit=100)
        assert result["processed"] == 2 and result["linked"] == 0
        rows = (
            (
                await session.execute(
                    select(ingest_receipts.c.revision_id).where(
                        ingest_receipts.c.id.in_([outcomes[0].receipt_id, outcomes[1].receipt_id])
                    )
                )
            )
            .scalars()
            .all()
        )
        assert rows == [None, None]


@pytest.mark.asyncio
async def test_watermark_detects_earlier_transaction_committing_after_first_page(article_env):
    from app.models.articles import article_revisions

    _, client, factory, now, outcomes = article_env
    async with factory() as writer:
        await writer.execute(
            update(article_revisions)
            .where(article_revisions.c.id == outcomes[0].revision_id)
            .values(title="Committed after page one", updated_at=now - timedelta(days=1))
        )
        first = (await client.get("/api/v1/articles", params={"limit": 2})).json()
        assert first["refresh_required"] is False
        await writer.commit()
    second = await client.get("/api/v1/articles", params={"limit": 2, "cursor": first["next_cursor"]})
    assert second.status_code == 200, second.text
    assert second.json()["refresh_required"] is True
    # The continuation captures the NEW watermark, not the pre-commit value.
    # A later pg_current_snapshot can legitimately move during background DB
    # work; stable no-write pagination is covered separately above.
    import base64, json
    encoded = second.json()["next_cursor"].split(".")[0]
    continuation = json.loads(base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)))
    assert continuation["watermark"] == second.json()["watermark"]
    assert continuation["watermark"] != first["watermark"]


@pytest_asyncio.fixture
async def receipt_clock_env(auth_env):
    """One revision, three independent raw observations, and unknown transport."""
    import json
    from app.domain.normalization import Transport
    from app.repositories.articles import ArticleRepository
    from app.models.articles import article_revisions

    _, client, factory = auth_env
    await add_user(factory)
    await login(client)
    now = datetime.now(timezone.utc).replace(microsecond=0)
    early = now - timedelta(days=3)
    late = now - timedelta(days=1)
    expected = {}
    known = []
    async with factory() as session:
        repo = ArticleRepository(session)
        for offset, scraped, received in ((1, None, now - timedelta(days=5)), (2, early, now), (3, late, now)):
            value = article()
            value.pop("_pipeline")
            value.pop("url_hash", None)
            value.update(
                url="https://example.test/repeated-scrape",
                fingerprint="unchanged-body",
                source="clock-source",
                scraped_at=scraped.isoformat() if scraped else None,
            )
            outcome = await repo.ingest(
                json.dumps(value).encode(), Transport("clock-test", "raw", 0, offset), received_at=received
            )
            known.append(outcome)
            expected[outcome.receipt_id] = scraped
        unresolved = await repo.ingest(b"invalid", Transport("clock-test", "raw", 0, 4), received_at=now)
        expected[unresolved.receipt_id] = None
        assert len({outcome.revision_id for outcome in known}) == 1
        canonical = await session.scalar(
            select(article_revisions.c.scraped_at).where(article_revisions.c.id == known[0].revision_id)
        )
        assert canonical == late
    yield client, now, early, late, known, unresolved, expected


@pytest.mark.asyncio
async def test_receipt_scrape_clock_output_filters_and_null_provenance(receipt_clock_env):
    client, now, early, late, known, unresolved, expected = receipt_clock_env
    response = await client.get("/api/v1/articles", params={"grain": "receipt", "time_basis": "received", "limit": 200})
    assert response.status_code == 200, response.text
    rows = {row["receipt_id"]: row for row in response.json()["items"]}
    assert set(rows) == set(expected)
    for receipt_id, scraped in expected.items():
        actual = rows[receipt_id]["scraped_at"]
        assert (datetime.fromisoformat(actual) if actual else None) == scraped
    assert rows[known[0].receipt_id]["observation_id"] is not None
    assert "received_at_fallback" in rows[known[0].receipt_id]["quality_flags"]
    assert rows[unresolved.receipt_id]["observation_id"] is None
    assert "unresolved_receipt" in rows[unresolved.receipt_id]["quality_flags"]
    for outcome, scraped in ((known[1], early), (known[2], late)):
        page = await client.get(
            "/api/v1/articles",
            params={
                "grain": "receipt",
                "time_basis": "scraped",
                "from": (scraped - timedelta(hours=1)).isoformat(),
                "to": (scraped + timedelta(hours=1)).isoformat(),
            },
        )
        assert page.status_code == 200, page.text
        assert [row["receipt_id"] for row in page.json()["items"]] == [outcome.receipt_id]
        detail = await client.get("/api/v1/articles/receipt:" + outcome.receipt_id)
        assert detail.status_code == 200, detail.text
        assert datetime.fromisoformat(detail.json()["item"]["scraped_at"]) == scraped
    # Latest and revision grains deliberately retain their canonical revision clock.
    for grain in ("latest_article", "revision"):
        page = await client.get("/api/v1/articles", params={"grain": grain})
        assert page.status_code == 200, page.text
        assert len(page.json()["items"]) == 1
        assert datetime.fromisoformat(page.json()["items"][0]["scraped_at"]) == late


@pytest.mark.asyncio
@pytest.mark.parametrize("sort", ["scraped_at", "-scraped_at"])
async def test_receipt_scrape_clock_continuations(receipt_clock_env, sort):
    client, now, early, late, known, unresolved, expected = receipt_clock_env
    descending = sort.startswith("-")
    nonnull = [known[2].receipt_id, known[1].receipt_id] if descending else [known[1].receipt_id, known[2].receipt_id]
    nulls = sorted([known[0].receipt_id, unresolved.receipt_id], reverse=descending)
    params = {"grain": "receipt", "time_basis": "received", "sort": sort, "limit": 1}
    actual = []
    for _ in range(4):
        page = await client.get("/api/v1/articles", params=params)
        assert page.status_code == 200, page.text
        body = page.json()
        assert body["refresh_required"] is False
        actual.extend(row["receipt_id"] for row in body["items"])
        if body["next_cursor"] is None:
            break
        params["cursor"] = body["next_cursor"]
    assert actual == nonnull + nulls
