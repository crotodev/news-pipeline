"""Public administration contracts. Internal configuration and credentials stay private."""
from datetime import datetime
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator, field_serializer
from app.config import AlertName, RetentionDays
from app.schemas.alerts import SourceSchedule
from app.schemas.dashboard import WorkspacePage

Role = Literal["viewer", "analyst", "operator", "admin"]
Reason = Annotated[str, Field(min_length=1, max_length=160, pattern=r"^[\w][\w .,'()/-]*$")]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)


class Preferences(Input):
    timezone: str = Field(default="UTC", min_length=1, max_length=100)
    theme: Literal["system", "light", "dark"] = "system"
    density: Literal["comfortable", "compact"] = "comfortable"

    @field_validator("timezone")
    @classmethod
    def timezone_name(cls, value):
        return SourceSchedule(timezone=value).timezone


class ThemeChange(Input):
    theme: Literal["system", "light", "dark"]


class SourceWrite(Input):
    version: int = Field(ge=0)
    expected_schedule: SourceSchedule
    freshness_threshold: int = Field(ge=1, le=31536000)
    reason: Reason


class SourceSetting(BaseModel):
    source_id: str
    version: int
    expected_schedule: SourceSchedule | None
    freshness_threshold: int | None


class SourceSettings(BaseModel):
    request_id: str
    items: list[SourceSetting]


class IntegrationStatus(BaseModel):
    request_id: str
    alert_destinations: list[AlertName]
    crawl_workers: list[AlertName]
    import_catalog: list[AlertName]
    artifact_storage_configured: bool
    prometheus_configured: bool


class UserSetting(BaseModel):
    id: str
    email: str
    role: Role
    disabled: bool
    bootstrap_pending: bool


class UserList(WorkspacePage):
    items: list[UserSetting]


class AccountAccess(Input):
    role: Role
    disabled: bool


class UserChange(AccountAccess):
    observed: AccountAccess
    reason: Reason


class UserCreate(Input):
    email: str = Field(min_length=3, max_length=320, pattern=r"^[^\s@]+@[^\s@]+$")
    initial_password: SecretStr = Field(min_length=12, max_length=256)
    role: Role
    reason: Reason


class RetentionWrite(Input):
    version: int = Field(ge=0)
    raw_payload_days: RetentionDays | None
    artifacts: bool
    reason: Reason


class PolicyView(BaseModel):
    raw_payload: Literal["enabled", "disabled"]
    raw_payload_days: RetentionDays | None
    artifacts: Literal["enabled", "disabled"]
    article_detail: Literal["blocked_unaggregated_queries"]
    operational_events: Literal["blocked_explanatory_evidence"]
    retained: str
    aggregate_definition: str
    aggregate_semantics: Literal["snapshot"]
    aggregate_grains: list[Literal["receipt", "revision"]]
    aggregate_time_basis: Literal["received"]
    aggregate_dimensions: list[str]
    live_dashboard_substitution: Literal[False]
    replay_after_payload_expiry: Literal["unavailable"]
    chunk_rows: int = Field(ge=1, le=500)


class PolicyResponse(BaseModel):
    request_id: str
    policy: PolicyView
    source: Literal["startup", "administrator"]
    version: int
    minimum_raw_payload_days: RetentionDays | None
    artifact_expiry_permitted: bool


class CatalogItem(BaseModel):
    id: AlertName
    format: Literal["legacy", "committed"]
    kind: Literal["raw", "enriched"]


class Catalog(BaseModel):
    request_id: str
    items: list[CatalogItem] = Field(max_length=200)


class HistoryScope(BaseModel):
    scope: Literal["catalog_files", "retained_database_count_snapshots"]
    complete: Literal[False]


class HistoryBase(BaseModel):
    request_id: str
    as_of: datetime
    observed_at: datetime | None
    coverage: HistoryScope
    warnings: list[str]
    next_cursor: str | None


class ImportClock(BaseModel):
    catalog_id: str | None = None
    earliest: datetime | None = None
    latest: datetime | None = None
    complete_through: datetime | None = None
    complete_through_scope: str | None = None
    certification: str | None = None
    received_at: datetime | None = None
    rows_total: int | None = None
    quarantined: int | None = None
    missing_clocks: bool | None = None
    partial: bool
    error_code: str | None = None


    @field_serializer("earliest", "latest", "complete_through", "received_at", when_used="json-unless-none")
    def clock_string(self, value):
        # Keep the pre-existing numeric UTC offset representation on the wire.
        return value.isoformat()


class Manifest(BaseModel):
    id: str
    path_id: str
    file_hash: str
    row_cursor: int
    status: str
    updated_at: datetime
    coverage: ImportClock


class ImportHistory(HistoryBase):
    items: list[Manifest] = Field(max_length=200)


class SnapshotCoverage(BaseModel):
    semantics: Literal["snapshot"]
    as_of: datetime
    observed_at: datetime | None
    complete_through: datetime
    complete_through_scope: str
    expiry_cutoff: datetime
    detail_rows: str
    article_bodies: str
    raw_payload: str
    filters: str
    dimensions: str
    model_cohort: str
    late_observations: str
    source_coverage: str
    parity_verified: bool


class CountSnapshot(BaseModel):
    definition_version: str
    grain: Literal["receipt", "revision"]
    time_basis: Literal["received"]
    time_bucket: datetime
    window_end: datetime
    dimension_key: str
    model_version_id: str
    counts: dict[Literal["article_count"], int]
    sums: dict[str, float]
    coverage: SnapshotCoverage
    source_watermark: str
    created_at: datetime
    updated_at: datetime


class SnapshotHistory(HistoryBase):
    items: list[CountSnapshot] = Field(max_length=200)
