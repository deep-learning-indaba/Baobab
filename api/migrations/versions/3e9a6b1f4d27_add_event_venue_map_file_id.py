"""Add event.venue_map_file_id.

Revision ID: 3e9a6b1f4d27
Revises: 7c1d4e9a2b58
Create Date: 2026-12-10 10:00:00.000000

"""

# revision identifiers, used by Alembic.
revision = '3e9a6b1f4d27'
down_revision = '7c1d4e9a2b58'

from alembic import op
import sqlalchemy as sa


def upgrade():
    op.add_column('event', sa.Column('venue_map_file_id', sa.String(length=64), nullable=True))


def downgrade():
    op.drop_column('event', 'venue_map_file_id')
