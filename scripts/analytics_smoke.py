"""Publish one synthetic raw article and verify the authenticated packaged console."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from datetime import datetime, timezone
from uuid import uuid4

import httpx

ROOT = Path(__file__).resolve().parents[1]


def article(marker, now):
    url = f"https://smoke.example.invalid/{marker}"
    body = f"Local synthetic article for {marker}."
    return dict(title=f"Console smoke {marker}", text=body, summary=marker, source="smoke.example.invalid",
                author="Smoke fixture", url=url, url_hash=hashlib.sha256(url.encode()).hexdigest(),
                fingerprint=hashlib.sha256(body.encode()).hexdigest(),
                scraped_at=now.isoformat(), published_at=now.isoformat())


def publish(payload, bootstrap, project):
    if project:
        # The packaged deployment deliberately publishes no Kafka host port.
        code = """import sys,json
from kafka import KafkaProducer
p=KafkaProducer(bootstrap_servers=sys.argv[1],acks='all',max_block_ms=15000)
m=p.send('raw_news',sys.stdin.buffer.read()).get(timeout=20)
print(json.dumps([m.partition,m.offset]))
p.close(timeout=3)"""
        result = subprocess.run(["docker", "compose", "-p", project, "-f", "docker-compose.yml",
            "-f", "compose.analytics.yml", "exec", "-T", "news-streamer", "python", "-c", code, bootstrap],
            input=json.dumps(payload).encode(), capture_output=True, cwd=ROOT, timeout=45)
        if result.returncode:
            raise RuntimeError("In-network raw producer failed: " + result.stderr.decode(errors="replace")[-1200:])
        return json.loads(result.stdout)
    from confluent_kafka import Producer
    result = []
    producer = Producer({"bootstrap.servers": bootstrap, "acks": "all", "message.timeout.ms": 15000})
    producer.produce("raw_news", json.dumps(payload).encode(),
                     on_delivery=lambda err, msg: result.append((err, msg.partition(), msg.offset())))
    if producer.flush(20) or not result or result[0][0]:
        raise RuntimeError("Raw producer did not receive a Kafka acknowledgement")
    return result[0][1:]


def until(read, description, timeout):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if value := read():
            return value
        time.sleep(1)
    raise RuntimeError(f"Timed out waiting for {description}")


def login(client, prefix):
    result = client.post("/api/v1/auth/login", json={"email": os.environ[prefix + "_EMAIL"],
                                                       "password": os.environ[prefix + "_PASSWORD"]})
    result.raise_for_status()
    client.headers["X-CSRF-Token"] = result.json()["csrf_token"]


def get(client, route, **params):
    response = client.get("/api/v1/" + route, params=params)
    response.raise_for_status()
    return response.json()


def caught_up(metrics, batch_boundary):
    """Require fresh collector, Kafka and analytics DB clocks covering the completed batch."""
    if metrics["state"] != "ok" or not metrics.get("as_of"):
        return None
    series = metrics["series"]

    def values(name, **labels):
        return [p["value"] for p in series if p["name"] == "pipeline_" + name
                and all(p["labels"].get(k) == v for k, v in labels.items())]

    if values("collector_fresh") != [1]:
        return None
    as_of = datetime.fromisoformat(metrics["as_of"]).timestamp()
    earliest = max(batch_boundary.timestamp(), as_of - 30)
    collector_clock = values("collector_observed_timestamp_seconds")
    for clocks in (
        collector_clock,
        values("evidence_timestamp_seconds", stage="kafka"),
        values("evidence_timestamp_seconds", stage="analytics"),
    ):
        if len(clocks) != 1 or type(clocks[0]) not in (int, float) or not earliest <= clocks[0] <= as_of:
            return None
    for stage, metric, topics in (
        ("spark", "spark_backlog", ["raw_news"]),
        ("analytics", "analytics_lag", ["raw_news", "enriched_news", "pipeline_events"]),
    ):
        for topic in topics:
            if values(metric, topic=topic) != [0] or 1 in values("offset_unavailable", stage=stage, topic=topic):
                return None
    return datetime.fromtimestamp(collector_clock[0], timezone.utc)


def smoke(args):
    if not __debug__:
        raise RuntimeError("Run smoke with Python assertions enabled")
    base = args.base_url.rstrip("/")
    marker = "smoke" + uuid4().hex
    payload = article(marker, datetime.now(timezone.utc))
    with httpx.Client(base_url=base, headers={"Origin": base}, timeout=12) as client, \
            httpx.Client(base_url=base, headers={"Origin": base}, timeout=12) as other:
        assert client.get("/api/v1/articles").status_code == 401
        assert client.post("/internal/v1/crawl-jobs/claim").status_code == 404
        login(client, "ANALYTICS_SMOKE")
        login(other, "ANALYTICS_SMOKE_OTHER")
        assert get(client, "me")["user"]["id"] != get(other, "me")["user"]["id"]
        partition, offset = publish(payload, args.bootstrap_servers, args.compose_project)
        print(f"Published {marker} at raw_news/{partition}/{offset}", flush=True)

        def enriched():
            page = get(client, "articles", q=marker)
            return next((row for row in page["items"] if row["title"] == payload["title"] and row["result_id"]), None)

        row = until(enriched, "indexed enrichment", args.timeout)
        detail = get(client, "articles/" + row["id"])
        item = detail["item"]
        assert item["text"] == payload["text"] and not item["has_error"]
        assert item["sentiment_label"] and item["category_label"]
        assert all(item["model_version_ids"].get(k) for k in ("sentiment", "topic"))
        meta = item["inference_provenance"]["pipeline"]
        assert (meta["topic"], meta["partition"], meta["offset"]) == ("raw_news", partition, offset)
        assert meta["processing_id"] == item["result_id"]
        lineage = get(client, "articles/" + row["id"] + "/lineage")["items"]
        assert {"raw_news", "enriched_news"} <= {r["transport"]["topic"] for r in lineage if r["transport"]}
        coverage = detail["coverage"]
        assert any(p["topic"] == "raw_news" and p["partition"] == partition and p["next_offset"] > offset
                   for p in coverage["partitions"])

        def committed():
            batches = get(client, "streaming", checkpoint_generation=meta["checkpoint_generation"],
                          batch_id=meta["batch_id"])["items"]
            for batch in batches:
                sinks = {s["sink"] for s in batch["sinks"] if s["status"] == "completed" and s["rows"]}
                if (batch["status"] == "completed" and {"kafka", "parquet"} <= sinks and
                    any(p["topic"] == "raw_news" and p["partition"] == partition and p["end_offset"] > offset
                        for p in batch["source_offsets"])):
                    return batch
        batch = until(committed, "completed Spark source offsets and both required sinks", args.timeout)
        print("Completed Spark batch", batch["id"], "offsets", batch["source_offsets"], flush=True)
        boundary = datetime.fromisoformat(batch["observed_at"])
        observed = until(lambda: caught_up(get(client, "operations/metrics/pipeline_status"), boundary),
                         "post-batch zero Spark raw backlog and analytics raw/enriched/event lag", args.timeout)
        print(f"Zero Spark raw backlog and analytics raw/enriched/event lag at {observed.isoformat()} "
              f"after batch boundary {boundary.isoformat()}", flush=True)

        command = ["node", str(ROOT / "apps/analytics-web/scripts/smoke-browser.mjs"), base, marker]
        subprocess.run(command, check=True, timeout=90)
        spec = dict(filters={"q": marker}, columns=["id", "title"], format="jsonl", confirm_large=True)
        response = client.post("/api/v1/exports", json=spec, headers={"Idempotency-Key": marker})
        response.raise_for_status()
        job_id = response.json()["item"]["id"]

        def finished():
            job = get(client, "jobs/" + job_id)["item"]
            if job["state"] in ("failed", "cancelled"):
                raise RuntimeError("Export ended in " + job["state"])
            return job["artifact_id"] if job["state"] == "succeeded" else None

        artifact = until(finished, "owned export", args.timeout)
        path = "/api/v1/artifacts/" + artifact + "/download"
        download = client.get(path)
        download.raise_for_status()
        assert json.loads(download.content) == {"id": row["id"], "title": payload["title"]}
        assert hashlib.sha256(download.content).hexdigest() == download.headers["X-Artifact-SHA256"]
        assert other.get(path).status_code == 404
        assert httpx.get(base + path, timeout=10).status_code == 401
        print("PASS", marker, "covered source and sinks, authenticated browser detail and owned export", artifact)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--bootstrap-servers", required=True)
    parser.add_argument("--compose-project", help="Run the producer on this Compose network using its internal Kafka address")
    parser.add_argument("--timeout", type=int, default=180)
    smoke(parser.parse_args())
