"""Identify processed Stripe webhook events by Stripe event id.

Revision ID: c3e9a71f52b4
Revises: a4f6c2e81d93
Create Date: 2026-12-30 12:00:00.000000

"""

# revision identifiers, used by Alembic.
revision = 'c3e9a71f52b4'
down_revision = 'a4f6c2e81d93'

from alembic import op
import sqlalchemy as sa


def upgrade():
    op.drop_constraint('uq_stripe_webhook_events_idempotency_key', 'stripe_webhook_event', type_='unique')
    op.alter_column('stripe_webhook_event', 'idempotency_key',
                    new_column_name='stripe_event_id',
                    type_=sa.String(length=255),
                    existing_nullable=False)
    op.execute("UPDATE stripe_webhook_event SET stripe_event_id = event->>'id'")
    op.create_unique_constraint('uq_stripe_webhook_event_stripe_event_id', 'stripe_webhook_event', ['stripe_event_id'])


def downgrade():
    op.drop_constraint('uq_stripe_webhook_event_stripe_event_id', 'stripe_webhook_event', type_='unique')
    op.execute("UPDATE stripe_webhook_event SET stripe_event_id = COALESCE(event->'request'->>'idempotency_key', event->>'id')")
    op.alter_column('stripe_webhook_event', 'stripe_event_id',
                    new_column_name='idempotency_key',
                    type_=sa.String(length=50),
                    existing_nullable=False)
    op.create_unique_constraint('uq_stripe_webhook_events_idempotency_key', 'stripe_webhook_event', ['idempotency_key'])
