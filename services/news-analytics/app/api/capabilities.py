"""Implemented article query capabilities; unavailable integrations stay explicit."""

from fastapi import APIRouter, Depends, Request
from app.auth.permissions import Principal, ROLE_PERMISSIONS, require_permission
from app.schemas.queries import ArticleFilters, SORTS

router = APIRouter(prefix="/api/v1")


@router.get("/capabilities")
async def capabilities(request: Request, principal: Principal = Depends(require_permission("read"))):
    settings = request.app.state.settings
    return dict(
        request_id=request.state.request_id,
        auth_mode=settings.auth_mode,
        permissions=list(ROLE_PERMISSIONS[principal.role]),
        integrations=[],
        llm_analysis="retained_article_detail",
        managed_crawls_configured=bool(settings.crawl_workers),
        supported_fields=["from" if field == "from_" else field for field in ArticleFilters.model_fields],
        article_grains=["latest_article", "revision", "receipt"],
        article_sorts=list(SORTS),
        page_default=settings.page_default,
        page_max=settings.page_max,
        default_window_days=7,
        max_window_days=366,
        receipt_default_time_basis="received",
        cursor_ttl_seconds=settings.cursor_ttl_seconds,
        count_types=["unavailable"],
        provenance="partial",
        watermark_scope="database",
        unavailable_features=["prometheus", "model_registry", "operational_events", "oidc_login"] + ([] if settings.artifact_root else ["exports", "reports"]) + ([] if settings.crawl_workers else ["managed_crawls"]),
        export_limits={"rows":settings.export_max_rows,"bytes":settings.export_max_bytes,"execution_ms":settings.export_timeout_ms,
                       "queue_wait_seconds":settings.export_queue_timeout_seconds,"retention_days":settings.retention_artifact_days},
    )
