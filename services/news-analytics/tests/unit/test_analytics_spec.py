"""Strict allowlists and bounded analytical specifications."""
import pytest
from pydantic import ValidationError


@pytest.mark.parametrize("change", [
    {"metric": "count; drop table users"}, {"dimension": "text"}, {"operator": "sql"},
    {"field":"title"}, {"label":"positive"},
    {"top_n": 51}, {"bins": 21}, {"timezone": "Mars/Olympus"}, {"bucket": "minute"},
    {"metric": "confidence_histogram", "operator": "count"},
    {"metric": "field_completeness", "field": "text"},
    {"metric": "sentiment_proportion"}, {"filters": {"grain": "physical_attempt"}},
    {"filters": {"from": "2026-01-01T00:00:00Z", "to": "2027-02-01T00:00:00Z"}},
])
def test_invalid_specs(change):
    from app.schemas.analytics import AnalyticsQuery
    with pytest.raises(ValidationError):
        AnalyticsQuery.model_validate({"metric": "count", **change})


def test_defaults_and_catalog_are_typed():
    from app.schemas.analytics import AnalyticsQuery, AnalyticsCatalog
    from app.queries.catalog import catalog
    query = AnalyticsQuery(metric="count")
    assert query.operator == "count" and query.top_n == 10
    assert AnalyticsCatalog.model_validate(catalog()).metrics


def test_prior_window_overflow_is_validation_error():
    from app.schemas.analytics import AnalyticsQuery
    with pytest.raises(ValidationError):
        AnalyticsQuery.model_validate({"metric": "count", "comparison": "previous_period", "filters": {
            "from": "0001-01-01T00:00:00Z", "to": "0001-01-02T00:00:00Z"}})

@pytest.mark.parametrize("cohort", [
    {}, None, [[{"kind":"labels"}]], [{"kind":"sql","expression":"1=1"}],
    [{"kind":"labels","field":"text","values":["x"]}],
    [{"kind":"labels","field":"source","operator":"contains","values":["x"]}],
    [{"kind":"labels","field":"source","values":["x"],"sql":"drop"}],
    [{"kind":"labels","field":"source","values":["x"]*51}],
    [{"kind":"confidence","field":"sentiment_score","lower":.5,"upper":.5}],
    [{"kind":"confidence","field":"sentiment_score","lower":0,"upper":.5,"upper_inclusive":True}],
    [{"kind":"model_version","model_kind":"any.path","version":"v1"}],
    [{"kind":"labels","field":"source","include_null":"true"}],
    [{"kind":"labels","field":"source","values":[str(i)+"é"*100 for i in range(30)]}],
    [{"kind":"labels","field":"source"}]*9,
])
def test_strict_shared_cohort(cohort):
    from app.schemas.queries import ArticleFilters
    with pytest.raises(ValidationError): ArticleFilters(cohort=cohort)

@pytest.mark.parametrize("filters,zone", [
    ({"from":"0001-01-01T00:00:00Z","to":"0001-01-02T00:00:00Z"},"America/New_York"),
    ({"from":"9999-12-31T00:00:00Z","to":"9999-12-31T23:00:00Z"},"UTC"),
])
def test_display_or_bucket_timestamp_overflow_is_typed_validation(filters,zone):
    from app.schemas.analytics import AnalyticsQuery
    with pytest.raises(ValidationError):
        AnalyticsQuery(metric="count",dimension="time",timezone=zone,filters=filters)
