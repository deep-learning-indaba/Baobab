from app import db


class OrganiserGender:
    FEMALE = 'female'
    MALE = 'male'
    OTHER = 'other'
    PREFER_NOT_TO_SAY = 'prefer_not_to_say'
    ALL = (FEMALE, MALE, OTHER, PREFER_NOT_TO_SAY)


class OrganiserCommittee(db.Model):
    __tablename__ = 'organiser_committee'

    id = db.Column(db.Integer(), primary_key=True)
    event_id = db.Column(db.Integer(), db.ForeignKey('event.id'), nullable=False, index=True)
    # {language code: text}, with at least the event's primary language.
    name = db.Column(db.JSON(), nullable=False)
    # Optional section heading on the website, e.g. {"en": "Leadership", "fr": "Direction"}.
    heading = db.Column(db.JSON(none_as_null=True), nullable=True)
    # One level of nesting only: a parent never has a parent itself.
    parent_id = db.Column(db.Integer(), db.ForeignKey('organiser_committee.id'), nullable=True)
    email = db.Column(db.String(255), nullable=True)
    show_email = db.Column(db.Boolean(), nullable=False, default=True)
    # Position among committees with the same parent_id.
    sort_order = db.Column(db.Integer(), nullable=False, default=0)

    memberships = db.relationship('OrganiserMembership', back_populates='committee',
                                  cascade='all, delete-orphan', lazy='selectin',
                                  order_by='OrganiserMembership.sort_order, OrganiserMembership.id')


class OrganiserRole(db.Model):
    __tablename__ = 'organiser_role'

    id = db.Column(db.Integer(), primary_key=True)
    event_id = db.Column(db.Integer(), db.ForeignKey('event.id'), nullable=False, index=True)
    name = db.Column(db.JSON(), nullable=False)


class Organiser(db.Model):
    """A person on at least one of the event's committees, with or without a linked account.

    The row is removed with its last membership.
    """
    __tablename__ = 'organiser'
    __table_args__ = (db.UniqueConstraint('event_id', 'user_id', name='uq_organiser_event_user'),)

    id = db.Column(db.Integer(), primary_key=True)
    event_id = db.Column(db.Integer(), db.ForeignKey('event.id'), nullable=False, index=True)
    # The name the admin typed. Shown while no usable account is linked.
    name = db.Column(db.String(200), nullable=False)
    # Shown on the website when show_email is on: usually the Indaba address, but any address works.
    email = db.Column(db.String(255), nullable=True)
    user_id = db.Column(db.Integer(), db.ForeignKey('app_user.id'), nullable=True, index=True)
    show_email = db.Column(db.Boolean(), nullable=False, default=False)
    gender = db.Column(db.String(20), nullable=True)  # OrganiserGender

    user = db.relationship('AppUser', foreign_keys=[user_id])
    memberships = db.relationship('OrganiserMembership', back_populates='organiser',
                                  cascade='all, delete-orphan', lazy='selectin')


class OrganiserMembership(db.Model):
    __tablename__ = 'organiser_membership'
    __table_args__ = (db.UniqueConstraint('organiser_id', 'committee_id', name='uq_organiser_membership'),)

    id = db.Column(db.Integer(), primary_key=True)
    organiser_id = db.Column(db.Integer(), db.ForeignKey('organiser.id'), nullable=False, index=True)
    committee_id = db.Column(db.Integer(), db.ForeignKey('organiser_committee.id'), nullable=False, index=True)
    role_id = db.Column(db.Integer(), db.ForeignKey('organiser_role.id'), nullable=False)
    sort_order = db.Column(db.Integer(), nullable=False, default=0)

    organiser = db.relationship('Organiser', back_populates='memberships')
    committee = db.relationship('OrganiserCommittee', back_populates='memberships')
    role = db.relationship('OrganiserRole')


def localised(texts, language, primary):
    """Pick the text for `language`, falling back to `primary`, then any non-empty value, then ''."""
    texts = texts or {}
    for key in (language, primary):
        if texts.get(key):
            return texts[key]
    for value in texts.values():
        if value:
            return value
    return ''
