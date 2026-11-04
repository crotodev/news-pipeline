"""Strict typed exact cohorts shared by table and analytics."""

import json
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class LabelCohort(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    kind: Literal["labels"]
    field: Literal["source", "category_label", "sentiment_label"]
    operator: Literal["in", "not_in"] = "in"
    values: list[str] = Field(default_factory=list, max_length=50)
    include_null: bool = False

    @field_validator("values")
    @classmethod
    def strings(cls, values):
        if any(not v or len(v) > 128 for v in values):
            raise ValueError("Cohort values require 1 to 128 characters")
        return sorted(set(values))


class ConfidenceCohort(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    kind: Literal["confidence"]
    field: Literal["sentiment_score", "category_score"]
    lower: float | None = Field(default=None, ge=0, le=1, allow_inf_nan=False)
    upper: float | None = Field(default=None, ge=0, le=1, allow_inf_nan=False)
    upper_inclusive: bool = False
    missing: bool = False

    @model_validator(mode="after")
    def interval(self):
        if self.missing:
            if self.lower is not None or self.upper is not None or self.upper_inclusive:
                raise ValueError("Missing cohort has no numeric bounds")
        elif self.lower is None or self.upper is None or self.lower >= self.upper:
            raise ValueError("Confidence cohort requires ordered half-open bounds")
        if self.upper_inclusive and self.upper != 1:
            raise ValueError("Only the final confidence bin includes 1")
        return self


class ModelVersionCohort(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    kind: Literal["model_version"]
    model_kind: Literal["sentiment", "topic"]
    version: str | None = Field(max_length=128, min_length=1)


QualityRuleId = Literal[
    "missing_publication",
    "invalid_timestamp",
    "invalid_confidence",
    "partial_enrichment",
    "cross_url_fingerprint",
    "same_url_revisions",
    "repeated_receipt",
    "quarantined_receipt",
]


class QualityRuleCohort(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    kind: Literal["quality_rule"]
    rule: QualityRuleId
    version: Literal[1]

    @field_validator("version", mode="before")
    @classmethod
    def strict_version(cls, value):
        if type(value) is not int:
            raise ValueError("Rule version must be an integer")
        return value


CohortPredicate = Annotated[
    LabelCohort | ConfidenceCohort | ModelVersionCohort | QualityRuleCohort,
    Field(discriminator="kind"),
]


def validate_cohort_size(values):
    if not isinstance(values, list):
        raise ValueError("Cohort must be a predicate list")
    payload = [v.model_dump() if isinstance(v, BaseModel) else v for v in values]
    if (
        len(
            json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode(
                "utf-8"
            )
        )
        > 4096
    ):
        raise ValueError("Cohort exceeds 4096 UTF8 bytes")
    return values
