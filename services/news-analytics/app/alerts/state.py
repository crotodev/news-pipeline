"""Deterministic alert transitions. Incident acknowledgement is an independent action."""
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

from app.schemas.alerts import AlertCause, AlertStatus, RuleWrite

CADENCE_SECONDS = 30
MAX_EVALUATION_GAP = timedelta(seconds=CADENCE_SECONDS)


@dataclass(frozen=True)
class Reading:
    value: float | None
    samples: int
    reason: str | None


@dataclass(frozen=True)
class State:
    status: AlertStatus = "normal"
    since: datetime | None = None
    cause: AlertCause | None = None
    evaluated_at: datetime | None = None


@dataclass(frozen=True)
class Decision:
    state: State
    event: Literal["fired", "resolved"] | None = None


def transition(previous: State, rule: RuleWrite, reading: Reading, now: datetime) -> Decision:
    known = reading.value is not None and reading.reason is None and reading.samples >= rule.minimum_samples
    if previous.status == "firing":
        recovered = known and (reading.value <= rule.recovery_threshold if rule.direction == "above"
                               else reading.value >= rule.recovery_threshold)
        if recovered:
            return Decision(State(evaluated_at=now), "resolved")
        return Decision(State("firing", previous.since, previous.cause, now))

    breached = known and (reading.value > rule.threshold if rule.direction == "above"
                          else reading.value < rule.threshold)
    if breached:
        cause = "threshold"
    elif not known and reading.reason != "expected_idle" and rule.no_data_policy == "fire":
        cause = "no_data"
    else:
        return Decision(State("normal" if known else "no_data", evaluated_at=now))

    continuous = (previous.cause == cause and previous.since is not None
                  and previous.evaluated_at is not None
                  and timedelta(0) < now - previous.evaluated_at <= MAX_EVALUATION_GAP)
    since = previous.since if continuous else now
    if now - since >= timedelta(seconds=rule.persistence_seconds):
        return Decision(State("firing", since, cause, now), "fired")
    return Decision(State("pending" if known else "no_data", since, cause, now))
