"""Add event_group table and event.event_group_id.

Revision ID: 7c1d4e9a2b58
Revises: 5b8e2d4c9a17
Create Date: 2026-12-04 10:00:00.000000

"""

# revision identifiers, used by Alembic.
revision = '7c1d4e9a2b58'
down_revision = '5b8e2d4c9a17'

from alembic import op
import sqlalchemy as sa


def upgrade():
    op.create_table(
        'event_group',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('organisation_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.JSON(), nullable=False),
        sa.Column('sort_order', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['organisation_id'], ['organisation.id']),
        sa.PrimaryKeyConstraint('id'))
    op.create_index(op.f('ix_event_group_organisation_id'), 'event_group', ['organisation_id'], unique=False)
    op.add_column('event', sa.Column('event_group_id', sa.Integer(), nullable=True))
    op.create_index(op.f('ix_event_event_group_id'), 'event', ['event_group_id'], unique=False)
    op.create_foreign_key('event_event_group_id_fkey', 'event', 'event_group',
                          ['event_group_id'], ['id'], ondelete='SET NULL')


def downgrade():
    op.drop_constraint('event_event_group_id_fkey', 'event', type_='foreignkey')
    op.drop_index(op.f('ix_event_event_group_id'), table_name='event')
    op.drop_column('event', 'event_group_id')
    op.drop_index(op.f('ix_event_group_organisation_id'), table_name='event_group')
    op.drop_table('event_group')
