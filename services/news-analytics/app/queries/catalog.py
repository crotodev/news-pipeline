"""Static metric/operator/dimension allowlist for chart and dashboard clients."""
from app.schemas.analytics import (
    AnalyticsCatalog, MetricDefinition, LexicalPolicy, OPERATORS,
)

STOPWORDS = sorted(
    "a an and are as at be by for from has have in is it of on or that the this "
    "to was were will with".split()
)
LEXICAL_POLICY = LexicalPolicy(stopwords=STOPWORDS)
COMPLETENESS_FIELDS = [
    "title", "author", "summary", "source", "published_at", "scraped_at",
    "sentiment_label", "sentiment_score", "category_label", "category_score",
]


def catalog():
    denominators = {
        "count": "All rows at the requested grain, after shared filters.",
        "error_proportion": "All rows; numerator has_error=true.",
        "sentiment_proportion": "Rows with a non-null sentiment label; numerator matches label.",
        "category_proportion": "Rows with a non-null category label; numerator matches label.",
        "field_completeness": "All rows; numerator field is non-null and nonempty for text.",
        "publication_delay": "Rows with both publication and scrape timestamps and nonnegative publication-to-scrape seconds. Missing or reversed pairs excluded from the valid-pair denominator.",
        "latency_distribution": (
            "Rows with known received and inferred timestamps (actual attempt for "
            "enriched receipts, otherwise selected result) and nonnegative elapsed seconds."
        ),
        "confidence_histogram": (
            "Per selected sentiment/topic model version; missing scores explicit; "
            "bins lower-inclusive upper-exclusive except final 1."
        ),
        "lexical_terms": (
            "Distinct filtered grain rows containing each lexical title term; "
            "terms overlap and are not semantic topics."
        ),
    }
    metrics = []
    for name, operator in OPERATORS.items():
        own_dimension = name in {"confidence_histogram", "lexical_terms"}
        fields = []
        if name == "confidence_histogram":
            fields = ["sentiment_score", "category_score"]
        elif name == "field_completeness":
            fields = COMPLETENESS_FIELDS
        unit = "proportion" if operator == "proportion" else "rows"
        if name in {"latency_distribution", "publication_delay"}:
            unit = "seconds"
        metrics.append(MetricDefinition(
            id=name,
            operator=operator,
            dimensions=["none"] if own_dimension else ["none", "source", "category", "sentiment", "time"],
            unit=unit,
            denominator=denominators[name],
            fields=fields,
            requires_label=name in {"sentiment_proportion", "category_proportion"},
            drilldown_supported=name != "lexical_terms",
        ))
    return AnalyticsCatalog(metrics=metrics, lexical_policy=LEXICAL_POLICY).model_dump()
