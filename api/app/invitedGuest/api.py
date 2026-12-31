
from flask_restful import reqparse, fields, marshal_with
import flask_restful as restful
from sqlalchemy.exc import IntegrityError

from app.utils.auth import auth_required, event_admin_required
from app import LOGGER
from app import db
from flask import g

from app.users.models import AppUser
from app.invitedGuest.models import InvitedGuest
from app.invitedGuest import responses
from app.utils.errors import (
    EVENT_NOT_FOUND,
    USER_NOT_FOUND,
    ADD_INVITED_GUEST_FAILED,
    INVITED_GUEST_FOR_EVENT_EXISTS,
    FORBIDDEN,
    INVITED_GUEST_EMAIL_FAILED,
    INVITED_GUEST_NOT_FOUND,
    DELETE_INVITED_GUEST_FAILED,
    EMAIL_IN_USE,
    POLICY_NOT_AGREED,
)
from app.invitedGuest.mixins import InvitedGuestListMixin, InvitedGuestTagMixin
from app.users import api as UserAPI
from app.users.mixins import SignupMixin
from app.users.repository import UserRepository as user_repository
from app.events.repository import EventRepository as event_repository
from app.invitedGuest.repository import InvitedGuestRepository as invited_guest_repository
from app.utils import misc
from app.email_template.service import queue_email
from app.utils.language import translation_for

user_profile_list_fields = {
    'user_id': fields.Integer,
    'email': fields.String,
    'firstname': fields.String,
    'lastname': fields.String,
    'user_title': fields.String,
}

invited_guest = {
    'invited_guest_id': fields.Integer,
    'event_id': fields.Integer,
    'user': user_profile_list_fields,
    'role': fields.String,
    'tags': fields.Raw,
    'status': fields.String,
    'responded_at': fields.DateTime(dt_format='iso8601'),
    'rejection_note': fields.String,
}

def invitedGuest_info(invitedGuest, user):
    return {
        'invitedGuest_id': invitedGuest.id,
        'event_id': invitedGuest.event_id,
        'user_id': invitedGuest.user_id,
        'role': invitedGuest.role,
        'fullname': user.formal_name
    }

def _serialize_tag(tag, language):
    translation = tag.get_translation(language)
    if translation is None:
        LOGGER.warn('Could not find {} translation for tag id {}'.format(language, tag.id))
        translation = translation_for(tag, 'en')
    return {
        'id': tag.id,
        'event_id': tag.event_id,
        'tag_type': tag.tag_type.value.upper(),
        'name': translation.name,
        'description': translation.description
    }

class InvitedGuestAPI(restful.Resource):

    @staticmethod
    def _serialize_invited_guest(invited_guest, language):
        return {
            'invited_guest_id': invited_guest.id,
            'event_id': invited_guest.event_id,
            'user_id': invited_guest.user_id,
            'role': invited_guest.role,
            'tags': [_serialize_tag(it.tag, language) for it in invited_guest.invited_guest_tags],
            'status': invited_guest.status.value,
            'responded_at': invited_guest.responded_at.isoformat() if invited_guest.responded_at else None,
            'rejection_note': invited_guest.rejection_note,
        }
    
    @auth_required
    def get(self):
        req_parser = reqparse.RequestParser()
        req_parser.add_argument('event_id', type=int, required=True)
        req_parser.add_argument('invited_guest_id', type=int, required=True)
        req_parser.add_argument('language', type=str, required=True)
        args = req_parser.parse_args()
        event_id = args['event_id']
        invited_guest_id = args['invited_guest_id']
        language = args['language']
        current_user_id = g.current_user['id']

        current_user = user_repository.get_by_id(current_user_id)
        if not (current_user.is_event_admin(event_id) or current_user.is_admin):
            return FORBIDDEN
    
        invited_guest = invited_guest_repository.get_by_id(invited_guest_id)
        if not invited_guest or invited_guest.event_id != event_id:
            return INVITED_GUEST_NOT_FOUND

        return InvitedGuestAPI._serialize_invited_guest(invited_guest, language)
        
    @auth_required
    def post(self, send_email=True):
        req_parser = reqparse.RequestParser()
        req_parser.add_argument('event_id', type=int, required=True)
        req_parser.add_argument('email', type=str, required=True)
        req_parser.add_argument('role', type=str, required=True)
        req_parser.add_argument('tag_ids', type=list, required=False, location='json')
        args = req_parser.parse_args()
        event_id = args['event_id']
        email = args['email']
        role = args['role']
        tag_ids = args['tag_ids']

        current_user = user_repository.get_by_id(g.current_user['id'])
        if not current_user.is_event_admin(event_id):
            return FORBIDDEN

        user = user_repository.get_by_email(email, g.organisation.id)

        if not user:
            return USER_NOT_FOUND

        event = event_repository.get_by_id(event_id)
        if not event:
            return EVENT_NOT_FOUND

        existingInvitedGuest = invited_guest_repository.get_for_event_and_user(event_id, user.id)

        if existingInvitedGuest:
            return INVITED_GUEST_FOR_EVENT_EXISTS

        try:
            invitedGuest = invited_guest_repository.add_invited_guest(event_id, user.id, role, tag_ids, commit=False)
        except IntegrityError:
            db.session.rollback()
            LOGGER.error(
                "Failed to add invited guest: {}".format(email))
            return ADD_INVITED_GUEST_FAILED

        if send_email:
            try:
                responses.send_invitation_email(invitedGuest, user, event, commit=False)
                db.session.commit()
            except Exception as e:
                db.session.rollback()
                LOGGER.error('Failed to send email to invited guest with user Id {}, due to {}'.format(user.id, e))
                return INVITED_GUEST_EMAIL_FAILED
        else:
            db.session.commit()

        return invitedGuest_info(invitedGuest, user), 201

    @auth_required
    @event_admin_required
    def delete(self, event_id):
        req_parser = reqparse.RequestParser()
        req_parser.add_argument('invited_guest_id', type=int, required=True)
        args = req_parser.parse_args()
        invited_guest_id = args['invited_guest_id']

        invited_guest = invited_guest_repository.get_by_id(invited_guest_id)
        if not invited_guest or invited_guest.event_id != event_id:
            return INVITED_GUEST_NOT_FOUND
        role = invited_guest.role

        event = event_repository.get_by_id(event_id)
        user = user_repository.get_by_id(invited_guest.user_id)

        try:
            invited_guest_repository.delete_invited_guest(invited_guest_id, commit=False)
            try:
                with db.session.begin_nested():
                    queue_email('guest-removal', user, event=event, context={'guest': role})
                    db.session.flush()
            except Exception as e:
                LOGGER.error('Failed to send removal email to guest with user Id {}, due to {}'.format(user.id, e))
            db.session.commit()
        except Exception as e:
            db.session.rollback()
            LOGGER.error('Failed to delete invited guest with user Id {}, due to {}'.format(user.id, e))
            return DELETE_INVITED_GUEST_FAILED

        return {"invited_guest_id": invited_guest_id}, 200

class InvitedGuestTagAPI(restful.Resource, InvitedGuestTagMixin):
    @event_admin_required
    def post(self, event_id):
        args = self.req_parser.parse_args()
        tag_id = args['tag_id']
        invited_guest_id = args['invited_guest_id']
        language = args['language']

        invited_guest = invited_guest_repository.get_by_id(invited_guest_id)
        if not invited_guest or invited_guest.event_id != event_id:
            return INVITED_GUEST_NOT_FOUND

        invited_guest_tag = invited_guest_repository.tag_invited_guest(invited_guest_id, tag_id)
        return _serialize_tag(invited_guest_tag.tag, language), 201

    @event_admin_required
    def delete(self, event_id):
        args = self.req_parser.parse_args()

        tag_id = args['tag_id']
        invited_guest_id = args['invited_guest_id']

        invited_guest = invited_guest_repository.get_by_id(invited_guest_id)
        if not invited_guest or invited_guest.event_id != event_id:
            return INVITED_GUEST_NOT_FOUND

        invited_guest_repository.remove_tag_from_invited_guest(invited_guest_id, tag_id)

        return {}, 200

class CreateUser(SignupMixin, restful.Resource):

    @auth_required
    def post(self):
        args = self.req_parser.parse_args()

        guest_parser = reqparse.RequestParser()
        guest_parser.add_argument('event_id', type=int, required=True)
        guest_parser.add_argument('role', type=str, required=True)
        guest_parser.add_argument('tag_ids', type=list, required=False, location='json')
        guest_args = guest_parser.parse_args()
        event_id = guest_args['event_id']
        role = guest_args['role']
        tag_ids = guest_args['tag_ids']

        current_user = user_repository.get_by_id(g.current_user['id'])
        if not current_user.is_event_admin(event_id):
            return FORBIDDEN

        if not args['policy_agreed']:
            return POLICY_NOT_AGREED

        email = args['email']
        if user_repository.get_by_email(email, g.organisation.id) is not None:
            LOGGER.info("email: {} already in use".format(email))
            return EMAIL_IN_USE

        event = event_repository.get_by_id(event_id)
        if not event:
            return EVENT_NOT_FOUND

        user = AppUser(
            email=email,
            firstname=args['firstname'],
            lastname=args['lastname'],
            user_title=args['user_title'],
            password=UserAPI.UserAPI().randomPassword(),
            organisation_id=g.organisation.id,
        )
        user.user_primaryLanguage = args['language']
        user.verified_email = True
        db.session.add(user)

        try:
            db.session.flush()
        except IntegrityError:
            db.session.rollback()
            LOGGER.error("email: {} already in use".format(email))
            return EMAIL_IN_USE

        try:
            invited_guest = invited_guest_repository.add_invited_guest(
                event_id, user.id, role, tag_ids, commit=False
            )
            invited_guest.account_setup_required = True
        except IntegrityError:
            db.session.rollback()
            LOGGER.error("Failed to add invited guest: {}".format(email))
            return ADD_INVITED_GUEST_FAILED

        try:
            responses.send_invitation_email(invited_guest, user, event, commit=False)
            db.session.commit()
        except Exception as e:
            db.session.rollback()
            LOGGER.error('Failed to send email for invited guest with user Id {} due to: {}'.format(user.id, e))
            return INVITED_GUEST_EMAIL_FAILED

        return invitedGuest_info(invited_guest, user), 201


class InvitedGuestView():
    def __init__(self, invitedGuest, language: str):
        self.invited_guest_id = invitedGuest.InvitedGuest.id
        self.event_id = invitedGuest.InvitedGuest.event_id
        self.role = invitedGuest.InvitedGuest.role
        self.status = invitedGuest.InvitedGuest.status.value
        self.responded_at = invitedGuest.InvitedGuest.responded_at
        self.rejection_note = invitedGuest.InvitedGuest.rejection_note
        self.user_id = invitedGuest.AppUser.id
        self.email = invitedGuest.AppUser.email
        self.firstname = invitedGuest.AppUser.firstname
        self.lastname = invitedGuest.AppUser.lastname
        self.user_title = invitedGuest.AppUser.user_title
        self.tags = [_serialize_tag(it.tag, language) for it in invitedGuest.InvitedGuest.invited_guest_tags]


class InvitedGuestList(InvitedGuestListMixin, restful.Resource):

    @marshal_with(invited_guest)
    @auth_required
    def get(self):
        args = self.req_parser.parse_args()
        event_id = args['event_id']
        language = args['language']
        current_user_id = g.current_user['id']

        current_user = user_repository.get_by_id(current_user_id)
        if not (current_user.is_event_admin(event_id) or current_user.is_admin):
            return FORBIDDEN

        invited_guests = db.session.query(InvitedGuest, AppUser).filter_by(event_id=event_id).join(
            AppUser, InvitedGuest.user_id == AppUser.id).all()

        views = [InvitedGuestView(invited_guest, language)
                 for invited_guest in invited_guests]
        return views


class CheckIfInvitedGuest(InvitedGuestListMixin, restful.Resource):
    @auth_required
    def get(self):
        args = self.req_parser.parse_args()
        event_id = args['event_id']
        current_user_id = g.current_user['id']

        existing_invited_guest = invited_guest_repository.get_active_for_event_and_user(event_id, current_user_id)

        try:
            if existing_invited_guest is None:
                return "Not an invited guest", 404
            else:
                return "Invited Guest", 200
        except Exception as e:
            return 'Could not access DB', 400
