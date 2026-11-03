"""Authenticated bounded analytics endpoints with shared unsafe-request CSRF."""
from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession
from app.auth.permissions import Principal, require_permission
from app.db import get_session
from app.schemas.analytics import AnalyticsQuery, AnalyticsResponse, CatalogResponse
from app.queries.catalog import catalog
from app.queries.aggregates import query_analytics
read_permission = require_permission('read')
router = APIRouter(prefix='/api/v1/analytics', dependencies=[Depends(read_permission)])

async def dataset_session(
    request: Request,
    principal: Principal = Depends(read_permission),
    auth_session: AsyncSession = Depends(get_session),
):
    # Permission and unsafe-request CSRF checks have completed. current_user only
    # SELECTs into a frozen Principal, so release its read transaction before
    # acquiring the independent repeatable-read dataset connection. Otherwise a
    # panel wave can hold every pool connection while each waits for a second.
    await auth_session.rollback()
    async with request.app.state.session_factory() as session:
        yield session

@router.get('/catalog', response_model=CatalogResponse)

async def get_catalog(request: Request):
    return {'request_id': request.state.request_id, **catalog()}

@router.post('/query', response_model=AnalyticsResponse)

async def query(spec: AnalyticsQuery, request: Request, session: AsyncSession=Depends(dataset_session)):
    return {'request_id': request.state.request_id, **await query_analytics(session, spec, request.app.state.settings)}
