"""Guest responses to an invitation, shared by the token endpoints and the
event-home endpoint."""
from datetime import datetime

from app import db
from app.forms import system as form_system
from app.forms.models import FormResponse
from app.email_template.service import queue_email
from app.invitedGuest.models import InvitedGuestStatus
from app.invitedGuest.repository import InvitedGuestRepository as invited_guest_repository
from app.offer.repository import OfferRepository as offer_repository
from app.utils import errors

MAX_NOTE_LENGTH = 1000


def is_expired(invited_guest):
    expires_at = invited_guest.link_expires_at()
    return expires_at is not None and datetime.now() > expires_at


def send_invitation_email(invited_guest, user, event, commit=True):
    """Queue the email carrying the invitation link and stamp `invited_at`. A guest whose
    account still needs setting up gets `new-guest`, anyone else `guest-invitation`."""
    if invited_guest.account_setup_required:
        queue_email('new-guest', user, event=event, context={'guest': invited_guest, 'account': invited_guest})
    else:
        queue_email('guest-invitation', user, event=event, context={'guest': invited_guest})
    invited_guest.invited_at = datetime.now()
    if commit:
        db.session.commit()


def offer_state(offer):
    """'pending', 'accepted' or 'rejected' for an offer that is still live or was declined, else None."""
    if offer is None:
        return None
    if offer.candidate_response is True:
        return 'accepted'
    if offer.candidate_response is False:
        return 'rejected'
    return None if offer.is_expired() else 'pending'


def accept_invitation(invited_guest, commit=True):
    """Move a pending invitation to accepted. Accepting again is a no-op.
    Returns an error response, or None on success. `commit=False` leaves the commit to the caller."""
    if invited_guest.status == InvitedGuestStatus.REJECTED:
        return errors.INVITATION_REJECTED
    if invited_guest.status == InvitedGuestStatus.PENDING:
        invited_guest_repository.set_status(invited_guest, InvitedGuestStatus.ACCEPTED, commit=commit)
    return None


def accept_on_registration(user_id, event_id, commit=True):
    """Submitting a registration counts as accepting. A declined invitation is left alone."""
    invited_guest = invited_guest_repository.get_for_event_and_user(event_id, user_id)
    if invited_guest and invited_guest.status == InvitedGuestStatus.PENDING:
        invited_guest_repository.set_status(invited_guest, InvitedGuestStatus.ACCEPTED, commit=commit)


def _withdraw_registration(invited_guest):
    form = form_system.get_registration_form(invited_guest.event_id)
    if form is None:
        return False
    response = form_system.get_submitted_response(form, invited_guest.user_id)
    if response is None:
        return False
    response.is_withdrawn = True
    response.withdrawn_timestamp = datetime.now()
    response.is_submitted = False
    return True


def decline_invitation(invited_guest, note, decline_offer, acting_user_id):
    """Decline the invitation, applying the offer and registration rules.

    Declining again changes nothing. Returns the response body.
    """
    user_id = invited_guest.user_id
    event_id = invited_guest.event_id
    open_offer = offer_repository.get_open_for_user_and_event(user_id, event_id)

    if invited_guest.status != InvitedGuestStatus.REJECTED:
        keeps_accepted_offer = (open_offer is not None and open_offer.candidate_response is True
                                and not decline_offer)
        registration_withdrawn = False
        if not keeps_accepted_offer:
            registration_withdrawn = _withdraw_registration(invited_guest)
        if open_offer is not None and decline_offer:
            offer_repository.decline_offer(open_offer, note, acting_user_id, commit=False)
        invited_guest_repository.set_status(invited_guest, InvitedGuestStatus.REJECTED, note, commit=False)
        db.session.commit()
    else:
        registration_withdrawn = False
        form = form_system.get_registration_form(event_id)
        if form is not None:
            latest = (db.session.query(FormResponse).filter_by(form_id=form.id, user_id=user_id)
                      .order_by(FormResponse.id.desc()).first())
            registration_withdrawn = bool(latest and latest.is_withdrawn)

    offer = offer_repository.get_by_user_id_for_event(user_id, event_id)
    return {
        'status': invited_guest.status.value,
        'offer_status': offer_state(offer),
        'registration_withdrawn': registration_withdrawn,
    }


def reset_invitation(invited_guest):
    """Return a declined invitation to pending with a new link. Returns an error response, or None."""
    if invited_guest.status != InvitedGuestStatus.REJECTED:
        return errors.INVITATION_NOT_REJECTED
    invited_guest_repository.reset(invited_guest)
    return None
