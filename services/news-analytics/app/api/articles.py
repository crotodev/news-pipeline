"""Authenticated article search and bounded detail, revisions and receipt lineage."""

import json
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, Request
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, ValidationError, ConfigDict
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.problems import Problem
from app.auth.permissions import require_permission
from app.db import get_session
from app.schemas.queries import ArticleFilters, ArticlePage, ArticleListResponse, ArticleDetailResponse
from app.queries.articles import query_articles, article_detail, dataset_state
from app.queries.cursors import CursorCodec, InvalidCursor

router = APIRouter(prefix="/api/v1/articles", dependencies=[Depends(require_permission("read"))])
LIST_FILTERS = {"sources", "category_labels", "sentiment_labels", "quality_flags", "model_version_ids"}


class QuerySpec(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)
    filters: ArticleFilters
    page: ArticlePage


async def parse_query(request: Request) -> QuerySpec:
    values = {}
    if len(request.url.query) > 16384:
        raise Problem(422, "query_limit", "Query specification is too large")
    for key in request.query_params:
        field = key[:-2] if key.endswith("[]") else key
        if key.endswith("[]") and field not in LIST_FILTERS:
            raise Problem(422, "validation", "Array syntax is unavailable for a scalar query field")
        all_values = request.query_params.getlist(key)
        if field in values or (field not in LIST_FILTERS and len(all_values) != 1):
            raise Problem(422, "validation", "Repeated scalar query field")
        if field in LIST_FILTERS:
            values[field] = all_values
        else:
            values[field] = all_values[0]
    page_values = {key: values.pop(key) for key in ("limit", "sort", "cursor") if key in values}
    page_values.setdefault("limit", request.app.state.settings.page_default)
    try:
        if "cohort" in values:
            if len(values["cohort"].encode("utf-8")) > 4096:
                raise ValueError("Cohort exceeds byte limit")
            try:
                values["cohort"] = json.loads(values["cohort"])
            except RecursionError:
                raise Problem(422, "validation", "Cohort JSON is too deeply nested") from None
        filters = ArticleFilters.model_validate(values)
        filters.window(datetime.now(timezone.utc))
        page = ArticlePage.model_validate(page_values)
        if page.limit > request.app.state.settings.page_max:
            raise ValueError("Page limit exceeds configured maximum")
        return QuerySpec(filters=filters, page=page)
    except ValidationError as error:
        raise RequestValidationError(error.errors()) from None
    except ValueError:
        raise Problem(422, "query_window", "Query window or page limit is invalid") from None


def codec(request):
    settings = request.app.state.settings
    return CursorCodec(settings.session_secret.get_secret_value(), settings.cursor_ttl_seconds)


async def run_query(request, session, spec, *, scope=None):
    try:
        result = await query_articles(
            session, spec.filters, spec.page, codec(request), request.app.state.settings, scope=scope
        )
    except InvalidCursor:
        raise Problem(422, "invalid_cursor", "Cursor is invalid, expired or belongs to a different query") from None
    return {"request_id": request.state.request_id, **result}


@router.get("", response_model=ArticleListResponse)
async def articles(
    request: Request, spec: QuerySpec = Depends(parse_query), session: AsyncSession = Depends(get_session)
):
    return await run_query(request, session, spec)


@router.get("/{id}", response_model=ArticleDetailResponse)
async def detail(id: str, request: Request, session: AsyncSession = Depends(get_session)):
    item = await article_detail(session, id, request.app.state.settings)
    if item is None:
        raise Problem(404, "article_missing", "Article row was not found")
    watermark, observed, coverage, warnings = await dataset_state(session)
    return dict(
        request_id=request.state.request_id,
        item=item,
        as_of=datetime.now(timezone.utc),
        observed_at=observed,
        watermark=watermark,
        watermark_scope="database",
        coverage=coverage,
        warnings=warnings,
    )


async def history(id, request, session, spec, grain):
    # Link lookup is bounded and only the detail endpoint serializes body text.
    item = await article_detail(session, id, request.app.state.settings, body=False)
    if item is None:
        raise Problem(404, "article_missing", "Article row was not found")
    values = spec.filters.model_dump(by_alias=True)
    values["grain"] = grain
    if "time_basis" not in request.query_params:
        values["time_basis"] = "received" if grain == "receipt" else "scraped"
    filters = ArticleFilters.model_validate(values)
    if item["url_hash"] is None:
        scope = ("id", id)  # An unresolved receipt can still describe its own transport lineage.
    else:
        scope = ("url_hash", item["url_hash"])
    return await run_query(request, session, QuerySpec(filters=filters, page=spec.page), scope=scope)


@router.get("/{id}/lineage", response_model=ArticleListResponse)
async def lineage(
    id: str, request: Request, spec: QuerySpec = Depends(parse_query), session: AsyncSession = Depends(get_session)
):
    return await history(id, request, session, spec, "receipt")


@router.get("/{id}/revisions", response_model=ArticleListResponse)
async def revisions(
    id: str, request: Request, spec: QuerySpec = Depends(parse_query), session: AsyncSession = Depends(get_session)
):
    return await history(id, request, session, spec, "revision")
