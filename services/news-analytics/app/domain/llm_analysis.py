"""Bound retained full-article analysis for the authorized article detail."""

import json
from datetime import datetime, timezone
from typing import Literal, Mapping

from pydantic import BaseModel

MAX_ANALYSIS_BYTES = 32 * 1024
MAX_ANALYSIS_DEPTH = 8
LLM_FIELD_BYTE_LIMITS = {
    "llm_analysis": MAX_ANALYSIS_BYTES,
    "llm_model": 256,
    "llm_inferred_at": 128,
    "llm_error": 4096,
}


class LlmAnalysisContent(BaseModel):
    summary: str
    key_points: list[str]
    entities: list[str]
    sentiment: str
    caveats: list[str]


class LlmAnalysisEvidence(BaseModel):
    revision_id: str
    processing_id: str
    receipt_id: str
    origin: Literal["enriched", "import"]


class LlmAnalysisDetail(BaseModel):
    status: Literal[
        "available", "unavailable", "disabled", "expired",
        "error", "malformed", "unknown_version", "too_large",
    ]
    evidence: LlmAnalysisEvidence | None = None
    model: str | None = None
    inferred_at: datetime | None = None
    error: str | None = None
    schema_version: int | str | None = None
    analysis: LlmAnalysisContent | None = None
    raw_analysis: str | None = None


class AnalysisTooLarge(ValueError):
    pass


class AnalysisTooDeep(ValueError):
    pass


def _require_bytes(value: str, limit: int) -> None:
    if len(value) > limit or len(value.encode("utf-8")) > limit:
        raise AnalysisTooLarge()


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate analysis key")
        result[key] = value
    return result


def _reject_constant(_: str) -> None:
    raise ValueError("nonfinite analysis number")


def decode_analysis_json(raw: str) -> object:
    """Check UTF-8 bytes and container depth before handing the string to JSON."""
    _require_bytes(raw, MAX_ANALYSIS_BYTES)
    depth = 0
    quoted = escaped = False
    for char in raw:
        if quoted:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                quoted = False
        elif char == '"':
            quoted = True
        elif char in "{[":
            depth += 1
            if depth > MAX_ANALYSIS_DEPTH:
                raise AnalysisTooDeep()
        elif char in "}]":
            if depth == 0:
                raise ValueError("unbalanced analysis containers")
            depth -= 1
    data = json.loads(raw, object_pairs_hook=_unique_object, parse_constant=_reject_constant)
    # Catch escaped lone surrogates and numeric overflows before JSON serialization.
    json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
    return data


def _text_field(fields: Mapping[str, object], name: str) -> str | None:
    value = fields.get(name)
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("invalid analysis metadata")
    _require_bytes(value, LLM_FIELD_BYTE_LIMITS[name])
    if not value.strip():
        raise ValueError("empty analysis metadata")
    return value


def _timestamp(value: str | None) -> datetime | None:
    if value is None:
        return None
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if result.utcoffset() is None:
        raise ValueError("analysis timestamp requires a timezone")
    return result.astimezone(timezone.utc)


def read_llm_analysis(fields: Mapping[str, object], *, oversized: bool = False) -> LlmAnalysisDetail:
    """Interpret only the four streamer keys. The original stays text."""
    if oversized:
        return LlmAnalysisDetail(status="too_large")
    if all(fields.get(field) is None for field in LLM_FIELD_BYTE_LIMITS):
        status = "disabled" if all(field in fields for field in LLM_FIELD_BYTE_LIMITS) else "unavailable"
        return LlmAnalysisDetail(status=status)
    raw = fields.get("llm_analysis")
    data = None
    if isinstance(raw, str):
        try:
            data = decode_analysis_json(raw)
        except AnalysisTooLarge:
            return LlmAnalysisDetail(status="too_large")
        except AnalysisTooDeep:
            raw = None
        except UnicodeError:
            # The original can itself be valid UTF-8 with a lone surrogate escape.
            try:
                _require_bytes(raw, MAX_ANALYSIS_BYTES)
            except UnicodeError:
                raw = None
        except ValueError:
            pass  # Keep the bounded original for authenticated inspection.

    original = raw if isinstance(raw, str) else None
    try:
        model = _text_field(fields, "llm_model")
        inferred_at = _timestamp(_text_field(fields, "llm_inferred_at"))
        error = _text_field(fields, "llm_error")
    except AnalysisTooLarge:
        return LlmAnalysisDetail(status="too_large")
    except (ValueError, OverflowError):
        return LlmAnalysisDetail(status="malformed", raw_analysis=original)

    metadata = dict(model=model, inferred_at=inferred_at, raw_analysis=original)
    if error is not None:
        return LlmAnalysisDetail(status="error", error=error, **metadata)
    if not isinstance(data, dict):
        return LlmAnalysisDetail(status="malformed", **metadata)

    version = data.get("schema_version")
    if "schema_version" in data and not (
        (type(version) is int and 0 <= version <= 2**53 - 1)
        or (isinstance(version, str) and bool(version.strip()) and len(version.encode("utf-8")) <= 128)
    ):
        return LlmAnalysisDetail(status="malformed", **metadata)
    if version not in (None, 1):
        return LlmAnalysisDetail(status="unknown_version", schema_version=version, **metadata)

    if any(not isinstance(data.get(field), str) or not data[field].strip()
           for field in ("summary", "sentiment")) or any(
        not isinstance(data.get(field), list) or any(not isinstance(item, str) for item in data[field])
        for field in ("key_points", "entities", "caveats")
    ):
        return LlmAnalysisDetail(status="malformed", schema_version=version, **metadata)
    return LlmAnalysisDetail(
        status="available", schema_version=version,
        analysis=LlmAnalysisContent.model_validate(data), **metadata,
    )
