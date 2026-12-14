"""Programme: session favourites and reminder preferences.

Revision ID: 3e8a5b7c9d21
Revises: 7c1d4e9a2b58
Create Date: 2026-12-10 14:00:00.000000

"""

# revision identifiers, used by Alembic.
revision = '3e8a5b7c9d21'
down_revision = '7c1d4e9a2b58'

from alembic import op
import sqlalchemy as sa


def upgrade():
    op.create_table(
        'programme_session_favourite',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('session_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['session_id'], ['programme_session.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['app_user.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('session_id', 'user_id', name='uq_session_favourite'),
    )
    op.create_index('ix_session_favourite_user', 'programme_session_favourite', ['user_id'])

    op.create_table(
        'programme_reminder_preference',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('event_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('reminder_minutes', sa.JSON(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['event_id'], ['event.id']),
        sa.ForeignKeyConstraint(['user_id'], ['app_user.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('event_id', 'user_id', name='uq_reminder_pref_event_user'),
    )


def downgrade():
    op.drop_table('programme_reminder_preference')
    op.drop_index('ix_session_favourite_user', table_name='programme_session_favourite')
    op.drop_table('programme_session_favourite')
