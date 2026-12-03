"""Persist one-time OIDC transactions and preserve local session provenance."""
from alembic import op
import sqlalchemy as sa

revision = "0008_oidc_auth"
down_revision = "0007_history_retention"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("oidc_role_cap", sa.Text()))
    op.add_column("users", sa.Column("oidc_mapped_role", sa.Text()))
    op.create_check_constraint("ck_oidc_mapped_role", "users", "oidc_mapped_role IN ('viewer','analyst','operator','admin')")
    op.create_check_constraint("ck_oidc_role_cap", "users", "oidc_role_cap IN ('viewer','analyst','operator','admin')")
    op.add_column("sessions", sa.Column("auth_method", sa.Text(), nullable=False, server_default="local"))
    op.create_check_constraint("ck_session_method", "sessions", "auth_method IN ('local','oidc','emergency')")
    op.create_table("oidc_flows", sa.Column("state_hash", sa.Text(), primary_key=True),
                    sa.Column("browser_hash", sa.Text(), nullable=False), sa.Column("return_to", sa.Text(), nullable=False),
                    sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_oidc_flow_expiry", "oidc_flows", ["expires_at"])


def downgrade():
    # Hold the lock through DDL so an administrator cannot add a cap after this check.
    op.execute("LOCK TABLE users IN ACCESS EXCLUSIVE MODE")
    op.execute("""DO $$ BEGIN
        IF EXISTS (SELECT 1 FROM users WHERE oidc_role_cap IS NOT NULL) THEN
            RAISE EXCEPTION 'Explicit OIDC role caps prevent downgrade';
        END IF;
    END $$""")
    # Older runtimes cannot enforce OIDC or emergency session policy.
    op.execute("DELETE FROM sessions WHERE auth_method <> 'local'")
    op.drop_table("oidc_flows")
    op.drop_column("sessions", "auth_method")
    op.drop_column("users", "oidc_role_cap")
    op.drop_column("users", "oidc_mapped_role")
