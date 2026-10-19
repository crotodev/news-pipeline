# Analytics contracts, version 1

The portable contract lives in `contracts/analytics/v1/`. Both schemas use JSON
Schema Draft 2020-12. `event.schema.json` describes telemetry envelopes;
`article-metadata.schema.json` describes existing articles with optional additive
`_pipeline` metadata. `identity-vectors.json` freezes cross-service expectations.
Services in Git submodules must copy/use these vectors in their contract tests,
rather than importing Python across submodule boundaries.

## Identity

Every digest is lowercase SHA256 of UTF-8 encoded canonical JSON:
`json.dumps([kind, *parts], ensure_ascii=False, separators=(",", ":"), allow_nan=False)`.
The kind is part of the hashed array. There are no delimiter concatenations,
ASCII escapes, sorting of arbitrary input objects, or implicit coercions.

| Identity | Kind and ordered parts | Meaning |
| --- | --- | --- |
| Transport | `transport-v1`, cluster generation, topic, partition, offset | One source delivery position. Recreated topics/clusters require a new persisted generation even if topic, partition, and offset repeat. |
| Logical envelope | Producer's event kind and immutable identifying inputs | One fact such as checkpoint generation, batch ID, and sink. Repeated delivery keeps the same event ID and consumers deduplicate by it. |
| Revision | `revision-v1`, supplied URL hash, content fingerprint | Same URL plus changed content creates a new revision. Never rehash or overwrite the supplied URL hash. |
| Processing | `processing-v1`, replay ID or input event ID, pipeline version, preprocessing version, sorted model name/version pairs | One actual processing result. Replay retries keep their replay ID; changed actual versions create a new processing ID. |

`processing_id(input_event_id, pipeline_version, preprocessing_version,
model_versions, replay_id=None)` sorts model pairs lexically by name. Unknown
version values are JSON null; do not substitute configured model aliases for
observed artifact IDs. The caller must identify the concrete model/artifact
actually used. An empty model mapping is valid when no models were observed.
At least an input or replay identity is required.

Transport coordinates require nonempty generation/topic strings and actual
nonnegative integers. Booleans, fractional numbers, integral floats such as
`1.0`, and numeric strings are rejected. Valid inputs retain the exact canonical
serialization above. Revision inputs must both be nonempty strings.

The scraper canonicalizes URLs with w3lib while retaining the original URL.
Its body fingerprint is SHA256 of stripped article text. For legacy records
without a fingerprint, `legacy_fingerprint(text)` applies that same stripped-body
rule. Missing body is not silently replaced with empty content. An explicitly
empty body can be hashed but remains a separate article quality concern.
Legacy URL hashes remain authoritative, and unknown transport, processing, and
model provenance stays null.

A progress event ID must include a monotonically increasing producer sequence,
for example `stable_id("crawl.progress", run_id, sequence)`. Sequence state is a
producer responsibility; schema validation cannot establish ordering across
messages. Immutable events reuse their ID on retry. The vectors freeze these
cases; this task does not implement storage deduplication or projections.

## Telemetry envelope

All envelope keys below are required. Nullable context fields explicitly record
unknown or inapplicable provenance. Unknown envelope keys are rejected; bounded
future telemetry belongs in `payload`.

| Field | Type and bounds |
| --- | --- |
| `schema_version` | Integer, exactly `1`. |
| `event_id` | Nonempty string, at most 256 characters; stable logical fact identity. |
| `kind` | One of the fourteen kinds in the payload table below. |
| `service` | Nonempty string, at most 128 characters. |
| `observed_at` | Valid UTC calendar timestamp ending in `Z`, seconds required, optional 1–9 fractional digits, at most 30 characters. |
| `run_id` | Nonempty string up to 256 characters, or null. |
| `checkpoint_generation` | Nonempty string up to 256 characters, or null; required non-null for stream, batch, and sink events. |
| `batch_id` | Nonnegative integer up to signed 64-bit maximum, or null; required non-null for stream, batch, and sink events. |
| `article_event_id` | Raw article event identity up to 256 characters, or null. |
| `severity` | `debug`, `info`, `warning`, `error`, or `critical`. |
| `payload` | Object selected by `kind`, at most 64 properties. |

The complete original wire event must be at most 65,536 UTF-8 bytes, including
whitespace. Dictionary inputs are measured as compact UTF-8 JSON without ASCII
escaping. `error_preview` is at most 4,096 UTF-8 bytes at any payload depth.
All contract inputs, including articles and telemetry dictionaries or decoded
wire JSON, allow at most 32 nested object/array levels. The root object counts as
level 1 and the telemetry payload object as level 2; scalar leaves add no level.
An iterative depth check runs before serialization, preview traversal, and schema
validation. Excess nesting and decoder recursion overflow produce `ValueError`
with a nesting reason, preserving the documented rejection boundary.

All JSON numbers must be finite, including extension fields. NaN, positive or
negative Infinity, numeric overflow such as `1e999`, invalid UTF-8, duplicate
object keys, and malformed JSON are rejected. Byte limits require executable
validation; JSON Schema character lengths alone do not enforce them.

## Type-specific payloads

Every field listed in the second column is required. Counters and sequence
numbers are nonnegative integer JSON values bounded by 9,223,372,036,854,775,807.
Durations and rates are finite nonnegative numbers. Identifiers and short labels
are nonempty strings up to 256 characters. Error previews are nonempty strings
with both the character and UTF-8 byte limits above.

| Kind | Required payload fields |
| --- | --- |
| `crawl.started` | `seed_count` counter. |
| `crawl.progress` | `sequence`, `pages_crawled`, `articles_emitted` counters. |
| `crawl.completed` | `pages_crawled`, `articles_emitted` counters; `duration_ms`. |
| `crawl.failed` | `error_preview`. |
| `delivery.failed` | `destination` short label; `error_preview`. |
| `stream.progress` | `sequence`, `input_rows` counters; `processed_rows_per_second`; `completed_offsets` array. |
| `batch.started` | `input_rows` counter. |
| `batch.completed` | `input_rows`, `output_rows` counters; `duration_ms`. |
| `batch.failed` | `error_preview`. |
| `sink.completed` | `sink` short label; `rows` counter; `duration_ms`. |
| `sink.failed` | `sink` short label; `error_preview`. |
| `record.rejected` | `reason` short label; `stage` equal to `decode`, `schema`, or `quality`. |
| `service.heartbeat` | `status` equal to `running`, `idle`, `degraded`, or `stopping`. |
| `training.completed` | `model_name`, actual `model_version` identifiers; `duration_ms`. |

`completed_offsets` has at most 256 entries. Each entry requires exactly
`cluster_generation`, `topic` (1–249 characters), `partition`, and `end_offset`.
The numeric fields are nonnegative integer counters. `end_offset` is the
exclusive next offset after successfully completed processing, never merely a
consumer's fetched position. Envelope checkpoint generation and batch identity
associate these measurements with durable progress. Generation must match the
source broker generation before lag can be computed. Empty offsets mean no
completion evidence, not zero lag.

Each payload allows bounded additional JSON fields for forward-compatible
telemetry: keys up to 128 characters, strings up to 4,096 characters, arrays up
to 256 items, objects up to 64 properties, and finite numbers. Nested values
obey the same bounds and the whole event byte limit. These extensions are
preserved but do not create arbitrary grouping dimensions. Article IDs, URLs,
fingerprints, exception messages, and per-job IDs must never be metric labels.

## Article metadata and compatibility

All existing article fields remain valid, including nullable or irregular
optional values. This schema deliberately does not turn absent titles, invalid
publication dates, unknown sources, inference errors, or missing capability
outputs into decoder failures. Later projection/quality logic classifies that
evidence separately. Every arbitrary additional article field is preserved in
storage; only an explicit bounded allowlist may become indexed filters,
aggregations, or query/grouping dimensions. Additional fields grant no query
capability by themselves.

Typical retained fields include `title`, `author`, `text`, `summary`, `url`,
`source`, `published_at`, `scraped_at`, `url_hash`, `fingerprint`, sentiment and
category labels/scores/inference timestamps/errors, and `llm_analysis`,
`llm_model`, `llm_inferred_at`, `llm_error`. This task changes no existing producer
or streamer fields and adds no constraints on these legacy article values.

If present, `_pipeline` is an object with required `schema_version: 1` and the
following required nullable fields:

| Field | Evidence |
| --- | --- |
| `event_id` | Raw article transport identity; retained by enriched records. |
| `cluster_generation`, `topic`, `partition`, `offset` | Raw source transport coordinates. Topic is 1–249 characters; coordinates are nonnegative signed-64-bit integer values. |
| `revision_id` | Lowercase 64-character SHA256 digest, or null. |
| `processing_id` | Lowercase 64-character SHA256 digest, or null. |
| `model_versions` | Object with at most 32 actual model name/version pairs, or null. Names are 1–128 characters; each version is a 1–256-character string or null. |
| `checkpoint_generation`, `batch_id` | Actual processing checkpoint generation and batch coordinate, or null. |

Optional nullable metadata fields are `pipeline_version`,
`preprocessing_version`, `replay_of`, and `replay_id`. Identifier strings are
1–256 characters. Unknown metadata keys are rejected so versioned provenance
stays explicit. Legacy articles may omit `_pipeline` entirely; when metadata is
provided for them, its unknown fields remain null. Validators do not synthesize
metadata or mutate input values.

LLM-disabled articles retain null LLM version and outputs; this is capability
unavailability, not inference failure. LLM-enabled records contain the actual
model artifact/version and a processing identity derived from it.

## Fixtures and executable entry points

`fixture-manifest.json` explicitly classifies every scenario fixture as one
article, an article array, a valid event, invalid event, or invalid JSON. Array
fixtures are validated article by article against the article schema. The two
invalid fixtures are intentional negative cases, never accepted sample data.

`raw-valid.json`, `enriched-valid.json`, and `enriched-first.json` share raw event
and revision identities. Both enriched fixtures are valid before the raw record
arrives; arrival ordering imposes no contract rejection. Projection merging is
Task 03. `duplicate-delivery.json` repeats the same article exactly;
`same-url-two-versions.json` keeps the supplied URL hash while changing content,
fingerprint, revision, and transport position. `enriched-legacy.json` freezes
unknown provenance and stripped-body fallback. The idle crawl and LLM-enabled/
disabled fixtures preserve distinct capability/status evidence.

Runtime APIs in `services/news-analytics/app/domain/contracts.py`:

- `validate_event(bytes | str | dict) -> dict` strictly decodes, applies byte and
  finite-number checks, and validates the selected envelope/payload schema.
- `validate_article(dict) -> dict` checks finite JSON and additive metadata,
  retaining arbitrary legacy fields without normalization or quality decisions.

Both return the validated, unmodified value. `ValueError` identifies JSON decode,
finite-number, size, or nesting rejection; `jsonschema.ValidationError` identifies schema
rejection. Runtime integer validation deliberately rejects integral float values
that stock JSON Schema validators normally accept. UTC calendar validation uses
the standard library so optional jsonschema format dependencies cannot silently
weaken it. Schemas are loaded relative to the repository contract directory;
container packaging must include that directory when Task 02 adds deployment.

Run `.venv/Scripts/python -m pytest services/news-analytics/tests/unit/test_identity.py -q`
from the repository root using Python 3.11 with pytest and jsonschema installed.
