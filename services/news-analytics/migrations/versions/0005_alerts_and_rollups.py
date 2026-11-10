"""Alert history, notification outbox and compatible rollup storage."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0005_alerts_and_rollups"
down_revision = "0004c_schedule_error"
branch_labels = None
depends_on = None

OLD_KINDS = "'export','report','crawl','replay','import','retention'"
NEW_KINDS = OLD_KINDS + ",'alert_evaluation','alert_delivery'"


def clock(name, *, nullable=False, default=None):
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable, server_default=default)


def timestamps():
    return [clock("created_at", default=sa.func.now()), clock("updated_at", default=sa.func.now())]


def link(name, target, *, nullable=False):
    return sa.Column(name, sa.Text(), sa.ForeignKey(target), nullable=nullable)


def document(name):
    return sa.Column(name, JSONB(none_as_null=True), nullable=False)


def page(table, *scope):
    op.create_index("ix_" + table + "_page", table, [*scope, sa.text("created_at DESC"), sa.text("id DESC")])


def upgrade():
    op.drop_constraint("ck_job_kind", "jobs", type_="check")
    op.create_check_constraint("ck_job_kind", "jobs", f"type IN ({NEW_KINDS})")

    op.create_table(
        "alert_rules",
        sa.Column("id", sa.Text(), primary_key=True),
        link("owner_id", "users.id"),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        document("spec"),
        sa.Column("schedule_error", sa.Text()),
        link("job_id", "jobs.id", nullable=True),
        clock("next_evaluation_at"),
        *timestamps(),
        sa.CheckConstraint("version > 0 AND jsonb_typeof(spec) = 'object'", name="ck_alert_rule_spec"),
        sa.CheckConstraint("schedule_error IN ('owner_unavailable', 'invalid_rule')", name="ck_alert_schedule_error"),
    )
    page("alert_rules")
    op.create_index("ix_alert_rule_due", "alert_rules", ["next_evaluation_at", "id"],
                    postgresql_where=sa.text("enabled AND schedule_error IS NULL"))

    op.create_table(
        "alert_evaluations",
        sa.Column("rule_id", sa.Text(), sa.ForeignKey("alert_rules.id"), primary_key=True),
        sa.Column("evaluated_at", sa.DateTime(timezone=True), primary_key=True),
        sa.Column("rule_version", sa.Integer(), nullable=False),
        clock("observed_at", nullable=True),
        sa.Column("result", sa.Text(), nullable=False),
        sa.Column("sample_count", sa.Integer(), nullable=False),
        sa.Column("coverage", sa.Text(), nullable=False),
        document("evaluation"),
        sa.CheckConstraint("rule_version > 0 AND sample_count >= 0", name="ck_alert_evaluation_sample"),
        sa.CheckConstraint("result IN ('normal','pending','firing','no_data','suppressed')", name="ck_alert_evaluation_result"),
    )

    op.create_table(
        "incidents",
        sa.Column("id", sa.Text(), primary_key=True),
        link("rule_id", "alert_rules.id"),
        sa.Column("rule_version", sa.Integer(), nullable=False),
        sa.Column("fingerprint", sa.Text(), nullable=False, unique=True),
        sa.Column("state", sa.Text(), nullable=False),
        sa.Column("cause", sa.Text(), nullable=False),
        document("trigger"),
        document("latest_evaluation"),
        clock("acknowledged_at", nullable=True),
        link("acknowledged_by", "users.id", nullable=True),
        clock("resolved_at", nullable=True),
        *timestamps(),
        sa.CheckConstraint("state IN ('firing','resolved') AND (state = 'resolved') = (resolved_at IS NOT NULL)",
                           name="ck_incident_state"),
        sa.CheckConstraint("(acknowledged_at IS NULL) = (acknowledged_by IS NULL)", name="ck_incident_ack"),
        sa.CheckConstraint("rule_version > 0 AND length(fingerprint) = 64 AND cause IN ('threshold','no_data')",
                           name="ck_incident_trigger"),
    )
    page("incidents")
    op.create_index("ix_incidents_rule_page", "incidents", ["rule_id", sa.text("created_at DESC"), sa.text("id DESC")])
    op.create_index("uq_incident_active_rule", "incidents", ["rule_id"], unique=True,
                    postgresql_where=sa.text("resolved_at IS NULL"))

    op.create_table(
        "incident_events",
        sa.Column("id", sa.Text(), primary_key=True),
        link("incident_id", "incidents.id"),
        link("actor_id", "users.id", nullable=True),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("note", sa.Text()),
        *timestamps(),
        sa.CheckConstraint("kind IN ('fired','resolved','acknowledged','note','notification','notification_suppressed')",
                           name="ck_incident_event_kind"),
        sa.CheckConstraint("(kind = 'note') = (note IS NOT NULL) AND length(note) <= 2000", name="ck_incident_event_note"),
    )
    page("incident_events", "incident_id")
    op.create_index("uq_incident_event_transition", "incident_events", ["incident_id", "kind"], unique=True,
                    postgresql_where=sa.text("kind <> 'note'"))

    op.create_table(
        "silences",
        sa.Column("id", sa.Text(), primary_key=True),
        link("rule_id", "alert_rules.id"),
        link("owner_id", "users.id"),
        sa.Column("reason", sa.Text(), nullable=False),
        clock("ends_at"),
        clock("revoked_at", nullable=True),
        *timestamps(),
        sa.CheckConstraint("ends_at > created_at AND length(reason) BETWEEN 1 AND 2000", name="ck_silence_range"),
    )
    page("silences")
    op.create_index("ix_silence_active_rule", "silences", ["rule_id", "ends_at"],
                    postgresql_where=sa.text("revoked_at IS NULL"))

    op.create_table(
        "notification_outbox",
        sa.Column("id", sa.Text(), primary_key=True),
        link("incident_id", "incidents.id"),
        sa.Column("destination", sa.Text(), nullable=False),
        sa.Column("idempotency_key", sa.Text(), nullable=False, unique=True),
        sa.Column("state", sa.Text(), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        clock("next_attempt_at", nullable=True),
        link("job_id", "jobs.id", nullable=True),
        sa.Column("error_code", sa.Text()),
        *timestamps(),
        sa.UniqueConstraint("incident_id", "destination", name="uq_notification_incident_destination"),
        sa.CheckConstraint("length(idempotency_key) = 64 AND attempts BETWEEN 0 AND 3", name="ck_notification_attempts"),
        sa.CheckConstraint("state IN ('pending','sent','failed','suppressed') AND (state = 'pending') = (next_attempt_at IS NOT NULL)",
                           name="ck_notification_state"),
    )
    page("notification_outbox", "incident_id")
    op.create_index("ix_notification_due", "notification_outbox", ["next_attempt_at", "id"],
                    postgresql_where=sa.text("state = 'pending'"))

    op.create_table(
        "analytics_rollups",
        sa.Column("definition_version", sa.Text(), primary_key=True),
        sa.Column("grain", sa.Text(), primary_key=True),
        sa.Column("time_basis", sa.Text(), primary_key=True),
        sa.Column("time_bucket", sa.DateTime(timezone=True), primary_key=True),
        sa.Column("dimension_key", sa.Text(), primary_key=True),
        # Empty string is the explicit unversioned cohort in this non-null key.
        sa.Column("model_version_id", sa.Text(), primary_key=True),
        clock("window_end"),
        document("counts"),
        document("sums"),
        document("coverage"),
        sa.Column("source_watermark", sa.Text(), nullable=False),
        *timestamps(),
        sa.CheckConstraint("grain IN ('latest_article','revision','receipt') AND time_basis IN ('scraped','published','received')",
                           name="ck_rollup_grain"),
        sa.CheckConstraint("window_end > time_bucket", name="ck_rollup_window"),
    )


def downgrade():
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM alert_rules)
                OR EXISTS (SELECT 1 FROM analytics_rollups)
                OR EXISTS (SELECT 1 FROM annotations WHERE target_type = 'incident')
                OR EXISTS (SELECT 1 FROM jobs WHERE type IN ('alert_evaluation','alert_delivery'))
            THEN
                RAISE EXCEPTION 'Downgrade would discard retained alert or rollup data';
            END IF;
        END $$;
    """)
    for table in ("analytics_rollups", "notification_outbox", "silences", "incident_events", "incidents",
                  "alert_evaluations", "alert_rules"):
        op.drop_table(table)
    op.drop_constraint("ck_job_kind", "jobs", type_="check")
    op.create_check_constraint("ck_job_kind", "jobs", f"type IN ({OLD_KINDS})")
