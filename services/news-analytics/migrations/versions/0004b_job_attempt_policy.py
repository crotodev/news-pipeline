"""Persist effective attempt policy without guessing historical handler safety."""
from alembic import op
import sqlalchemy as sa

revision = '0004b_job_attempt_policy'
down_revision = '0004_jobs_and_reports'
branch_labels = None
depends_on = None


def upgrade():
    # NULL means unknown for pre-upgrade executions. Enqueue policy cannot
    # prove which deployed handler actually issued their effects.
    op.add_column('job_attempts', sa.Column('retry_policy', sa.Text(), nullable=True))
    op.create_check_constraint('ck_job_attempt_retry_policy', 'job_attempts',
        "retry_policy IS NULL OR retry_policy IN ('safe_repeat','operator_only')")


def downgrade():
    op.drop_constraint('ck_job_attempt_retry_policy', 'job_attempts', type_='check')
    op.drop_column('job_attempts', 'retry_policy')
