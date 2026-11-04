"""Authenticated quality summaries and deliberately structure-only quarantine."""

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from app.api.articles import parse_query, QuerySpec
from app.api.analytics import dataset_session
from app.api.problems import Problem
from app.auth.permissions import require_permission
from app.db import get_session
from app.models.articles import quarantine_records
from app.queries.quality import query_quality
from app.schemas.quality import QualityResponse, QuarantineResponse

router = APIRouter(
    prefix="/api/v1/quality", dependencies=[Depends(require_permission("read"))]
)


@router.get("", response_model=QualityResponse)
async def quality(
    request: Request,
    spec: QuerySpec = Depends(parse_query),
    session=Depends(dataset_session),
):
    return {
        "request_id": request.state.request_id,
        **await query_quality(session, spec.filters, request.app.state.settings),
    }


@router.get("/quarantine/{id}", response_model=QuarantineResponse)
async def quarantine(id: str, request: Request, session=Depends(get_session)):
    if not id.startswith("receipt:"):
        raise Problem(404, "quarantine_missing", "Quarantined receipt was not found")
    row = (
        (
            await session.execute(
                select(
                    quarantine_records.c.reason,
                    quarantine_records.c.payload_hash,
                    quarantine_records.c.retry_status,
                ).where(quarantine_records.c.receipt_id == id[8:])
            )
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise Problem(404, "quarantine_missing", "Quarantined receipt was not found")
    # Never expose stored raw preview values or attacker-controlled field names.
    return {
        "request_id": request.state.request_id,
        "item": {
            "id": id,
            **row,
            "preview": '{"payload":"[REDACTED: quarantined input]"}',
            "preview_policy": "structure_only_v1",
        },
    }
