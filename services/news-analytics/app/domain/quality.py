"""Version 1 deterministic predicates, shared by summaries and exact cohorts.

History rules use all retained evidence; parent filters select output rows only.
No assertion is made about deleted or unseen history.
"""

from sqlalchemy import and_, or_, exists, select, literal
from app.models import articles as t

RULE_VERSION = 1
RULE_TITLES = {
    "missing_publication": "Missing publication date",
    "invalid_timestamp": "Malformed timestamps",
    "invalid_confidence": "Impossible confidence values",
    "partial_enrichment": "Partial enrichment",
    "cross_url_fingerprint": "Repeated fingerprint across URLs",
    "same_url_revisions": "Same URL revisions",
    "repeated_receipt": "Repeated physical receipts",
    "quarantined_receipt": "Quarantined required fields",
}
HISTORY_RULES = {"cross_url_fingerprint", "same_url_revisions", "repeated_receipt"}
RECEIPT_RULES = {"repeated_receipt", "quarantined_receipt"}


def eligible(rows, rule, grain):
    if rule in RECEIPT_RULES:
        return literal(grain == "receipt")
    if rule == "partial_enrichment":
        return rows.c.result_id.is_not(None)
    return rows.c.revision_id.is_not(None)


def quality_predicate(rows, rule, grain, version=1):
    """Only server-owned identifiers enter this builder; all values are bound."""
    if version != RULE_VERSION or rule not in RULE_TITLES:
        raise ValueError("Unsupported quality rule/version")
    if rule in RECEIPT_RULES and grain != "receipt":
        raise ValueError("Quality rule requires receipt grain")
    flags = rows.c.quality_flags
    if rule == "missing_publication":
        predicate = rows.c.published_at.is_(None)
    elif rule == "invalid_timestamp":
        predicate = or_(
            *(
                flags.contains([name])
                for name in (
                    "invalid_published_at",
                    "invalid_scraped_at",
                    "invalid_sentiment_inferred_at",
                    "invalid_category_inferred_at",
                    "invalid_llm_inferred_at",
                )
            )
        )
    elif rule == "invalid_confidence":
        predicate = or_(
            *(
                flags.contains([name])
                for name in ("invalid_sentiment_score", "invalid_category_score")
            )
        )
    elif rule == "partial_enrichment":
        predicate = or_(
            rows.c.sentiment_label.is_(None),
            rows.c.category_label.is_(None),
            rows.c.sentiment_score.is_(None),
            rows.c.category_score.is_(None),
            rows.c.has_error,
        )
    elif rule in {"cross_url_fingerprint", "same_url_revisions"}:
        current = t.article_revisions.alias("quality_current")
        other = t.article_revisions.alias("quality_history")
        relation = (
            and_(
                other.c.fingerprint == current.c.fingerprint,
                other.c.url_hash != current.c.url_hash,
                current.c.fingerprint != "",
            )
            if rule == "cross_url_fingerprint"
            else and_(
                other.c.url_hash == current.c.url_hash, other.c.id != current.c.id
            )
        )
        predicate = exists(
            select(1)
            .select_from(current.join(other, relation))
            .where(current.c.id == rows.c.revision_id)
        )
    elif rule == "repeated_receipt":
        current = t.ingest_receipts.alias("quality_receipt")
        other = t.ingest_receipts.alias("quality_receipt_history")
        predicate = exists(
            select(1)
            .select_from(
                current.join(
                    other,
                    and_(
                        other.c.payload_hash == current.c.payload_hash,
                        other.c.id != current.c.id,
                        other.c.origin.in_(["raw", "enriched", "import"]),
                    ),
                )
            )
            .where(current.c.id == rows.c.receipt_id)
        )
    else:
        predicate = rows.c.receipt_status == "quarantined"
    return and_(eligible(rows, rule, grain), predicate)
