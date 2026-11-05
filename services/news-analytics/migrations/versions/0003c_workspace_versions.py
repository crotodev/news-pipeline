"""Add CAS versions to existing private annotation objects."""
from alembic import op
import sqlalchemy as sa
revision = '0003c_workspace_versions'
down_revision = '0003b_topic_identity'
branch_labels = None
depends_on = None

def upgrade():
    op.add_column('annotations', sa.Column('version',sa.Integer(),nullable=False,server_default='1'))
    op.create_check_constraint('ck_annotation_version','annotations','version > 0')

def downgrade():
    op.drop_constraint('ck_annotation_version','annotations',type_='check')
    op.drop_column('annotations','version')
