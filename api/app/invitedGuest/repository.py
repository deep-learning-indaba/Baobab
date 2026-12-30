from app import db
from app.invitedGuest.models import InvitedGuest, GuestRegistration, InvitedGuestTag, InvitedGuestStatus
from app.utils.misc import make_code
from datetime import datetime
from app.registration.models import RegistrationForm

class InvitedGuestRepository():

    @staticmethod
    def get_by_id(invited_guest_id):
        return (db.session.query(InvitedGuest)
                .filter_by(id=invited_guest_id)
                .first())
    
    @staticmethod
    def get_for_event_and_user(event_id, user_id):
        return (db.session.query(InvitedGuest)
                .filter(InvitedGuest.event_id == event_id, InvitedGuest.user_id == user_id)
                .first())

    @staticmethod
    def get_by_token(token):
        return (db.session.query(InvitedGuest)
                .filter(InvitedGuest.invitation_token == token)
                .first())

    @staticmethod
    def get_active_for_event_and_user(event_id, user_id):
        """The user's invitation unless they declined it."""
        return (db.session.query(InvitedGuest)
                .filter(InvitedGuest.event_id == event_id, InvitedGuest.user_id == user_id,
                        InvitedGuestRepository.active_filter())
                .first())

    @staticmethod
    def active_filter():
        """Filter expression for joins and subqueries that excludes declined guests."""
        return InvitedGuest.status != InvitedGuestStatus.REJECTED

    @staticmethod
    def set_status(invited_guest, status, note=None, commit=True):
        invited_guest.status = status
        invited_guest.responded_at = datetime.now()
        invited_guest.rejection_note = note if status == InvitedGuestStatus.REJECTED else None
        if commit:
            db.session.commit()
        return invited_guest

    @staticmethod
    def reset(invited_guest):
        """Return the invitation to pending with a new token. The caller commits, so the
        reset and the email carrying the new link can succeed or fail together."""
        invited_guest.status = InvitedGuestStatus.PENDING
        invited_guest.rejection_note = None
        invited_guest.responded_at = None
        invited_guest.invitation_token = make_code()
        return invited_guest

    @staticmethod
    def consume_account_setup(invited_guest_id):
        """Atomically clear `account_setup_required`; True only for the one caller that cleared it.
        Does not commit."""
        updated = (db.session.query(InvitedGuest)
                   .filter(InvitedGuest.id == invited_guest_id, InvitedGuest.account_setup_required == True)  # noqa: E712
                   .update({InvitedGuest.account_setup_required: False}, synchronize_session=False))
        return updated == 1

    @staticmethod
    def clear_account_setup_for_user(user_id):
        """The user has chosen a password some other way, so no invitation link may set one. Does not commit."""
        (db.session.query(InvitedGuest)
         .filter(InvitedGuest.user_id == user_id, InvitedGuest.account_setup_required == True)  # noqa: E712
         .update({InvitedGuest.account_setup_required: False}, synchronize_session=False))

    @staticmethod
    def get_registration_for_event_and_user(event_id, user_id):
        return (db.session.query(GuestRegistration)
                .filter(GuestRegistration.user_id == user_id)
                .join(RegistrationForm, GuestRegistration.registration_form_id == RegistrationForm.id)
                .filter(RegistrationForm.event_id == event_id)
                .first())

    @staticmethod
    def add_invited_guest(event_id, user_id, role, tag_ids, commit=True):
        invited_guest = InvitedGuest(event_id, user_id, role)
        db.session.add(invited_guest)
        db.session.flush()

        for tag_id in (tag_ids or []):
            invited_guest_tag = InvitedGuestTag(invited_guest.id, tag_id)
            db.session.add(invited_guest_tag)

        if commit:
            db.session.commit()
        else:
            db.session.flush()
        return invited_guest
    
    @staticmethod
    def delete_invited_guest(invited_guest_id, commit=True):
        invited_guest = db.session.query(InvitedGuest).filter(InvitedGuest.id == invited_guest_id).first()
        invited_guest_tags = db.session.query(InvitedGuestTag).filter(InvitedGuestTag.invited_guest_id == invited_guest_id).all()
        for tag in invited_guest_tags:
            db.session.delete(tag)
        db.session.delete(invited_guest)
        if commit:
            db.session.commit()
        else:
            db.session.flush()
        return invited_guest
    
    @staticmethod
    def tag_invited_guest(invited_guest_id, tag_id):
        invited_guest_tag = InvitedGuestTag(invited_guest_id, tag_id)
        db.session.add(invited_guest_tag)
        db.session.commit()
        return invited_guest_tag

    @staticmethod
    def remove_tag_from_invited_guest(invited_guest_id, tag_id):
        (db.session.query(InvitedGuestTag)
         .filter_by(invited_guest_id=invited_guest_id, tag_id=tag_id)
         .delete())
        db.session.commit()