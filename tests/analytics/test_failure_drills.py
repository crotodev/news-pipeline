"""Packaged test prerequisites shared by the release and recovery drills."""
from pathlib import Path


def test_standalone_spark_suite_uses_the_canonical_identity_vectors():
    root = Path(__file__).resolve().parents[2]
    assert (root / "services/news-streamer/tests/identity-vectors.json").read_bytes() == (
        root / "contracts/analytics/v1/identity-vectors.json").read_bytes()


def test_standalone_scraper_suite_uses_the_canonical_event_schema():
    root = Path(__file__).resolve().parents[2]
    assert (root / "services/news-scraper/tests/event.schema.json").read_bytes() == (
        root / "contracts/analytics/v1/event.schema.json").read_bytes()
