# News Pipeline

A comprehensive, end-to-end data pipeline for scraping, processing, and analyzing news articles from multiple global news sources. This pipeline integrates web scraping, machine learning classification, sentiment analysis, and real-time streaming to provide actionable insights from news data.

## Overview

The News Pipeline automatically collects articles from major news outlets, classifies them by category and sentiment, and streams the results for downstream consumption. The system is designed to be scalable, modular, and easy to extend with new data sources and models.

### Key Features

- **Multi-source Web Scraping**: Crawls news from 13+ news outlets including CNN, BBC, Reuters, New York Times, and more
- **Text Classification**: Machine learning-based article classification
- **Sentiment Analysis**: Transformer-based sentiment scoring using fine-tuned models
- **Real-time Streaming**: Kafka integration for real-time data streaming
- **Multiple Sinks**: Support for JSON, MongoDB, and Kafka outputs
- **Containerized Deployment**: Models served via API with Gunicorn

## Pipeline Architecture

![Pipeline Diagram](docs/pipeline.png)

## Run the analytics console

The [operator guide](docs/analytics/operator-guide.md) covers daily investigations, sharing and bounded jobs. The [recovery runbook](docs/analytics/runbook.md) covers degraded dependencies, data gaps, backup and isolated restore. See [release validation](docs/analytics/release-validation.md) for measured capacity, acceptance coverage and known limits.

From the repository root, initialize the submodules and use Docker Compose 2.24.4 or later. The live console requires local ONNX sentiment and topic models with their tokenizers under `ANALYTICS_MODEL_ROOT`. Set this path in the Compose environment file. The model service opens these directories read-only and runs offline.

The following PowerShell commands create credentials for a fresh local installation. The Python command creates each secret file exclusively. Keep existing files when restarting a project.

```powershell
git submodule update --init --recursive
New-Item -ItemType Directory -Force infra/analytics/local | Out-Null
Copy-Item infra/analytics/analytics.env.example infra/analytics/local/compose.env
py -3.11 -c "from pathlib import Path; import secrets; root=Path('infra/analytics/local'); [(root/name).open('x').write(secrets.token_urlsafe(48)) for name in ('db_password','session_secret')]"
$live = @('compose', '--env-file', 'infra/analytics/local/compose.env', '-p', 'news-analytics', '-f', 'docker-compose.yml', '-f', 'compose.analytics.yml')
docker @live config -q
docker @live up -d --build
docker @live ps -a
docker @live run --rm --no-deps analytics-api python -m app.cli.bootstrap_admin --email admin@example.test
```

Open [the local console](http://localhost:8080), sign in with the one-time administrator password, and choose a new password. Use Settings to provision additional users. Changing the port also requires updating `ANALYTICS_PUBLIC_ORIGIN` to the exact browser origin. The web server publishes one loopback port and proxies authenticated requests under `/api/v1/`. Kafka, PostgreSQL, Prometheus, the collector, model inventory and crawler control API are accessible inside the project network.

Kafka initialization creates `raw_news`, `enriched_news` and `pipeline_events`. The analytics services wait for migrations, and article reads can continue during a monitoring outage. The worker executes jobs, the scheduler ticks every 30 seconds and the purge service checks expired artifacts every five minutes. PostgreSQL, Kafka, streamer data, metrics and artifacts use project-scoped named volumes. Kafka and Prometheus have retention limits and exports have configurable quotas. Plan host disk capacity for the article database and Parquet archive. For an upgraded installation with historical operational receipts, run the following command once after migration. It is safe to repeat and preserves consumer offsets.

```powershell
docker @live run --rm --no-deps analytics-migrate python -m app.ingestion.events --page-size 100
```

### Optional integrations and HTTPS

`infra/analytics/local/settings.env` holds common backend settings. Put API-only OIDC settings in `auth.env` and the client secret in `auth/client_secret` beneath the same directory. Set `ANALYTICS_OIDC_CLIENT_SECRET_FILE=/run/analytics-auth/client_secret` in `auth.env`. For HTTPS, provide `tls/fullchain.pem` and `tls/privkey.pem`, set `ANALYTICS_PUBLIC_ORIGIN=https://localhost:8443` or your exact HTTPS origin, and add `-f compose.analytics-tls.yml` after the analytics overlay. The HTTPS port binds to loopback, the API trusts the web container's exact proxy IP, and Secure cookies are enabled. Configure a non-overlapping subnet and matching proxy address if necessary. See the [OIDC registration, role mapping and emergency administrator instructions](docs/analytics/authentication.md).

The API, worker and scheduler read `integrations.env`. Configure allowed import roots and catalogs there using the worker's read-only `/pipeline` mount. For optional alert destinations or crawler worker registrations, set the file references shown in [the environment example](infra/analytics/analytics.env.example) and put the corresponding JSON under `local/integrations/`. The file contents use the configured destination or worker name as the key. A destination has an HTTPS `url` and optional `bearer_token`. A worker has a `token` of at least 32 characters and an allowed `spiders` list. To enable managed crawls, put the matching token in `local/crawl_token`, set `ANALYTICS_CRAWL_WORKER_ID` to the registered worker name, then run `docker @live --profile managed-crawl up -d --build scraper-control`. Treat these as startup settings and recreate the affected services after changes.

For managed crawls in HTTPS/OIDC mode, enable the TLS overlay and the `managed-crawl` profile together. Provide a dedicated server certificate with the DNS SAN `analytics-web` in `local/crawl-tls/fullchain.pem`, its matching private key in `local/crawl-tls/privkey.pem`, and the signing CA's public PEM in `local/crawl-ca.pem`. The worker verifies the server name and chain on the unpublished internal TLS port 9443. The API authenticates its bearer token. The public web listener denies crawler control routes. Recreate `crawl-control-tls` and `scraper-control` when rotating the certificate or CA. Install an overlapping CA bundle on the worker first when rotating between issuers. Keep the CA signing key outside the deployment. See the [managed crawl configuration](docs/analytics/managed-crawls.md).

Start the shared-mode worker with the configured HTTPS origin and both credential sets in place:

```powershell
docker @live -f compose.analytics-tls.yml --profile managed-crawl up -d --build scraper-control
```

### Isolated demo

Use a separate project whose name ends in `-demo`, with a separate database, session secret and browser origin. For a fresh demo alongside the live console:

```powershell
New-Item -ItemType Directory -Force infra/analytics/local/demo | Out-Null
py -3.11 -c "from pathlib import Path; import secrets; root=Path('infra/analytics/local/demo'); [(root/name).open('x').write(secrets.token_urlsafe(48)) for name in ('db_password','session_secret')]"
@('ANALYTICS_DEMO_WEB_PORT=18081') | Set-Content -Encoding ascii infra/analytics/local/demo/compose.env
$demo = @('compose', '--env-file', 'infra/analytics/local/demo/compose.env', '-p', 'news-analytics-demo', '-f', 'docker-compose.yml', '-f', 'compose.analytics.yml', '-f', 'compose.analytics-demo.yml')
docker @demo up -d --build
docker @demo run --rm --no-deps analytics-api python -m app.cli.bootstrap_admin --email demo-admin@example.test
```

Open [the demo console](http://127.0.0.1:18081), rotate the initial password and follow **Explore the demo articles** in the banner. Use `localhost` for live and `127.0.0.1` for demo, so each host has its own session cookie. The demo overlay configures its trusted origin from `ANALYTICS_DEMO_WEB_PORT`. The seed writes three synthetic articles dated October 17, 2026. Repeated seeding preserves their receipt identities. The default demo runs with live ingestion, crawlers, monitoring and scheduling disabled. Run `docker @demo down` or `docker @live down` to stop the corresponding project and retain its data.

### Verify a live test deployment

Use a dedicated live test project with two distinct local users who have completed password rotation. The first needs export permission. Set `ANALYTICS_SMOKE_EMAIL`, `ANALYTICS_SMOKE_PASSWORD`, `ANALYTICS_SMOKE_OTHER_EMAIL` and `ANALYTICS_SMOKE_OTHER_PASSWORD` in the shell. Install Python 3.11, Node.js, the web dependencies and a Playwright browser. The example uses installed Microsoft Edge on Windows.

```powershell
py -3.11 -m venv .venv
.venv/Scripts/python -m pip install httpx==0.28.1
npm.cmd --prefix apps/analytics-web ci
$env:ANALYTICS_BROWSER_CHANNEL = 'msedge'
.venv/Scripts/python scripts/analytics_smoke.py --base-url http://localhost:8080 --bootstrap-servers kafka:29092 --compose-project news-analytics-test
```

Replace the project and origin with the test deployment's actual values. The producer runs inside its streamer container so the broker can stay private. The smoke waits for both sinks, completed Spark offsets and independent analytics lag, opens the article body and coverage in the authenticated browser, and checks the downloaded export's contents, checksum and ownership. It prints `PASS` when these checks succeed.

## Run end-to-end

Prerequisites: Docker Desktop, Python 3.11 (for the smoke test only).

```bash
git submodule update --init --recursive
docker compose up -d --build           # kafka, mongodb, model API, streamer
docker compose ps                      # wait for news-pipeline-model-api to be healthy

# Verify the whole flow with a synthetic article
py -3.11 -m venv .venv
.venv/Scripts/python -m pip install -r scripts/requirements.txt
.venv/Scripts/python scripts/e2e_smoke.py

# Crawl real news into raw_news
docker compose --profile scrape run --rm news-scraper
```

Enriched articles are published to the `enriched_news` topic and written as Parquet to the `streamer-data` volume.

### Enable local Ollama analysis (optional)

The streamer can add a structured analysis of the entire extracted article body using a separately managed Ollama instance. It is disabled by default. Install [Ollama](https://ollama.com/download), choose a model that fits your RAM/VRAM, and replace `your-model:tag` with its actual name:

```powershell
ollama pull your-model:tag
# Run in another terminal if the Ollama app/service is not already serving:
ollama serve
```

Then recreate the streamer with analysis enabled:

```powershell
$env:OLLAMA_ENABLED = "true"
$env:OLLAMA_MODEL = "your-model:tag"
docker compose up -d --build news-streamer
```

Compose defaults to `http://host.docker.internal:11434` to reach Ollama on the Docker Desktop host. Override `OLLAMA_BASE_URL` for another reachable server. When running the streamer directly on the host, the default is `http://localhost:11434`. This stack does not start Ollama or download models.

Long articles are analyzed in segments and the observations are synthesized. This adds local CPU/GPU work and batch latency. The context budget is checked explicitly; oversized tokens or synthesis prompts produce an article error rather than a silently truncated result. Ollama failures are recorded in `llm_error`, and articles continue to Kafka/Parquet. Enriched records include `llm_analysis`, `llm_model`, `llm_inferred_at`, and `llm_error`; all four are null when disabled. See the [streamer setup and settings](services/news-streamer/README.md#optional-full-article-analysis-with-ollama) for all seven environment variables, context limits, and output fields.

To opt out, set `$env:OLLAMA_ENABLED = "false"` and run `docker compose up -d news-streamer` again.

Per-service tests:

```bash
docker build --target test -t news-streamer-test services/news-streamer && docker run --rm news-streamer-test
docker build --target test -t news-scraper-test services/news-scraper && docker run --rm news-scraper-test
py -3.11 -m venv services/news-model-api/.venv
services/news-model-api/.venv/Scripts/python -m pip install -r services/news-model-api/requirements.txt -r services/news-model-api/requirements-dev.txt
cd services/news-model-api && .venv/Scripts/python -m pytest
```

On macOS/Linux use `python3.11` and `.venv/bin/python` instead of `py -3.11` and `.venv/Scripts/python`.
