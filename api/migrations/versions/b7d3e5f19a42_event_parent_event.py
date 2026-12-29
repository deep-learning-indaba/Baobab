"""Add event.parent_event_id.

Revision ID: b7d3e5f19a42
Revises: a4f6c2e81d93
Create Date: 2026-12-29 12:00:00.000000

"""

# revision identifiers, used by Alembic.
revision = 'b7d3e5f19a42'
down_revision = 'a4f6c2e81d93'

from alembic import op
import sqlalchemy as sa


def upgrade():
    op.add_column('event', sa.Column('parent_event_id', sa.Integer(), nullable=True))
    op.create_foreign_key('event_parent_event_id_fkey', 'event', 'event',
                          ['parent_event_id'], ['id'], ondelete='SET NULL')
    op.create_index(op.f('ix_event_parent_event_id'), 'event', ['parent_event_id'], unique=False)


def downgrade():
    op.drop_index(op.f('ix_event_parent_event_id'), table_name='event')
    op.drop_constraint('event_parent_event_id_fkey', 'event', type_='foreignkey')
    op.drop_column('event', 'parent_event_id')
