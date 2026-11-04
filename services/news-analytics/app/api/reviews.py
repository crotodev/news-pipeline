"""Session-owned review CAS, append-only history and audit in one transaction."""

from datetime import datetime, timezone
from uuid import uuid4
from fastapi import APIRouter, Depends, Request, Query
from sqlalchemy import select, update, insert
from app.api.problems import Problem, ProblemBody
from app.auth.permissions import require_permission, Principal
from app.db import get_session
from app.models.operations import review_labels, review_label_history, model_versions
from app.models.access import audit_events
from app.queries.articles import filtered_rows, set_query_timeout
from app.schemas.quality import ReviewWrite, ReviewResponse, ReviewHistoryResponse

router = APIRouter(prefix="/api/v1/reviews")


@router.get(
    "",
    response_model=ReviewHistoryResponse,
    dependencies=[Depends(require_permission("read"))],
)
async def history(
    request: Request,
    revision_id: str = Query(min_length=1, max_length=128),
    session=Depends(get_session),
):
    current = (
        (
            await session.execute(
                select(review_labels)
                .where(review_labels.c.revision_id == revision_id)
                .order_by(review_labels.c.reviewed_at.desc(), review_labels.c.id)
                .limit(101)
            )
        )
        .mappings()
        .all()
    )
    rows = (
        (
            await session.execute(
                select(review_label_history)
                .where(review_label_history.c.revision_id == revision_id)
                .order_by(
                    review_label_history.c.reviewed_at.desc(),
                    review_label_history.c.version.desc(),
                    review_label_history.c.review_label_id,
                )
                .limit(101)
            )
        )
        .mappings()
        .all()
    )
    return {
        "request_id": request.state.request_id,
        "items": current[:100],
        "history": [{**r, "id": r["review_label_id"]} for r in rows[:100]],
        "history_truncated": len(rows) > 100 or len(current) > 100,
    }


@router.post("", response_model=ReviewResponse, responses={409: {"model": ProblemBody}})
async def write(
    spec: ReviewWrite,
    request: Request,
    principal: Principal = Depends(require_permission("analyze")),
    session=Depends(get_session),
):
    if len(spec.sample.model_dump_json(by_alias=True).encode()) > 16384:
        raise Problem(
            422, "sample_limit", "Review sample provenance exceeds its bounded size"
        )
    if spec.dimension == "sentiment" and spec.label not in {
        "negative",
        "neutral",
        "positive",
    }:
        raise Problem(422, "review_label", "Unsupported sentiment label")
    now = datetime.now(timezone.utc)
    filters = spec.sample.filters
    window = filters.window(now)
    if filters.from_ is None or filters.to is None:
        raise Problem(
            422, "review_sample", "Review requires the exact resolved sample window"
        )
    await set_query_timeout(session, request.app.state.settings.analytics_timeout_ms)
    rows = filtered_rows(filters, window).subquery("review_sample")
    row = (
        (await session.execute(select(rows).where(rows.c.id == spec.article_id)))
        .mappings()
        .one_or_none()
    )
    if row is None or row["revision_id"] is None:
        raise Problem(
            404, "review_article", "Article is unavailable in the selected sample"
        )
    expected = spec.expected_evidence
    if (
        row["revision_id"] != expected.revision_id
        or row["result_id"] != expected.result_id
        or row["model_version_ids"] != expected.model_version_ids
    ):
        raise Problem(
            409,
            "review_evidence_changed",
            "Displayed article or prediction changed; reload evidence before labeling",
        )
    model_kind = "topic" if spec.dimension == "category" else "sentiment"
    versions = row["model_version_ids"] or {}
    actual_model = versions.get(model_kind)
    if spec.model_version_id is not None and spec.model_version_id != actual_model:
        raise Problem(
            422, "review_model", "Model version does not match the selected prediction"
        )
    model = (
        (
            await session.execute(
                select(model_versions).where(model_versions.c.id == actual_model)
            )
        )
        .mappings()
        .one_or_none()
        if actual_model
        else None
    )
    selected_model = actual_model if model is not None else None
    if spec.model_version_id is not None and model is None:
        raise Problem(422, "review_model", "Model context is unavailable")
    if model is not None:
        if model["kind"] not in {model_kind, spec.dimension}:
            raise Problem(422, "review_model", "Model context is unavailable")
        if model["labels"] and spec.label not in model["labels"]:
            raise Problem(
                422, "review_label", "Label is unavailable for the selected model"
            )
    provenance = {
        **spec.sample.model_dump(mode="json", by_alias=True),
        "article_id": spec.article_id,
        "revision_id": row["revision_id"],
        "result_id": row["result_id"],
        "model_version_ids": versions,
        "validated_at": now.isoformat(),
        "evidence_scope": "retained_at_review_time",
        "selection_policy": "client_selected_no_probability_claim",
        "filter_membership": "verified_at_review_time",
        "watermark_status": "client_reported_not_verified",
        "displayed_evidence": expected.model_dump(),
        "displayed_evidence_status": "matched_at_review_time",
    }
    current = None
    if spec.review_id:
        current = (
            (
                await session.execute(
                    select(review_labels).where(review_labels.c.id == spec.review_id)
                )
            )
            .mappings()
            .one_or_none()
        )
        if current is None:
            raise Problem(404, "review_missing", "Review was not found")
        if (
            current["revision_id"] != row["revision_id"]
            or current["dimension"] != spec.dimension
            or current["model_version_id"] != selected_model
            or (
                current["model_version_id"]
                or (current["sample_provenance"].get("model_version_ids") or {}).get(
                    model_kind
                )
            )
            != actual_model
        ):
            raise Problem(
                422, "review_context", "Review identity and model context cannot change"
            )
    elif spec.expected_version != 0:
        raise Problem(422, "review_version", "New review requires version zero")
    review_id = spec.review_id or uuid4().hex
    version = spec.expected_version + 1
    values = dict(
        revision_id=row["revision_id"],
        model_version_id=selected_model,
        reviewer_id=principal.id,
        dimension=spec.dimension,
        label=spec.label,
        reviewed_at=now,
        version=version,
        sample_provenance=provenance,
    )
    if current is None:
        await session.execute(insert(review_labels).values(id=review_id, **values))
    else:
        updated = await session.execute(
            update(review_labels)
            .where(
                review_labels.c.id == review_id,
                review_labels.c.version == spec.expected_version,
            )
            .values(**values, updated_at=now)
            .returning(review_labels.c.id)
        )
        if updated.scalar_one_or_none() is None:
            raise Problem(
                409,
                "review_conflict",
                "Review changed; reload its current version before saving",
            )
    await session.execute(
        insert(review_label_history).values(review_label_id=review_id, **values)
    )
    await session.execute(
        insert(audit_events).values(
            id=uuid4().hex,
            actor_id=principal.id,
            action="review.update" if current else "review.create",
            target=review_id,
            request_id=request.state.request_id,
            before_redacted={"version": current["version"]} if current else None,
            after_redacted={"version": version, "dimension": spec.dimension},
        )
    )
    await session.commit()
    return {"request_id": request.state.request_id, "item": {"id": review_id, **values}}
