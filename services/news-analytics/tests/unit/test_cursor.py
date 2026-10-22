"""Canonical query serialization and signed continuation tokens."""

from datetime import datetime, timedelta, timezone
import pytest


def test_query_modules_exist():
    assert __import__("importlib").util.find_spec("app.queries"), "typed article query package is missing"


def test_filters_are_canonical_bounded_and_strict():
    from app.schemas.queries import ArticleFilters
    from pydantic import ValidationError

    a = ArticleFilters(sources=["b", "a", "b"])
    b = ArticleFilters(sources=["a", "b"])
    assert a.canonical_json() == b.canonical_json()
    start, end = a.window(datetime(2026, 10, 22, tzinfo=timezone.utc))
    assert end - start == timedelta(days=7)
    for values in (
        {"grain": "sql"},
        {"operator": "drop"},
        {"sentiment_score_min": 2},
        {"category_score_min": 0.9, "category_score_max": 0.1},
        {"from": "2026-10-22T00:00:00Z", "to": "2026-10-21T00:00:00Z"},
        {"from": "2024-01-01T00:00:00Z", "to": "2026-10-21T00:00:00Z"},
        {"from": "2026-10-01T00:00:00"},
    ):
        with pytest.raises(ValidationError):
            ArticleFilters.model_validate(values)


def test_cursor_bound_to_filters_sort_expiry_watermark_and_window():
    from app.queries.cursors import CursorCodec, InvalidCursor

    codec = CursorCodec("s" * 40)
    token = codec.encode(
        filter_hash="abc",
        sort="-scraped_at",
        last=[None, "revision:x"],
        watermark="v1",
        window=["2026-10-01T00:00:00+00:00", "2026-10-08T00:00:00+00:00"],
        now=100,
    )
    state = codec.decode(token, filter_hash="abc", sort="-scraped_at", now=101)
    assert state["last"] == [None, "revision:x"] and state["watermark"] == "v1"
    for altered, digest, sort, now in (
        (token + "x", "abc", "-scraped_at", 101),
        (token, "wrong", "-scraped_at", 101),
        (token, "abc", "title", 101),
        (token, "abc", "-scraped_at", 1001),
        ("x" * 20000, "abc", "-scraped_at", 101),
    ):
        with pytest.raises(InvalidCursor):
            codec.decode(altered, filter_hash=digest, sort=sort, now=now)


def test_extreme_timestamp_windows_are_validation_errors():
    from app.schemas.queries import ArticleFilters
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        ArticleFilters.model_validate({"from": "0001-01-01T00:00:00+01:00"})
    filters = ArticleFilters.model_validate({"to": "0001-01-01T00:00:00Z"})
    with pytest.raises(ValueError):
        filters.window(datetime.now(timezone.utc))
