"""Frozen access/workspace schema. No references to later migration groups."""
from alembic import op
revision = '0002'
down_revision = '0001b_event_receipts'
branch_labels = None
depends_on = None
from sqlalchemy import (Table, Column, Text, Integer, Boolean, DateTime, ForeignKey,
                        ForeignKeyConstraint, UniqueConstraint, CheckConstraint, Index,
                        func, text)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy import MetaData
metadata = MetaData()


def times():
    return [Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
            Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())]


def json_object(name, *, nullable=False):
    return Column(name, JSONB, nullable=nullable, server_default=text("'{}'::jsonb"))


users = Table("users", metadata,
    Column("id", Text, primary_key=True), Column("subject", Text, unique=True, nullable=False),
    Column("email", Text, unique=True, nullable=False), Column("password_hash", Text),
    Column("role", Text, nullable=False), Column("disabled", Boolean, nullable=False, server_default=text("false")),
    Column("bootstrap_pending", Boolean, nullable=False, server_default=text("false")), *times(),
    CheckConstraint("role IN ('viewer','analyst','operator','admin')", name="ck_user_role"),
    CheckConstraint("email = lower(email) AND length(email) BETWEEN 3 AND 320", name="ck_user_email"))

sessions = Table("sessions", metadata,
    Column("token_hash", Text, primary_key=True), Column("user_id", Text, ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
    Column("csrf_hash", Text, nullable=False), Column("expires_at", DateTime(timezone=True), nullable=False), *times(),
    CheckConstraint("length(token_hash) = 64 AND length(csrf_hash) = 64", name="ck_session_hashes"))
Index("ix_session_user", sessions.c.user_id)
Index("ix_session_expiry", sessions.c.expires_at)

user_preferences = Table("user_preferences", metadata,
    Column("user_id", Text, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    Column("timezone", Text, nullable=False, server_default="UTC"),
    Column("theme", Text, nullable=False, server_default="system"), json_object("preferences"), *times(),
    CheckConstraint("theme IN ('system','light','dark')", name="ck_preference_theme"))

source_settings = Table("source_settings", metadata,
    Column("source_id", Text, primary_key=True), json_object("expected_schedule"),
    Column("freshness_threshold", Integer, nullable=False), json_object("crawl_limits"),
    Column("version", Integer, nullable=False, server_default="1"), *times(),
    CheckConstraint("freshness_threshold > 0 AND version > 0", name="ck_source_settings_limits"),
    CheckConstraint("jsonb_typeof(crawl_limits) = 'object'", name="ck_source_crawl_limits"))

integration_settings = Table("integration_settings", metadata,
    Column("id", Text, primary_key=True), Column("kind", Text, nullable=False),
    Column("enabled", Boolean, nullable=False, server_default=text("false")), json_object("public_config"),
    Column("secret_reference", Text), Column("version", Integer, nullable=False, server_default="1"), *times(),
    CheckConstraint("version > 0", name="ck_integration_version"))
notification_destinations = Table("notification_destinations", metadata,
    Column("id", Text, primary_key=True), Column("integration_id", Text, ForeignKey("integration_settings.id"), nullable=False),
    Column("allowlisted_endpoint", Text, nullable=False),
    Column("enabled", Boolean, nullable=False, server_default=text("false")), *times())

saved_views = Table("saved_views", metadata,
    Column("id", Text, primary_key=True), Column("owner_id", Text, ForeignKey("users.id"), nullable=False),
    Column("visibility", Text, nullable=False, server_default="private"), Column("title", Text, nullable=False),
    json_object("filter_spec"), Column("column_spec", JSONB, nullable=False, server_default=text("'[]'::jsonb")),
    Column("version", Integer, nullable=False, server_default="1"), *times(),
    CheckConstraint("visibility IN ('private','shared') AND version > 0", name="ck_saved_view_state"))
Index("ix_saved_view_owner", saved_views.c.owner_id)

dashboards = Table("dashboards", metadata,
    Column("id", Text, primary_key=True), Column("owner_id", Text, ForeignKey("users.id"), nullable=False),
    Column("visibility", Text, nullable=False, server_default="private"), Column("title", Text, nullable=False),
    Column("published_revision_id", Text), Column("version", Integer, nullable=False, server_default="1"), *times(),
    CheckConstraint("visibility IN ('private','shared') AND version > 0", name="ck_dashboard_state"),
    ForeignKeyConstraint(["id", "published_revision_id"], ["dashboard_revisions.dashboard_id", "dashboard_revisions.id"],
                         name="fk_dashboard_published_revision", use_alter=True))
Index("ix_dashboard_owner", dashboards.c.owner_id)
dashboard_revisions = Table("dashboard_revisions", metadata,
    Column("id", Text, primary_key=True), Column("dashboard_id", Text, ForeignKey("dashboards.id"), nullable=False),
    json_object("spec"), Column("created_by", Text, ForeignKey("users.id"), nullable=False), *times(),
    UniqueConstraint("dashboard_id", "id", name="uq_dashboard_revision_parent"))
annotations = Table("annotations", metadata,
    Column("id", Text, primary_key=True), Column("owner_id", Text, ForeignKey("users.id"), nullable=False),
    Column("target_type", Text, nullable=False), Column("target_id", Text, nullable=False),
    Column("time_range", JSONB), Column("body", Text, nullable=False), *times())
Index("ix_annotation_target", annotations.c.target_type, annotations.c.target_id)
audit_events = Table("audit_events", metadata,
    Column("id", Text, primary_key=True), Column("actor_id", Text, ForeignKey("users.id")),
    Column("action", Text, nullable=False), Column("target", Text, nullable=False), Column("reason", Text),
    Column("request_id", Text, nullable=False), Column("before_redacted", JSONB), Column("after_redacted", JSONB),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()))
Index("ix_audit_time", audit_events.c.created_at.desc(), audit_events.c.id.desc())


def upgrade():
    bind = op.get_bind()
    for table in metadata.sorted_tables:
        table.create(bind, checkfirst=False)
    op.create_foreign_key("fk_dashboard_published_revision", "dashboards", "dashboard_revisions",
                          ["id", "published_revision_id"], ["dashboard_id", "id"])


def downgrade():
    op.drop_constraint("fk_dashboard_published_revision", "dashboards", type_="foreignkey")
    for table in reversed(metadata.sorted_tables):
        table.drop(op.get_bind(), checkfirst=False)
