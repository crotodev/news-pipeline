"""Closed, versioned alert and incident API models."""
from datetime import datetime
from typing import Annotated, Generic, Literal, TypeVar
from zoneinfo import ZoneInfo

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

from app.schemas.analytics import AnalyticsQuery, FieldName, MetricDefinition
from app.schemas.dashboard import WorkspacePage
from app.schemas.queries import ArticleFilters, DatasetCoverage

AlertStatus = Literal["normal", "pending", "firing", "no_data", "suppressed", "disabled"]
IncidentStatus = Literal["firing", "resolved"]
AlertCause = Literal["threshold", "no_data"]
OperationalMetric = Literal["model_availability", "model_latency", "spark_backlog", "analytics_lag", "source_freshness"]
Identity = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]
Name = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,127}$")]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=128)]
Note = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
DeliveryStatus = Literal["pending", "sent", "failed", "suppressed"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AnalyticsSignal(StrictModel):
    kind: Literal["analytics"]
    metric: Literal["count", "error_proportion", "sentiment_proportion", "category_proportion", "field_completeness"]
    filters: ArticleFilters = Field(default_factory=ArticleFilters)
    field: FieldName | None = None
    label: str | None = Field(default=None, min_length=1, max_length=128)

    @model_validator(mode="after")
    def supported(self):
        if self.filters.from_ is not None or self.filters.to is not None:
            raise ValueError("Alert analytics uses a rolling window")
        self.query(self.filters)
        return self

    def query(self, filters):
        return AnalyticsQuery(metric=self.metric, filters=filters, field=self.field, label=self.label)


class OperationalSignal(StrictModel):
    kind: Literal["operational"]
    metric: OperationalMetric
    source: Name | None = None

    @model_validator(mode="after")
    def supported(self):
        if (self.metric == "source_freshness") != (self.source is not None):
            raise ValueError("Specify a source only for source_freshness")
        return self


Signal = Annotated[AnalyticsSignal | OperationalSignal, Field(discriminator="kind")]


class RuleWrite(StrictModel):
    title: Title
    severity: Literal["info", "warning", "error", "critical"] = "warning"
    signal: Signal
    direction: Literal["above", "below"]
    threshold: float = Field(ge=0, allow_inf_nan=False)
    recovery_threshold: float = Field(ge=0, allow_inf_nan=False)
    window_seconds: int = Field(default=300, ge=30, le=86400)
    persistence_seconds: int = Field(default=60, ge=0, le=86400)
    minimum_samples: int = Field(default=1, ge=1, le=1000000)
    no_data_policy: Literal["hold", "fire"] = "hold"
    enabled: bool = True
    destinations: list[Name] = Field(default_factory=list, max_length=4)

    @model_validator(mode="after")
    def compatible(self):
        if self.direction == "above" and self.recovery_threshold > self.threshold:
            raise ValueError("Above recovery threshold must not exceed the firing threshold")
        if self.direction == "below" and self.recovery_threshold < self.threshold:
            raise ValueError("Below recovery threshold must not precede the firing threshold")
        if isinstance(self.signal, OperationalSignal):
            if self.window_seconds > 21600 or self.minimum_samples > self.window_seconds // 30 + 1:
                raise ValueError("Operational windows allow at most six hours of 30-second samples")
            unit_interval = self.signal.metric == "model_availability"
        else:
            unit_interval = self.signal.metric != "count"
        if unit_interval and max(self.threshold, self.recovery_threshold) > 1:
            raise ValueError("This signal uses values from 0 to 1")
        if len(set(self.destinations)) != len(self.destinations):
            raise ValueError("Destination names must be unique")
        return self


class Evidence(BaseModel):
    value: float | None = None
    sample_count: int = 0
    eligible_count: int = 0
    observed_at: datetime | None = None
    collector_observed_at: datetime | None = None
    definition: str
    definition_version: Literal["alert-scalar-v1"] = "alert-scalar-v1"
    unit: str
    stage: str | None = None
    window_from: datetime
    window_to: datetime
    coverage: Literal["observed", "complete", "incomplete", "unknown"]
    reason: str | None = None
    query: AnalyticsQuery | None = None
    selected_model_versions: list[str] = Field(default_factory=list)
    watermark: str | None = None
    dataset_coverage: DatasetCoverage | None = None
    expected_schedule: "SourceSchedule | None" = None
    source_id: Name | None = None
    source_freshness_threshold_seconds: int | None = None


class SourceInterval(StrictModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    weekday: int = Field(ge=0, le=6, description="Monday is 0")
    start_minute: int = Field(ge=0, lt=1440)
    end_minute: int = Field(gt=0, le=1440)

    @model_validator(mode="after")
    def ordered(self):
        if self.start_minute >= self.end_minute:
            raise ValueError("Source schedule intervals must be ordered within one day")
        return self


class SourceSchedule(StrictModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    paused: bool = False
    timezone: str = Field(default="UTC", min_length=1, max_length=100)
    intervals: list[SourceInterval] = Field(default_factory=list, max_length=28)

    @field_validator("timezone")
    @classmethod
    def known_timezone(cls, value):
        try:
            ZoneInfo(value)
        except (KeyError, ValueError):
            raise ValueError("Valid IANA timezone required") from None
        return value

    @model_validator(mode="after")
    def nonoverlapping(self):
        intervals = sorted(self.intervals, key=lambda interval: (interval.weekday, interval.start_minute))
        if any(left.weekday == right.weekday and left.end_minute > right.start_minute
               for left, right in zip(intervals, intervals[1:])):
            raise ValueError("Source expectation intervals must not overlap")
        return self


class Evaluation(BaseModel):
    state: AlertStatus
    evaluated_at: datetime
    since: datetime | None = None
    cause: AlertCause | None = None
    rule_version: int | None = None
    evidence: Evidence


class Trigger(BaseModel):
    rule: RuleWrite
    evidence: Evidence


class RuleItem(BaseModel):
    id: Identity
    owner_id: str
    version: int
    created_at: datetime
    updated_at: datetime
    spec: RuleWrite
    evaluation: Evaluation | None
    state: AlertStatus
    schedule_error: Literal["owner_unavailable", "invalid_rule"] | None
    next_evaluation_at: datetime


class IncidentItem(BaseModel):
    id: Identity
    rule_id: Identity
    rule_version: int
    fingerprint: str
    state: IncidentStatus
    cause: AlertCause
    created_at: datetime
    updated_at: datetime
    acknowledged_at: datetime | None
    acknowledged_by: str | None
    resolved_at: datetime | None
    trigger: Trigger
    latest_evaluation: Evaluation
    active_silence_until: datetime | None


class IncidentEventItem(BaseModel):
    id: Identity
    incident_id: Identity
    kind: Literal["fired", "resolved", "acknowledged", "note", "notification", "notification_suppressed"]
    actor_id: str | None
    note: Note | None
    created_at: datetime


class SilenceWrite(StrictModel):
    rule_id: Identity
    ends_at: AwareDatetime
    reason: Note


class SilenceItem(BaseModel):
    id: Identity
    rule_id: Identity
    owner_id: str
    created_at: datetime
    ends_at: datetime
    reason: Note
    revoked_at: datetime | None
    updated_at: datetime


class DeliveryItem(BaseModel):
    id: Identity
    incident_id: Identity
    destination: Name
    state: DeliveryStatus
    attempts: int
    error_code: str | None
    created_at: datetime
    updated_at: datetime


class NoteWrite(StrictModel):
    note: Note


Item = TypeVar("Item")


class AlertResponse(BaseModel, Generic[Item]):
    request_id: str
    item: Item


class AlertPage(WorkspacePage, Generic[Item]):
    items: list[Item]


class PreviewResponse(BaseModel):
    request_id: str
    evaluation: Evaluation


class OperationalDefinition(BaseModel):
    id: OperationalMetric
    definition: str
    unit: str
    stage: str


class AlertCatalog(BaseModel):
    request_id: str
    cadence_seconds: Literal[30] = 30
    analytics: list[MetricDefinition]
    operational: list[OperationalDefinition]
    sources: list[Name]
    sources_truncated: bool
    destinations: list[Name]
