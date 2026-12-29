"""Add user_lookup_attempt, the rate-limit log for user-lookup questions.

Revision ID: b3d7e91a5c28
Revises: a8f3c2d71e46
Create Date: 2026-12-12 14:10:00.000000

"""

# revision identifiers, used by Alembic.
revision = 'b3d7e91a5c28'
down_revision = 'a8f3c2d71e46'

from alembic import op
import sqlalchemy as sa


def upgrade():
    op.create_table(
        'user_lookup_attempt',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['app_user.id']),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_user_lookup_attempt_user_id'), 'user_lookup_attempt', ['user_id'], unique=False)
    op.create_index(op.f('ix_user_lookup_attempt_created_at'), 'user_lookup_attempt', ['created_at'], unique=False)


def downgrade():
    op.drop_index(op.f('ix_user_lookup_attempt_created_at'), table_name='user_lookup_attempt')
    op.drop_index(op.f('ix_user_lookup_attempt_user_id'), table_name='user_lookup_attempt')
    op.drop_table('user_lookup_attempt')
