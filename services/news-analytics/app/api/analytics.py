"""Authenticated bounded analytics endpoints with shared unsafe-request CSRF."""
from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession
from app.auth.permissions import require_permission
from app.schemas.analytics import AnalyticsQuery, AnalyticsResponse, CatalogResponse
from app.queries.catalog import catalog
from app.queries.aggregates import query_analytics
router = APIRouter(prefix='/api/v1/analytics', dependencies=[Depends(require_permission('read'))])

async def dataset_session(request: Request):
    async with request.app.state.session_factory() as session:
        yield session

@router.get('/catalog', response_model=CatalogResponse)

async def get_catalog(request: Request):
    return {'request_id': request.state.request_id, **catalog()}

@router.post('/query', response_model=AnalyticsResponse)

async def query(spec: AnalyticsQuery, request: Request, session: AsyncSession=Depends(dataset_session)):
    return {'request_id': request.state.request_id, **await query_analytics(session, spec, request.app.state.settings)}
