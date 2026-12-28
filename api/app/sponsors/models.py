from datetime import datetime

from app import db


class SponsorTier:
    PLATINUM = 'platinum'
    GOLD = 'gold'
    SILVER = 'silver'
    COMMUNITY = 'community'
    ORDERED = (PLATINUM, GOLD, SILVER, COMMUNITY)   # directory order


class SponsorStatus:
    DRAFT = 'draft'
    PUBLISHED = 'published'


class SocialPlatform:
    ALL = ('linkedin', 'x', 'facebook', 'instagram', 'youtube', 'github', 'other')


class SponsorDocumentType:
    ALL = ('brochure', 'presentation', 'video', 'job_posting', 'other')


sponsor_category = db.Table(
    'sponsor_category',
    db.Column('sponsor_id', db.Integer(), db.ForeignKey('sponsor.id', ondelete='CASCADE'), primary_key=True),
    db.Column('tag_id', db.Integer(), db.ForeignKey('tag.id', ondelete='CASCADE'), primary_key=True),
)


class Sponsor(db.Model):
    __tablename__ = 'sponsor'

    id = db.Column(db.Integer(), primary_key=True)
    event_id = db.Column(db.Integer(), db.ForeignKey('event.id'), nullable=False, index=True)
    name = db.Column(db.String(200), nullable=False)
    tier = db.Column(db.String(20), nullable=False)            # SponsorTier
    status = db.Column(db.String(20), nullable=False, default=SponsorStatus.DRAFT)  # SponsorStatus
    booth_number = db.Column(db.String(20), nullable=True)
    tagline = db.Column(db.JSON(none_as_null=True), nullable=True)      # {lang: text}, 200 chars max each
    description = db.Column(db.JSON(none_as_null=True), nullable=True)  # {lang: markdown}, 10,000 chars max each
    website = db.Column(db.String(500), nullable=True)                  # http(s) only
    logo_file_id = db.Column(db.String(64), nullable=True)
    banner_file_id = db.Column(db.String(64), nullable=True)
    created_at = db.Column(db.DateTime(), nullable=False, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime(), nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    categories = db.relationship('Tag', secondary=sponsor_category, lazy='selectin')
    social_links = db.relationship('SponsorSocialLink', cascade='all, delete-orphan', lazy='selectin',
                                   order_by='SponsorSocialLink.sort_order')
    documents = db.relationship('SponsorDocument', cascade='all, delete-orphan', lazy='selectin',
                                order_by='SponsorDocument.sort_order')


class SponsorSocialLink(db.Model):
    __tablename__ = 'sponsor_social_link'

    id = db.Column(db.Integer(), primary_key=True)
    sponsor_id = db.Column(db.Integer(), db.ForeignKey('sponsor.id', ondelete='CASCADE'), nullable=False, index=True)
    platform = db.Column(db.String(20), nullable=False)    # SocialPlatform
    url = db.Column(db.String(500), nullable=False)        # http(s) only
    sort_order = db.Column(db.Integer(), nullable=False, default=0)


class SponsorDocument(db.Model):
    __tablename__ = 'sponsor_document'

    id = db.Column(db.Integer(), primary_key=True)
    sponsor_id = db.Column(db.Integer(), db.ForeignKey('sponsor.id', ondelete='CASCADE'), nullable=False, index=True)
    title = db.Column(db.JSON(), nullable=False)                    # {lang: text}, primary language required
    description = db.Column(db.JSON(none_as_null=True), nullable=True)
    doc_type = db.Column(db.String(20), nullable=False)             # SponsorDocumentType
    # Exactly one of file_id / url is set.
    file_id = db.Column(db.String(64), nullable=True)
    filename = db.Column(db.String(255), nullable=True)             # original name, used for Download
    url = db.Column(db.String(500), nullable=True)                  # http(s) only
    sort_order = db.Column(db.Integer(), nullable=False, default=0)
