"""Administrator-only audit history with stable scoped keyset pagination."""
from datetime import datetime
from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel
from sqlalchemy import select
from app.api.reports import PageCursor, PageLimit
from app.auth.audit import redact
from app.auth.permissions import require_permission
from app.db import get_session
from app.models.access import audit_events
from app.repositories.workspace import WorkspaceRepository
from app.schemas.dashboard import WorkspacePage

router = APIRouter(prefix="/api/v1")


class AuditItem(BaseModel):
    id: str
    created_at: datetime
    actor_id: str | None
    action: str
    target: str
    reason: str | None
    request_id: str
    before_redacted: dict | None
    after_redacted: dict | None


class AuditPage(WorkspacePage):
    items: list[AuditItem]


@router.get("/audit", response_model=AuditPage)
async def audit_page(request: Request, actor_id: str | None=Query(None, min_length=1, max_length=128),
                     action: str | None=Query(None, min_length=1, max_length=128),
                     target: str | None=Query(None, min_length=1, max_length=512),
                     limit: PageLimit=50, cursor: PageCursor=None,
                     actor=Depends(require_permission("admin")), session=Depends(get_session)):
    filters = {"actor_id": actor_id, "action": action, "target": target}
    query = select(audit_events, audit_events.c.created_at.label("updated_at"))
    for name, value in filters.items():
        if value is not None:
            query = query.where(audit_events.c[name] == value)
    repo = WorkspaceRepository(session, actor, request.state.request_id, request.app.state.settings)
    page = await repo.page(query, audit_events, limit, cursor, {"kind": "audit", **filters})
    for row in page["items"]:
        for field in ("before_redacted", "after_redacted"):
            row[field] = redact(row[field])
    return {"request_id": request.state.request_id, **page}
