from functools import wraps

from flask import g, request
import flask_restful as restful

from app import db
from app.events.models import Event
from app.organisers.models import OrganiserCommittee, OrganiserMembership, OrganiserRole, Organiser
from app.users.repository import UserRepository as user_repository
from app.utils import errors
from app.utils.auth import get_user_from_request

NAME_MAX_LENGTH = 100
ROLE_NAME_MAX_LENGTH = 60
EMAIL_MAX_LENGTH = 255


def organiser_editor_required(func):
    """Requires an event admin of the event in the URL, from the caller's own organisation.

    The organisation check matters because is_event_admin is true for a site admin of any
    organisation. The event is made available as g.organiser_event.
    """
    @wraps(func)
    def wrapper(*args, **kwargs):
        user = get_user_from_request()
        if not user:
            return errors.UNAUTHORIZED

        event_id = kwargs.get('event_id')
        event = Event.query.filter_by(id=event_id, organisation_id=g.organisation.id).first()
        if event is None:
            return errors.EVENT_NOT_FOUND

        user_info = user_repository.get_by_id(user['id'])
        if (not user_info or user_info.organisation_id != event.organisation_id
                or not user_info.is_event_admin(event_id)):
            return errors.FORBIDDEN

        g.current_user = user
        g.organiser_event = event
        return func(*args, **kwargs)

    return wrapper


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _clean_texts(value, event, label, max_length, primary_required):
    """Returns (cleaned {language: text} dict, None) or (None, error response)."""
    if not isinstance(value, dict):
        return None, errors.ORGANISERS_INVALID('A {} is required.'.format(label))

    languages = event.effective_languages
    cleaned = {}
    for code, text in value.items():
        if code not in languages:
            return None, errors.ORGANISERS_INVALID('Unknown language: {}.'.format(code))
        if text is None:
            text = ''
        if not isinstance(text, str):
            return None, errors.ORGANISERS_INVALID('The {} must be text.'.format(label))
        text = text.strip()
        if len(text) > max_length:
            return None, errors.ORGANISERS_INVALID(
                'The {} can be at most {} characters.'.format(label, max_length))
        if text:
            cleaned[code] = text

    if primary_required and event.primary_language not in cleaned:
        return None, errors.ORGANISERS_INVALID(
            'A {} in the primary language is required.'.format(label))
    return cleaned, None


def _clean_email(value):
    """Returns (cleaned email or None, None) or (None, error response)."""
    if value is None:
        return None, None
    if not isinstance(value, str):
        return None, errors.ORGANISERS_INVALID('The email must be text.')
    value = value.strip()
    if not value:
        return None, None
    local, _, domain = value.partition('@')
    if len(value) > EMAIL_MAX_LENGTH or value.count('@') != 1 or not local or not domain:
        return None, errors.ORGANISERS_INVALID('The email address is not valid.')
    return value, None


def _committee_json(committee):
    return {
        'id': committee.id,
        'name': committee.name,
        'heading': committee.heading,
        'parent_id': committee.parent_id,
        'email': committee.email,
        'show_email': committee.show_email,
        'sort_order': committee.sort_order,
        'members': [{'id': m.id, 'organiser_id': m.organiser_id, 'role_id': m.role_id,
                     'sort_order': m.sort_order} for m in committee.memberships],
    }


def _role_json(role, in_use):
    return {'id': role.id, 'name': role.name, 'in_use': in_use}


def _event_committees(event_id, parent_id):
    return (OrganiserCommittee.query
            .filter_by(event_id=event_id, parent_id=parent_id)
            .order_by(OrganiserCommittee.sort_order, OrganiserCommittee.id)
            .all())


def _find_committee(event_id, committee_id):
    return OrganiserCommittee.query.filter_by(id=committee_id, event_id=event_id).first()


def _find_role(event_id, role_id):
    return OrganiserRole.query.filter_by(id=role_id, event_id=event_id).first()


def _role_in_use(role_id):
    return OrganiserMembership.query.filter_by(role_id=role_id).first() is not None


def _next_sort_order(event_id, parent_id, exclude_id=None):
    siblings = [c for c in _event_committees(event_id, parent_id) if c.id != exclude_id]
    return siblings[-1].sort_order + 1 if siblings else 0


def _renumber_siblings(event_id, parent_id):
    for index, sibling in enumerate(_event_committees(event_id, parent_id)):
        sibling.sort_order = index


def _validate_parent(event_id, parent_id, committee):
    """Returns (parent id, None) or (None, error response). `committee` is None when creating."""
    if parent_id is None:
        return None, None
    if not _is_int(parent_id):
        return None, errors.ORGANISERS_INVALID('parent_id must be a committee id or null.')
    if committee is not None and parent_id == committee.id:
        return None, errors.ORGANISERS_INVALID('A committee cannot be its own parent.')
    parent = _find_committee(event_id, parent_id)
    if parent is None:
        return None, errors.ORGANISERS_INVALID('The parent committee must belong to this event.')
    if parent.parent_id is not None:
        return None, errors.ORGANISERS_INVALID('Committees can only be nested one level deep.')
    if committee is not None and _event_committees(event_id, committee.id):
        return None, errors.ORGANISERS_INVALID('A committee with sub-committees cannot have a parent.')
    return parent_id, None


def _parse_committee(event, body, committee):
    """Validates the keys present in `body`. Returns (changes dict, None) or (None, error response).

    On create (`committee` is None) the name is required; on update an absent key is unchanged.
    """
    if not isinstance(body, dict):
        return None, errors.ORGANISERS_INVALID('A JSON body is required.')

    changes = {}
    if committee is None or 'name' in body:
        name, error = _clean_texts(body.get('name'), event, 'name', NAME_MAX_LENGTH, True)
        if error:
            return None, error
        changes['name'] = name

    if 'heading' in body:
        if body['heading'] is None:
            changes['heading'] = None
        else:
            heading, error = _clean_texts(body['heading'], event, 'heading', NAME_MAX_LENGTH, False)
            if error:
                return None, error
            changes['heading'] = heading or None

    if 'email' in body:
        email, error = _clean_email(body['email'])
        if error:
            return None, error
        changes['email'] = email

    if 'show_email' in body:
        if not isinstance(body['show_email'], bool):
            return None, errors.ORGANISERS_INVALID('show_email must be true or false.')
        changes['show_email'] = body['show_email']

    if 'parent_id' in body:
        parent_id, error = _validate_parent(event.id, body['parent_id'], committee)
        if error:
            return None, error
        changes['parent_id'] = parent_id
    return changes, None


class OrganiserEditorAPI(restful.Resource):
    @organiser_editor_required
    def get(self, event_id):
        top_level = _event_committees(event_id, None)
        committees = []
        for parent in top_level:
            committees.append(parent)
            committees.extend(_event_committees(event_id, parent.id))

        roles = OrganiserRole.query.filter_by(event_id=event_id).all()
        primary = g.organiser_event.primary_language
        roles.sort(key=lambda r: ((r.name or {}).get(primary) or '').lower())
        used = {role_id for (role_id,) in db.session.query(OrganiserMembership.role_id).distinct()}

        return {
            'committees': [_committee_json(c) for c in committees],
            'roles': [_role_json(r, r.id in used) for r in roles],
            'organisers': [],
        }, 200


class OrganiserCommitteeListAPI(restful.Resource):
    @organiser_editor_required
    def post(self, event_id):
        changes, error = _parse_committee(g.organiser_event, request.get_json(silent=True), None)
        if error:
            return error

        parent_id = changes.get('parent_id')
        committee = OrganiserCommittee(
            event_id=event_id, name=changes['name'], heading=changes.get('heading'),
            parent_id=parent_id, email=changes.get('email'),
            show_email=changes.get('show_email', True),
            sort_order=_next_sort_order(event_id, parent_id))
        db.session.add(committee)
        db.session.commit()
        return _committee_json(committee), 201


class OrganiserCommitteeAPI(restful.Resource):
    @organiser_editor_required
    def put(self, event_id, committee_id):
        committee = _find_committee(event_id, committee_id)
        if committee is None:
            return errors.ORGANISER_COMMITTEE_NOT_FOUND

        changes, error = _parse_committee(g.organiser_event, request.get_json(silent=True), committee)
        if error:
            return error

        old_parent_id = committee.parent_id
        new_parent_id = changes.pop('parent_id', old_parent_id)
        for key, value in changes.items():
            setattr(committee, key, value)
        if new_parent_id != old_parent_id:
            committee.sort_order = _next_sort_order(event_id, new_parent_id, committee.id)
            committee.parent_id = new_parent_id
            db.session.flush()
            _renumber_siblings(event_id, old_parent_id)
        db.session.commit()
        return _committee_json(committee), 200

    @organiser_editor_required
    def delete(self, event_id, committee_id):
        committee = _find_committee(event_id, committee_id)
        if committee is None:
            return errors.ORGANISER_COMMITTEE_NOT_FOUND
        if _event_committees(event_id, committee.id):
            return errors.ORGANISER_COMMITTEE_HAS_SUBCOMMITTEES

        organiser_ids = {m.organiser_id for m in committee.memberships}
        parent_id = committee.parent_id
        db.session.delete(committee)
        db.session.flush()
        for organiser_id in organiser_ids:
            if OrganiserMembership.query.filter_by(organiser_id=organiser_id).first() is None:
                organiser = Organiser.query.get(organiser_id)
                if organiser is not None:
                    db.session.delete(organiser)
        _renumber_siblings(event_id, parent_id)
        db.session.commit()
        return {}, 200


class OrganiserCommitteeOrderAPI(restful.Resource):
    @organiser_editor_required
    def put(self, event_id):
        body = request.get_json(silent=True)
        if not isinstance(body, dict) or 'parent_id' not in body:
            return errors.ORGANISERS_INVALID('parent_id is required (use null for top-level committees).')
        parent_id = body['parent_id']
        ordered_ids = body.get('ordered_ids')
        if not isinstance(ordered_ids, list) or not all(_is_int(i) for i in ordered_ids):
            return errors.ORGANISERS_INVALID('ordered_ids must be a list of committee ids.')
        if parent_id is not None and (not _is_int(parent_id) or _find_committee(event_id, parent_id) is None):
            return errors.ORGANISERS_INVALID('The parent committee must belong to this event.')

        siblings = {c.id: c for c in _event_committees(event_id, parent_id)}
        if len(ordered_ids) != len(set(ordered_ids)) or set(ordered_ids) != set(siblings):
            return errors.ORGANISERS_INVALID('ordered_ids must contain each committee exactly once.')

        for index, committee_id in enumerate(ordered_ids):
            siblings[committee_id].sort_order = index
        db.session.commit()
        return [_committee_json(siblings[committee_id]) for committee_id in ordered_ids], 200


class OrganiserRoleListAPI(restful.Resource):
    @organiser_editor_required
    def post(self, event_id):
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            return errors.ORGANISERS_INVALID('A JSON body is required.')
        name, error = _clean_texts(body.get('name'), g.organiser_event, 'name', ROLE_NAME_MAX_LENGTH, True)
        if error:
            return error

        primary = g.organiser_event.primary_language
        for role in OrganiserRole.query.filter_by(event_id=event_id).all():
            existing = ((role.name or {}).get(primary) or '').lower()
            if existing == name[primary].lower():
                return _role_json(role, _role_in_use(role.id)), 200

        role = OrganiserRole(event_id=event_id, name=name)
        db.session.add(role)
        db.session.commit()
        return _role_json(role, False), 201


class OrganiserRoleAPI(restful.Resource):
    @organiser_editor_required
    def put(self, event_id, role_id):
        role = _find_role(event_id, role_id)
        if role is None:
            return errors.ORGANISER_ROLE_NOT_FOUND

        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            return errors.ORGANISERS_INVALID('A JSON body is required.')
        name, error = _clean_texts(body.get('name'), g.organiser_event, 'name', ROLE_NAME_MAX_LENGTH, True)
        if error:
            return error

        role.name = name
        db.session.commit()
        return _role_json(role, _role_in_use(role.id)), 200

    @organiser_editor_required
    def delete(self, event_id, role_id):
        role = _find_role(event_id, role_id)
        if role is None:
            return errors.ORGANISER_ROLE_NOT_FOUND
        if _role_in_use(role.id):
            return errors.ORGANISER_ROLE_IN_USE

        db.session.delete(role)
        db.session.commit()
        return {}, 200
