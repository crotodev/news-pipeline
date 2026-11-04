"""Typed quality diagnostics and bounded review provenance."""

from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator
from app.schemas.queries import ArticleFilters, DatasetEnvelope
from app.schemas.cohorts import QualityRuleId


class QualityFinding(BaseModel):
    rule: QualityRuleId
    title: str
    version: Literal[1] = 1
    state: Literal["ok", "unavailable"]
    reason: str | None = None
    sample_count: int | None
    eligible_count: int
    evidence_scope: Literal["selected_row", "retained_history"]
    eligible_scope: str
    drilldown: ArticleFilters | None


class QualitySource(BaseModel):
    source: str | None
    sample_count: int
    flagged_count: int


class QualityResponse(DatasetEnvelope):
    filters: ArticleFilters
    rule_version: Literal[1] = 1
    sample_count: int
    findings: list[QualityFinding]
    sources: list[QualitySource]
    sources_truncated: bool


class QuarantineItem(BaseModel):
    id: str
    reason: str
    payload_hash: str
    preview: str
    preview_policy: Literal["structure_only_v1"] = "structure_only_v1"
    retry_status: str


class QuarantineResponse(BaseModel):
    request_id: str
    item: QuarantineItem


class ReviewSample(BaseModel):
    model_config = ConfigDict(extra="forbid")
    filters: ArticleFilters
    watermark: str = Field(min_length=1, max_length=128)
    rule_version: Literal[1]

    @field_validator("rule_version", mode="before")
    @classmethod
    def strict_version(cls, v):
        if type(v) is not int:
            raise ValueError("Rule version must be an integer")
        return v


class ReviewEvidence(BaseModel):
    """Required exact context returned by the displayed article detail."""

    model_config = ConfigDict(extra="forbid", strict=True)
    revision_id: str = Field(min_length=1, max_length=128)
    result_id: str | None = Field(min_length=1, max_length=128)
    model_version_ids: dict[str, str | None] | None = Field(max_length=20)


class ReviewWrite(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    article_id: str = Field(min_length=1, max_length=256)
    review_id: str | None = Field(default=None, min_length=1, max_length=128)
    dimension: Literal["sentiment", "category"]
    label: str = Field(min_length=1, max_length=128)
    model_version_id: str | None = Field(default=None, min_length=1, max_length=128)
    expected_version: int = Field(ge=0, le=2_147_483_646)
    sample: ReviewSample
    expected_evidence: ReviewEvidence

    @field_validator("label")
    @classmethod
    def nonblank(cls, value):
        if not value.strip():
            raise ValueError("Label must not be blank")
        return value.strip()


class ReviewItem(BaseModel):
    id: str
    revision_id: str
    model_version_id: str | None
    reviewer_id: str
    dimension: str
    label: str
    reviewed_at: datetime
    version: int
    sample_provenance: dict


class ReviewResponse(BaseModel):
    request_id: str
    item: ReviewItem


class ReviewHistoryResponse(BaseModel):
    request_id: str
    items: list[ReviewItem]
    history: list[ReviewItem]
    history_truncated: bool
