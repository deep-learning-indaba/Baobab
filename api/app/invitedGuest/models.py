import enum
from datetime import datetime, time

from app import db
from app.tags.models import Tag
from app.utils.misc import make_code


class InvitedGuestStatus(str, enum.Enum):
    PENDING = 'pending'
    ACCEPTED = 'accepted'
    REJECTED = 'rejected'


class InvitedGuest(db.Model):
    __tablename__ = "invited_guest"
    __table_args__ = tuple([
        db.Index("invited_guest_lookup", "event_id", "user_id"),
        db.Index("invited_guest_event_lookup", "event_id")
    ])

    id = db.Column(db.Integer(), primary_key=True)
    event_id = db.Column(db.Integer(), db.ForeignKey(
        "event.id"), nullable=False)
    user_id = db.Column(db.Integer(), db.ForeignKey(
        "app_user.id"), nullable=False)
    role = db.Column(db.String(50), nullable=False)
    status = db.Column(db.Enum(InvitedGuestStatus, name='invited_guest_status',
                               values_callable=lambda x: [e.value for e in x]),
                       nullable=False, default=InvitedGuestStatus.PENDING)
    responded_at = db.Column(db.DateTime(), nullable=True)
    rejection_note = db.Column(db.String(), nullable=True)
    # Bearer token in the invitation link.
    invitation_token = db.Column(db.String(255), nullable=False, unique=True, default=make_code)
    # True while the account was created by an admin for this invitation and
    # its owner hasn't chosen a password yet. Gates the account-setup step.
    account_setup_required = db.Column(db.Boolean(), nullable=False, default=False)
    invited_at = db.Column(db.DateTime(), nullable=True)

    invited_guest_tags = db.relationship('InvitedGuestTag')
    event = db.relationship('Event', foreign_keys=[event_id])

    def __init__(self, event_id, user_id, role, status=InvitedGuestStatus.PENDING):
        self.event_id = event_id
        self.user_id = user_id
        self.role = role
        self.status = status

    @property
    def is_active(self):
        return self.status != InvitedGuestStatus.REJECTED

    def link_expires_at(self):
        """End of the event's last day, or None (no expiry) when the event has no end date."""
        end_date = self.event.end_date if self.event else None
        if end_date is None:
            return None
        return datetime.combine(end_date.date(), time.max)

class InvitedGuestTag(db.Model):
    id = db.Column(db.Integer(), primary_key=True)
    invited_guest_id = db.Column(db.Integer(), db.ForeignKey('invited_guest.id'), nullable=False)
    tag_id = db.Column(db.Integer(), db.ForeignKey('tag.id'), nullable=False)

    invited_guest = db.relationship('InvitedGuest', foreign_keys=[invited_guest_id])
    tag = db.relationship('Tag', foreign_keys=[tag_id])

    def __init__(self, invited_guest_id, tag_id):
        self.invited_guest_id = invited_guest_id
        self.tag_id = tag_id

class GuestRegistration(db.Model):
    __tablename__ = "guest_registration"

    id = db.Column(db.Integer(), primary_key=True)
    user_id = db.Column(db.Integer(), db.ForeignKey(
        "app_user.id"), nullable=False)
    registration_form_id = db.Column(db.Integer(), db.ForeignKey(
        "registration_form.id"), nullable=False)
    confirmed = db.Column(db.Boolean(), nullable=False)
    created_at = db.Column(db.DateTime(), nullable=True)
    confirmation_email_sent_at = db.Column(db.DateTime(), nullable=True)

    answers = db.relationship('GuestRegistrationAnswer')

    def confirm(self, timestamp):
        self.confirmed = True
        self.confirmation_email_sent_at = timestamp


class GuestRegistrationAnswer(db.Model):
    __tablename__ = "guest_registration_answer"
    __table_args__ = tuple([
        db.Index("guest_registration_answer_lookup", "guest_registration_id", "registration_question_id", "is_active"),
    ])

    id = db.Column(db.Integer(), primary_key=True)
    guest_registration_id = db.Column(db.Integer(), db.ForeignKey(
        'guest_registration.id'), nullable=False)
    registration_question_id = db.Column(db.Integer(), db.ForeignKey(
        'registration_question.id'), nullable=False)
    
    registration_question = db.relationship('RegistrationQuestion', foreign_keys=[registration_question_id])

    value = db.Column(db.String(), nullable=False)
    is_active = db.Column(db.Boolean(), nullable=False)
    created_on = db.Column(db.DateTime, nullable=False)
