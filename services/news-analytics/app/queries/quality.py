"""One bounded snapshot over the shared article relation and rule predicates."""

import asyncio
from datetime import datetime, timezone
from sqlalchemy import select, func, or_, false
from app.api.problems import Problem
from app.domain.quality import (
    RULE_TITLES,
    RECEIPT_RULES,
    HISTORY_RULES,
    eligible,
    quality_predicate,
)
from app.queries.articles import filtered_rows, dataset_state, set_query_timeout
from app.schemas.queries import ArticleFilters
from app.schemas.cohorts import QualityRuleCohort


async def query_quality(session, filters, settings):
    now = datetime.now(timezone.utc)
    window = filters.window(now)
    filters = ArticleFilters.model_validate(
        {**filters.model_dump(by_alias=True), "from": window[0], "to": window[1]}
    )
    await session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
    try:
        async with asyncio.timeout(settings.analytics_timeout_ms / 1000):
            await set_query_timeout(session, settings.analytics_timeout_ms)
            watermark, observed, coverage, warnings = await dataset_state(session)
            rows = filtered_rows(filters, window).subquery("quality_rows")
            total = await session.scalar(select(func.count()).select_from(rows))
            findings, predicates = [], []
            for rule, title in RULE_TITLES.items():
                unavailable = rule in RECEIPT_RULES and filters.grain != "receipt"
                reason = "Requires receipt grain" if unavailable else None
                count, denominator, drilldown = None, 0, None
                if not unavailable:
                    predicate = quality_predicate(rows, rule, filters.grain)
                    predicates.append(predicate)
                    denominator, count = (
                        await session.execute(
                            select(
                                func.count().filter(
                                    eligible(rows, rule, filters.grain)
                                ),
                                func.count().filter(predicate),
                            ).select_from(rows)
                        )
                    ).one()
                    cohort = list(filters.cohort)
                    added = QualityRuleCohort(kind="quality_rule", rule=rule, version=1)
                    if added not in cohort:
                        cohort.append(added)
                    try:
                        drilldown = ArticleFilters.model_validate(
                            {**filters.model_dump(by_alias=True), "cohort": cohort}
                        )
                    except ValueError:
                        reason = "Exact drilldown exceeds cohort bounds; simplify parent cohort"
                findings.append(
                    dict(
                        rule=rule,
                        title=title,
                        state="unavailable" if unavailable else "ok",
                        reason=reason,
                        sample_count=count,
                        eligible_count=denominator,
                        evidence_scope=(
                            "retained_history"
                            if rule in HISTORY_RULES
                            else "selected_row"
                        ),
                        eligible_scope=(
                            "physical_receipts"
                            if rule in RECEIPT_RULES
                            else (
                                "rows_with_inference"
                                if rule == "partial_enrichment"
                                else "rows_with_revision"
                            )
                        ),
                        drilldown=drilldown,
                    )
                )
            sources = (
                (
                    await session.execute(
                        select(
                            rows.c.source,
                            func.count().label("sample_count"),
                            func.count()
                            .filter(or_(*predicates) if predicates else false())
                            .label("flagged_count"),
                        )
                        .group_by(rows.c.source)
                        .order_by(func.count().desc(), rows.c.source)
                        .limit(101)
                    )
                )
                .mappings()
                .all()
            )
            return dict(
                filters=filters,
                rule_version=1,
                sample_count=total,
                findings=findings,
                sources=sources[:100],
                sources_truncated=len(sources) > 100,
                as_of=now,
                observed_at=observed,
                coverage={
                    **coverage,
                    "window": {
                        "from": window[0],
                        "to": window[1],
                        "time_basis": filters.time_basis,
                    },
                },
                warnings=warnings,
                watermark=watermark,
                watermark_scope="database",
            )
    except TimeoutError:
        raise Problem(
            503, "quality_timeout", "Quality query unavailable; narrow the window"
        ) from None
