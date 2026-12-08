"""Measure production article/aggregate read paths in a NEW disposable PostgreSQL database.

Run in the analytics service test image with its isolated DATABASE_URL environment.
The database must be named analytics_benchmark_*. A migrated, empty database is
required for --seed. A subsequent measurement run may reuse the seeded corpus.
"""
import argparse
import asyncio
from collections import Counter
from contextlib import AsyncExitStack
import json
import math
import os
import time
import secrets
import subprocess
import sys
from uuid import uuid4

import httpx

import psycopg
from app.auth.local import hash_password

from app.config import Settings


# Vary subject, length, source, publication and arrival dates independently.
PARAGRAPHS = [
    "Residents attended a public meeting on Monday to discuss the budget and the timetable for repairs. ",
    "The research team published a preliminary assessment after comparing measurements from six sites. ",
    "Rail services resumed after overnight inspections, with a revised schedule for regional commuters. ",
    "The council will take written comments ahead of a vote on the proposed district boundaries. ",
    "A cooperative of local growers reported higher demand at its weekly produce market. ",
    "The hospital added appointments for an outreach program serving smaller towns across the county. ",
    "Teachers described how new reading materials were tested during the previous school term. ",
    "Engineers compared electricity demand across several neighborhoods during a cold snap. ",
]


def seed(connection, size):
    with connection.transaction():
        # Serialize the empty check and the entire seed, including the final batch.
        connection.execute("LOCK TABLE article_revisions IN EXCLUSIVE MODE")
        if connection.execute("SELECT EXISTS(SELECT 1 FROM article_revisions)").fetchone()[0]:
            raise ValueError("Seed requires an empty database")
        for start in range(1, size + 1, 10000):
            end = min(start + 9999, size)
            connection.execute("""CREATE TEMP TABLE bench_batch ON COMMIT DROP AS
                SELECT i, md5(i::text) AS id, md5((i - (i %% 10 = 0)::int)::text) AS url_id,
                timestamptz '2026-10-01' + (i * 1777 %% 7776000) * interval '1 second' AS scraped,
                CASE WHEN i %% 10 < 7 THEN 'metro' ELSE 'desk-' || (i %% 43)::text END AS source,
                (SELECT string_agg(p[(i + j*3) %% 8 + 1], '' ORDER BY j)
                 FROM generate_series(1, 9 + i %% 23) AS j) ||
                CASE WHEN i %% 97 = 0 THEN 'Watershed analysis.' ELSE 'Regional bulletin.' END AS body
                FROM generate_series(%s::int, %s::int) i CROSS JOIN (SELECT %s::text[] AS p) words""",
                               (start, end, PARAGRAPHS))
            connection.execute("""INSERT INTO article_revisions
                (id,url_hash,fingerprint,title,author,text,url,source,published_at,scraped_at,origin,provenance)
                SELECT id,url_id,id,'Regional report '||i,CASE WHEN i % 8 != 0 THEN 'Desk reporter' END,
                body,'https://fixture.invalid/'||url_id,source,
                CASE WHEN i % 11 != 0 THEN scraped - interval '2 hours' END,scraped,'raw','{}'
                FROM bench_batch""")
            connection.execute("""INSERT INTO article_observations
                (event_id,revision_id,received_at,scraped_at,transport_order,ordering_key,quality_flags)
                SELECT id,id,scraped + (i % 72) * interval '1 hour',scraped,'{}',
                jsonb_build_array(scraped::text,scraped::text,'raw',0,i,id),'[]' FROM bench_batch""")
            connection.execute("""INSERT INTO ingest_receipts
                (id,cluster_generation,topic,partition,"offset",received_at,payload_hash,origin,revision_id,observation_id)
                SELECT id,'benchmark','raw_news',0,i-1,scraped + (i % 72) * interval '1 hour',
                id,'raw',id,id FROM bench_batch""")
            connection.execute("""INSERT INTO article_latest(url_hash,observation_id,revision_id,ordering_key)
                SELECT DISTINCT ON (url_id) url_id,id,id,jsonb_build_array(scraped::text,id) FROM bench_batch
                ORDER BY url_id,scraped DESC,id DESC ON CONFLICT (url_hash) DO UPDATE
                SET observation_id=excluded.observation_id,revision_id=excluded.revision_id,
                    ordering_key=excluded.ordering_key
                WHERE article_latest.ordering_key < excluded.ordering_key""")
            connection.execute("DROP TABLE pg_temp.bench_batch")
            if end % 100000 == 0 or end == size:
                print(json.dumps({"generated": end}), flush=True)
    connection.execute("ANALYZE")


def inventory(connection):
    fields = connection.execute("""SELECT count(*), sum(octet_length(text)),
        avg(octet_length(text))::int, count(*) FILTER (WHERE published_at IS NULL),
        pg_database_size(current_database()) FROM article_revisions""").fetchone()
    indexes = connection.execute("""SELECT indexrelname, pg_relation_size(indexrelid)
        FROM pg_stat_user_indexes WHERE relname IN ('article_revisions','article_latest','article_observations')
        ORDER BY indexrelname""").fetchall()
    return dict(zip(("revisions", "body_bytes", "mean_body_bytes", "null_publications", "database_bytes"), fields),
                index_bytes=dict(indexes))


async def measure(database, readers, rounds):
    """Measure HTTP through the same Uvicorn factory, authentication, database pool and serializers as deployment."""
    origin = "http://127.0.0.1:8000"
    run_id = uuid4().hex
    password = secrets.token_urlsafe(32)
    digest = hash_password(password)
    server = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:create_app", "--factory",
                               "--host", "127.0.0.1", "--port", "8000", "--no-access-log"],
                              env={**os.environ, "ANALYTICS_TRUSTED_ORIGINS": json.dumps([origin])})
    window = {"from": "2026-11-28T00:00:00Z", "to": "2026-12-28T00:00:00Z"}
    async def sample(client, kind):
        started = time.perf_counter()
        error = None
        try:
            if kind == "article_page":
                response = await client.get("/api/v1/articles", params={**window, "q": "watershed", "sources[]": "metro", "limit": 50})
            else:
                response = await client.post("/api/v1/analytics/query", json={"metric":"count", "dimension":"source", "filters":window})
            payload = response.json()
            if response.is_error:
                error = str(response.status_code) + ":" + str(payload.get("type", "http_error"))
            elif not (payload["items"] if kind == "article_page" else payload["periods"][0]["sample_count"]):
                error = "empty_cohort"
        except (httpx.HTTPError, KeyError, ValueError) as exc:
            error = type(exc).__name__
        return time.perf_counter() - started, error

    try:
        async with AsyncExitStack() as stack:
            clients = [await stack.enter_async_context(httpx.AsyncClient(base_url=origin, timeout=30,
                       trust_env=False, headers={"Origin": origin})) for _ in range(readers)]
            for _ in range(100):
                if server.poll() is not None:
                    raise RuntimeError("Benchmark API exited before readiness")
                try:
                    if (await clients[0].get("/ready")).is_success:
                        break
                except httpx.ConnectError:
                    pass
                await asyncio.sleep(0.1)
            else:
                raise RuntimeError("Benchmark API readiness timed out")
            for index, client in enumerate(clients):
                ident = run_id + str(index)
                email = ident + "@benchmark.invalid"
                database.execute("INSERT INTO users (id,subject,email,password_hash,role) VALUES (%s,%s,%s,%s,'viewer')",
                                 (ident, "local:"+ident, email, digest))
                login = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
                login.raise_for_status()
                client.headers["X-CSRF-Token"] = login.json()["csrf_token"]
            results = {}
            for kind in ("article_page", "dashboard_by_source"):
                samples = []
                for _ in range(rounds):
                    samples.extend(await asyncio.gather(*(sample(client, kind) for client in clients)))
                timings = sorted(latency for latency, _ in samples)
                results[kind] = {"samples": len(timings), "failures": dict(Counter(e for _, e in samples if e)),
                                 **{f"p{p}_seconds": round(timings[math.ceil(p/100*len(timings))-1], 4) for p in (50,95,99)}}
            return results
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait()
        # Audit records retain actor references. Disable each run-specific account and revoke its sessions.
        ids = [run_id + str(i) for i in range(readers)]
        with database.transaction():
            database.execute("DELETE FROM sessions WHERE user_id=ANY(%s)", (ids,))
            database.execute("UPDATE users SET disabled=true, password_hash=NULL WHERE id=ANY(%s)", (ids,))



def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", action="store_true")
    parser.add_argument("--revisions", type=int, default=1_000_000, choices=range(1,1_000_001), metavar="1..1000000")
    parser.add_argument("--readers", type=int, default=5, choices=range(1, 11))
    parser.add_argument("--rounds", type=int, default=6, choices=range(1, 31))
    parser.add_argument("--profile", choices=("reference", "default-768m"), default="reference",
                        help="Acceptance budget for the 30-day source dashboard: 2s reference, 5s at 768MiB")
    args = parser.parse_args()
    settings = Settings()
    url = settings.database_url.get_secret_value().replace("postgresql+psycopg://", "postgresql://")
    with psycopg.connect(url, autocommit=True) as connection:
        database = connection.execute("SELECT current_database()").fetchone()[0]
        if not database.startswith("analytics_benchmark_"):
            parser.error("use a dedicated analytics_benchmark_* database")
        started = time.perf_counter()
        if args.seed:
            seed(connection, args.revisions)
        stats = inventory(connection)
        if stats["revisions"] != args.revisions:
            parser.error("existing corpus count differs from --revisions")
        print(json.dumps({"database": database, **stats, "seed_and_inventory_seconds": time.perf_counter()-started},
                         default=str), flush=True)
        results = asyncio.run(measure(connection, args.readers, args.rounds))
    limits = {"article_page": 1, "dashboard_by_source": 5 if args.profile == "default-768m" else 2}
    print(json.dumps({"readers": args.readers, "rounds": args.rounds, "profile": args.profile,
                      "p95_limits_seconds": limits, "results": results}), flush=True)
    return int(any(result["failures"] or result["p95_seconds"] >= limits[route]
                   for route, result in results.items()))


if __name__ == "__main__":
    raise SystemExit(main())
