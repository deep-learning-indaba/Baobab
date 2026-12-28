"""Add sponsors, their links, documents and categories, event_role.sponsor_id and the SPONSOR_CATEGORY tag type.

Revision ID: b7c1d9e3a5f2
Revises: a4f6c2e81d93
Create Date: 2026-12-28 12:00:00.000000

"""

# revision identifiers, used by Alembic.
revision = 'b7c1d9e3a5f2'
down_revision = 'a4f6c2e81d93'

from alembic import op
import sqlalchemy as sa


def upgrade():
    op.execute("ALTER TABLE tag ALTER COLUMN tag_type TYPE VARCHAR(255);")
    op.execute("DROP TYPE IF EXISTS tag_type;")
    op.execute(
        "CREATE TYPE tag_type AS ENUM ("
        "'RESPONSE', 'REGISTRATION', 'GRANT', 'QUESTION', 'CHECKIN', 'OFFER_NOTE', "
        "'INTEREST', 'TRACK', 'SESSION_TYPE', 'SPONSOR_CATEGORY'"
        ");"
    )
    op.execute("ALTER TABLE tag ALTER COLUMN tag_type TYPE tag_type USING (tag_type::tag_type);")

    op.create_table(
        'sponsor',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('event_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=200), nullable=False),
        sa.Column('tier', sa.String(length=20), nullable=False),
        sa.Column('status', sa.String(length=20), nullable=False),
        sa.Column('booth_number', sa.String(length=20), nullable=True),
        sa.Column('tagline', sa.JSON(none_as_null=True), nullable=True),
        sa.Column('description', sa.JSON(none_as_null=True), nullable=True),
        sa.Column('website', sa.String(length=500), nullable=True),
        sa.Column('logo_file_id', sa.String(length=64), nullable=True),
        sa.Column('banner_file_id', sa.String(length=64), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['event_id'], ['event.id']),
        sa.PrimaryKeyConstraint('id'))
    op.create_index(op.f('ix_sponsor_event_id'), 'sponsor', ['event_id'], unique=False)

    op.create_table(
        'sponsor_category',
        sa.Column('sponsor_id', sa.Integer(), nullable=False),
        sa.Column('tag_id', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['sponsor_id'], ['sponsor.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['tag_id'], ['tag.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('sponsor_id', 'tag_id'))

    op.create_table(
        'sponsor_social_link',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('sponsor_id', sa.Integer(), nullable=False),
        sa.Column('platform', sa.String(length=20), nullable=False),
        sa.Column('url', sa.String(length=500), nullable=False),
        sa.Column('sort_order', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['sponsor_id'], ['sponsor.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'))
    op.create_index(op.f('ix_sponsor_social_link_sponsor_id'), 'sponsor_social_link', ['sponsor_id'], unique=False)

    op.create_table(
        'sponsor_document',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('sponsor_id', sa.Integer(), nullable=False),
        sa.Column('title', sa.JSON(), nullable=False),
        sa.Column('description', sa.JSON(none_as_null=True), nullable=True),
        sa.Column('doc_type', sa.String(length=20), nullable=False),
        sa.Column('file_id', sa.String(length=64), nullable=True),
        sa.Column('filename', sa.String(length=255), nullable=True),
        sa.Column('url', sa.String(length=500), nullable=True),
        sa.Column('sort_order', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['sponsor_id'], ['sponsor.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'))
    op.create_index(op.f('ix_sponsor_document_sponsor_id'), 'sponsor_document', ['sponsor_id'], unique=False)

    op.add_column('event_role', sa.Column('sponsor_id', sa.Integer(), nullable=True))
    op.create_foreign_key('event_role_sponsor_id_fkey', 'event_role', 'sponsor',
                          ['sponsor_id'], ['id'], ondelete='CASCADE')
    op.create_index(op.f('ix_event_role_sponsor_id'), 'event_role', ['sponsor_id'], unique=False)


def downgrade():
    op.drop_index(op.f('ix_event_role_sponsor_id'), table_name='event_role')
    op.drop_constraint('event_role_sponsor_id_fkey', 'event_role', type_='foreignkey')
    # Representative roles have no meaning without their sponsor.
    op.execute("DELETE FROM event_role WHERE sponsor_id IS NOT NULL;")
    op.drop_column('event_role', 'sponsor_id')

    op.drop_index(op.f('ix_sponsor_document_sponsor_id'), table_name='sponsor_document')
    op.drop_table('sponsor_document')
    op.drop_index(op.f('ix_sponsor_social_link_sponsor_id'), table_name='sponsor_social_link')
    op.drop_table('sponsor_social_link')
    op.drop_table('sponsor_category')
    op.drop_index(op.f('ix_sponsor_event_id'), table_name='sponsor')
    op.drop_table('sponsor')

    op.execute("DELETE FROM tag_translation WHERE tag_id IN (SELECT id FROM tag WHERE tag_type = 'SPONSOR_CATEGORY');")
    op.execute("DELETE FROM tag WHERE tag_type = 'SPONSOR_CATEGORY';")
    op.execute("ALTER TABLE tag ALTER COLUMN tag_type TYPE VARCHAR(255);")
    op.execute("DROP TYPE IF EXISTS tag_type;")
    op.execute(
        "CREATE TYPE tag_type AS ENUM ("
        "'RESPONSE', 'REGISTRATION', 'GRANT', 'QUESTION', 'CHECKIN', 'OFFER_NOTE', "
        "'INTEREST', 'TRACK', 'SESSION_TYPE'"
        ");"
    )
    op.execute("ALTER TABLE tag ALTER COLUMN tag_type TYPE tag_type USING (tag_type::tag_type);")
