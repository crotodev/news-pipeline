"""Executable, portable identity and event-contract acceptance vectors."""
import copy
import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator, ValidationError

from app.domain.identity import (
    legacy_fingerprint, processing_id, revision_id, stable_id, transport_id,
)
from app.domain.contracts import validate_article, validate_event

CONTRACTS = Path(__file__).resolve().parents[4] / "contracts" / "analytics" / "v1"
VECTORS = json.loads((CONTRACTS / "identity-vectors.json").read_text(encoding="utf-8"))


def fixture(name):
    return json.loads((CONTRACTS / name).read_text(encoding="utf-8"))


@pytest.mark.parametrize("vector", VECTORS["stable"] + VECTORS["logical"])
def test_canonical_json_identity_matches_shared_golden_vectors(vector):
    assert stable_id(vector["kind"], *vector["parts"]) == vector["expected"]


@pytest.mark.parametrize("vector", VECTORS["transport"])
def test_transport_includes_cluster_generation(vector):
    assert transport_id(*vector["args"]) == vector["expected"]


def test_topic_recreation_cannot_collide_with_old_transport():
    assert transport_id("old", "raw", 0, 0) != transport_id("new", "raw", 0, 0)


@pytest.mark.parametrize("partition,offset", [(-1, 0), (0, -1), (True, 0), (0, False), (1.0, 0), (0, 1.5), ("0", 0), (0, None)])
def test_invalid_transport_coordinates_are_rejected(partition, offset):
    with pytest.raises(ValueError):
        transport_id("cluster", "raw", partition, offset)


@pytest.mark.parametrize("generation,topic", [("", "raw"), ("cluster", ""), (None, "raw"), ("cluster", 123)])
def test_invalid_transport_names_are_rejected(generation, topic):
    with pytest.raises(ValueError):
        transport_id(generation, topic, 0, 0)


@pytest.mark.parametrize("vector", VECTORS["revision"])
def test_revision_preserves_supplied_url_hash(vector):
    assert revision_id(*vector["args"]) == vector["expected"]


def test_same_url_different_content_changes_revision():
    versions = fixture("same-url-two-versions.json")
    assert versions[0]["url_hash"] == versions[1]["url_hash"]
    assert revision_id(versions[0]["url_hash"], versions[0]["fingerprint"]) != revision_id(versions[1]["url_hash"], versions[1]["fingerprint"])


@pytest.mark.parametrize("url_hash,fingerprint", [("", "fp"), ("hash", ""), (None, "fp"), ("hash", None)])
def test_revision_requires_both_inputs(url_hash, fingerprint):
    with pytest.raises(ValueError):
        revision_id(url_hash, fingerprint)


@pytest.mark.parametrize("vector", VECTORS["processing"])
def test_processing_matches_frozen_actual_version_and_replay_vectors(vector):
    args = {key: value for key, value in vector.items() if key != "expected"}
    assert processing_id(**args) == vector["expected"]


def test_processing_model_order_does_not_change_identity():
    assert processing_id("raw-A", None, None, {"b": "2", "a": None}) == processing_id("raw-A", None, None, {"a": None, "b": "2"})


def test_processing_replay_has_retry_identity_and_actual_versions_change_it():
    ids = [vector["expected"] for vector in VECTORS["processing"]]
    assert ids[0] != ids[1]
    assert ids[0] != ids[2]
    assert ids[2] == ids[3]
    assert processing_id(None, None, None, {}, replay_id="replay-A")


@pytest.mark.parametrize("identity,replay", [(None, None), ("", None), ("", "")])
def test_processing_requires_input_or_replay_identity(identity, replay):
    with pytest.raises(ValueError):
        processing_id(identity, None, None, {}, replay_id=replay)


def test_legacy_body_fingerprint_is_stripped_and_provenance_remains_unknown():
    vector = VECTORS["legacy"]
    assert legacy_fingerprint(vector["text"]) == vector["fingerprint"]
    legacy = fixture("enriched-legacy.json")
    validate_article(legacy)
    assert legacy["url_hash"] == vector["url_hash"]
    assert all(value is None for key, value in legacy["_pipeline"].items() if key != "schema_version")


def test_duplicate_delivery_reuses_raw_and_logical_identity():
    deliveries = fixture("duplicate-delivery.json")
    assert deliveries[0] == deliveries[1]
    events = [stable_id("sink.completed", "checkpoint-A", 12, "kafka") for _ in range(2)]
    assert len(set(events)) == 1
    assert stable_id("crawl.progress", "run-A", 1) != stable_id("crawl.progress", "run-A", 2)


@pytest.mark.parametrize("name", ["enriched-first.json", "enriched-valid.json"])
def test_enriched_before_raw_fixtures_keep_join_identity_without_order_assumption(name):
    raw, enriched = fixture("raw-valid.json"), fixture(name)
    validate_article(enriched)
    assert enriched["_pipeline"]["event_id"] == raw["_pipeline"]["event_id"]
    assert enriched["_pipeline"]["revision_id"] == raw["_pipeline"]["revision_id"]
    assert enriched["_pipeline"]["processing_id"] is not None


def test_every_committed_fixture_has_an_explicit_validation_classification():
    manifest = fixture("fixture-manifest.json")
    covered = set(manifest["fixtures"])
    documents = {p.name for p in CONTRACTS.iterdir() if p.suffix in {".json", ".bin"}}
    schemas = {name for name in documents if name.endswith(".schema.json")}
    for name in schemas:
        Draft202012Validator.check_schema(fixture(name))
    actual = documents - schemas - {"identity-vectors.json", "fixture-manifest.json"}
    assert covered == actual
    for name, classification in manifest["fixtures"].items():
        if classification == "invalid-json":
            with pytest.raises(ValueError):
                validate_event((CONTRACTS / name).read_bytes())
        elif classification == "invalid-event":
            with pytest.raises(ValidationError):
                validate_event(fixture(name))
        else:
            values = fixture(name)
            if classification == "articles":
                for article in values:
                    validate_article(article)
            elif classification == "article":
                validate_article(values)
            elif classification == "event":
                validate_event(values)
            else:
                pytest.fail(f"unrecognized classification: {classification}")


@pytest.mark.parametrize("schema_name", ["event.schema.json", "article-metadata.schema.json"])
def test_schemas_are_valid_draft_2020_12(schema_name):
    Draft202012Validator.check_schema(fixture(schema_name))


def test_article_extra_fields_are_preserved_and_legacy_without_metadata_is_allowed():
    article = {"url_hash": "preserve-me", "text": "body", "custom_nested": {"tags": ["science", 1]}}
    before = copy.deepcopy(article)
    assert validate_article(article) == before
    assert article == before


@pytest.mark.parametrize("field,value", [("partition", True), ("offset", -1), ("batch_id", 1.5), ("schema_version", 2)])
def test_article_metadata_types_and_coordinates_are_enforced(field, value):
    article = fixture("raw-valid.json")
    article["_pipeline"][field] = value
    with pytest.raises(ValidationError):
        validate_article(article)


@pytest.mark.parametrize("field,value", [("schema_version", 2), ("kind", "arbitrary.unknown"), ("observed_at", "2026-02-30T12:00:00Z"), ("observed_at", "2026-10-17T12:00:00+01:00"), ("batch_id", True)])
def test_invalid_event_envelope_is_rejected(field, value):
    event = fixture("sink-failed.json")
    event[field] = value
    with pytest.raises(ValidationError):
        validate_event(event)


def test_required_event_fields_cannot_be_omitted():
    baseline = fixture("sink-failed.json")
    for field in baseline:
        event = copy.deepcopy(baseline)
        del event[field]
        with pytest.raises(ValidationError):
            validate_event(event)


@pytest.mark.parametrize("kind,payload", [
    ("crawl.started", {"seed_count": 1}),
    ("crawl.progress", {"sequence": 1, "pages_crawled": 2, "articles_emitted": 1}),
    ("crawl.completed", {"pages_crawled": 2, "articles_emitted": 1, "duration_ms": 100}),
    ("crawl.failed", {"error_preview": "failed"}),
    ("delivery.failed", {"destination": "raw-news", "error_preview": "failed"}),
    ("stream.progress", {"sequence": 1, "input_rows": 2, "processed_rows_per_second": 1.2, "completed_offsets": [{"cluster_generation": "cluster-A", "topic": "raw-news", "partition": 0, "end_offset": 43}]}),
    ("batch.started", {"input_rows": 2}),
    ("batch.completed", {"input_rows": 2, "output_rows": 2, "duration_ms": 100}),
    ("batch.failed", {"error_preview": "failed"}),
    ("sink.completed", {"sink": "kafka", "rows": 2, "duration_ms": 10}),
    ("sink.failed", {"sink": "kafka", "error_preview": "failed"}),
    ("record.rejected", {"reason": "invalid_json", "stage": "decode"}),
    ("service.heartbeat", {"status": "idle"}),
    ("training.completed", {"model_name": "sentiment", "model_version": "actual-v1", "duration_ms": 100}),
])
def test_each_kind_requires_and_validates_its_core_payload(kind, payload):
    event = fixture("spark-progress.json")
    event.update(kind=kind, payload=payload)
    validate_event(event)
    for field in payload:
        broken = copy.deepcopy(event)
        del broken["payload"][field]
        with pytest.raises(ValidationError):
            validate_event(broken)
    event["payload"]["future_telemetry"] = {"values": [1, "bounded"]}
    validate_event(event)
    event["payload"]["future_telemetry"] = "x" * 4097
    with pytest.raises(ValidationError):
        validate_event(event)


def test_wrong_payload_types_and_negative_counters_are_rejected():
    for value in [True, -1, "2", 1.2]:
        event = fixture("spark-progress.json")
        event["payload"]["input_rows"] = value
        with pytest.raises(ValidationError):
            validate_event(event)


@pytest.mark.parametrize("number", [float("nan"), float("inf"), float("-inf")])
def test_nonfinite_numbers_are_rejected_at_all_depths(number):
    event = fixture("spark-progress.json")
    event["payload"]["extra"] = {"nested": [number]}
    with pytest.raises(ValueError):
        validate_event(event)
    with pytest.raises(ValueError):
        stable_id("invalid", number)
    with pytest.raises(ValueError):
        validate_article({"custom": number})


@pytest.mark.parametrize("literal", ["NaN", "Infinity", "-Infinity", "1e999"])
def test_nonfinite_wire_numbers_are_rejected(literal):
    event = json.dumps(fixture("spark-progress.json"))
    event = event.replace('"input_rows": 2', f'"input_rows": {literal}')
    with pytest.raises(ValueError):
        validate_event(event)


def test_event_utf8_limit_counts_original_wire_bytes():
    event = json.dumps(fixture("sink-failed.json"), ensure_ascii=False, separators=(",", ":"))
    exact = event + " " * (65536 - len(event.encode("utf-8")))
    validate_event(exact.encode("utf-8"))
    with pytest.raises(ValueError):
        validate_event(exact + " ")


def test_error_preview_utf8_limit_is_not_a_character_limit():
    event = fixture("sink-failed.json")
    event["payload"]["error_preview"] = "é" * 2048
    validate_event(event)
    event["payload"]["error_preview"] += "é"
    with pytest.raises(ValueError):
        validate_event(event)


def test_decoding_rejects_non_utf8_and_duplicate_keys():
    for raw in [b"\xff", b'{"kind":"sink.failed","kind":"sink.completed"}']:
        with pytest.raises(ValueError):
            validate_event(raw)


@pytest.mark.parametrize("field,value", [("partition", 1.0), ("offset", 2.0), ("batch_id", 12.0)])
def test_article_coordinates_require_integer_json_types(field, value):
    article = fixture("raw-valid.json")
    article["_pipeline"][field] = value
    with pytest.raises(ValidationError):
        validate_article(article)


def test_stream_offsets_reject_invalid_coordinates_and_missing_generation():
    for field, value in [("partition", True), ("partition", -1), ("end_offset", 1.0), ("end_offset", -1), ("cluster_generation", "")]:
        event = fixture("spark-progress.json")
        event["payload"]["completed_offsets"][0][field] = value
        with pytest.raises(ValidationError):
            validate_event(event)


def test_stream_progress_requires_checkpoint_and_batch_identity():
    for field in ["checkpoint_generation", "batch_id"]:
        event = fixture("spark-progress.json")
        event[field] = None
        with pytest.raises(ValidationError):
            validate_event(event)


def test_dictionary_event_size_limit_applies_to_multibyte_extensions():
    event = fixture("spark-progress.json")
    event["payload"]["extra"] = ["東京" * 1000] * 12
    with pytest.raises(ValueError):
        validate_event(event)


def test_optional_article_quality_problems_do_not_become_decoder_rejections():
    article = fixture("raw-valid.json")
    article.update(title=None, published_at="unknown", source={"unexpected": "shape"})
    assert validate_article(article) == article


def test_supported_kind_rejects_another_kinds_payload():
    event = fixture("spark-progress.json")
    event["kind"] = "sink.completed"
    with pytest.raises(ValidationError):
        validate_event(event)


@pytest.mark.parametrize("value", [{"a": 2}, {"a": ""}, {"": "version"}, None])
def test_processing_rejects_malformed_actual_model_versions(value):
    with pytest.raises(ValueError):
        processing_id("input", None, None, value)


def test_legacy_fingerprint_rejects_missing_body_instead_of_inventing_content():
    with pytest.raises(ValueError):
        legacy_fingerprint(None)


@pytest.mark.parametrize("name", ["raw-valid.json", "enriched-valid.json", "enriched-first.json", "llm-enabled.json", "llm-disabled.json"])
def test_article_fixture_ids_match_observed_provenance(name):
    article = fixture(name)
    metadata = article["_pipeline"]
    assert metadata["event_id"] == transport_id(metadata["cluster_generation"], metadata["topic"], metadata["partition"], metadata["offset"])
    assert metadata["revision_id"] == revision_id(article["url_hash"], article["fingerprint"])
    if metadata["processing_id"] is not None:
        assert metadata["processing_id"] == processing_id(metadata["event_id"], metadata["pipeline_version"], metadata["preprocessing_version"], metadata["model_versions"])


def test_llm_capability_changes_actual_processing_identity():
    enabled, disabled = fixture("llm-enabled.json"), fixture("llm-disabled.json")
    assert disabled["_pipeline"]["model_versions"]["llm"] is None
    assert disabled["llm_analysis"] is None
    assert disabled["llm_error"] is None
    assert enabled["_pipeline"]["model_versions"]["llm"] == enabled["llm_model"]
    assert enabled["_pipeline"]["processing_id"] != disabled["_pipeline"]["processing_id"]


def test_exact_wire_limit_is_not_reinterpreted_after_number_normalization():
    event = fixture("spark-progress.json")
    event["payload"]["extra"] = ["x" * 4096] * 15 + [""]
    wire = json.dumps(event, separators=(",", ":")).replace('"processed_rows_per_second":1.2', '"processed_rows_per_second":1e2')
    event["payload"]["extra"][-1] = "x" * (65536 - len(wire.encode("utf-8")))
    wire = json.dumps(event, separators=(",", ":")).replace('"processed_rows_per_second":1.2', '"processed_rows_per_second":1e2')
    assert len(wire.encode("utf-8")) == 65536
    assert validate_event(wire)["payload"]["processed_rows_per_second"] == 100.0


@pytest.mark.parametrize("input_type", ["dict", "wire"])
@pytest.mark.parametrize("container", ["array", "object"])
@pytest.mark.parametrize("depth", [31, 32])
def test_nesting_limit_accepts_the_last_permitted_container(input_type, container, depth):
    event = fixture("sink-failed.json")
    nested = 0
    for _ in range(depth - 2):  # Root object and payload object consume two levels.
        nested = [nested] if container == "array" else {"value": nested}
    event["payload"]["extension"] = nested
    value = event if input_type == "dict" else json.dumps(event)
    assert validate_event(value)["kind"] == "sink.failed"


@pytest.mark.parametrize("input_type", ["dict", "wire"])
@pytest.mark.parametrize("container", ["array", "object"])
@pytest.mark.parametrize("depth", [33, 202, 2002])
def test_nesting_limit_rejects_excess_depth_as_value_error(input_type, container, depth):
    event = fixture("sink-failed.json")
    if input_type == "dict":
        nested = 0
        for _ in range(depth - 2):
            nested = [nested] if container == "array" else {"value": nested}
        event["payload"]["extension"] = nested
        value = event
    else:
        event["payload"]["extension"] = "NESTING_SENTINEL"
        opening, closing = ("[", "]") if container == "array" else ('{"value":', "}")
        encoded = opening * (depth - 2) + "0" + closing * (depth - 2)
        value = json.dumps(event).replace('"NESTING_SENTINEL"', encoded)
        assert len(value.encode("utf-8")) < 65536
    with pytest.raises(ValueError, match="nesting"):
        validate_event(value)


@pytest.mark.parametrize("depth", [32, 33, 2002])
def test_article_nesting_uses_the_same_controlled_boundary(depth):
    nested = 0
    for _ in range(depth - 1):
        nested = [nested]
    article = {"additional": nested}
    if depth == 32:
        assert validate_article(article) is article
    else:
        with pytest.raises(ValueError, match="nesting"):
            validate_article(article)
