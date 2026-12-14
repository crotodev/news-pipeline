"""Typed bounded analytics catalog, request and result interfaces."""
from datetime import datetime, timedelta, timezone
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator, model_validator
from app.schemas.queries import ArticleFilters, DatasetEnvelope, DatasetCoverage
Metric = Literal['count', 'error_proportion', 'sentiment_proportion', 'category_proportion', 'field_completeness', 'latency_distribution', 'publication_delay', 'confidence_histogram', 'lexical_terms']
Dimension = Literal['none', 'source', 'category', 'sentiment', 'time']
Operator = Literal['count', 'proportion', 'distribution', 'histogram', 'frequency']
FieldName = Literal['title', 'author', 'summary', 'source', 'published_at', 'scraped_at', 'sentiment_label', 'sentiment_score', 'category_label', 'category_score']
OPERATORS = {'count': 'count', 'error_proportion': 'proportion', 'sentiment_proportion': 'proportion', 'category_proportion': 'proportion', 'field_completeness': 'proportion', 'latency_distribution': 'distribution', 'publication_delay': 'distribution', 'confidence_histogram': 'histogram', 'lexical_terms': 'frequency'}


class TimeBucketing(BaseModel):
    alignment: Literal["UTC"] = "UTC"
    timezone_role: Literal["display_labels_only"] = "display_labels_only"
    hour_seconds: Literal[3600] = 3600
    day_seconds: Literal[86400] = 86400
    boundaries: Literal["lower_inclusive_upper_exclusive"] = "lower_inclusive_upper_exclusive"
    definition: str = "Fixed UTC intervals; a day is 24 hours, not a local calendar day."
    empty_buckets: Literal["omitted"] = "omitted"


class AnalyticsQuery(BaseModel):
    model_config = ConfigDict(extra='forbid')
    metric: Metric
    operator: Operator | None = None
    filters: ArticleFilters = Field(default_factory=ArticleFilters)
    dimension: Dimension = 'none'
    field: FieldName | None = None
    label: str | None = Field(default=None, min_length=1, max_length=128)
    top_n: int = Field(default=10, ge=1, le=50)
    bins: int = Field(default=10, ge=2, le=20)
    bucket: Literal['hour', 'day'] = 'day'
    timezone: str = Field(default='UTC', max_length=100)
    comparison: Literal['none', 'previous_period'] = 'none'

    @field_validator('timezone')
    @classmethod
    def zone(cls, value):
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError('Unsupported timezone') from None
        return value

    @model_validator(mode='after')
    def compatible(self, info: ValidationInfo):
        if self.field is not None and self.metric not in {'field_completeness', 'confidence_histogram'}:
            raise ValueError('This metric does not accept a field')
        if self.label is not None and self.metric not in {'sentiment_proportion', 'category_proportion'}:
            raise ValueError('This metric does not accept a label')
        expected = OPERATORS[self.metric]
        if self.operator is None:
            self.operator = expected
        if self.operator != expected:
            raise ValueError('Metric/operator combination is unsupported')
        if self.metric in {'sentiment_proportion', 'category_proportion'} and self.label is None:
            raise ValueError('Label proportion requires a label')
        if self.metric == 'field_completeness' and self.field is None:
            raise ValueError('Completeness requires a field')
        if self.metric == 'confidence_histogram' and self.field not in {'sentiment_score', 'category_score'}:
            raise ValueError('Confidence requires a model score field')
        if self.metric in {'confidence_histogram', 'lexical_terms'} and self.dimension != 'none':
            raise ValueError('This metric uses its own dimension')
        needed = 2 if self.metric == 'confidence_histogram' else int(self.dimension in {'source', 'category', 'sentiment'})
        if len(self.filters.cohort) + needed > 8:
            raise ValueError('No cohort capacity for exact drilldown')
        as_of = (info.context or {}).get('analytics_as_of')
        self.windows(as_of if as_of is not None else datetime.now(timezone.utc))
        return self

    def windows(self, now):
        current = self.filters.window(now)
        if self.dimension == 'time' and self.bucket == 'hour' and (current[1] - current[0] > timedelta(hours=399)):
            raise ValueError('Hourly grouping allows at most 399 hours')
        result = [('current', current)]
        if self.comparison == 'previous_period':
            try:
                prior = (current[0] - (current[1] - current[0]), current[0])
            except OverflowError:
                raise ValueError('Prior period exceeds timestamp range') from None
            result.append(('prior', prior))
        if self.dimension == "time":
            try:
                zone = ZoneInfo(self.timezone)
                for _, (start, end) in result:
                    start.astimezone(zone)
                    end.astimezone(zone)
                    floor = end.replace(minute=0, second=0, microsecond=0)
                    if self.bucket == "day":
                        floor = floor.replace(hour=0)
                    floor + timedelta(hours=1 if self.bucket == "hour" else 24)
            except (OverflowError, ValueError):
                raise ValueError("Time bucket exceeds the supported timestamp range") from None
        return result

class Distribution(BaseModel):
    min: float | None
    p50: float | None
    p95: float | None
    max: float | None

class AnalyticsPoint(BaseModel):
    key: str | None
    bucket_start: datetime | None = None
    bucket_end: datetime | None = None
    value: float | None
    state: Literal['ok', 'insufficient_data']
    sample_count: int
    eligible_count: int
    numerator: int | None = None
    distribution: Distribution | None = None
    model_version_ids: dict[str, str | None] | None = None
    bin_lower: float | None = None
    bin_upper: float | None = None
    bin_upper_inclusive: bool = False
    is_other: bool = False
    drilldown: ArticleFilters | None = None
    drilldown_supported: bool = True

class AnalyticsPeriod(BaseModel):
    period: Literal['current', 'prior']
    from_: datetime = Field(alias='from')
    to: datetime
    state: Literal['ok', 'insufficient_data', 'insufficient_history']
    sample_count: int
    eligible_count: int
    points: list[AnalyticsPoint]
    coverage: DatasetCoverage

class Comparison(BaseModel):
    state: Literal['ok', 'insufficient_history', 'zero_denominator', 'unsupported']
    absolute_change: float | None = None
    relative_change: float | None = None

class LexicalPolicy(BaseModel):
    label: Literal['lexical terms'] = 'lexical terms'
    version: Literal['title-ascii-v1'] = 'title-ascii-v1'
    fields: list[str] = ['title']
    token_pattern: str = '[a-z]{2,32}'
    stopwords: list[str]
    counting: Literal['distinct_grain_rows_containing_term'] = 'distinct_grain_rows_containing_term'
    max_title_characters: int = 512
    max_rows: int = 10000
    case_policy: Literal['ASCII lowercase; non-ASCII letters are separators'] = 'ASCII lowercase; non-ASCII letters are separators'

class AnalyticsResponse(DatasetEnvelope):
    time_bucketing: TimeBucketing = Field(default_factory=TimeBucketing)
    spec: AnalyticsQuery
    periods: list[AnalyticsPeriod]
    comparison: Comparison | None = None
    selected_model_versions: list[str]
    selected_model_versions_complete: Literal[True] = True
    execution: Literal['direct'] = 'direct'
    lexical_policy: LexicalPolicy | None = None

class MetricDefinition(BaseModel):
    id: Metric
    operator: Operator
    dimensions: list[Dimension]
    unit: str
    denominator: str
    fields: list[FieldName] = []
    requires_label: bool = False
    drilldown_supported: bool = True

class AnalyticsLimits(BaseModel):
    max_window_days: int = 366
    max_top_n: int = 50
    max_bins: int = 20
    max_time_buckets: int = 400
    max_model_versions: int = 100
    max_confidence_cohorts: int = 20
    max_cohort_predicates: int = 8
    max_cohort_bytes: int = 4096
    max_cohort_values: int = 50
    lexical_max_rows: int = 10000

class AnalyticsCatalog(BaseModel):
    time_bucketing: TimeBucketing = Field(default_factory=TimeBucketing)
    metrics: list[MetricDefinition]
    limits: AnalyticsLimits = Field(default_factory=AnalyticsLimits)
    grains: list[str] = ['latest_article', 'revision', 'receipt']
    confidence_semantics: str = 'Model output confidence, never accuracy; separate selected model-kind/version cohorts.'
    lexical_policy: LexicalPolicy

class CatalogResponse(AnalyticsCatalog):
    request_id: str
