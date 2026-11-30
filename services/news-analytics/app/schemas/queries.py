"""Stable, strict filters shared by article, analytical and asynchronous queries."""

import hashlib
from datetime import datetime, timedelta, timezone
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.domain.llm_analysis import LlmAnalysisDetail
from app.schemas.cohorts import CohortPredicate, validate_cohort_size

Grain = Literal["latest_article", "revision", "receipt"]
TimeBasis = Literal["scraped", "published", "received"]
SORT_FIELDS = ("scraped_at", "published_at", "received_at", "title", "source", "sentiment_score", "category_score")
SORTS = tuple(v for field in SORT_FIELDS for v in (field, "-" + field))


class ArticleFilters(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)
    from_: datetime | None = Field(default=None, alias="from")
    to: datetime | None = None
    time_basis: TimeBasis = "scraped"
    grain: Grain = "latest_article"
    sources: list[str] = Field(default_factory=list, max_length=100)
    category_labels: list[str] = Field(default_factory=list, max_length=100)
    sentiment_labels: list[str] = Field(default_factory=list, max_length=100)
    sentiment_score_min: float | None = Field(default=None, ge=0, le=1, allow_inf_nan=False)
    sentiment_score_max: float | None = Field(default=None, ge=0, le=1, allow_inf_nan=False)
    category_score_min: float | None = Field(default=None, ge=0, le=1, allow_inf_nan=False)
    category_score_max: float | None = Field(default=None, ge=0, le=1, allow_inf_nan=False)
    has_error: bool | None = None
    quality_flags: list[str] = Field(default_factory=list, max_length=100)
    model_version_ids: list[str] = Field(default_factory=list, max_length=100)
    q: str | None = Field(default=None, max_length=256)
    cohort: list[CohortPredicate] = Field(default_factory=list, max_length=8)

    @field_validator("cohort", mode="before")
    @classmethod
    def bounded_cohort(cls, values):
        return validate_cohort_size(values)

    @model_validator(mode="before")
    @classmethod
    def grain_defaults(cls, values):
        if isinstance(values, dict) and values.get("grain") == "receipt" and "time_basis" not in values:
            return {**values, "time_basis": "received"}
        return values

    @field_validator("from_", "to")
    @classmethod
    def aware(cls, value):
        if value is not None:
            if value.tzinfo is None or value.utcoffset() is None:
                raise ValueError("Timestamps require an explicit timezone")
            try:
                return value.astimezone(timezone.utc)
            except (OverflowError, ValueError):
                raise ValueError("Timestamp exceeds the supported UTC range") from None
        return value

    @field_validator("sources", "category_labels", "sentiment_labels", "quality_flags", "model_version_ids")
    @classmethod
    def canonical_list(cls, values):
        if any(not value or len(value) > 128 for value in values):
            raise ValueError("Filter values require 1 to 128 characters")
        return sorted(set(values))

    @field_validator("q")
    @classmethod
    def text_search(cls, value):
        return value.strip() or None if value is not None else None

    @model_validator(mode="after")
    def intervals(self):
        for field in ("sentiment_score", "category_score"):
            lower, upper = getattr(self, field + "_min"), getattr(self, field + "_max")
            if lower is not None and upper is not None and lower > upper:
                raise ValueError("Score interval must be ordered")
        if self.from_ is not None and self.to is not None:
            self.window(self.to)
        return self

    def window(self, as_of: datetime) -> tuple[datetime, datetime]:
        end = self.to or as_of
        try:
            start = self.from_ or end - timedelta(days=7)
        except OverflowError:
            raise ValueError("Time window exceeds the supported timestamp range") from None
        if start >= end or end - start > timedelta(days=366):
            raise ValueError("Time window requires 0 to 366 days")
        return start, end

    def canonical_json(self) -> str:
        return self.model_dump_json(by_alias=True)

    def filter_hash(self) -> str:
        return hashlib.sha256(self.canonical_json().encode()).hexdigest()


class ArticlePage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sort: str = "-scraped_at"
    limit: int = Field(default=50, ge=1, le=200)
    cursor: str | None = Field(default=None, max_length=8192)

    @field_validator("sort")
    @classmethod
    def allowed_sort(cls, value):
        if value not in SORTS:
            raise ValueError("Unsupported sort")
        return value


class ArticleItem(BaseModel):
    """List and history projection deliberately has no article text/payload field."""

    id: str
    revision_id: str | None
    url_hash: str | None
    observation_id: str | None
    receipt_id: str | None
    result_id: str | None
    title: str | None
    author: str | None
    summary: str | None
    url: str | None
    source: str | None
    published_at: datetime | None
    scraped_at: datetime | None
    received_at: datetime | None
    origin: Literal["raw", "enriched", "import"]
    sentiment_label: str | None
    sentiment_score: float | None
    category_label: str | None
    category_score: float | None
    model_version_ids: dict[str, str | None] | None
    has_error: bool
    transport: dict | None
    receipt_status: Literal["not_applicable", "linked", "unresolved", "quarantined"]
    attempt_outcome: Literal["success", "partial", "failed"] | None
    attempt_inferred_at: datetime | None
    result_selection: Literal["canonical_revision_result", "canonical_processing_result"]
    quality_flags: list[str]
    provenance: dict | None
    inference_provenance: dict | None


class ArticleDetailItem(ArticleItem):
    text: str | None
    llm_analysis: LlmAnalysisDetail


class DatasetCoverage(BaseModel):
    status: Literal["unknown", "complete", "incomplete"]
    partitions: list[dict]
    truncated: bool
    provenance: Literal["partial"]
    receipt_links: str
    window: dict | None = None
    imports: list[dict] = []
    imports_truncated: bool = False
    retention: dict = {}


class DatasetEnvelope(BaseModel):
    request_id: str
    as_of: datetime
    observed_at: datetime | None
    coverage: DatasetCoverage
    warnings: list[str]
    watermark: str
    watermark_scope: Literal["database"]


class ArticleCount(BaseModel):
    type: Literal["exact", "estimated", "unavailable"]
    value: int | None = Field(default=None, ge=0)


class ArticleListResponse(DatasetEnvelope):
    items: list[ArticleItem]
    next_cursor: str | None
    refresh_required: bool
    count: ArticleCount


class ArticleDetailResponse(DatasetEnvelope):
    item: ArticleDetailItem
