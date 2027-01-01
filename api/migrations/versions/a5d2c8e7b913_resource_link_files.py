"""Resource links can point at an uploaded file; venue maps become resource links.

Revision ID: a5d2c8e7b913
Revises: c3e9a71f52b4
Create Date: 2026-12-30 12:00:00.000000

"""

# revision identifiers, used by Alembic.
revision = 'a5d2c8e7b913'
down_revision = 'c3e9a71f52b4'

from alembic import op
import sqlalchemy as sa


def upgrade():
    op.add_column('event_resource_link', sa.Column('file_id', sa.String(length=64), nullable=True))
    op.add_column('event_resource_link', sa.Column('file_name', sa.String(length=255), nullable=True))
    op.alter_column('event_resource_link', 'url', existing_type=sa.String(length=1024), nullable=True)
    op.execute(
        "INSERT INTO event_resource_link "
        "(event_id, title_en, title_fr, url, file_id, file_name, category, icon, sort_order, created_at) "
        "SELECT id, 'Venue map', 'Plan du lieu', NULL, venue_map_file_id, NULL, NULL, 'fas fa-map-marked-alt', 0, now() "
        "FROM event WHERE venue_map_file_id IS NOT NULL AND venue_map_file_id <> ''")
    op.create_check_constraint(
        'ck_event_resource_link_target', 'event_resource_link', '(url IS NULL) <> (file_id IS NULL)')
    op.drop_column('event', 'venue_map_file_id')


def downgrade():
    op.add_column('event', sa.Column('venue_map_file_id', sa.String(length=64), nullable=True))
    op.drop_constraint('ck_event_resource_link_target', 'event_resource_link', type_='check')
    op.execute("DELETE FROM event_resource_link WHERE url IS NULL")
    op.alter_column('event_resource_link', 'url', existing_type=sa.String(length=1024), nullable=False)
    op.drop_column('event_resource_link', 'file_name')
    op.drop_column('event_resource_link', 'file_id')
