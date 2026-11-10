"""Closed job capabilities. Downstream tasks register real, typed handlers here.

SAFE_REPEAT is a promise covering partial effects AND repeated execution after a
lost lease. A timeout alone never establishes that promise. Handlers must use
context.checkpoint() before effects and fence their own writes with context.lease;
a lease cannot retract an external effect already issued by a stale process.
"""
import json
from dataclasses import dataclass
from enum import StrEnum
from typing import Awaitable, Callable, Generic, TypeVar, TYPE_CHECKING

from pydantic import BaseModel, ValidationError
from app.api.problems import Problem

if TYPE_CHECKING:
    from app.jobs.worker import JobContext


class JobKind(StrEnum):
    EXPORT = 'export'
    REPORT = 'report'
    CRAWL = 'crawl'
    REPLAY = 'replay'
    IMPORT = 'import'
    RETENTION = 'retention'
    ALERT_EVALUATION = 'alert_evaluation'
    ALERT_DELIVERY = 'alert_delivery'


class RetryPolicy(StrEnum):
    SAFE_REPEAT = 'safe_repeat'
    OPERATOR_ONLY = 'operator_only'


class RetryableJobError(Exception):
    """An explicit transient failure; its message is never persisted or audited."""


def canonical_job_payload(payload: BaseModel) -> tuple[dict, bytes]:
    validated = payload.model_dump(mode='json')
    try:
        wire = json.dumps(validated, sort_keys=True, separators=(',', ':'),
                          ensure_ascii=False, allow_nan=False).encode()
    except (ValueError, TypeError):
        raise Problem(422, 'job_payload', 'Invalid finite job specification') from None
    if len(wire) > 65536:
        raise Problem(422, 'job_specification', 'Invalid bounded job specification')
    return validated, wire


P = TypeVar('P', bound=BaseModel)


@dataclass(frozen=True)
class HandlerSpec(Generic[P]):
    kind: JobKind
    payload_model: type[P]
    run: Callable[['JobContext', P], Awaitable[str | None]]
    retry_policy: RetryPolicy
    max_attempts: int = 1

    def __post_init__(self):
        if not isinstance(self.kind, JobKind) or not isinstance(self.retry_policy, RetryPolicy):
            raise ValueError('Explicit job kind and retry policy required')
        if not issubclass(self.payload_model, BaseModel) or self.payload_model.model_config.get('extra') != 'forbid':
            raise ValueError('Job payload schema must forbid extra fields')
        if not callable(self.run) or not 1 <= self.max_attempts <= 10:
            raise ValueError('Invalid handler configuration')

    def validate(self, payload: dict) -> P:
        try:
            return self.payload_model.model_validate(payload, strict=True)
        except ValidationError:
            raise Problem(422, 'job_payload', 'Invalid job specification') from None


    def validate_wire(self, payload: dict) -> P:
        """Strict JSON semantics accept encoded datetime/UUID, never numeric text."""
        try:
            wire = json.dumps(payload, allow_nan=False, separators=(',', ':'))
            return self.payload_model.model_validate_json(wire, strict=True)
        except (ValidationError, ValueError, TypeError):
            raise Problem(422, 'job_payload', 'Invalid persisted job specification') from None


class HandlerRegistry:
    def __init__(self, specs: tuple[HandlerSpec, ...] | list[HandlerSpec] = ()):
        self._specs = {}
        for spec in specs:
            if spec.kind in self._specs:
                raise ValueError('Duplicate job handler')
            self._specs[spec.kind] = spec

    def require(self, kind: JobKind) -> HandlerSpec:
        spec = self._specs.get(kind)
        if spec is None:
            raise Problem(503, 'job_unsupported', 'Job capability unavailable')
        return spec

    @property
    def supported(self) -> tuple[JobKind, ...]:
        return tuple(self._specs)
