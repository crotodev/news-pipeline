"""Operator-facing PostgreSQL backup and isolated restore acceptance tests."""
import os
from pathlib import Path
import subprocess
import time
from uuid import uuid4

import pytest


ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "infra" / "analytics"


def invoke(script, *args):
    return subprocess.run(["pwsh", "-NoProfile", "-NonInteractive", "-File",
                           str(SCRIPTS / script), *map(str, args)], capture_output=True, text=True)


def test_backup_refuses_existing_file_before_contacting_database(tmp_path):
    archive = tmp_path / "existing.dump"
    archive.write_bytes(b"preserve")
    result = invoke("backup.ps1", "-Project", "analytics-test-backup", "-Database", "analytics",
                    "-DatabaseUser", "analytics", "-Archive", archive)
    assert result.returncode and "already exists" in result.stderr
    assert archive.read_bytes() == b"preserve"


def test_restore_requires_disposable_project_before_contacting_database(tmp_path):
    archive = tmp_path / "existing.dump"
    archive.write_bytes(b"fixture")
    result = invoke("restore.ps1", "-Project", "news-pipeline", "-Database", "analytics",
                    "-DatabaseUser", "analytics", "-Archive", archive)
    assert result.returncode and "isolated restore project" in result.stderr


@pytest.mark.skipif(os.getenv("ANALYTICS_LIVE_RESTORE") != "1", reason="requires local Docker and PowerShell 7.4+")
def test_archive_restore_reconciles_durable_state(tmp_path):
    suffix = uuid4().hex[:12]
    source = "analytics-test-recovery-" + suffix
    target = "analytics-restore-recovery-" + suffix
    network = source + "_analytics-test"
    source_db = source + "-postgres-1"
    target_db = target + "-postgres-1"
    worker = source + "-drill-ingester"
    image = os.getenv("ANALYTICS_DRILL_IMAGE", "news-analytics-test-analytics-test")

    def docker(*args):
        return subprocess.check_output(["docker", *args], cwd=ROOT, text=True, timeout=180).strip()

    def compose(project, *args):
        return docker("compose", "-p", project, "-f", "compose.analytics-test.yml", *args)

    def run(host, database, *command, background=False):
        flags = ["-d", "--name", worker] if background else ["--rm"]
        return docker("run", *flags, "--network", network, "-e",
            f"ANALYTICS_DATABASE_URL=postgresql+psycopg://analytics_test:analytics_test_only@{host}:5432/{database}",
            "-e", "ANALYTICS_SESSION_SECRET=isolated-restore-fixture-session-secret",
            "-e", "ANALYTICS_CONSUMER_LEASE_SECONDS=5", "-e", "PYTHONPATH=/workspace/services/news-analytics",
            "-v", f"{ROOT / 'tests/analytics/backup_drill_fixture.py'}:/tmp/fixture.py:ro", image, *command)

    def fixture(*args, host=source_db, database="analytics_test"):
        return run(host, database, "python", "/tmp/fixture.py", *args)

    def wait_position(expected):
        deadline = time.monotonic() + 45
        while time.monotonic() < deadline:
            if fixture("position") == str(expected):
                return
            time.sleep(.5)
        pytest.fail(f"Kafka did not acknowledge offset {expected}")

    def sql(container, database, query):
        return docker("exec", container, "psql", "-U", "analytics_test", "-d", database,
                      "-XAt", "-v", "ON_ERROR_STOP=1", "-c", query)

    def stop_worker():
        docker("stop", "-t", "8", worker)
        docker("rm", worker)

    try:
        compose(source, "up", "-d", "--wait", "postgres", "kafka")
        run(source_db, "analytics_test", "alembic", "upgrade", "head")
        fixture("topics")
        fixture("seed")
        fixture("publish", "1")
        run(source_db, "analytics_test", "python", "-m", "app.ingestion.main", background=True)
        wait_position(1)
        # Publish while PostgreSQL is physically stopped. Ack must remain at the durable position.
        docker("stop", source_db)
        fixture("publish", "2")
        time.sleep(6)
        assert fixture("position") == "1"
        docker("start", source_db)
        wait_position(2)
        stop_worker()
        compose(target, "up", "-d", "--wait", "postgres")
        check_archive(tmp_path, source, target, sql)
        # Only this restored database joins the source's disposable Kafka network.
        docker("network", "connect", network, target_db)
        fixture("publish", "3")
        print(fixture("reconcile", host=target_db, database="restored_history"))
        assert fixture("position") == "2"
        run(target_db, "restored_history", "python", "-m", "app.ingestion.main", background=True)
        wait_position(3)
        stop_worker()
        for db, name, count in [(source_db, "analytics_test", 2), (target_db, "restored_history", 3)]:
            assert sql(db, name, "SELECT count(*) FROM article_revisions") == str(count)
            assert sql(db, name, "SELECT count(*) FROM ingest_receipts") == str(count)
            assert sql(db, name, "SELECT next_offset FROM consumer_offsets WHERE topic='raw_news'") == str(count)
    finally:
        if docker("ps", "-a", "--filter", f"name=^/{worker}$", "--format", "{{.Names}}") == worker:
            docker("rm", "-f", worker)
        compose(target, "down", "--volumes")
        compose(source, "down", "--volumes")


def check_archive(tmp_path, source, target, sql):
    archive = tmp_path / "history.dump"
    args = ["-DatabaseUser", "analytics_test", "-Archive", archive]
    backup = invoke("backup.ps1", "-Project", source, "-Database", "analytics_test", *args)
    assert backup.returncode == 0, backup.stderr
    restore = invoke("restore.ps1", "-Project", target, "-Database", "restored_history", *args)
    assert restore.returncode == 0, restore.stderr
    assert archive.read_bytes()[:5] == b"PGDMP"
    again = invoke("restore.ps1", "-Project", target, "-Database", "restored_history", *args)
    assert again.returncode != 0 and "already exists" in again.stderr
    def summary(project, database):
        query = """SELECT (SELECT count(*) FROM article_revisions),
              (SELECT count(*) FROM ingest_receipts),
              (SELECT jsonb_agg(to_jsonb(r) ORDER BY r.id) FROM saved_views r),
              (SELECT jsonb_agg(to_jsonb(r) ORDER BY r.id) FROM dashboards r),
              (SELECT jsonb_agg(to_jsonb(r) ORDER BY to_jsonb(r)::text) FROM dashboard_revisions r),
              (SELECT jsonb_agg(to_jsonb(r) ORDER BY to_jsonb(r)::text) FROM consumer_offsets r),
              (SELECT jsonb_agg(to_jsonb(r) ORDER BY to_jsonb(r)::text) FROM model_versions r)"""
        return sql(f"{project}-postgres-1", database, query)
    before = summary(source, "analytics_test")
    assert all(part.strip() not in ("", "0", "null", "[]") for part in before.strip().split("|"))
    assert before == summary(target, "restored_history")
