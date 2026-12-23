"""Add status, token and response fields to invited_guest.

Revision ID: c4e8a2b6d913
Revises: 8bcf731dfb90
Create Date: 2026-12-13 15:30:00.000000

"""

# revision identifiers, used by Alembic.
revision = 'c4e8a2b6d913'
down_revision = '8bcf731dfb90'

import uuid

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

status_enum = postgresql.ENUM('pending', 'accepted', 'rejected', name='invited_guest_status', create_type=False)


def upgrade():
    bind = op.get_bind()
    status_enum.create(bind, checkfirst=True)

    op.add_column('invited_guest', sa.Column('status', status_enum, nullable=True))
    op.add_column('invited_guest', sa.Column('responded_at', sa.DateTime(), nullable=True))
    op.add_column('invited_guest', sa.Column('rejection_note', sa.String(), nullable=True))
    op.add_column('invited_guest', sa.Column('invitation_token', sa.String(length=255), nullable=True))
    op.add_column('invited_guest', sa.Column('account_setup_required', sa.Boolean(), nullable=True))
    op.add_column('invited_guest', sa.Column('invited_at', sa.DateTime(), nullable=True))

    for (invited_guest_id,) in bind.execute(sa.text('SELECT id FROM invited_guest')).fetchall():
        bind.execute(
            sa.text('UPDATE invited_guest SET invitation_token = :token WHERE id = :id'),
            {'token': str(uuid.uuid4()), 'id': invited_guest_id})

    # Guests who already registered (legacy or new forms) have accepted by doing so.
    op.execute("""
        UPDATE invited_guest SET status = 'accepted'
        WHERE EXISTS (
            SELECT 1 FROM guest_registration gr
            JOIN registration_form rf ON rf.id = gr.registration_form_id
            WHERE gr.user_id = invited_guest.user_id AND rf.event_id = invited_guest.event_id
        ) OR EXISTS (
            SELECT 1 FROM form_response fr
            JOIN form f ON f.id = fr.form_id
            WHERE fr.user_id = invited_guest.user_id AND f.event_id = invited_guest.event_id
              AND f.form_type = 'registration' AND fr.is_submitted = true
        )
    """)
    op.execute("UPDATE invited_guest SET status = 'pending' WHERE status IS NULL")
    op.execute("UPDATE invited_guest SET account_setup_required = false")

    op.alter_column('invited_guest', 'status', existing_type=status_enum, nullable=False)
    op.alter_column('invited_guest', 'invitation_token', existing_type=sa.String(length=255), nullable=False)
    op.alter_column('invited_guest', 'account_setup_required', existing_type=sa.Boolean(), nullable=False)
    op.create_unique_constraint('uq_invited_guest_invitation_token', 'invited_guest', ['invitation_token'])


def downgrade():
    op.drop_constraint('uq_invited_guest_invitation_token', 'invited_guest', type_='unique')
    op.drop_column('invited_guest', 'invited_at')
    op.drop_column('invited_guest', 'account_setup_required')
    op.drop_column('invited_guest', 'invitation_token')
    op.drop_column('invited_guest', 'rejection_note')
    op.drop_column('invited_guest', 'responded_at')
    op.drop_column('invited_guest', 'status')
    status_enum.drop(op.get_bind(), checkfirst=True)
