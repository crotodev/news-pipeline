"""Database mappings for alerts. Alembic owns physical constraints and indexes."""

from sqlalchemy import Boolean, Column, DateTime, Integer, Table, Text
from sqlalchemy.dialects.postgresql import JSONB

from app.models.articles import metadata, timestamps


def time(name, **kwargs):
    return Column(name, DateTime(timezone=True), **kwargs)


alert_rules = Table(
    "alert_rules", metadata,
    Column("id", Text, primary_key=True), Column("owner_id", Text), Column("version", Integer),
    Column("enabled", Boolean), Column("spec", JSONB), Column("schedule_error", Text), Column("job_id", Text),
    time("next_evaluation_at"), *timestamps(),
)

alert_evaluations = Table(
    "alert_evaluations", metadata, Column("rule_id", Text, primary_key=True),
    time("evaluated_at", primary_key=True), Column("rule_version", Integer),
    time("observed_at"), Column("result", Text), Column("sample_count", Integer),
    Column("coverage", Text), Column("evaluation", JSONB),
)

incidents = Table(
    "incidents", metadata, Column("id", Text, primary_key=True), Column("rule_id", Text),
    Column("rule_version", Integer), Column("fingerprint", Text), Column("state", Text),
    Column("cause", Text), Column("trigger", JSONB), Column("latest_evaluation", JSONB),
    time("acknowledged_at"), Column("acknowledged_by", Text), time("resolved_at"), *timestamps(),
)

incident_events = Table(
    "incident_events", metadata, Column("id", Text, primary_key=True), Column("incident_id", Text),
    Column("actor_id", Text), Column("kind", Text), Column("note", Text), *timestamps(),
)

silences = Table(
    "silences", metadata, Column("id", Text, primary_key=True), Column("rule_id", Text),
    Column("owner_id", Text), Column("reason", Text), time("ends_at"), time("revoked_at"), *timestamps(),
)

notification_outbox = Table(
    "notification_outbox", metadata, Column("id", Text, primary_key=True), Column("incident_id", Text),
    Column("destination", Text), Column("idempotency_key", Text), Column("state", Text),
    Column("attempts", Integer), time("next_attempt_at"), Column("job_id", Text),
    Column("error_code", Text), *timestamps(),
)
