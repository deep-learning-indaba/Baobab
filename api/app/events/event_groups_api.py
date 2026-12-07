from flask import g, request
import flask_restful as restful

from app import db
from app.events.models import Event, EventGroup
from app.organisation.api import org_admin_required
from app.organisation.repository import OrganisationRepository as organisation_repository
from app.utils.auth import auth_required
from app.utils.errors import EVENT_GROUP_INVALID, EVENT_GROUP_NOT_FOUND, EVENT_NOT_FOUND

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
        db.session.delete(group)
        db.session.flush()
        for index, remaining in enumerate(_org_groups()):
            remaining.sort_order = index
        db.session.commit()
        return {}, 200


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
    @org_admin_required
    def get(self):
        language = request.args.get('language')
        events = (Event.query
                  .filter_by(organisation_id=g.organisation.id)
                  .order_by(Event.start_date.desc(), Event.id.desc())
                  .all())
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
