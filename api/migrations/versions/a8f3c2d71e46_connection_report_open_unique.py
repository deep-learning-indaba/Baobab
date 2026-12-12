"""Allow at most one open connection_report per reporter, reported user, event and category.

Revision ID: a8f3c2d71e46
Revises: 2d9a64c8f135
Create Date: 2026-11-20 10:00:00.000000

"""

# revision identifiers, used by Alembic.
revision = 'a8f3c2d71e46'
down_revision = '2d9a64c8f135'

from alembic import op
import sqlalchemy as sa


def upgrade():
    # Keep the oldest open report in each group and dismiss the rest.
    op.execute("""
        UPDATE connection_report
        SET status = 'dismissed', resolved_at = now()
        WHERE status = 'open'
          AND id NOT IN (
            SELECT min(id) FROM connection_report
            WHERE status = 'open'
            GROUP BY event_id, reporter_user_id, reported_user_id, category
          )
    """)
    op.create_index('uq_connection_report_open', 'connection_report',
                    ['event_id', 'reporter_user_id', 'reported_user_id', 'category'],
                    unique=True, postgresql_where=sa.text("status = 'open'"))


def downgrade():
    op.drop_index('uq_connection_report_open', table_name='connection_report')
