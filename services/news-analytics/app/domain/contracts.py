"""Executable v1 schema validation, strict JSON decoding, and UTF-8 limits.

Schema validation does not enrich articles or classify optional-field quality.
Callers retain decoder/schema rejection separately from later quality evidence.
"""
import json
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker, validators

MAX_EVENT_BYTES = 64 * 1024
MAX_ERROR_PREVIEW_BYTES = 4 * 1024
MAX_NESTING_DEPTH = 32
# JSON Schema normally considers 1.0 an integer. Coordinates must preserve the
# exact integer JSON type used by transport_id's normative serialization.
ContractValidator = validators.extend(
    Draft202012Validator,
    type_checker=Draft202012Validator.TYPE_CHECKER.redefine(
        "integer", lambda checker, value: type(value) is int
    ),
)
FORMAT_CHECKER = FormatChecker()


@FORMAT_CHECKER.checks("date-time", raises=ValueError)
def _date_time(value: object) -> bool:
    if not isinstance(value, str):
        return True  # The schema type check owns non-string rejection.
    datetime.fromisoformat(value.replace("Z", "+00:00"))
    return True


CONTRACT_DIRECTORY = Path(__file__).resolve().parents[4] / "contracts" / "analytics" / "v1"


@lru_cache(maxsize=2)
def _validator(name: str) -> Draft202012Validator:
    schema = json.loads((CONTRACT_DIRECTORY / name).read_text(encoding="utf-8"))
    return ContractValidator(schema, format_checker=FORMAT_CHECKER)


def _check_nesting(value: object) -> None:
    """Bound container depth iteratively before any recursive traversal."""
    pending = [(value, 1)]
    while pending:
        item, depth = pending.pop()
        if isinstance(item, (dict, list, tuple)):
            if depth > MAX_NESTING_DEPTH:
                raise ValueError(f"JSON exceeds maximum nesting depth of {MAX_NESTING_DEPTH}")
            children = item.values() if isinstance(item, dict) else item
            pending.extend((child, depth + 1) for child in children)


def _json_bytes(value: object) -> bytes:
    # allow_nan=False checks all nesting levels, including parsed overflow (1e999).
    return json.dumps(
        value, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def _reject_constant(value: str) -> None:
    raise ValueError(f"nonfinite JSON number: {value}")


def _unique_object(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON object key")
        result[key] = value
    return result


def _check_error_previews(value: object) -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            if key == "error_preview" and isinstance(child, str):
                if len(child.encode("utf-8")) > MAX_ERROR_PREVIEW_BYTES:
                    raise ValueError("error preview exceeds 4 KiB UTF-8")
            _check_error_previews(child)
    elif isinstance(value, list):
        for child in value:
            _check_error_previews(child)


def validate_event(value: bytes | str | dict) -> dict:
    """Return the unmodified event; reject invalid JSON, byte limits, or schema.

    Wire input is measured before decoding, including whitespace. Dictionary input
    is measured using compact, non-ASCII-escaped canonical JSON serialization.
    At most 32 container levels are allowed, including the root object.
    ValueError denotes a decode/finite-number/size/nesting rejection; jsonschema's
    ValidationError denotes a schema rejection. Neither fabricates provenance.
    """
    try:
        wire_input = isinstance(value, (bytes, str))
        if wire_input:
            encoded = value if isinstance(value, bytes) else value.encode("utf-8")
            if len(encoded) > MAX_EVENT_BYTES:
                raise ValueError("event exceeds 64 KiB UTF-8")
            value = json.loads(
                encoded.decode("utf-8"), parse_constant=_reject_constant,
                object_pairs_hook=_unique_object,
            )
        _check_nesting(value)
        encoded = _json_bytes(value)
        if not wire_input and len(encoded) > MAX_EVENT_BYTES:
            raise ValueError("event exceeds 64 KiB UTF-8")
        _check_error_previews(value)
        _validator("event.schema.json").validate(value)
        return value
    except RecursionError as exc:
        raise ValueError(f"JSON exceeds maximum nesting depth of {MAX_NESTING_DEPTH}") from exc


def validate_article(value: dict) -> dict:
    """Validate metadata and the same nesting bound without mutating articles."""
    try:
        _check_nesting(value)
        _json_bytes(value)
        _validator("article-metadata.schema.json").validate(value)
        return value
    except RecursionError as exc:
        raise ValueError(f"JSON exceeds maximum nesting depth of {MAX_NESTING_DEPTH}") from exc
