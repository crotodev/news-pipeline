"""Offset arithmetic: missing evidence is unknown, never an observed zero."""
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Backlog:
    value: int | None
    reason: str | None


def spark_backlog(earliest: int, latest: int, completed_end: int | None, fresh: bool) -> Backlog:
    if not fresh or completed_end is None:
        return Backlog(None, "progress_unavailable")
    if completed_end < earliest:
        return Backlog(None, "retention_gap")
    if completed_end > latest:
        return Backlog(None, "offset_generation_mismatch")
    return Backlog(latest - completed_end, None)


def ratio(numerator: int, denominator: int) -> float | None:
    if numerator < 0 or denominator < 0 or numerator > denominator:
        raise ValueError("invalid cohort counts")
    return numerator / denominator if denominator else None


def measured_backlog(*, earliest, latest, completed_end, observed_at, now, freshness_s,
                     generation, expected_generation, topic_id, bound_topic_id):
    if generation != expected_generation:
        return Backlog(None, "offset_generation_mismatch")
    if not topic_id or not bound_topic_id:
        return Backlog(None, "topic_identity_unavailable")
    if topic_id != bound_topic_id:
        return Backlog(None, "offset_generation_mismatch")
    fresh = observed_at is not None and 0 <= (now-observed_at).total_seconds() <= freshness_s
    return spark_backlog(earliest, latest, completed_end, fresh)


def total_backlog(values):
    """A missing partition makes the whole topic unknown; partial sums mislead."""
    if not values: return Backlog(None, "offsets_unavailable")
    for value in values:
        if value.value is None: return value
    return Backlog(sum(value.value for value in values), None)
