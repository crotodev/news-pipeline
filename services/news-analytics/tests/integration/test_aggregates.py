"""Hand-calculated direct-query analytics against isolated PostgreSQL.

Five articles: alpha=3, beta=2; all positive/politics, scores .8/.7.
Duplicate physical receipt adds one receipt, never an article or revision.
"""
import json
import os
from datetime import datetime, timedelta, timezone
import pytest
from sqlalchemy import update, select, text
from test_article_queries import article_env
from test_auth import auth_env, add_user, login

pytestmark = [pytest.mark.integration, pytest.mark.skipif(
    os.getenv("ANALYTICS_INTEGRATION") != "1", reason="requires Compose PostgreSQL")]


async def query(client, **spec):
    csrf = (await client.get("/api/v1/me")).json()["csrf_token"]
    response = await client.post("/api/v1/analytics/query", json={"metric": "count", **spec},
                                 headers={"X-CSRF-Token": csrf})
    assert response.status_code == 200, response.text
    return response.json()


def point(body):
    return body["periods"][0]["points"][0]


@pytest.mark.asyncio
async def test_auth_csrf_catalog(auth_env):
    _, client, factory = auth_env
    assert (await client.get("/api/v1/analytics/catalog")).status_code == 401
    assert (await client.post("/api/v1/analytics/query", json={"metric": "count"})).status_code == 401
    await add_user(factory, role="viewer")
    await login(client)
    catalog = await client.get("/api/v1/analytics/catalog")
    assert catalog.status_code == 200 and catalog.json()["metrics"]
    assert (await client.post("/api/v1/analytics/query", json={"metric": "count"})).status_code == 403
    csrf = (await client.get("/api/v1/me")).json()["csrf_token"]
    assert (await client.post("/api/v1/analytics/query", json={"metric": "count"},
        headers={"X-CSRF-Token": csrf, "Origin": "https://evil.test"})).status_code == 403
    assert point(await query(client))["value"] == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("filters,expected", [
    ({},5), ({"sources":["alpha"]},3), ({"category_labels":["politics"]},5),
    ({"sentiment_labels":["negative"]},0), ({"sentiment_score_min":.9},0),
    ({"category_score_max":.6},0), ({"has_error":False},5),
    ({"quality_flags":["never"]},0), ({"model_version_ids":["never"]},0),
    ({"q":"Climate"},3), ({"sources":["alpha' OR 1=1 --"]},0),
])
async def test_shared_filter_table_parity(article_env, filters, expected):
    _, client, _, _, _ = article_env
    body = await query(client, filters=filters)
    assert point(body)["value"] == expected
    assert body["periods"][0]["sample_count"] == expected
    params = {k if not isinstance(v,list) else k+"[]":v for k,v in filters.items()}
    table = (await client.get("/api/v1/articles", params=params)).json()
    assert len(table["items"]) == expected
    assert all(k in body for k in ("request_id","as_of","observed_at","coverage","warnings","watermark"))
    assert "body-only-secret" not in json.dumps(body)


@pytest.mark.asyncio
async def test_other_exact_drilldown(article_env):
    _, client, _, _, _ = article_env
    body = await query(client, dimension="source", top_n=1)
    points = body["periods"][0]["points"]
    assert [(p["key"],p["value"]) for p in points] == [("alpha",3),("Other",2)]
    for p in points:
        assert point(await query(client, filters=p["drilldown"]))["value"] == p["sample_count"]
        response = await client.get("/api/v1/articles", params={"cohort":json.dumps(p["drilldown"]["cohort"])})
        assert response.status_code == 200, response.text
        assert len(response.json()["items"]) == p["sample_count"]


@pytest.mark.asyncio
async def test_proportions_empty_and_completeness(article_env):
    _, client, factory, _, outcomes = article_env
    from app.models.articles import inference_results
    async with factory() as session:
        await session.execute(update(inference_results).where(inference_results.c.id==outcomes[0].processing_id)
                              .values(sentiment_label=None,sentiment_score=None))
        await session.commit()
    p = point(await query(client, metric="sentiment_proportion",label="positive"))
    assert (p["value"],p["numerator"],p["eligible_count"],p["sample_count"]) == (1,4,4,5)
    p = point(await query(client, metric="field_completeness",field="sentiment_score"))
    assert (p["value"],p["numerator"],p["eligible_count"]) == (.8,4,5)
    p = point(await query(client, metric="error_proportion",filters={"sources":["missing"]}))
    assert p["value"] is None and p["state"] == "insufficient_data" and p["eligible_count"] == 0


@pytest.mark.asyncio
async def test_half_open_periods_and_dst(article_env):
    _, client, factory, now, outcomes = article_env
    from app.models.articles import article_revisions
    # Fall-back repeats 01:00 with distinct offsets; two UTC hours must stay separate.
    start = datetime(2026,11,1,5,tzinfo=timezone.utc)
    async with factory() as session:
        for i,outcome in enumerate(outcomes):
            await session.execute(update(article_revisions).where(article_revisions.c.id==outcome.revision_id)
                                  .values(scraped_at=start+timedelta(hours=i-1)))
        await session.commit()
    filters={"from":start.isoformat(),"to":(start+timedelta(hours=2)).isoformat()}
    body=await query(client,filters=filters,dimension="time",bucket="hour",timezone="America/New_York",comparison="previous_period")
    current,prior=body["periods"]
    assert current["sample_count"]==2 and prior["sample_count"]==1
    assert [p["key"] for p in current["points"]]==["2026-11-01T01:00:00-04:00","2026-11-01T01:00:00-05:00"]
    assert body["comparison"]["absolute_change"]==1 and body["comparison"]["relative_change"]==1


@pytest.mark.asyncio
async def test_confidence_bins_model_cohorts_and_late_correction(article_env):
    _,client,factory,_,outcomes=article_env
    from app.models.articles import inference_results
    async with factory() as session:
        for i,outcome in enumerate(outcomes):
            await session.execute(update(inference_results).where(inference_results.c.id==outcome.processing_id)
                .values(sentiment_score=[0,.5,1,None,.8][i],model_version_ids={"sentiment":"v1" if i<3 else "v2","topic":"c1"}))
        await session.commit()
    first=await query(client,metric="confidence_histogram",field="sentiment_score",bins=2)
    ps=first["periods"][0]["points"]
    assert sum(p["sample_count"] for p in ps)==5
    assert first["selected_model_versions"]==["c1","v1","v2"]
    assert len({json.dumps(p["model_version_ids"],sort_keys=True) for p in ps})==2
    assert sorted(p["value"] for p in ps)==[0,1,1,1,2]
    for p in ps:
        assert point(await query(client,filters=p["drilldown"]))["value"]==p["sample_count"]
    async with factory() as session:
        await session.execute(update(inference_results).where(inference_results.c.id==outcomes[0].processing_id)
                              .values(sentiment_score=.9,updated_at=datetime.now(timezone.utc)))
        await session.commit()
    second=await query(client,metric="confidence_histogram",field="sentiment_score",bins=2)
    assert second["watermark"]!=first["watermark"]
    assert [p["value"] for p in second["periods"][0]["points"]]!=[p["value"] for p in ps]


@pytest.mark.asyncio
async def test_receipt_grain_and_observation_clock(article_env):
    _,client,factory,now,outcomes=article_env
    from app.models.articles import ingest_receipts,article_observations
    async with factory() as session:
        r=dict((await session.execute(select(ingest_receipts).where(ingest_receipts.c.id==outcomes[0].receipt_id))).mappings().one())
        r.update(id="duplicate-physical",offset=100)
        await session.execute(ingest_receipts.insert().values(**r))
        await session.execute(update(article_observations).where(article_observations.c.revision_id==outcomes[0].revision_id)
                              .values(scraped_at=now-timedelta(days=2)))
        await session.commit()
    for grain,expected in [("latest_article",5),("revision",5),("receipt",6)]:
        assert point(await query(client,filters={"grain":grain}))["value"]==expected
    f={"grain":"receipt","time_basis":"scraped","from":(now-timedelta(hours=1)).isoformat(),"to":(now+timedelta(hours=1)).isoformat()}
    assert point(await query(client,filters=f))["value"]==4


@pytest.mark.asyncio
async def test_latency_and_lexical_policy(article_env):
    _,client,factory,now,outcomes=article_env
    from app.models.articles import inference_results
    async with factory() as session:
        for i,outcome in enumerate(outcomes):
            await session.execute(update(inference_results).where(inference_results.c.id==outcome.processing_id)
                                  .values(inferred_at=now+timedelta(seconds=i)))
        await session.commit()
    p=point(await query(client,metric="latency_distribution"))
    assert p["eligible_count"]==5 and p["distribution"]=={"min":0,"p50":2,"p95":3.8,"max":4}
    body=await query(client,metric="lexical_terms",top_n=2)
    ps=body["periods"][0]["points"]
    assert [(p["key"],p["value"]) for p in ps]==[("climate",3),("policy",3)]
    assert body["lexical_policy"]["label"]=="lexical terms"
    assert all(p["drilldown"] is None and not p["drilldown_supported"] for p in ps)


@pytest.mark.asyncio
async def test_query_plan_is_direct_bounded_and_parameterized(article_env):
    from app.schemas.analytics import AnalyticsQuery
    from app.queries.aggregates import aggregate_statement
    from sqlalchemy.dialects import postgresql
    _,client,factory,now,_=article_env
    spec=AnalyticsQuery(metric="count",filters={"sources":["alpha' OR 1=1 --"]})
    statement=aggregate_statement(spec,spec.filters.window(now))
    sql=str(statement.compile(dialect=postgresql.dialect()))
    assert "alpha' OR" not in sql and "LIMIT" in sql
    async with factory() as session:
        from sqlalchemy.sql.expression import Executable, ClauseElement
        from sqlalchemy.ext.compiler import compiles
        class Explain(Executable, ClauseElement):
            inherit_cache = False
            def __init__(self, statement): self.statement=statement
        @compiles(Explain)
        def compile_explain(element, compiler, **kwargs):
            return "EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) "+compiler.process(element.statement, **kwargs)
        plan=(await session.execute(Explain(statement))).scalar_one()
        assert plan[0]["Plan"]["Actual Rows"]==1
        await session.execute(text("""INSERT INTO article_revisions
            (id,url_hash,fingerprint,title,text,url,source,scraped_at,origin,provenance)
            SELECT 'planr'||n,'planu'||n,'planf'||n,CASE WHEN n%1000=0 THEN 'rarekeyword' ELSE 'ordinary news' END,
                'fixture body','https://plan.test/'||n,'planfixture',now(),'raw','{}'::jsonb
            FROM generate_series(1,10000) n"""))
        await session.execute(text("""INSERT INTO article_observations
            (event_id,revision_id,received_at,scraped_at,transport_order,ordering_key,quality_flags)
            SELECT 'plane'||n,'planr'||n,now(),now(),'[]'::jsonb,'[]'::jsonb,'[]'::jsonb FROM generate_series(1,10000) n"""))
        await session.execute(text("""INSERT INTO article_latest (url_hash,observation_id,revision_id,ordering_key)
            SELECT 'planu'||n,'plane'||n,'planr'||n,'[]'::jsonb FROM generate_series(1,10000) n"""))
        await session.execute(text("""INSERT INTO ingest_receipts
            (id,cluster_generation,topic,partition,"offset",received_at,payload_hash,origin,revision_id,observation_id)
            SELECT 'planreceipt'||n,'plan','raw',0,n,now(),'hash','raw','planr'||n,'plane'||n
            FROM generate_series(1,10000) n"""))
        for name in ("article_revisions","article_observations","article_latest","ingest_receipts"):
            await session.execute(text("ANALYZE "+name))
        def nodes(node):
            yield node
            for child in node.get("Plans",[]): yield from nodes(child)
        now=datetime.now(timezone.utc)
        for grain in ("latest_article","revision","receipt"):
            spec=AnalyticsQuery(metric="count",filters={"grain":grain,"q":"rarekeyword"})
            statement=aggregate_statement(spec,spec.filters.window(now))
            row=(await session.execute(statement)).mappings().one()
            assert row["sample_count"]==10
            plan=(await session.execute(Explain(statement))).scalar_one()[0]
            indexes={n.get("Index Name") for n in nodes(plan["Plan"]) if n.get("Index Name")}
            assert "ix_article_search" in indexes
            assert plan["Plan"]["Node Type"]=="Limit" and plan["Plan"]["Actual Rows"]==1
            print(f"TASK15_QUERY_PLAN grain={grain} fixture_rows=10000 matched=10 output=1 ms={plan['Execution Time']} indexes={sorted(indexes)}")
        await session.execute(text("""INSERT INTO inference_results
            (id,revision_id,model_version_ids,sentiment_score,errors,provenance,result_order)
            SELECT 'planmodel'||n,'planr'||n,jsonb_build_object('sentiment','version'||n),0.5,'{}'::jsonb,'{}'::jsonb,'[]'::jsonb
            FROM generate_series(1,21) n"""))
        await session.execute(text("""UPDATE article_latest l SET result_id=r.id
            FROM inference_results r WHERE l.revision_id=r.revision_id"""))
        await session.commit()
    csrf=(await client.get("/api/v1/me")).json()["csrf_token"]
    for spec,code in [({"metric":"confidence_histogram","field":"sentiment_score"},"model_cohort_limit"),
                      ({"metric":"lexical_terms"},"lexical_limit")]:
        response=await client.post("/api/v1/analytics/query",json=spec,headers={"X-CSRF-Token":csrf})
        assert response.status_code==422 and response.json()["type"].endswith(code)
    async with factory() as session:
        await session.execute(text("""INSERT INTO inference_results
            (id,revision_id,model_version_ids,sentiment_score,errors,provenance,result_order)
            SELECT 'planmodel'||n,'planr'||n,jsonb_build_object('sentiment','version'||n),0.5,'{}'::jsonb,'{}'::jsonb,'[]'::jsonb
            FROM generate_series(22,101) n"""))
        await session.execute(text("""UPDATE article_latest l SET result_id=r.id
            FROM inference_results r WHERE l.revision_id=r.revision_id"""))
        await session.commit()
    response=await client.post("/api/v1/analytics/query",json={"metric":"count"},headers={"X-CSRF-Token":csrf})
    assert response.status_code==422 and response.json()["type"].endswith("model_version_limit")


@pytest.mark.asyncio
async def test_null_other_combined_parent_and_bin_table_parity(article_env):
    _,client,factory,_,outcomes=article_env
    from app.models.articles import inference_results
    async with factory() as session:
        await session.execute(update(inference_results).where(inference_results.c.id==outcomes[4].processing_id)
                              .values(category_label=None,sentiment_score=.5,model_version_ids=None))
        await session.commit()
    body=await query(client,dimension="category",top_n=1,filters={"sources":["alpha"],"q":"Climate"})
    assert [(p["key"],p["value"]) for p in body["periods"][0]["points"]]==[("politics",2),("Other",1)]
    for p in body["periods"][0]["points"]:
        f=p["drilldown"]
        assert f["sources"]==["alpha"] and f["q"]=="Climate"
        assert point(await query(client,filters=f))["value"]==p["value"]
        params={"sources[]":"alpha","q":"Climate","from":f["from"],"to":f["to"],"cohort":json.dumps(f["cohort"])}
        table=await client.get("/api/v1/articles",params=params)
        assert table.status_code==200 and len(table.json()["items"])==p["value"]
    body=await query(client,metric="confidence_histogram",field="sentiment_score",bins=2,filters={"sources":["alpha"]})
    assert "model_version_unknown" in body["warnings"]
    for p in body["periods"][0]["points"]:
        f=p["drilldown"]
        table=await client.get("/api/v1/articles",params={"sources[]":"alpha","cohort":json.dumps(f["cohort"])})
        assert table.status_code==200 and len(table.json()["items"])==p["sample_count"]
    # Null is a first-class group too, rather than the literal string "null".
    ps=(await query(client,dimension="category",top_n=2))["periods"][0]["points"]
    assert [(p["key"],p["value"]) for p in ps]==[("politics",4),(None,1)]


@pytest.mark.asyncio
@pytest.mark.parametrize("value", ["broken", "{}", "null", '[[{}]]',
    '[{"kind":"labels","field":"source","operator":"sql","values":["x"]}]',
    '[{"kind":"model_version","model_kind":"secret.path","version":"x"}]',
    '[{"kind":"labels","field":"source","values":["x"],"extra":true}]'])
async def test_bad_table_cohorts_are_typed_422(article_env,value):
    _,client,_,_,_=article_env
    response=await client.get("/api/v1/articles",params={"cohort":value})
    assert response.status_code==422 and response.json()["request_id"]


@pytest.mark.asyncio
@pytest.mark.parametrize("cohort", [
    "[" * 1100 + "0" + "]" * 1100,
    '{"x":' * 550 + "0" + "}" * 550,
])
async def test_deep_table_cohorts_are_sanitized_typed_422(article_env,cohort):
    _,client,_,_,_=article_env
    response=await client.get("/api/v1/articles",params={"cohort":cohort})
    body=response.json()
    assert response.status_code==422
    assert body["type"]=="urn:news-analytics:problem:validation"
    assert body["request_id"]
    assert cohort not in response.text

@pytest.mark.asyncio
async def test_snapshot_remains_coherent_during_late_commit(article_env,monkeypatch):
    from app.queries import aggregates
    from app.models.articles import inference_results
    _,client,factory,_,outcomes=article_env
    original=aggregates.dataset_state
    committed=False
    async def state_then_commit(session):
        nonlocal committed
        state=await original(session)
        if not committed:
            async with factory() as writer:
                await writer.execute(update(inference_results).where(inference_results.c.id==outcomes[0].processing_id)
                                     .values(sentiment_label="negative",updated_at=datetime.now(timezone.utc)))
                await writer.commit()
            committed=True
        return state
    monkeypatch.setattr(aggregates,"dataset_state",state_then_commit)
    first=await query(client,metric="sentiment_proportion",label="positive",comparison="previous_period")
    assert point(first)["numerator"]==5 and first["comparison"]["state"]=="insufficient_history"
    second=await query(client,metric="sentiment_proportion",label="positive")
    assert point(second)["numerator"]==4 and second["watermark"]!=first["watermark"]


@pytest.mark.asyncio
async def test_no_invented_latency_unknown_and_negative(article_env):
    _,client,factory,now,outcomes=article_env
    from app.models.articles import inference_results,inference_attempts
    async with factory() as session:
        await session.execute(update(inference_results).values(inferred_at=None))
        await session.execute(update(inference_attempts).values(inferred_at=None))
        await session.execute(update(inference_results).where(inference_results.c.id==outcomes[0].processing_id)
                              .values(inferred_at=now-timedelta(seconds=1)))
        await session.commit()
    for grain in ("latest_article","receipt"):
        p=point(await query(client,metric="latency_distribution",filters={"grain":grain}))
        assert p["value"] is None and p["eligible_count"]==0 and p["sample_count"]==5


@pytest.mark.asyncio
async def test_model_versions_are_actual_complete_selected_values(article_env):
    _,client,factory,_,outcomes=article_env
    from app.models.articles import inference_results
    async with factory() as session:
        for i,outcome in enumerate(outcomes):
            await session.execute(update(inference_results).where(inference_results.c.id==outcome.processing_id)
                                  .values(model_version_ids={"sentiment":"s1","topic":f"t{i}"}))
        await session.commit()
    body=await query(client,filters={"model_version_ids":["s1"]})
    assert body["selected_model_versions"]==["s1","t0","t1","t2","t3","t4"]
    assert body["selected_model_versions_complete"] is True


@pytest.mark.asyncio
async def test_failed_dependency_is_unavailable_stale_not_zero(article_env):
    _,client,factory,_,_=article_env
    async with factory() as session:
        await session.execute(text("ALTER TABLE article_latest RENAME TO unavailable_latest"))
        await session.commit()
    csrf=(await client.get("/api/v1/me")).json()["csrf_token"]
    response=await client.post("/api/v1/analytics/query",json={"metric":"count"},headers={"X-CSRF-Token":csrf})
    assert response.status_code==503 and response.json()["stale"] is True
    assert "periods" not in response.json() and "unavailable_latest" not in response.text

@pytest.mark.asyncio
async def test_lexical_document_frequency_not_semantic_or_token_count(article_env):
    _,client,factory,_,outcomes=article_env
    from app.models.articles import article_revisions
    titles=["The CLIMATE climate a market","climate café", "of the and", "one "+"x"*33, "z"*512+" hidden"]
    async with factory() as session:
        for title,outcome in zip(titles,outcomes):
            await session.execute(update(article_revisions).where(article_revisions.c.id==outcome.revision_id).values(title=title))
        await session.commit()
    body=await query(client,metric="lexical_terms",top_n=50)
    assert [(p["key"],p["value"]) for p in body["periods"][0]["points"]]==[("climate",2),("caf",1),("market",1),("one",1)]


@pytest.mark.asyncio
async def test_category_sentiment_groups_errors_and_zero_prior_value(article_env):
    _,client,factory,now,outcomes=article_env
    from app.models.articles import inference_results,article_revisions
    async with factory() as session:
        await session.execute(update(inference_results).where(inference_results.c.id==outcomes[0].processing_id)
                              .values(errors={"sentiment":"unavailable"},category_label="finance"))
        for i,outcome in enumerate(outcomes):
            await session.execute(update(article_revisions).where(article_revisions.c.id==outcome.revision_id)
                                  .values(scraped_at=now-timedelta(hours=1 if i<3 else 3)))
        await session.commit()
    filters={"from":(now-timedelta(hours=2)).isoformat(),"to":now.isoformat()}
    body=await query(client,metric="error_proportion",filters=filters,comparison="previous_period")
    assert point(body)["value"]==pytest.approx(1/3)
    assert body["comparison"]=={"state":"zero_denominator","absolute_change":pytest.approx(1/3),"relative_change":None}
    ps=(await query(client,dimension="category"))["periods"][0]["points"]
    assert [(p["key"],p["value"]) for p in ps]==[("politics",4),("finance",1)]
    assert point(await query(client,dimension="sentiment"))["value"]==5
    p=point(await query(client,metric="category_proportion",label="finance"))
    assert (p["value"],p["numerator"],p["eligible_count"])==(.2,1,5)

@pytest.mark.asyncio
async def test_topic_confidence_fractional_edges_exact_table_cohorts(article_env):
    _,client,factory,_,outcomes=article_env
    from app.models.articles import inference_results
    async with factory() as session:
        for value,outcome in zip([0,7/13,1,None,.5],outcomes):
            await session.execute(update(inference_results).where(inference_results.c.id==outcome.processing_id)
                                  .values(category_score=value,model_version_ids={"topic":"topic-13"}))
        await session.commit()
    body=await query(client,metric="confidence_histogram",field="category_score",bins=13)
    ps=body["periods"][0]["points"]
    assert len(ps)==14 and sum(p["sample_count"] for p in ps)==5
    assert ps[7]["sample_count"]==1 and ps[7]["bin_lower"]==7/13
    for p in ps:
        assert p["model_version_ids"]=={"topic":"topic-13"}
        f=p["drilldown"]
        response=await client.get("/api/v1/articles",params={"cohort":json.dumps(f["cohort"])})
        assert response.status_code==200 and len(response.json()["items"])==p["sample_count"]

@pytest.mark.asyncio
@pytest.mark.parametrize("zone,bucket,counts", [
    ("Australia/Lord_Howe","hour",[2,2,1]),
    ("Asia/Kathmandu","hour",[2,2,1]),
    ("Asia/Kathmandu","day",[5]),
])
async def test_fixed_utc_buckets_exact_under_fractional_dst_and_offsets(article_env,zone,bucket,counts):
    _,client,factory,_,outcomes=article_env
    from app.models.articles import article_revisions
    start=datetime(2026,4,4,14,tzinfo=timezone.utc)
    async with factory() as session:
        for i,outcome in enumerate(outcomes):
            await session.execute(update(article_revisions).where(article_revisions.c.id==outcome.revision_id)
                                  .values(scraped_at=start+timedelta(minutes=30*i)))
        await session.commit()
    window={"from":(start-timedelta(minutes=15)).isoformat(),"to":(start+timedelta(hours=3)).isoformat()}
    body=await query(client,dimension="time",bucket=bucket,timezone=zone,filters=window)
    assert body["time_bucketing"]["alignment"]=="UTC"
    assert body["time_bucketing"]["timezone_role"]=="display_labels_only"
    ps=body["periods"][0]["points"]
    assert [p["sample_count"] for p in ps]==counts and sum(counts)==5
    ids=[]
    for p in ps:
        lower=datetime.fromisoformat(p["bucket_start"])
        upper=datetime.fromisoformat(p["bucket_end"])
        assert lower.utcoffset()==timedelta(0) and upper-lower==timedelta(hours=1 if bucket=="hour" else 24)
        assert lower.minute==0 and (bucket!="day" or lower.hour==0)
        assert point(await query(client,filters=p["drilldown"]))["value"]==p["sample_count"]
        table=await client.get("/api/v1/articles",params={"from":p["drilldown"]["from"],"to":p["drilldown"]["to"]})
        assert len(table.json()["items"])==p["sample_count"]
        ids.extend(row["id"] for row in table.json()["items"])
    assert len(ids)==len(set(ids))==5
    catalog=(await client.get("/api/v1/analytics/catalog")).json()
    assert catalog["time_bucketing"]["day_seconds"]==86400

@pytest.mark.asyncio
async def test_parallel_dashboard_queries_release_auth_connection(database, monkeypatch):
    """One full panel wave must not hold the entire pool while requesting second connections."""
    import asyncio
    import httpx
    from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
    from app.config import Settings
    from app.main import create_app
    from app.api import analytics
    url, options = database
    engine = create_async_engine(url, connect_args=options, pool_size=3, max_overflow=0, pool_timeout=.25)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    settings = Settings(database_url=url, session_secret='test-session-secret-with-at-least-32-characters', trusted_origins=['http://testserver'])
    app = create_app(settings)
    app.state.engine, app.state.session_factory = engine, factory
    try:
        await add_user(factory, role='viewer')
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://testserver', headers={'Origin':'http://testserver'}) as client:
            await login(client)
            csrf = (await client.get('/api/v1/me')).json()['csrf_token']
            headers = {'X-CSRF-Token':csrf}
            # Sequential real queries succeed with the same pool and data.
            for dimension in ['time','category','sentiment']:
                assert (await client.post('/api/v1/analytics/query', json={'metric':'count','dimension':dimension}, headers=headers)).status_code == 200
            original = analytics.query_analytics
            entered = 0
            ready = asyncio.Event()
            async def panel_wave(session, spec, settings):
                nonlocal entered
                entered += 1
                if entered == 3:
                    ready.set()
                await asyncio.wait_for(ready.wait(), 3)
                return await original(session, spec, settings)
            monkeypatch.setattr(analytics, 'query_analytics', panel_wave)
            responses = await asyncio.wait_for(asyncio.gather(*[
                client.post('/api/v1/analytics/query', json={'metric':'count','dimension':dimension}, headers=headers)
                for dimension in ['time','category','sentiment']
            ]), 5)
            assert [response.status_code for response in responses] == [200,200,200]
            assert all(response.json()['watermark_scope'] == 'database' for response in responses)
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_publication_delay_uses_valid_pairs_distinct_from_inference(article_env):
    from app.models.articles import article_revisions
    _,client,factory,_,_=article_env
    async with factory() as session,session.begin():
        await session.execute(update(article_revisions).values(published_at=text("scraped_at - interval '120 seconds'")))
    body=await query(client,metric='publication_delay')
    value=point(body)
    assert value['value']==120 and value['eligible_count']==value['sample_count']
    assert value['distribution']['p95']==120 and value['drilldown']
    async with factory() as session,session.begin():
        await session.execute(update(article_revisions).values(published_at=text("scraped_at + interval '1 second'")))
    missing=point(await query(client,metric='publication_delay'))
    assert missing['eligible_count']==0 and missing['value'] is None
