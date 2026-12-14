# Analytics console release validation

The December 7, 2026 local release exercise used isolated Docker projects and synthetic news. The full analytics service suite passed **837 tests** in 681.17 seconds. The 22 checks skipped by the standalone suite all passed against a running Prometheus scrape: each of the 11 fixed queries was evaluated as an instant and a range query.

## Operator journeys

| Journey | What the release evidence established |
| --- | --- |
| Sign in and trace a degraded stage | A real HTTPS provider completed the browser sign-in. The operations browser fixture stopped the model service and inspected correlated stage, run, batch and event evidence. The packaged pipeline recorded an actual partial sink failure. An absent correlation is displayed as unknown. |
| Explore and save | Real API and PostgreSQL browser suites exercised search, filters, server paging, article body, revisions, partial lineage and reopening a saved view across sessions. |
| Chart to export | In one authenticated PostgreSQL-backed browser session, the Categories table opened the chart's exact cohort and resolved UTC interval in Explore. An all-filtered JSONL export retained that cohort and interval in the same job's persisted manifest. The downloaded row IDs and checksum matched, and a second signed-in principal received 404 for that job, manifest and download. Select the optional Row ID column in Explore when the exported identifiers are needed. |
| Publish and share | The authenticated dashboard browser published a layout, changed its private draft, checked the first publication from a second user's browser session and cloned it to a distinct dashboard. |
| Review model evidence | Actual API browser tests selected labeled history and contrasted reviewed-sample accuracy with separate current/baseline drift counts. The model service's semantic tests used existing local artifacts mounted read-only with networking disabled. |
| Resolve an incident | An actual model transport outage and real Prometheus evaluation produced a no-data episode. Acknowledgement retained the condition and fresh readiness resolved the episode. A scheduled alert was also observed on the packaged pipeline. |
| Preview and execute replay | A browser froze one actual stored receipt and confirmed it. The standard job dispatcher sent the replay to Kafka. The ingester linked the new receipt to its source, retaining one revision. The same job had preview, confirmation, send-intent and delivery audit records. A separate broker crash/retry test established stable logical processing across two physical sends. |
| Schedule and cancel crawl | A standard scraper image claimed the scheduled job over the private TLS listener. Its real child reached the synthetic site on an internal-only network, reported five seconds of progress, acknowledged cancellation and exited. The terminal job and worker both reported cancelled. |
| Import and retain | The import tests repeated the same archive without increasing logical counts or moving Kafka cursors. Retention tests reconciled snapshot counts and eligible expired receipt bytes. The policy preserves article bodies and revision rows. |
| Work without optional integrations | Authenticated core article reads and feature-specific unavailable states were exercised in the local browser and service fixtures. Capability flags describe startup configuration. The dedicated feature responses carry observed health and timestamps. |

## Recovery and accessibility

The consumer recovery tests killed a child before and after a database commit, exercised an actual group rebalance, fenced a stale owner and paused when a retained offset expired. In a separate physical outage, the broker group remained at offset 1 while PostgreSQL was stopped and a second record arrived. After restart it advanced to 2. A custom-format backup restored into a separate Compose project reproduced article and receipt counts, saved views, dashboard publications and revisions, model versions and all persisted consumer positions. Three topic UUIDs and partition watermarks were checked against Kafka before starting the restored ingester. It consumed the third record and advanced to 3, while the original database stayed at 2.

| Failure drill | Observed outcome |
| --- | --- |
| Consumer killed before or after database commit and before Kafka acknowledgement | The restarted child sought from the database and preserved receipt and projection counts. |
| Kafka group rebalanced during processing | The new owner took over after fencing. The old token could no longer commit. |
| PostgreSQL physically stopped | Kafka held the acknowledged offset until the database returned. |
| Collector or Prometheus unavailable | Observations became stale, disconnected or unknown. Stored operations evidence remained readable. |
| Retained offsets expired | The gap and saved cursor survived restart, with the affected partition paused for explicit recovery. |
| Required sink failed after another succeeded | The real Spark batch retained distinct attempts and both final sink outcomes. Three physical enriched receipts represented one logical processing identity. |
| Two versions of one URL in a microbatch | The streamer test matched each revision with its own inference outcome and preserved row cardinality. |
| Serving process replaced | The Gunicorn test replaced a worker with two workers serving existing local models, then checked combined counters and histograms. Inference responses retained their serving version identities. |
| Export worker or crawler died | The export child was killed after its actual handler prepared an artifact and before terminal commit. A replacement recovered the same ID and CSV bytes. A second managed crawl lost its worker container while its child was active. It became interrupted with unknown worker outcome. An unacknowledged retry was refused. |
| Data changed during export | The export retained one consistent snapshot and manifest, including when records arrived during serialization. |
| Ownership, text and input boundaries | Existing cross-account job/artifact/dashboard, CSV escaping, signed cursor, text rendering and file-containment regression suites passed. |
| Archive restored and ingestion resumed | The independent target matched the source, reconciled every saved partition and consumed the next retained message. |

Chromium and axe tested the authenticated dashboard in light mode at 1440 px and dark mode at 390 px with reduced motion enabled. Both runs found zero violations under the selected WCAG A/AA rule tags. The browser verified the chart's accessible name and description, labeled data table, keyboard focus and activation, and absence of horizontal page overflow. These checks exercise the browser accessibility tree. A human screen-reader usability session remains unverified.

## Capacity

The fixture contained 1,000,000 revisions, 900,000 distinct URL hashes, 90,909 null publication timestamps, 1,883,006,041 bytes of article body text and 5,145,787,415 database bytes at initial measurement. Seeding and inventory took 339.36 seconds. Docker Desktop exposed 20 CPUs and 16,670,097,408 bytes of memory on a Samsung SSD 970 EVO Plus 2 TB. The Docker filesystem had roughly 929.5 GB free during the seed.

Five independently authenticated HTTP readers executed six concurrent rounds per endpoint. The article route used full-text search and a source filter with a 50-row limit. The dashboard route grouped a 30-day window by source. Every timed cell below reports **p50 / p95 / p99 seconds**, with 30 observations per route. All final profiles used 256 MiB of PostgreSQL shared memory.

| Database memory | Article page | Source dashboard | HTTP failures / timeouts |
| --- | --- | --- | --- |
| 768 MiB deployment default | 0.109 / 0.800 / 0.800 | 3.272 / 4.360 / 4.426 | 0 / 0 |
| 2 GiB | 0.095 / 0.610 / 0.610 | 0.757 / 2.030 / 2.127 | 0 / 0 |
| No container memory cap | 0.094 / 0.159 / 0.200 | 0.776 / 1.140 / 1.184 | 0 / 0 |

The accepted 768 MiB budget for this source dashboard is **5 seconds p95**. The original 2-second reference goal was exceeded on both capped profiles. Both capped tests placed the API and load driver together in a 512 MiB container. The uncapped result used the host's available Docker memory. The article p95 was below 1 second in each final profile. Other dashboard types, concurrent ingestion, a browser's initial JavaScript render and sustained peak load require separate measurement.

The first run exhausted PostgreSQL's default 64 MiB shared memory and returned 22 dashboard HTTP 503s. Increasing shared memory alone eliminated those failures but left uncapped dashboard p95 at 2.557 seconds. The query plan then allowed PostgreSQL to omit an unnecessary observation join when its columns were unused. The current query also excludes absent model maps before enumerating model versions.

To reproduce, use a migrated, empty `analytics_benchmark_*` database in an isolated Compose project. Run `scripts/analytics_benchmark.py --seed --revisions 1000000 --readers 5 --rounds 6` with the analytics service environment. Omit `--seed` to reuse the same corpus. Select `--profile default-768m` to evaluate the 5-second budget after applying the deployment's actual container limits. The profile selects acceptance thresholds only. The script prints actual body/database/index bytes, request failures and latency percentiles.

## Ingestion capacity

A separate isolated Kafka/PostgreSQL run measured one raw-topic partition and the normal analytics ingester entry point, independently of model inference. The database used the deployment's 768 MiB container cap and 256 MiB shared memory. The broker used the test harness's 512 MiB Java heap. The producer and ingester shared a test container without a memory cap. The run sent 2,200 unique synthetic article records with 4,469,270 payload bytes. It used the same Docker Desktop hardware as the read benchmark.

| Phase | Actual offer rate | Durable at final in-phase sample | Peak sampled offer-to-durable backlog | Time from final offer to observed durable cursor and broker ack |
| --- | --- | --- | --- | --- |
| 1,200 records in 120 seconds | 10.000/s | 1,199 at 9.994/s, 32 ms before the last offer | 1 | 0.073 s |
| 1,000 records in 10 seconds | 99.999/s | 812 at 81.778/s, 71 ms before the last offer | 180 | 2.237 s |

The PostgreSQL next offset, Kafka group acknowledgement and Kafka high watermark all reached 1,200 after sustained traffic and 2,200 after the burst. At each boundary the drill reconciled every delivered offset and payload checksum to its receipt, confirmed one latest article and revision per record, and found zero quarantined records. The burst temporarily exceeded durable processing throughput. The measured catch-up times stayed within the drill's 2-second sustained and 30-second burst limits. This measures a single raw partition on a small database without concurrent readers or production pipelines.

To reproduce from the root on Windows, use a fresh isolated project. The script checks that its Kafka topics and receipt table start empty.

```powershell
$project = 'analytics-test-ingestion-' + [guid]::NewGuid().ToString('N')
$benchmark = (Resolve-Path scripts/analytics_ingestion_benchmark.py).Path
$compose = @('compose', '-p', $project, '-f', 'compose.analytics-test.yml')
try {
  docker @compose up -d --wait postgres kafka
  if ($LASTEXITCODE) { throw 'Ingestion fixture startup failed' }
  docker update --memory 768m --memory-swap 1536m ($project + '-postgres-1')
  if ($LASTEXITCODE) { throw 'Ingestion database limit failed' }
  docker @compose run --build --rm -v "${benchmark}:/tmp/ingestion_benchmark.py:ro" analytics-test python /tmp/ingestion_benchmark.py
  if ($LASTEXITCODE) { throw 'Ingestion benchmark failed' }
} finally {
  docker @compose down --volumes
}
```

## Other service gates and boundaries

The default front-end Playwright suite uses fixture responses. Run the following additional gates from the repository root for the PostgreSQL-backed chart-to-export and accessibility flows, a real Kafka replay, and the isolated HTTPS provider/crawler drill. Each Insights browser invocation owns its own Compose project. On Windows use PowerShell 7.4+, Python 3.11 with `cryptography`, Docker Compose and the web project's installed Playwright Chromium. The wire fixture requires free loopback ports 18443 and 18444, an unused `analytics-test-task32-wire` project, and a new directory for ephemeral credentials.

```powershell
docker compose -p news-analytics-test -f compose.analytics-test.yml build analytics-test
Push-Location apps/analytics-web
npx.cmd playwright test --config playwright.insights.config.ts cross-filter.spec.ts accessibility.spec.ts
$env:ANALYTICS_CONSOLE_TEST_IMAGE = 'news-analytics-test-analytics-test'
node scripts/console-test.mjs --release-replay
Pop-Location

$fixture = Join-Path $env:TEMP ('news-analytics-wire-' + [guid]::NewGuid())
py -3.11 tests/analytics/wire/prepare.py $fixture
$wire = @('compose', '--env-file', (Join-Path $fixture 'tls.env'), '-p', 'analytics-test-task32-wire',
  '-f', 'docker-compose.yml', '-f', 'compose.analytics.yml', '-f', 'compose.analytics-tls.yml',
  '-f', 'tests/analytics/wire/compose.yml', '--profile', 'managed-crawl')
docker @wire up -d --build --wait local-provider local-news scraper-control
node tests/analytics/wire/acceptance.mjs $fixture
docker @wire down --volumes
```

The wire drill signs into a dedicated local provider, runs a scheduled cancellation and a separate worker crash, and expires its own fixture user's session. It uses an internal Docker network with a synthetic site at the registered spider's hostname. The browser trusts the generated test certificate only for this run. Protect the generated fixture directory as disposable test credentials.

| Gate | Recorded result |
| --- | --- |
| Standalone streamer test image | 119 passed, 1 skipped |
| Standalone scraper test image | 67 passed, 1 skipped, one upstream Twisted deprecation warning |
| Model API using existing real model files | 39 passed, 2 expected failures |
| Frontend | 214 unit tests passed, TypeScript and production build passed, default Playwright 4 passed |
| Live restore and refusal checks | 3 passed, including reconciliation and resumed ingestion |

The frontend's eager entry chunk was 1,144.90 kB (356.00 kB gzip). This is a separate initial-load cost. On the normal packaged Spark batch, the listener reported actual completed end offsets. On a retry that completed both sinks, Spark 4.1.1 raised an upstream Kafka metrics exception after checkpoint commit. Retry listener progress remains unknown. The three physical enriched receipts and single logical processing identity for that retry were independently verified. The release exercise used local fixtures and delivered no external notifications.

## Review follow-ups

| Area | Disposition |
| --- | --- |
| Calendar and event ordering | Earlier reviewed changes reject impossible calendar dates and normalize variable-precision observation times, including existing ordering keys. |
| Parquet retry inventory | Fixed in final review: selected generation/batch validation requires a unique date, exact inventory, safe paths and matching SHA-256. Unrelated historical markers are not evaluated for the selected retry. |
| Model warning and frontend tooling | The intentional model warning is now captured and asserted without private input text. The December unit gate invoked `vitest --run` without the earlier argument warning. Playwright's color-environment warning remains. The earlier reported development-only OpenAPI dependency audit finding was not reassessed in this exercise. |
| Dashboard delivery and filter context | Charts now load lazily with accessible table fallback. Content refresh resolves one shared anchor across panels. Export context includes a readable summary and expandable exact filters. |
| Review sample bounds | Fixed. A one-sided, out-of-range sample window returns 422 at the review route. |
| Model registry | Fixed inventory updates now advance the observation timestamp. The bounded model/training lists still truncate at 100 entries. |
| Workspace | The real browser now asserts that the saved annotation targets the exact inspected article. A stale annotation deletion offers direct latest-version reload before a deliberate retry; expired continuation pages offer restart independently of successful page data. |
| Worker diagnostics and identity | The unexpected child-start diagnostic no longer waits on an open stderr stream. All supported crawl worker IDs fit their internal lease identity. A 128-character ID completed claim, heartbeat and completion in the regression test. |
| History and retention | JSON-null receipts now remain ineligible for byte expiry. Typed policy, catalog and history responses and legacy unknown coverage were addressed in the earlier settings release. The earlier isolated pagination failure passed twice on retry with no confirmed cause. |
| Operations and preferences | Audit/job clocks use the saved display timezone. Header theme updates synchronize open preferences. Failed audit, jobs and storage continuations offer restart from the first page. The matching-target metrics regression now checks each duplicate freshness control independently. |
| Capability metadata | Fixed the unconditional unavailable entries. Optional features reflect startup configuration. Registry and operational evidence use their own observed coverage. |


## Consolidated final review validation (December 13)

The final fix adds policy-fenced automatic artifact expiry, retained-low Kafka bootstrap, selected-batch Parquet hash/inventory validation, administrator-attested interrupted-crawl resolution, and current-role checks for import/retention effects and retries. Pre-bootstrap loss remains disclosed as incomplete coverage; coverage-aware alerts can remain unknown. Saved-cursor loss, internal gaps and topic identity mismatch still fail closed. Manual retention requires administrator authority; configured scheduled delegation is separate. Resolution requires externally verified worker/child shutdown and never launches or transfers the old crawl.

Serving charts now use fixed Prometheus inference queries with target freshness and sample counts. The real local two-worker serving fixture demonstrated idle, sampled inference, item errors, target loss and recovery. These synthetic model fixtures do not establish semantic accuracy. Operational pages expose observed comparison, active incidents, idle sources, exact event correlation and partition offsets. Publication-to-scrape delay uses valid nonnegative timestamp pairs; stacked bar and time heatmap documents were authored, published and reopened by a reader with rendered charts and accessible tables.

The final browser suite passed four journeys, including exact chart-to-export row IDs and other-principal denial; a separate catalog check waited for lazy chart canvases before saving the visual handoff. Frontend validation passed 220 unit tests, API parity, typecheck and build, plus 16 focused tests after the background identity-refresh correction. The production entry is 616.33 kB (176.42 kB gzip); the lazy chart chunk is 586.56 kB (197.52 kB gzip). Vite's large-chunk warning remains. The standalone streamer suite passed 124 tests with one skip; focused model metrics/multiprocess tests passed three. Graceful Node SIGINT handling finalized the Playwright interrupted-test JSON report and removed only its own disposable Docker project; this does not claim Windows forced-termination recovery.

The full analytics run passed 850 tests with 22 live-Prometheus skips and found three failures. These concerned an overstrict database-wide watermark test expectation, operator retry authority, and a manual-retention fixture that needed explicit scheduled delegation. The scoped correction run passed 173 tests and exposed a scheduled-retention foreign-key defect. Internal per-owner paused schedule records now preserve delegation and durable ownership; the affected settings, retention and lease modules then passed 64 tests. An additional boundary test passed for duplicate ticks, hidden internal records, denied user resume and between-chunk policy disable. The original capacity, ingestion-topology, partial-retention and Spark-listener qualifications above remain unchanged; no new dependency audit, production identity-provider validation, manual screen-reader assessment or remote CI result is claimed.
