"""Add organiser committee, role, organiser and membership tables.

Revision ID: e4a91c5b7d20
Revises: 7c1d4e9a2b58
Create Date: 2026-12-11 10:00:00.000000

"""

# revision identifiers, used by Alembic.
revision = 'e4a91c5b7d20'
down_revision = '7c1d4e9a2b58'

from alembic import op
import sqlalchemy as sa


def upgrade():
    op.create_table(
        'organiser_committee',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('event_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.JSON(), nullable=False),
        sa.Column('heading', sa.JSON(none_as_null=True), nullable=True),
        sa.Column('parent_id', sa.Integer(), nullable=True),
        sa.Column('email', sa.String(length=255), nullable=True),
        sa.Column('show_email', sa.Boolean(), nullable=False),
        sa.Column('sort_order', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['event_id'], ['event.id']),
        sa.ForeignKeyConstraint(['parent_id'], ['organiser_committee.id']),
        sa.PrimaryKeyConstraint('id'))
    op.create_index(op.f('ix_organiser_committee_event_id'), 'organiser_committee', ['event_id'], unique=False)

    op.create_table(
        'organiser_role',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('event_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(['event_id'], ['event.id']),
        sa.PrimaryKeyConstraint('id'))
    op.create_index(op.f('ix_organiser_role_event_id'), 'organiser_role', ['event_id'], unique=False)

    op.create_table(
        'organiser',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('event_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=200), nullable=False),
        sa.Column('email', sa.String(length=255), nullable=True),
        sa.Column('user_id', sa.Integer(), nullable=True),
        sa.Column('show_email', sa.Boolean(), nullable=False),
        sa.Column('gender', sa.String(length=20), nullable=True),
        sa.ForeignKeyConstraint(['event_id'], ['event.id']),
        sa.ForeignKeyConstraint(['user_id'], ['app_user.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('event_id', 'user_id', name='uq_organiser_event_user'))
    op.create_index(op.f('ix_organiser_event_id'), 'organiser', ['event_id'], unique=False)
    op.create_index(op.f('ix_organiser_user_id'), 'organiser', ['user_id'], unique=False)

    op.create_table(
        'organiser_membership',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('organiser_id', sa.Integer(), nullable=False),
        sa.Column('committee_id', sa.Integer(), nullable=False),
        sa.Column('role_id', sa.Integer(), nullable=False),
        sa.Column('sort_order', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['organiser_id'], ['organiser.id']),
        sa.ForeignKeyConstraint(['committee_id'], ['organiser_committee.id']),
        sa.ForeignKeyConstraint(['role_id'], ['organiser_role.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('organiser_id', 'committee_id', name='uq_organiser_membership'))
    op.create_index(op.f('ix_organiser_membership_organiser_id'), 'organiser_membership', ['organiser_id'], unique=False)
    op.create_index(op.f('ix_organiser_membership_committee_id'), 'organiser_membership', ['committee_id'], unique=False)


def downgrade():
    op.drop_index(op.f('ix_organiser_membership_committee_id'), table_name='organiser_membership')
    op.drop_index(op.f('ix_organiser_membership_organiser_id'), table_name='organiser_membership')
    op.drop_table('organiser_membership')
    op.drop_index(op.f('ix_organiser_user_id'), table_name='organiser')
    op.drop_index(op.f('ix_organiser_event_id'), table_name='organiser')
    op.drop_table('organiser')
    op.drop_index(op.f('ix_organiser_role_event_id'), table_name='organiser_role')
    op.drop_table('organiser_role')
    op.drop_index(op.f('ix_organiser_committee_event_id'), table_name='organiser_committee')
    op.drop_table('organiser_committee')
