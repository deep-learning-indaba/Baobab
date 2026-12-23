"""Add form.test_mode and form_response.is_test.

Revision ID: c4e8a1f69d37
Revises: b3d7e91a5c28
Create Date: 2026-12-17 10:00:00.000000

"""

# revision identifiers, used by Alembic.
revision = 'c4e8a1f69d37'
down_revision = 'b3d7e91a5c28'

from alembic import op
import sqlalchemy as sa


def upgrade():
    op.add_column('form', sa.Column('test_mode', sa.Boolean(), nullable=False, server_default='false'))
    op.add_column('form_response', sa.Column('is_test', sa.Boolean(), nullable=False, server_default='false'))


def downgrade():
    op.drop_column('form_response', 'is_test')
    op.drop_column('form', 'test_mode')
