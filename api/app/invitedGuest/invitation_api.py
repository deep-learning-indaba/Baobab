"""Invitation endpoints: the public, token-addressed ones used from the
invitation email, and the logged-in ones used from the event home and by admins."""
import flask_restful as restful
from flask import g
from flask_restful import reqparse
from flask_restful.inputs import boolean

from app import LOGGER, db
from app.forms import system as form_system
from app.invitedGuest import responses
from app.invitedGuest.api import InvitedGuestAPI
from app.invitedGuest.models import InvitedGuestStatus
from app.invitedGuest.repository import InvitedGuestRepository as invited_guest_repository
from app.offer.repository import OfferRepository as offer_repository
from app.users.api import user_info
from app.users.repository import UserRepository as user_repository
from app.users.models import AppUser
from app.events.models import EventRole
from app.utils import errors
from app.utils.auth import auth_required, event_admin_required


def _invitation_for_token(token):
    """The invitation for `token`, or None when it doesn't exist or belongs to another organisation."""
    invited_guest = invited_guest_repository.get_by_token(token) if token else None
    if invited_guest is None or invited_guest.event.organisation_id != g.organisation.id:
        return None
    return invited_guest


def _registration_url(event):
    form = form_system.get_registration_form(event)
    if form is not None:
        return '/{}/forms/{}'.format(event.key, form.id)
    return '/{}/registration'.format(event.key)


def _parse_decline_args(args):
    """Returns (note, decline_offer, error)."""
    note = args['note']
    if note is not None and len(note) > responses.MAX_NOTE_LENGTH:
        return None, None, errors.INVITATION_NOTE_TOO_LONG
    return (note or None), bool(args['decline_offer']), None


def _reject_parser(*extra):
    parser = reqparse.RequestParser()
    for name in extra:
        parser.add_argument(name, type=str, required=False)
    parser.add_argument('note', type=str, required=False)
    parser.add_argument('decline_offer', type=boolean, required=False)
    return parser


class GuestInvitationAPI(restful.Resource):

    def get(self):
        req_parser = reqparse.RequestParser()
        req_parser.add_argument('token', type=str, required=True)
        req_parser.add_argument('language', type=str, required=False)
        args = req_parser.parse_args()

        invited_guest = _invitation_for_token(args['token'])
        if invited_guest is None:
            return errors.INVITATION_NOT_FOUND

        event = invited_guest.event
        language = event.resolve_language(args['language'])
        offer = offer_repository.get_open_for_user_and_event(invited_guest.user_id, event.id)

        body = {
            'event': {
                'id': event.id,
                'key': event.key,
                'name': event.get_name(language),
                'start_date': event.start_date.isoformat(),
                'end_date': event.end_date.isoformat() if event.end_date else None,
                'is_registration_open': event.is_registration_open,
                'registration_url': _registration_url(event),
            },
            'role': invited_guest.role,
            'status': invited_guest.status.value,
            'rejection_note': invited_guest.rejection_note,
            'account_setup_required': invited_guest.account_setup_required,
            'expired': responses.is_expired(invited_guest),
            'offer': {'status': responses.offer_state(offer)} if offer is not None else None,
        }
        if invited_guest.account_setup_required:
            user = db.session.query(AppUser).get(invited_guest.user_id)
            body['user'] = {
                'firstname': user.firstname,
                'lastname': user.lastname,
                'user_title': user.user_title,
                'email': user.email,
            }
        return body, 200


class GuestInvitationAcceptAPI(restful.Resource):

    def post(self):
        req_parser = reqparse.RequestParser()
        req_parser.add_argument('token', type=str, required=True)
        req_parser.add_argument('firstname', type=str, required=False)
        req_parser.add_argument('lastname', type=str, required=False)
        req_parser.add_argument('user_title', type=str, required=False)
        req_parser.add_argument('password', type=str, required=False)
        req_parser.add_argument('policy_agreed', type=boolean, required=False)
        args = req_parser.parse_args()

        invited_guest = _invitation_for_token(args['token'])
        if invited_guest is None:
            return errors.INVITATION_NOT_FOUND
        if responses.is_expired(invited_guest):
            return errors.INVITATION_EXPIRED
        if invited_guest.status == InvitedGuestStatus.REJECTED:
            return errors.INVITATION_REJECTED

        user = None
        if invited_guest.account_setup_required:
            if not (args['firstname'] and args['lastname'] and args['password'] and args['policy_agreed']):
                return errors.INVITATION_ACCOUNT_SETUP_INVALID
            user = db.session.query(AppUser).get(invited_guest.user_id)
            if user is None or user.is_deleted:
                return errors.INVITATION_NOT_FOUND
            invitation_id = invited_guest.id
            # Only the request that clears the flag may set the password.
            if invited_guest_repository.consume_account_setup(invitation_id):
                user.firstname = args['firstname']
                user.lastname = args['lastname']
                if args['user_title'] is not None:
                    user.user_title = args['user_title']
                user.set_password(args['password'])
                user.agree_to_policy()
                error = responses.accept_invitation(invited_guest, commit=False)
                if error:
                    db.session.rollback()
                    return error
                db.session.commit()
            else:
                db.session.rollback()
                user = None
                db.session.refresh(invited_guest)

        if user is None:
            error = responses.accept_invitation(invited_guest)
            if error:
                return error

        body = {'status': invited_guest.status.value}
        if user is not None:
            roles = db.session.query(EventRole).filter(EventRole.user_id == user.id).all()
            body['login'] = user_info(user, roles)
        return body, 200


class GuestInvitationRejectAPI(restful.Resource):

    def post(self):
        args = _reject_parser('token').parse_args()
        token = args['token']

        invited_guest = _invitation_for_token(token)
        if invited_guest is None:
            return errors.INVITATION_NOT_FOUND
        if responses.is_expired(invited_guest):
            return errors.INVITATION_EXPIRED
        note, decline_offer, error = _parse_decline_args(args)
        if error:
            return error

        user_id = invited_guest.user_id
        return responses.decline_invitation(invited_guest, note, decline_offer, user_id), 200


class InvitedGuestRespondAPI(restful.Resource):

    @auth_required
    def post(self):
        req_parser = _reject_parser('response')
        req_parser.add_argument('event_id', type=int, required=True)
        args = req_parser.parse_args()
        user_id = g.current_user['id']

        if args['response'] not in ('accept', 'reject'):
            return {'message': "response must be 'accept' or 'reject'."}, 400

        invited_guest = invited_guest_repository.get_for_event_and_user(args['event_id'], user_id)
        if invited_guest is None:
            return errors.INVITATION_NOT_FOUND
        if responses.is_expired(invited_guest):
            return errors.INVITATION_EXPIRED

        if args['response'] == 'accept':
            error = responses.accept_invitation(invited_guest)
            if error:
                return error
            return {'status': invited_guest.status.value}, 200

        note, decline_offer, error = _parse_decline_args(args)
        if error:
            return error
        return responses.decline_invitation(invited_guest, note, decline_offer, user_id), 200


class InvitedGuestResetAPI(restful.Resource):

    @auth_required
    @event_admin_required
    def post(self, event_id):
        req_parser = reqparse.RequestParser()
        req_parser.add_argument('invited_guest_id', type=int, required=True)
        req_parser.add_argument('language', type=str, required=False)
        args = req_parser.parse_args()

        invited_guest = invited_guest_repository.get_by_id(args['invited_guest_id'])
        if invited_guest is None or invited_guest.event_id != event_id:
            return errors.INVITED_GUEST_NOT_FOUND

        error = responses.reset_invitation(invited_guest)
        if error:
            return error
        user = user_repository.get_by_id(invited_guest.user_id)
        try:
            # Commits the reset together with the queued email.
            responses.send_invitation_email(invited_guest, user, invited_guest.event)
        except Exception as e:
            db.session.rollback()
            LOGGER.error('Failed to send invitation email to guest with user Id {}, due to {}'.format(user.id, e))
            return errors.INVITED_GUEST_EMAIL_FAILED
        return InvitedGuestAPI._serialize_invited_guest(invited_guest, args['language'] or 'en'), 200
