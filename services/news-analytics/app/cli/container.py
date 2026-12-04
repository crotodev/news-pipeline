"""Compose entry point. Resolve mounted credentials without printing secret values."""
import json
import os
import sys
from pathlib import Path
from urllib.parse import quote


def main():
    env = os.environ
    database = env["POSTGRES_DB"]
    project = env["COMPOSE_PROJECT_NAME"]
    if (database == "analytics_demo") != project.endswith("-demo"):
        raise SystemExit("The demo database requires a dedicated project ending in -demo")
    password = Path("/run/secrets/db_password").read_text().rstrip("\r\n")
    if not password:
        raise SystemExit("Empty database password")
    env["ANALYTICS_DATABASE_URL"] = (
        f"postgresql+psycopg://analytics:{quote(password, safe='')}@analytics-db/{database}"
    )
    for setting, path in (
        ("ANALYTICS_SESSION_SECRET", "/run/secrets/session_secret"),
        ("ANALYTICS_OIDC_CLIENT_SECRET", env.get("ANALYTICS_OIDC_CLIENT_SECRET_FILE")),
        ("ANALYTICS_CRAWL_WORKERS", env.get("ANALYTICS_CRAWL_WORKERS_FILE")),
        ("ANALYTICS_ALERT_DESTINATIONS", env.get("ANALYTICS_ALERT_DESTINATIONS_FILE")),
    ):
        if path:
            env[setting] = Path(path).read_text().rstrip("\r\n")
    if path := env.get("SPARK_GENERATION_FILE"):
        env["ANALYTICS_CHECKPOINT_GENERATION"] = json.loads(Path(path).read_text())["generation"]
    os.execvp(sys.argv[1], sys.argv[1:])


if __name__ == "__main__":
    main()
