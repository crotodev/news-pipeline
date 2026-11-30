"""Bound article inputs and derive deterministic projection identities and order."""
import hashlib
import json
import math
from dataclasses import dataclass
from datetime import datetime, timezone

from app.domain.contracts import validate_article
from app.domain.identity import legacy_fingerprint, processing_id, revision_id, stable_id, transport_id

MAX_ARTICLE_BYTES = 2 * 1024 * 1024
MAX_PREVIEW_BYTES = 4096
UTC = timezone.utc


@dataclass(frozen=True)
class Transport:
    cluster_generation: str
    topic: str
    partition: int
    offset: int
    kafka_timestamp: datetime | None = None

    @property
    def receipt_id(self) -> str:
        return transport_id(self.cluster_generation, self.topic, self.partition, self.offset)

    @property
    def order(self) -> list:
        return [self.cluster_generation, self.topic, self.partition, self.offset]


@dataclass(frozen=True)
class ImportTransport:
    """Archive identity is not a physical Kafka receipt or source coordinate."""
    file_hash: str
    row: int
    kind: str
    provenance: dict
    cluster_generation: None = None
    topic: None = None
    partition: None = None
    offset: None = None
    kafka_timestamp: None = None

    def __post_init__(self):
        if (not isinstance(self.file_hash,str) or len(self.file_hash)!=64
                or any(c not in '0123456789abcdef' for c in self.file_hash)
                or type(self.row) is not int or self.row<0 or self.kind not in ('raw','enriched')
                or any(v is not None for v in (self.cluster_generation,self.topic,self.partition,self.offset,self.kafka_timestamp))):
            raise ValueError('invalid_archive_transport')

    @property
    def receipt_id(self):
        return stable_id("archive-receipt-v1", self.kind, self.file_hash, self.row)

    @property
    def order(self):
        return [None, None, None, None]


def utc(value: datetime) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("received_at requires an aware datetime")
    return value.astimezone(UTC)


def iso(value: datetime) -> str:
    return value.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


def timestamp(value: object, name: str, flags: list[str]) -> datetime | None:
    if value is None:
        return None
    try:
        if not isinstance(value, str):
            raise ValueError()
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError()
        return parsed.astimezone(UTC)
    except (ValueError, OverflowError):
        flags.append("invalid_" + name)
        return None


def score(value: object, name: str, flags: list[str]) -> float | None:
    if value is None:
        return None
    if type(value) not in (int, float) or not 0 <= value <= 1 or not math.isfinite(value):
        flags.append("invalid_" + name)
        return None
    return float(value)


def preview(wire: bytes) -> str:
    readable = wire[:MAX_PREVIEW_BYTES].decode("utf-8", errors="replace").replace("\x00", "\ufffd")
    return readable.encode("utf-8")[:MAX_PREVIEW_BYTES].decode("utf-8", errors="ignore")


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate_json_key")
        result[key] = value
    return result


def _constant(value):
    raise ValueError("nonfinite_json_number")


def decode(wire: bytes, *, import_analysis_source: str | None = None) -> dict:
    if len(wire) > MAX_ARTICLE_BYTES:
        raise ValueError("article_exceeds_2_mib")
    value = json.loads(wire.decode("utf-8"), parse_constant=_constant, object_pairs_hook=_object)
    validate_article(value)  # Includes finite numbers and bounded nesting.
    if not isinstance(value, dict):
        raise ValueError("article_requires_object")
    for name in ("title", "text", "url", "source"):
        if not isinstance(value.get(name), str) or not value[name].strip():
            raise ValueError("invalid_" + name)
    for name in ("author", "summary", "url_hash", "fingerprint"):
        if value.get(name) is not None and (not isinstance(value[name], str) or not value[name].strip()):
            raise ValueError("invalid_" + name)
    if import_analysis_source is not None:
        try:
            _reject_nul(value.get("llm_analysis"))
        except ValueError:
            # Archive projection bytes still use the established decoded object.
            # Keep the analysis as source JSON text if that object cannot be stored.
            value["llm_analysis"] = import_analysis_source
    _reject_nul(value)
    return value


def _reject_nul(value: object) -> None:
    # PostgreSQL text/JSONB cannot store U+0000.
    pending = [value]
    while pending:
        item = pending.pop()
        if isinstance(item, str) and "\x00" in item:
            raise ValueError("unsupported_nul_character")
        if isinstance(item, dict):
            pending.extend(item.keys())
            pending.extend(item.values())
        elif isinstance(item, list):
            pending.extend(item)


@dataclass
class NormalizedArticle:
    revision: dict
    observation: dict
    result: dict | None
    attempt: dict | None


def normalize(value: dict, transport: Transport, received_at: datetime, origin: str,
              payload_hash: str, *, import_kind: str | None = None) -> NormalizedArticle:
    effective_origin = import_kind if origin == "import" else origin
    flags: list[str] = ["archive_import"] if origin == "import" else []
    meta = value.get("_pipeline") or {}
    url_hash = value.get("url_hash")
    if not url_hash:
        url_hash = hashlib.sha256(value["url"].encode("utf-8")).hexdigest()
        flags.append("url_hash_fallback_sha256_exact_url")
    fingerprint = value.get("fingerprint") or legacy_fingerprint(value["text"])
    rid = revision_id(url_hash, fingerprint)
    if meta.get("revision_id") and meta["revision_id"] != rid:
        raise ValueError("revision_identity_mismatch")
    published = timestamp(value.get("published_at"), "published_at", flags)
    scraped = timestamp(value.get("scraped_at"), "scraped_at", flags)
    if scraped is None:
        flags.append("received_at_fallback")
    known_input = meta.get("event_id")
    event_id = known_input or (transport.receipt_id if effective_origin != "enriched" else stable_id("legacy-observation-v1", rid))
    source_order = [meta.get(k) for k in ("cluster_generation", "topic", "partition", "offset")]
    if any(v is None for v in source_order):
        if origin == "import":
            flags.append("source_transport_unavailable")
        else:
            source_order = transport.order
            flags.append("source_transport_fallback")
    # Ordering sentinels are internal sort keys, never asserted source coordinates.
    order = [source_order[0] or "", source_order[1] or "",
             source_order[2] if source_order[2] is not None else -1,
             source_order[3] if source_order[3] is not None else -1]
    ordering = [iso(scraped or received_at), *order, event_id]
    result = attempt = None
    if effective_origin == "enriched":
        versions = meta.get("model_versions")
        if known_input or meta.get("replay_id"):
            pid = processing_id(known_input, meta.get("pipeline_version"), meta.get("preprocessing_version"), versions or {}, meta.get("replay_id"))
            if meta.get("processing_id") and meta["processing_id"] != pid:
                raise ValueError("processing_identity_mismatch")
        else:
            pid = stable_id("legacy-processing-v1", payload_hash)
        if known_input is None or versions is None:
            flags.append("legacy_ambiguous_order")
        sentiment_score = score(value.get("sentiment_score"), "sentiment_score", flags)
        category_score = score(value.get("category_score"), "category_score", flags)
        labels = {}
        errors = {}
        times = []
        for dimension in ("sentiment", "category", "llm"):
            inferred = timestamp(value.get(dimension + "_inferred_at"), dimension + "_inferred_at", flags)
            if inferred:
                times.append(inferred)
            error = value.get(dimension + "_error")
            if error is not None:
                if not isinstance(error, str):
                    flags.append("invalid_" + dimension + "_error")
                errors[dimension] = preview(str(error).encode())
            if dimension != "llm":
                label = value.get(dimension + "_label")
                if label is not None and not isinstance(label, str):
                    flags.append("invalid_" + dimension + "_label")
                    label = None
                labels[dimension] = label
        successes = sum(bool(labels[k]) and k not in errors for k in ("sentiment", "category"))
        outcome = "success" if successes == 2 and not errors else "partial" if successes else "failed"
        inferred_at = max(times) if times else None
        if inferred_at is None:
            flags.append("legacy_ambiguous_order")
        # Prefer success to partial/failure, actual outcome time, then immutable content.
        result_order = [{"failed": 0, "partial": 1, "success": 2}[outcome],
                        iso(inferred_at) if inferred_at else "", payload_hash]
        result = dict(id=pid, input_event_id=known_input, revision_id=rid,
                      model_version_ids=versions, sentiment_label=labels["sentiment"],
                      sentiment_score=sentiment_score, category_label=labels["category"],
                      category_score=category_score, inferred_at=inferred_at, errors=errors,
                      llm_json=value.get("llm_analysis"), result_order=result_order,
                      provenance={"quality_flags": sorted(set(flags)), "pipeline": meta,
                                  "result_receipt_id": transport.receipt_id,
                                  **({"import": transport.provenance} if origin == "import" else {})})
        attempt = dict(id=transport.receipt_id, processing_id=pid, outcome=outcome,
                       inferred_at=inferred_at, result_order=result_order,
                       quality_flags=sorted(set(flags)))
    revision = dict(id=rid, url_hash=url_hash, fingerprint=fingerprint,
                    title=value["title"], author=value.get("author"), text=value["text"],
                    summary=value.get("summary"), url=value["url"], source=value["source"],
                    published_at=published, scraped_at=scraped, origin=origin,
                    provenance={"quality_flags": sorted(set(flags)),
                                **({"import": transport.provenance} if origin == "import" else {}),
                                "canonical_order": [({"raw": 1, "enriched": 0}[effective_origin] if origin == "import" else {"enriched": 0, "raw": 2}[origin]),
                                                    *ordering, payload_hash]})
    observation = dict(event_id=event_id, revision_id=rid,
                       raw_receipt_id=transport.receipt_id if effective_origin != "enriched" else None,
                       received_at=received_at, scraped_at=scraped, transport_order=source_order,
                       ordering_key=ordering, replay_id=meta.get("replay_id"),
                       quality_flags=sorted(set(flags)))
    return NormalizedArticle(revision, observation, result, attempt)
