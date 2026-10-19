"""Version-one canonical identities shared through committed JSON vectors."""
import hashlib
import json
from collections.abc import Mapping


def stable_id(kind: str, *parts: object) -> str:
    encoded = json.dumps(
        [kind, *parts], ensure_ascii=False, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _nonempty_string(value: object) -> bool:
    return isinstance(value, str) and bool(value)


def transport_id(cluster_generation: str, topic: str, partition: int, offset: int) -> str:
    if (
        not _nonempty_string(cluster_generation)
        or not _nonempty_string(topic)
        or type(partition) is not int
        or type(offset) is not int
        or partition < 0
        or offset < 0
    ):
        raise ValueError("invalid transport coordinates")
    return stable_id("transport-v1", cluster_generation, topic, partition, offset)


def revision_id(url_hash: str, fingerprint: str) -> str:
    if not _nonempty_string(url_hash) or not _nonempty_string(fingerprint):
        raise ValueError("revision requires URL hash and content fingerprint")
    return stable_id("revision-v1", url_hash, fingerprint)


def processing_id(
    input_event_id: str | None,
    pipeline_version: str | None,
    preprocessing_version: str | None,
    model_versions: Mapping[str, str | None],
    replay_id: str | None = None,
) -> str:
    """A replay ID replaces the input identity so replay retries are idempotent."""
    if not _nonempty_string(replay_id or input_event_id):
        raise ValueError("processing requires input or replay identity")
    for value in (input_event_id, replay_id, pipeline_version, preprocessing_version):
        if value is not None and not isinstance(value, str):
            raise ValueError("identity and version values must be strings or null")
    if not isinstance(model_versions, Mapping) or any(
        not _nonempty_string(name)
        or (version is not None and not _nonempty_string(version))
        for name, version in model_versions.items()
    ):
        raise ValueError("model versions require named string or null versions")
    return stable_id(
        "processing-v1", replay_id or input_event_id, pipeline_version,
        preprocessing_version, sorted(model_versions.items()),
    )


def legacy_fingerprint(text: str) -> str:
    """Match the scraper's stripped-body hash; never derive or replace URL hashes."""
    if not isinstance(text, str):
        raise ValueError("legacy fingerprint requires article text")
    return hashlib.sha256(text.strip().encode("utf-8")).hexdigest()
