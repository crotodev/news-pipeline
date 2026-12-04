"""Validate the merged deployment, including inherited host port mappings."""
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[2]


def deployment(*extra, all_profiles=True):
    args = ["docker", "compose", "-p", "analytics-contract-demo"]
    for path in ("docker-compose.yml", "compose.analytics.yml", *extra):
        args.extend(["-f", path])
    if all_profiles:
        args.extend(["--profile", "*"])
    result = subprocess.run(args + ["config", "--format", "json"],
                            cwd=ROOT, check=True, capture_output=True, text=True)
    return json.loads(result.stdout)["services"]


def test_only_web_is_published_and_services_are_project_scoped():
    services = deployment()
    assert [(name, port["host_ip"]) for name, service in services.items()
            for port in service.get("ports", [])] == [("analytics-web", "127.0.0.1")]
    assert not any(s.get("container_name") for s in services.values())


def test_readers_and_workers_wait_for_schema():
    services = deployment()
    for name in ("api", "ingester", "collector", "worker", "scheduler", "purge"):
        deps = services["analytics-" + name]["depends_on"]
        assert deps["analytics-migrate"]["condition"] == "service_completed_successfully"
    assert "prometheus" not in services["analytics-api"]["depends_on"]
    assert services["analytics-ingester"]["depends_on"]["kafka-init"]["condition"] == "service_completed_successfully"
    assert "pipeline_events" in " ".join(services["kafka-init"]["command"])


def test_proxy_only_for_browser_api_and_redacts_queries():
    proxy = (ROOT / "infra/analytics/nginx.conf").read_text()
    assert "location /api/v1/" in proxy and "proxy_pass http://analytics-api:8000" in proxy
    assert "location /internal/" in proxy and "return 404" in proxy
    assert "access_log off" in proxy and "$request_uri" not in proxy


def test_demo_has_its_own_database_and_banner():
    services = deployment("compose.analytics-demo.yml", all_profiles=False)
    assert set(services) == {"analytics-" + name for name in
                             ("db", "migrate", "api", "worker", "purge", "web", "seed")}
    for name in ("api", "worker", "seed"):
        assert not services["analytics-" + name]["environment"].get("ANALYTICS_PROMETHEUS_URL")
        assert all(v["type"] == "volume" for v in services["analytics-" + name].get("volumes", []))
    assert services["analytics-db"]["environment"]["POSTGRES_DB"] == "analytics_demo"
    assert "DEMO" in services["analytics-web"]["environment"]["ANALYTICS_BANNER"]
    assert services["analytics-seed"]["depends_on"]["analytics-migrate"]["condition"] == "service_completed_successfully"


def test_credentials_are_scoped_to_the_services_that_consume_them(tmp_path, monkeypatch):
    for group in ("AUTH", "INTEGRATIONS"):
        path = tmp_path / (group.lower() + ".env")
        path.write_text(f"TEST_{group}=present\n")
        monkeypatch.setenv(f"ANALYTICS_{group}_FILE", str(path))
    services = deployment()
    for key, expected in (("TEST_AUTH", {"analytics-api"}),
                          ("TEST_INTEGRATIONS", {"analytics-api", "analytics-worker", "analytics-scheduler"})):
        assert {name for name, s in services.items() if key in s.get("environment", {})} == expected
    assert {name for name, s in services.items() if any(v["target"] == "/run/analytics-auth"
            for v in s.get("volumes", []))} == {"analytics-api"}
    for s in deployment("compose.analytics-demo.yml", all_profiles=False).values():
        assert not {"TEST_AUTH", "TEST_INTEGRATIONS"} & s.get("environment", {}).keys()


def test_tls_exposes_one_loopback_port_and_trusts_only_its_proxy(monkeypatch):
    monkeypatch.setenv("ANALYTICS_PUBLIC_ORIGIN", "https://localhost:18443")
    monkeypatch.setenv("ANALYTICS_TLS_PORT", "18443")
    monkeypatch.setenv("ANALYTICS_PROXY_IP", "172.28.231.17")
    services = deployment("compose.analytics-tls.yml")
    ports = [(name, p["host_ip"], p["published"]) for name, s in services.items() for p in s.get("ports", [])]
    assert ports == [("analytics-web", "127.0.0.1", "18443")]
    web_ip = services["analytics-web"]["networks"]["default"]["ipv4_address"]
    api = services["analytics-api"]
    assert json.loads(api["environment"]["ANALYTICS_TRUSTED_PROXY_IPS"]) == [web_ip] == ["172.28.231.17"]
    assert api["environment"]["ANALYTICS_SESSION_COOKIE_SECURE"] == "true"
    assert json.loads(api["environment"]["ANALYTICS_TRUSTED_ORIGINS"]) == ["https://localhost:18443"]
    assert {"--no-proxy-headers", "--no-access-log"} <= set(api["command"])


def test_marker_is_unique_and_contains_no_synthetic_enrichment():
    import runpy
    from datetime import datetime, timezone
    smoke = runpy.run_path(str(ROOT / "scripts/analytics_smoke.py"))
    now = datetime.now(timezone.utc)
    a, b = (smoke["article"](marker, now) for marker in ("smokea", "smokeb"))
    assert a["url_hash"] != b["url_hash"] and a["fingerprint"] != b["fingerprint"]
    assert "_pipeline" not in a and "sentiment" not in a
