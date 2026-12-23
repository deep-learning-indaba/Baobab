"""Add event_group_role table.

Revision ID: a4f6c2e81d93
Revises: 7e33b01efba7
Create Date: 2026-12-23 12:00:00.000000

"""

# revision identifiers, used by Alembic.
revision = 'a4f6c2e81d93'
down_revision = '7e33b01efba7'

from alembic import op
import sqlalchemy as sa


def upgrade():
    op.create_table(
        'event_group_role',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('event_group_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('role', sa.String(length=50), nullable=False),
        sa.ForeignKeyConstraint(['event_group_id'], ['event_group.id'],
                                name='event_group_role_event_group_id_fkey', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['app_user.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('event_group_id', 'user_id', 'role', name='event_group_role_unique'))
    op.create_index(op.f('ix_event_group_role_event_group_id'), 'event_group_role', ['event_group_id'], unique=False)
    op.create_index(op.f('ix_event_group_role_user_id'), 'event_group_role', ['user_id'], unique=False)


def downgrade():
    op.drop_index(op.f('ix_event_group_role_user_id'), table_name='event_group_role')
    op.drop_index(op.f('ix_event_group_role_event_group_id'), table_name='event_group_role')
    op.drop_table('event_group_role')
