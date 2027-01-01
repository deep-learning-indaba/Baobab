from flask import g, request
import flask_restful as restful

from app import db
from app.events.models import EVENT_CREATOR_ROLE, Event, EventGroup, EventGroupRole
from app.organisation.api import org_admin_required
from app.organisation.repository import OrganisationRepository as organisation_repository
from app.users.models import AppUser
from app.users.repository import UserRepository as user_repository
from app.utils.auth import auth_required
from app.utils.errors import (EVENT_GROUP_CREATOR_NOT_FOUND, EVENT_GROUP_INVALID, EVENT_GROUP_NOT_FOUND,
                              EVENT_NOT_FOUND, FORBIDDEN, USER_NOT_FOUND)

NAME_MAX_LENGTH = 100


def _group_json(group):
    return {'id': group.id, 'name': group.name, 'sort_order': group.sort_order}


def _event_json(event, language):
    return {
        'id': event.id,
        'key': event.key,
        'name': event.get_name(event.resolve_language(language)),
        'event_type': event.event_type.value.upper(),
        'start_date': event.start_date.isoformat() if event.start_date else None,
        'end_date': event.end_date.isoformat() if event.end_date else None,
        'event_group_id': event.event_group_id,
    }


def _org_groups():
    return (EventGroup.query
            .filter_by(organisation_id=g.organisation.id)
            .order_by(EventGroup.sort_order, EventGroup.id)
            .all())


def _find_group(group_id):
    return EventGroup.query.filter_by(id=group_id, organisation_id=g.organisation.id).first()


def _creators_json(group):
    creators = (AppUser.query
                .join(EventGroupRole, EventGroupRole.user_id == AppUser.id)
                .filter(EventGroupRole.event_group_id == group.id,
                        EventGroupRole.role == EVENT_CREATOR_ROLE)
                .order_by(AppUser.lastname, AppUser.firstname, AppUser.id)
                .all())
    return [{'user_id': u.id, 'firstname': u.firstname, 'lastname': u.lastname, 'email': u.email}
            for u in creators]


def _validate_name(body):
    """Returns (cleaned name dict, None) or (None, error response)."""
    name = body.get('name') if isinstance(body, dict) else None
    if not isinstance(name, dict):
        return None, EVENT_GROUP_INVALID('A name is required.')

    language_codes = organisation_repository.get_by_id(g.organisation.id).language_codes
    cleaned = {}
    for code, value in name.items():
        if code not in language_codes:
            return None, EVENT_GROUP_INVALID('Unknown language: {}.'.format(code))
        if value is None:
            value = ''
        if not isinstance(value, str):
            return None, EVENT_GROUP_INVALID('Names must be text.')
        value = value.strip()
        if len(value) > NAME_MAX_LENGTH:
            return None, EVENT_GROUP_INVALID(
                'Names can be at most {} characters.'.format(NAME_MAX_LENGTH))
        if value:
            cleaned[code] = value

    if not language_codes or language_codes[0] not in cleaned:
        return None, EVENT_GROUP_INVALID('A name in the primary language is required.')
    return cleaned, None


class EventGroupListAPI(restful.Resource):
    @auth_required
    def get(self):
        return [_group_json(group) for group in _org_groups()], 200

    @org_admin_required
    def post(self):
        name, error = _validate_name(request.get_json(silent=True))
        if error:
            return error

        existing = _org_groups()
        sort_order = existing[-1].sort_order + 1 if existing else 0
        group = EventGroup(g.organisation.id, name, sort_order)
        db.session.add(group)
        db.session.commit()
        return _group_json(group), 201


class EventGroupAPI(restful.Resource):
    @org_admin_required
    def put(self, group_id):
        group = _find_group(group_id)
        if group is None:
            return EVENT_GROUP_NOT_FOUND

        name, error = _validate_name(request.get_json(silent=True))
        if error:
            return error

        group.name = name
        db.session.commit()
        return _group_json(group), 200

    @org_admin_required
    def delete(self, group_id):
        group = _find_group(group_id)
        if group is None:
            return EVENT_GROUP_NOT_FOUND

        Event.query.filter_by(event_group_id=group.id).update({'event_group_id': None})
        EventGroupRole.query.filter_by(event_group_id=group.id).delete()
        db.session.delete(group)
        db.session.flush()
        for index, remaining in enumerate(_org_groups()):
            remaining.sort_order = index
        db.session.commit()
        return {}, 200


class EventGroupCreatorListAPI(restful.Resource):
    @org_admin_required
    def get(self, group_id):
        group = _find_group(group_id)
        if group is None:
            return EVENT_GROUP_NOT_FOUND
        return _creators_json(group), 200

    @org_admin_required
    def post(self, group_id):
        group = _find_group(group_id)
        if group is None:
            return EVENT_GROUP_NOT_FOUND

        body = request.get_json(silent=True)
        email = body.get('email') if isinstance(body, dict) else None
        if not isinstance(email, str) or not email.strip():
            return EVENT_GROUP_INVALID('An email is required.')

        user = user_repository.get_by_email(email.strip(), g.organisation.id)
        if user is None or user.is_deleted:
            return USER_NOT_FOUND

        existing = EventGroupRole.query.filter_by(
            event_group_id=group.id, user_id=user.id, role=EVENT_CREATOR_ROLE).first()
        if existing is not None:
            return EVENT_GROUP_INVALID('This user is already an event creator for this group.')

        db.session.add(EventGroupRole(EVENT_CREATOR_ROLE, user.id, group.id))
        db.session.commit()
        return _creators_json(group), 201


class EventGroupCreatorAPI(restful.Resource):
    @org_admin_required
    def delete(self, group_id, user_id):
        group = _find_group(group_id)
        if group is None:
            return EVENT_GROUP_NOT_FOUND

        role = EventGroupRole.query.filter_by(
            event_group_id=group.id, user_id=user_id, role=EVENT_CREATOR_ROLE).first()
        if role is None:
            return EVENT_GROUP_CREATOR_NOT_FOUND

        db.session.delete(role)
        db.session.commit()
        return _creators_json(group), 200


class EventGroupOrderAPI(restful.Resource):
    @org_admin_required
    def put(self):
        body = request.get_json(silent=True)
        ordered_ids = body.get('ordered_ids') if isinstance(body, dict) else None
        if not isinstance(ordered_ids, list) or any(
                not isinstance(i, int) or isinstance(i, bool) for i in ordered_ids):
            return EVENT_GROUP_INVALID('ordered_ids must be a list of event group ids.')

        groups = {group.id: group for group in _org_groups()}
        if len(ordered_ids) != len(set(ordered_ids)) or set(ordered_ids) != set(groups):
            return EVENT_GROUP_INVALID('ordered_ids must contain each event group exactly once.')

        for index, group_id in enumerate(ordered_ids):
            groups[group_id].sort_order = index
        db.session.commit()
        return [_group_json(groups[group_id]) for group_id in ordered_ids], 200


class EventGroupEventListAPI(restful.Resource):
    """GET /api/v1/event-groups/events   every event for organisation admins; for event
    creators, the events in the groups they create in"""

    @auth_required
    def get(self):
        user = user_repository.get_by_id(g.current_user['id'])
        if user is None or user.organisation_id != g.organisation.id:
            return FORBIDDEN

        query = Event.query.filter_by(organisation_id=g.organisation.id)
        if not user.is_admin:
            group_ids = [r.event_group_id for r in user.event_group_roles if r.role == EVENT_CREATOR_ROLE]
            if not group_ids:
                return FORBIDDEN
            query = query.filter(Event.event_group_id.in_(group_ids))

        language = request.args.get('language')
        events = query.order_by(Event.start_date.desc(), Event.id.desc()).all()
        return [_event_json(event, language) for event in events], 200


class EventGroupEventAPI(restful.Resource):
    @org_admin_required
    def put(self, event_id):
        event = Event.query.filter_by(id=event_id, organisation_id=g.organisation.id).first()
        if event is None:
            return EVENT_NOT_FOUND

        body = request.get_json(silent=True)
        if not isinstance(body, dict) or 'event_group_id' not in body:
            return EVENT_GROUP_INVALID('event_group_id is required (use null to clear it).')

        group_id = body['event_group_id']
        if group_id is None:
            event.event_group_id = None
        else:
            if not isinstance(group_id, int) or isinstance(group_id, bool):
                return EVENT_GROUP_INVALID('event_group_id must be an id or null.')
            group = _find_group(group_id)
            if group is None:
                return EVENT_GROUP_NOT_FOUND
            event.event_group_id = group.id

        db.session.commit()
        return _event_json(event, request.args.get('language')), 200
