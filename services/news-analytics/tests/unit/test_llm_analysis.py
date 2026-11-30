"""The adapter reads bounded streamer output without contacting inference."""

import json

import pytest

from app.domain.llm_analysis import MAX_ANALYSIS_BYTES, MAX_ANALYSIS_DEPTH, read_llm_analysis

RESULT = {
    "summary": "<script>alert(1)</script>",
    "key_points": ["A retained fact"],
    "entities": ["Example Inc."],
    "sentiment": "Mixed",
    "caveats": [],
}


def test_absent_fields_cannot_establish_whether_ollama_was_enabled():
    assert read_llm_analysis({}).status == "unavailable"
    assert read_llm_analysis({"other_summary": "Ignore me", "llm_analysis": None}).status == "unavailable"


def test_explicit_disabled_shape():
    result = read_llm_analysis(dict.fromkeys(("llm_analysis", "llm_model", "llm_inferred_at", "llm_error")))
    assert result.status == "disabled"
    assert result.analysis is result.raw_analysis is None


@pytest.mark.parametrize("version", [None, 1])
def test_streamer_schema_preserves_exact_original_and_plain_text(version):
    data = RESULT | {"unrecognized_field": "Only in the original"}
    if version is not None:
        data["schema_version"] = version
    raw = json.dumps(data, indent=2)
    result = read_llm_analysis({
        "llm_analysis": raw,
        "llm_model": "test-model:3b",
        "llm_inferred_at": "2026-10-17T08:00:03-04:00",
        "llm_error": None,
    })
    assert result.status == "available"
    assert result.schema_version == version
    assert result.model == "test-model:3b"
    assert result.inferred_at.isoformat() == "2026-10-17T12:00:03+00:00"
    assert result.analysis.model_dump() == RESULT
    assert result.raw_analysis == raw


@pytest.mark.parametrize("raw", [
    "{", "The article reports a science update.", "null", "[]",
    '{"summary":"Incomplete"}', '{"summary":"Twice","summary":"A duplicate"}',
    json.dumps(RESULT | {"entities": [1]}), json.dumps(RESULT | {"sentiment": " "}),
    json.dumps(RESULT | {"schema_version": True}),
    json.dumps(RESULT | {"summary": "\ud800"}),
    '{"unrecognized": 1e999}', '{"unrecognized": NaN}',
])
def test_invalid_json_or_schema_is_malformed_with_bounded_original(raw):
    result = read_llm_analysis({"llm_analysis": raw})
    assert result.status == "malformed"
    assert result.analysis is None
    assert result.raw_analysis == raw


def test_rejects_excess_depth_before_json_decode_and_does_not_count_brackets_in_text():
    nested = '{"extra":' + "[" * MAX_ANALYSIS_DEPTH + "0" + "]" * MAX_ANALYSIS_DEPTH + "}"
    result = read_llm_analysis({"llm_analysis": nested})
    assert result.status == "malformed"
    assert result.raw_analysis is None
    escaped = json.dumps(RESULT | {"summary": '"\\' + "[" * (MAX_ANALYSIS_DEPTH + 1)})
    assert read_llm_analysis({"llm_analysis": escaped}).status == "available"


@pytest.mark.parametrize("version", [2, "future"])
def test_unknown_schema_version_is_evidence_without_inferred_content(version):
    raw = json.dumps({"schema_version": version, "new_field": "A future format"})
    result = read_llm_analysis({"llm_analysis": raw})
    assert result.status == "unknown_version"
    assert result.schema_version == version
    assert result.analysis is None
    assert result.raw_analysis == raw


def test_recorded_failure_preserves_separate_attempt_metadata():
    result = read_llm_analysis({
        "llm_analysis": None,
        "llm_model": "test-model:3b",
        "llm_inferred_at": "2026-10-17T12:00:03Z",
        "llm_error": "<b>Recorded failure</b>",
    })
    assert result.status == "error"
    assert result.error == "<b>Recorded failure</b>"
    assert result.model == "test-model:3b"
    assert result.inferred_at.isoformat() == "2026-10-17T12:00:03+00:00"
    assert result.analysis is None


@pytest.mark.parametrize("fields", [
    {"llm_error": {"error": "wrong type"}},
    {"llm_inferred_at": "2026-10-17T12:00:03"},
    {"llm_inferred_at": 123},
    {"llm_model": "test-model:3b"},
])
def test_non_null_incomplete_metadata_remains_malformed(fields):
    assert read_llm_analysis(fields).status == "malformed"


def test_strict_size_bound_counts_utf8_and_preserves_exact_boundary_whitespace():
    minimal = json.dumps(RESULT)
    boundary = minimal + " " * (MAX_ANALYSIS_BYTES - len(minimal))
    allowed = read_llm_analysis({"llm_analysis": boundary})
    assert allowed.status == "available"
    assert allowed.raw_analysis == boundary
    oversized = json.dumps(RESULT | {"summary": "é" * (MAX_ANALYSIS_BYTES // 2)}, ensure_ascii=False)
    assert len(oversized) < MAX_ANALYSIS_BYTES < len(oversized.encode())
    for raw in (boundary + " ", oversized):
        rejected = read_llm_analysis({"llm_analysis": raw})
        assert rejected.status == "too_large"
        assert rejected.raw_analysis is rejected.analysis is None
