from datetime import UTC, datetime, timedelta

from app.alerts.state import Reading, State, transition
from app.schemas.alerts import RuleWrite

START = datetime(2026, 10, 19, 14, tzinfo=UTC)
RULE = RuleWrite.model_validate({
    "title": "Spark backlog", "signal": {"kind": "operational", "metric": "spark_backlog"},
    "direction": "above", "threshold": 100, "recovery_threshold": 80,
    "persistence_seconds": 60, "minimum_samples": 2, "no_data_policy": "hold",
})


def tick(state, seconds, value, *, samples=2, reason=None, rule=RULE):
    return transition(state, rule, Reading(value, samples, reason), START + timedelta(seconds=seconds))


def test_spikes_persistence_and_hysteresis():
    pending = tick(State(), 0, 110)
    assert pending.state.status == "pending"
    assert tick(pending.state, 30, 100).state.status == "normal"
    pending = tick(State(), 0, 110)
    pending = tick(pending.state, 30, 110)
    assert pending.event is None
    fired = tick(pending.state, 60, 110)
    assert fired.event == "fired"
    assert tick(fired.state, 90, 81).event is None
    assert tick(fired.state, 120, 80).event == "resolved"


def test_minimum_samples_and_missing_cannot_recover_or_complete_pending():
    pending = tick(State(), 0, 110)
    missing = tick(pending.state, 30, 110, samples=1)
    assert missing.state.status == "no_data"
    assert tick(missing.state, 60, 110).event is None
    assert tick(pending.state, 90, 110).event is None
    assert tick(State("firing"), 120, None, reason="collector_stale").state.status == "firing"
    assert tick(State("firing"), 120, 0, samples=1).event is None


def test_explicit_no_data_alert_does_not_use_idle_as_a_breach_or_recovery():
    rule = RULE.model_copy(update={"no_data_policy": "fire"})
    idle = tick(State(), 0, None, reason="expected_idle", rule=rule)
    assert idle.state.status == "no_data" and idle.state.since is None
    missing = tick(idle.state, 30, None, reason="retention_gap", rule=rule)
    missing = tick(missing.state, 60, None, reason="retention_gap", rule=rule)
    fired = tick(missing.state, 90, None, reason="retention_gap", rule=rule)
    assert fired.event == "fired" and fired.state.cause == "no_data"
    assert tick(fired.state, 120, None, reason="expected_idle", rule=rule).event is None
    assert tick(fired.state, 150, 20, rule=rule).event == "resolved"



def test_source_schedule_legacy_empty_local_half_open_and_strict_validation():
    import pytest
    from pydantic import ValidationError

    from app.alerts.evaluator import expected_at
    from app.schemas.alerts import SourceSchedule

    assert expected_at(SourceSchedule.model_validate({}), START)
    interval = {"weekday": 0, "start_minute": 600, "end_minute": 660}
    schedule = SourceSchedule.model_validate({"timezone": "America/New_York", "intervals": [interval]})
    assert expected_at(schedule, START)  # Monday 10:00 EDT
    assert not expected_at(schedule, START - timedelta(seconds=1))
    assert not expected_at(schedule, START + timedelta(hours=1))
    assert not expected_at(schedule.model_copy(update={"paused": True}), START)
    for invalid in (
        {"timezone": "Europe/Never"},
        {"paused": "false"},
        {"next_run_at": START.isoformat()},
        {"intervals": [{**interval, "weekday": "0"}]},
        {"intervals": [{**interval, "end_minute": 300}]},
        {"intervals": [interval, {**interval, "start_minute": 630}]},
    ):
        with pytest.raises(ValidationError):
            SourceSchedule.model_validate(invalid)


def test_skipped_cadence_resets_persistence():
    pending = tick(State(), 0, 110)
    missed = tick(pending.state, 60, 110)
    assert missed.event is None and missed.state.since == START + timedelta(seconds=60)


def test_redacted_notes_strip_credentials_in_supported_forms():
    from app.api.alerts import redact_note

    note = redact_note(
        "inspect outage\nauthorization: Bearer sentinel-auth\ncookie: session=sentinel-cookie; extra=sentinel-extra\n"
        "password='sentinel-pass' token=sentinel-token bearer sentinel-bearer https://alice:sentinel-url@example.test"
    )
    assert "inspect outage" in note
    assert "sentinel-" not in note
    assert "example.test" in note


async def assert_mock_delivery(monkeypatch):
    import json

    import httpx

    from app.alerts import delivery
    from app.config import AlertDestination

    calls = []
    client = httpx.AsyncClient

    def handle(request):
        calls.append(request)
        return httpx.Response(302, headers={"Location": "https://redirect.invalid/"})

    monkeypatch.setattr(delivery.httpx, "AsyncClient",
                        lambda **kw: client(transport=httpx.MockTransport(handle), **kw))
    dest = AlertDestination(url="https://fixture.invalid/alert", bearer_token="fixture-credential")
    assert await delivery.send(dest, "stable-fixture-key", "incident") == ("destination_rejected", False)
    request, = calls
    assert str(request.url) == "https://fixture.invalid/alert"
    assert request.headers["Idempotency-Key"] == "stable-fixture-key"
    assert request.headers["Authorization"] == "Bearer fixture-credential"
    assert json.loads(request.content) == {"type": "incident.fired", "incident_id": "incident"}


def test_outbound_http_rejects_redirects_and_uses_minimal_idempotent_body(monkeypatch):
    import asyncio

    asyncio.run(assert_mock_delivery(monkeypatch))
