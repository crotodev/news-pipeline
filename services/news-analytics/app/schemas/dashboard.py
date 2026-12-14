"""Closed, versioned workspace documents shared with the composer."""
import re
from datetime import datetime, timedelta
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from app.schemas.queries import ArticleFilters
from app.schemas.analytics import AnalyticsQuery

class StrictModel(BaseModel):
    model_config = ConfigDict(extra='forbid', populate_by_name=True)

class SavedArticleFilters(ArticleFilters):
    sort: Literal['scraped_at','-scraped_at','published_at','-published_at','received_at','-received_at','title','-title','source','-source','sentiment_score','-sentiment_score','category_score','-category_score'] = '-scraped_at'
    limit: int = Field(default=50, ge=1, le=200)

ColumnId = Literal['title','source','scraped_at','published_at','received_at','sentiment_score','category_score','id']
class ColumnPreference(StrictModel):
    id: ColumnId
    visible: bool = True
    width: int = Field(default=170, ge=110, le=650)

class ViewWrite(StrictModel):
    title: str = Field(min_length=1,max_length=120)
    visibility: Literal['private','shared'] = 'private'
    filter_spec: SavedArticleFilters = Field(default_factory=SavedArticleFilters)
    column_spec: list[ColumnPreference] = Field(default_factory=list,max_length=8)
    @field_validator('title')
    @classmethod
    def title_text(cls,value):
        if not value.strip(): raise ValueError('Title requires visible text')
        return value.strip()
    @field_validator('column_spec')
    @classmethod
    def columns(cls,value):
        if len({c.id for c in value}) != len(value): raise ValueError('Duplicate column')
        if value and not any(c.id=='title' and c.visible for c in value): raise ValueError('Title column must remain visible')
        return value

class WidgetLayout(StrictModel):
    x: int = Field(default=0,ge=0,le=11)
    y: int = Field(default=0,ge=0,le=119)
    width: int = Field(default=6,ge=1,le=12)
    height: int = Field(default=4,ge=2,le=12)
    @model_validator(mode='after')
    def fits(self):
        if self.x+self.width>12 or self.y+self.height>120: raise ValueError('Widget exceeds the 12 by 120 grid')
        return self

class WidgetConfig(StrictModel):
    chart: Literal['bar','line','stacked_bar','time_heatmap','table','metric'] = 'bar'
    show_table: bool = True
    drilldown: Literal['exact_when_supported'] = 'exact_when_supported'

class DashboardWidget(StrictModel):
    id: str = Field(min_length=1,max_length=64,pattern=r'^[a-zA-Z0-9_-]+$')
    schema_version: Literal[1] = 1
    kind: Literal['chart'] = 'chart'
    title: str = Field(min_length=1,max_length=120)
    query_schema_version: Literal[1] = 1
    query: AnalyticsQuery
    layout: WidgetLayout = Field(default_factory=WidgetLayout)
    config: WidgetConfig = Field(default_factory=WidgetConfig)
    @model_validator(mode='after')
    def compatible(self):
        if self.config.chart in ('line','time_heatmap') and self.query.dimension!='time': raise ValueError('Line charts require time grouping')
        if self.config.chart=='metric' and (self.query.dimension!='none' or self.query.metric not in {'count','error_proportion','sentiment_proportion','category_proportion','field_completeness'}): raise ValueError('Metric cards require a scalar metric')
        return self

class DashboardDocument(StrictModel):
    schema_version: Literal[1] = 1
    time_semantics: Literal['fixed_utc_intervals_display_timezone_only'] = 'fixed_utc_intervals_display_timezone_only'
    widgets: list[DashboardWidget] = Field(default_factory=list,max_length=24)
    @field_validator('widgets')
    @classmethod
    def unique_widgets(cls,value):
        if len({w.id for w in value}) != len(value): raise ValueError('Widget IDs must be unique')
        return value

class DashboardWrite(StrictModel):
    title: str = Field(min_length=1,max_length=120)
    visibility: Literal['private','shared'] = 'private'
    document: DashboardDocument
    _title = field_validator('title')(ViewWrite.title_text.__func__)

class AnnotationWindow(StrictModel):
    from_: datetime = Field(alias='from')
    to: datetime
    _aware = field_validator('from_','to')(ArticleFilters.aware.__func__)
    @model_validator(mode='after')
    def bounded(self):
        if not self.from_ < self.to or self.to-self.from_ > timedelta(days=366): raise ValueError('Annotation window requires 0 to 366 days')
        return self

class AnnotationWrite(StrictModel):
    target_type: Literal['article','run','time_window','incident']
    target_id: str = Field(min_length=1,max_length=256)
    time_range: AnnotationWindow | None = None
    body: str = Field(min_length=1,max_length=4000)
    @model_validator(mode='after')
    def target(self):
        if not self.body.strip(): raise ValueError('Annotation requires plain text')
        if self.target_type=='incident' and not re.fullmatch(r'[0-9a-f]{32}', self.target_id):
            raise ValueError('Incident annotations require an incident ID')
        if self.target_type=='time_window':
            if self.time_range is None or self.target_id!='window': raise ValueError('Time window requires explicit bounds and window identity')
        elif self.time_range is not None: raise ValueError('Only time-window annotations accept a time range')
        return self

class WorkspaceItem(StrictModel):
    id: str
    owner_id: str
    version: int
    created_at: datetime
    updated_at: datetime
class ViewItem(ViewWrite,WorkspaceItem): pass
class DashboardItem(DashboardWrite,WorkspaceItem):
    draft_revision_id: str
    published_revision_id: str | None
    document_state: Literal['draft','published']
class AnnotationItem(AnnotationWrite,WorkspaceItem): pass
class RevisionItem(StrictModel):
    id: str
    dashboard_id: str
    created_by: str
    created_at: datetime
    version: int
    document: DashboardDocument
    is_current_published: bool
class ViewResponse(StrictModel):
    request_id: str
    item: ViewItem
class WorkspacePage(StrictModel):
    request_id: str
    has_more: bool
    next_cursor: str | None
    refresh_required: bool
    watermark: str
    watermark_scope: Literal['database'] = 'database'
    as_of: datetime
    observed_at: datetime | None
    warnings: list[str]
class ViewList(WorkspacePage):
    request_id: str
    items: list[ViewItem]
    has_more: bool
class DashboardResponse(StrictModel):
    request_id: str
    item: DashboardItem
class DashboardList(WorkspacePage):
    request_id: str
    items: list[DashboardItem]
    has_more: bool
class AnnotationResponse(StrictModel):
    request_id: str
    item: AnnotationItem
class AnnotationList(WorkspacePage):
    request_id: str
    items: list[AnnotationItem]
    has_more: bool
class RevisionList(WorkspacePage):
    request_id: str
    items: list[RevisionItem]
    has_more: bool
class DeleteResponse(StrictModel):
    request_id: str
    deleted: Literal[True] = True
