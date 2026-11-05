"""Closed, bounded manifest and typed model analytics responses."""
from datetime import datetime
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator
from app.schemas.queries import DatasetEnvelope, ArticleFilters

Id = Annotated[str, Field(min_length=1,max_length=256,pattern=r'^[A-Za-z0-9][A-Za-z0-9._:-]*$')]
Digest = Annotated[str,Field(pattern=r'^[0-9a-f]{64}$')]
Scalar = str | int | float | bool | None

class Closed(BaseModel):
    model_config=ConfigDict(extra='forbid',allow_inf_nan=False)

class TrainingManifest(Closed):
    schema_version: Literal[1]
    training_run_id: Id
    kind: Literal['topic','sentiment']
    artifact_sha256: Digest
    artifact_format: Literal['training_checkpoint']
    labels: list[Annotated[str,Field(min_length=1,max_length=128)]] = Field(min_length=1,max_length=100)
    dataset: dict[str, Scalar] = Field(max_length=20)
    parameters: dict[str, Scalar] = Field(max_length=50)
    metrics: dict[str, Annotated[float,Field(allow_inf_nan=False)]] = Field(max_length=50)
    series: list[dict[str, Annotated[float,Field(allow_inf_nan=False)]]] = Field(default_factory=list,max_length=500)
    completed_at: datetime

    @field_validator('labels')
    @classmethod
    def distinct_labels(cls,value):
        if len(set(value))!=len(value):raise ValueError('Duplicate labels')
        return value

    @field_validator('dataset','parameters','metrics')
    @classmethod
    def bounded_scalars(cls,value):
        if any(len(k)>128 or (isinstance(v,str) and len(v)>512) for k,v in value.items()):raise ValueError('Metadata field exceeds bounds')
        return value

    @field_validator('series')
    @classmethod
    def bounded_points(cls,value):
        if any(len(p)>10 or any(len(k)>128 for k in p) for p in value):raise ValueError('Series point exceeds bounds')
        return value

    @field_validator('completed_at')
    @classmethod
    def aware(cls,value):
        if value.tzinfo is None:raise ValueError('Completion timestamp requires timezone')
        return value

class ExportManifest(Closed):
    artifact_sha256: Digest
    training_run_id: Id
    training_artifact_sha256: Digest
    dataset_id: Id | None = None

class InventoryTraining(Closed):
    training_run_id: Id | None = None
    training_artifact_sha256: Digest | None = None
    dataset_id: Id | None = None

class InventoryEntry(Closed):
    model_name: Literal['topic','sentiment']
    loaded: bool
    model_version: Digest | None = None
    tokenizer_version: Digest | None = None
    config_version: Digest | None = None
    preprocessing_version: Digest | None = None
    artifact_format: Literal['onnx','onnx-int8'] | None = None
    training: InventoryTraining | None = None

class Inventory(Closed):
    models: list[InventoryEntry] = Field(max_length=20)

class ModelItem(BaseModel):
    id: str
    kind: str
    artifact_hash: str | None
    labels: list[str]
    version_state: Literal['known','unregistered','legacy_unknown']
    role: str
    source: str
    training_link_state: Literal['unknown','verified_export']
    training_run_id: str | None = None
    tokenizer_version: str | None = None
    config_version: str | None = None
    preprocessing_version: str | None = None

class ReviewSelection(Closed):
    review_id: Annotated[str,Field(min_length=1,max_length=128)]
    version: Annotated[int,Field(ge=1)]

class ReviewChoice(BaseModel):
    review_id: str
    version: int
    revision_id: str
    result_id: str | None
    label: str
    dimension: str
    reviewed_at: datetime

class ModelsResponse(DatasetEnvelope):
    items: list[ModelItem]
    truncated: bool

class ModelDetailResponse(DatasetEnvelope):
    item: ModelItem
    review_choices: list[ReviewChoice]
    reviews_truncated: bool

class TrainingRunItem(BaseModel):
    id: str
    model_version_id: str
    dataset: dict
    parameters: dict
    metrics: dict
    series: list[dict]
    provenance: dict

class TrainingRunsResponse(DatasetEnvelope):
    items: list[TrainingRunItem]
    truncated: bool

class ModelDriftDistribution(BaseModel):
    state: Literal['ok','unavailable']
    reason: str | None
    divergence: float | None
    sample_counts: list[int]
    minimum_samples: int
    smoothing_alpha: float
    logarithm_base: int
    current_counts: list[int] = []
    baseline_counts: list[int] = []

class DriftResponse(DatasetEnvelope):
    model_version_id: str
    kind: str
    filters: ArticleFilters
    baseline_filters: ArticleFilters
    comparison_policy: Literal['same_model_previous_equal_window']
    labels: list[str]
    bins: list[float]
    bin_boundaries: Literal['lower_inclusive_upper_exclusive_last_inclusive']
    category: ModelDriftDistribution
    confidence: ModelDriftDistribution
    current_rows: int
    baseline_rows: int
    excluded_labels: list[int]
    excluded_confidence: list[int]

class MatrixCell(BaseModel):
    actual: str
    predicted: str
    count: int

class EvaluationSample(BaseModel):
    review_id: str
    version: int
    revision_id: str
    result_id: str
    actual: str
    predicted: str
    sample_provenance: dict

class EvaluationResponse(DatasetEnvelope):
    model_version_id: str
    dimension: str
    selection: list[ReviewSelection]
    selection_policy: Literal['client_selected_no_probability_claim']
    evidence_policy: Literal['immutable_review_version_exact_prediction_context']
    sample_count: int
    accuracy: float | None
    matrix: list[MatrixCell]
    selected: list[EvaluationSample]
    excluded: list[dict]
