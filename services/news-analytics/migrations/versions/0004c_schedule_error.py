"""Persist redacted schedule failures alongside the paused occurrence."""
from alembic import op
import sqlalchemy as sa

revision = '0004c_schedule_error'
down_revision = '0004b_job_attempt_policy'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('schedules', sa.Column('error_code', sa.Text(), nullable=True))
    op.create_check_constraint('ck_schedule_error_paused', 'schedules', 'error_code IS NULL OR paused')


def downgrade():
    op.drop_constraint('ck_schedule_error_paused', 'schedules', type_='check')
    op.drop_column('schedules', 'error_code')
