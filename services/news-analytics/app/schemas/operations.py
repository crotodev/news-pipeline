"""Authoritative bounded operational read contracts."""
from __future__ import annotations
from datetime import datetime, timedelta, timezone
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, model_validator

class OperationsFilters(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)
    from_: datetime | None = Field(default=None, alias="from")
    to: datetime | None = None
    sources: list[str] = Field(default_factory=list, max_length=32)
    q: str = Field(default="", max_length=200)
    service: str | None = Field(default=None, max_length=128)
    severity: Literal["debug","info","warning","error","critical"] | None = None
    run_id: str | None = Field(default=None, max_length=128)
    checkpoint_generation: str | None = Field(default=None, max_length=128)
    batch_id: int | None = Field(default=None, ge=0)
    limit: int = Field(default=50, ge=1, le=200)
    cursor: str | None = Field(default=None, max_length=8192)

    @model_validator(mode="after")
    def window(self):
        for value in (self.from_, self.to):
            if value and (value.tzinfo is None or value.utcoffset() is None):
                raise ValueError("Timezone-aware window required")
        if self.from_ and self.to and not timedelta(0) < self.to-self.from_ <= timedelta(days=366):
            raise ValueError("Invalid window")
        return self

class EventView(BaseModel):
    event_id: str
    kind: str
    service: str
    severity: str
    observed_at: datetime
    run_id: str | None
    checkpoint_generation: str | None
    batch_id: int | None
    article_event_id: str | None = None
    article_revision_id: str | None = None
    message_preview: str

class SinkView(BaseModel):
    sink: str
    attempt: int
    status: str
    rows: int | None
    completed_at: datetime | None
    error_code: str | None

class BatchView(BaseModel):
    id: str
    checkpoint_generation: str
    batch_id: int
    status: str
    observed_at: datetime | None
    counters: dict[str, float | int]
    timing: dict[str, float | int]
    source_offsets: list[dict]
    sinks: list[SinkView]

class RunView(BaseModel):
    run_id: str
    source: str | None
    status: str
    observed_status: str
    state: str
    started_at: datetime | None
    finished_at: datetime | None
    last_activity_at: datetime | None
    last_heartbeat: datetime | None
    heartbeat_expired: bool | None
    counters: dict[str, float | int | dict[str, int]]
    expectations: dict[str, float | int]
    events: list[EventView] = Field(default_factory=list)

class MetricPoint(BaseModel):
    # Scrape identities and evidence clocks stay internal to the query and resource projection.
    _scrape_target: tuple[str | None, str | None] = PrivateAttr(default=(None, None))
    _observed_at: datetime | None = PrivateAttr(default=None)
    name: str
    labels: dict[str, str]
    timestamp: datetime
    value: float | None

class OperationalCoverage(BaseModel):
    status: Literal["unknown", "partial"]
    scope: Literal["operational_events", "collector_metrics"]
    detail: str

class Envelope(BaseModel):
    request_id: str
    as_of: datetime
    observed_at: datetime | None
    coverage: OperationalCoverage
    warnings: list[str]

class MetricObservation(BaseModel):
    """Internal collector read result; the HTTP boundary adds request metadata."""
    state: Literal["ok","stale","empty","unavailable","disconnected","insufficient-history"]
    observed_at: datetime | None = None
    reason: str | None = None
    series: list[MetricPoint] = Field(default_factory=list)

class MetricsView(MetricObservation, Envelope):
    observed_at: datetime | None

class EventPage(Envelope):
    items: list[EventView]
    next_cursor: str | None = None

class BatchPage(Envelope):
    refresh_required: bool
    watermark: str
    items: list[BatchView]
    next_cursor: str | None = None

class RunPage(Envelope):
    refresh_required: bool
    watermark: str
    items: list[RunView]
    next_cursor: str | None = None

class BatchDetail(Envelope):
    item: BatchView

class RunDetail(Envelope):
    item: RunView

class StageView(BaseModel):
    id: str
    state: str
    observed_at: datetime | None

class OverviewView(Envelope):
    incidents_available: bool = True
    failures: list[EventView]
    stages: list[StageView]
    metrics: MetricsView
    backlog: float | None = None
    analytics_lag: float | None = None
    comparison: ObservedComparison | None = None
    active_incidents: list["ActiveIncident"] = Field(default_factory=list)
    incidents_truncated: bool = False


class SourceDirectoryItem(BaseModel):
    source_id: str
    configured: bool
    latest_run: RunView | None

class SourceDirectory(Envelope):
    items: list[SourceDirectoryItem]
    truncated: bool

class ObservedComparison(BaseModel):
    from_: datetime = Field(alias='from')
    to: datetime
    prior_from: datetime
    current_receipts: int
    prior_receipts: int
    receipts_per_second: float
    prior_receipts_per_second: float
    last_successful_delivery: datetime | None
    comparison_state: str

class ActiveIncident(BaseModel):
    id: str
    state: str
    cause: str
