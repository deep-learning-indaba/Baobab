import re
from functools import wraps

from flask import g, request
import flask_restful as restful

from sqlalchemy import case, func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import joinedload, selectinload

from app import db
from app.events.models import Event
from app.forms.user_lookup import is_linkable_user, linkable_users_query, resolve_lookup_user
from app.organisers.csv_import import CsvImportError, apply_import, plan_import
from app.organisers.models import (Organiser, OrganiserCommittee, OrganiserGender, OrganiserMembership,
                                   OrganiserRole, localised)
from app.organisers.rules import (PERSON_NAME_MAX_LENGTH, ROLE_NAME_MAX_LENGTH, account_status, display_name,
                                  is_valid_email)
from app.profiles.models import MemberProfile
from app.users.models import AppUser
from app.users.repository import UserRepository as user_repository
from app.utils import errors
from app.utils.auth import get_user_from_request

NAME_MAX_LENGTH = 100
SEARCH_MIN_LENGTH = 3
SEARCH_LIMIT = 8
FILE_ID_PATTERN = re.compile(r'^[0-9a-f]{32}$')
LINKEDIN_URL_PATTERN = re.compile(r'^https://([a-z]+\.)?linkedin\.com/')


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
        return None, errors.ORGANISERS_INVALID('required', 'A {} is required.'.format(label), field=label)

    languages = event.effective_languages
    cleaned = {}
    for code, text in value.items():
        if code not in languages:
            return None, errors.ORGANISERS_INVALID('unknown_language', 'Unknown language: {}.'.format(code),
                                                    field=label, language=code)
        if text is None:
            text = ''
        if not isinstance(text, str):
            return None, errors.ORGANISERS_INVALID('not_text', 'The {} must be text.'.format(label), field=label)
        text = text.strip()
        if len(text) > max_length:
            return None, errors.ORGANISERS_INVALID(
                'too_long', 'The {} can be at most {} characters.'.format(label, max_length),
                field=label, max=max_length, language=code)
        if text:
            cleaned[code] = text

    if primary_required and event.primary_language not in cleaned:
        return None, errors.ORGANISERS_INVALID(
            'required', 'A {} in the primary language is required.'.format(label), field=label)
    return cleaned, None


def _clean_email(value):
    """Returns (cleaned email or None, None) or (None, error response)."""
    if value is None:
        return None, None
    if not isinstance(value, str):
        return None, errors.ORGANISERS_INVALID('not_text', 'The email must be text.', field='email')
    value = value.strip()
    if not value:
        return None, None
    if not is_valid_email(value):
        return None, errors.ORGANISERS_INVALID('invalid_email', 'The email address is not valid.', field='email')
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
        return None, errors.ORGANISERS_INVALID('invalid_request', 'parent_id must be a committee id or null.',
                                             field='parent_id')
    if committee is not None and parent_id == committee.id:
        return None, errors.ORGANISERS_INVALID('own_parent', 'A committee cannot be its own parent.',
                                             field='parent_id')
    parent = _find_committee(event_id, parent_id)
    if parent is None:
        return None, errors.ORGANISERS_INVALID('parent_not_found', 'The parent committee must belong to this event.',
                                             field='parent_id')
    if parent.parent_id is not None:
        return None, errors.ORGANISERS_INVALID('nesting_too_deep', 'Committees can only be nested one level deep.',
                                             field='parent_id')
    if committee is not None and _event_committees(event_id, committee.id):
        return None, errors.ORGANISERS_INVALID('subcommittees_cannot_nest',
                                             'A committee with sub-committees cannot have a parent.',
                                             field='parent_id')
    return parent_id, None


def _parse_committee(event, body, committee):
    """Validates the keys present in `body`. Returns (changes dict, None) or (None, error response).

    On create (`committee` is None) the name is required; on update an absent key is unchanged.
    """
    if not isinstance(body, dict):
        return None, errors.ORGANISERS_INVALID('invalid_request', 'A JSON body is required.')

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
            return None, errors.ORGANISERS_INVALID('invalid_request', 'show_email must be true or false.', field='show_email')
        changes['show_email'] = body['show_email']

    if 'parent_id' in body:
        parent_id, error = _validate_parent(event.id, body['parent_id'], committee)
        if error:
            return None, error
        changes['parent_id'] = parent_id
    return changes, None


def _ordered_committees(event_id):
    """All of the event's committees: each top-level one followed by its children."""
    rows = (OrganiserCommittee.query.filter_by(event_id=event_id)
            .order_by(OrganiserCommittee.sort_order, OrganiserCommittee.id).all())
    children = {}
    for row in rows:
        if row.parent_id is not None:
            children.setdefault(row.parent_id, []).append(row)
    ordered = []
    for row in rows:
        if row.parent_id is None:
            ordered.append(row)
            ordered.extend(children.get(row.id, []))
    return ordered


def _organiser_json(organiser, public_user_ids):
    status = account_status(organiser)
    return {
        'id': organiser.id,
        'name': display_name(organiser),
        'entered_name': organiser.name,
        'user_id': organiser.user_id,
        'account_email': organiser.user.email if organiser.user else None,
        'account_status': status,
        'email': organiser.email,
        'show_email': organiser.show_email,
        'gender': organiser.gender,
        'profile_public': status == 'active' and organiser.user_id in public_user_ids,
        'committee_ids': sorted(m.committee_id for m in organiser.memberships),
    }


def _public_user_ids(user_ids):
    user_ids = [u for u in user_ids if u is not None]
    if not user_ids:
        return set()
    return {user_id for (user_id,) in db.session.query(MemberProfile.user_id).filter(
        MemberProfile.user_id.in_(user_ids), MemberProfile.visibility == 'public')}


def _event_organisers_json(event_id):
    organisers = (Organiser.query.filter_by(event_id=event_id)
                  .options(joinedload(Organiser.user)).order_by(Organiser.id).all())
    public_user_ids = _public_user_ids([o.user_id for o in organisers])
    organisers.sort(key=lambda o: (display_name(o).lower(), o.id))
    return [_organiser_json(o, public_user_ids) for o in organisers]


def _single_organiser_json(organiser):
    return _organiser_json(organiser, _public_user_ids([organiser.user_id]))


def _clean_person_name(value):
    """Returns (name with whitespace collapsed, None) or (None, error response)."""
    if not isinstance(value, str) or not value.strip():
        return None, errors.ORGANISERS_INVALID('required', 'A name is required.', field='name')
    value = ' '.join(value.split())
    if len(value) > PERSON_NAME_MAX_LENGTH:
        return None, errors.ORGANISERS_INVALID(
            'too_long', 'The name can be at most {} characters.'.format(PERSON_NAME_MAX_LENGTH),
            field='name', max=PERSON_NAME_MAX_LENGTH)
    return value, None


def _already_linked(event_id, user_id, exclude_id=None):
    """The organiser of this event linked to the account, if any."""
    query = Organiser.query.filter_by(event_id=event_id, user_id=user_id)
    if exclude_id is not None:
        query = query.filter(Organiser.id != exclude_id)
    return query.options(joinedload(Organiser.user)).first()


def _already_linked_response(organiser):
    return errors.ORGANISER_ACCOUNT_ALREADY_LINKED(organiser.id, display_name(organiser))


def _find_membership(event_id, membership_id):
    return (OrganiserMembership.query
            .join(OrganiserCommittee, OrganiserMembership.committee_id == OrganiserCommittee.id)
            .filter(OrganiserMembership.id == membership_id, OrganiserCommittee.event_id == event_id)
            .first())


def _membership_json(membership):
    return {'id': membership.id, 'organiser_id': membership.organiser_id,
            'committee_id': membership.committee_id, 'role_id': membership.role_id,
            'sort_order': membership.sort_order}


def _parse_role_id(event_id, body):
    """Returns (role id, None) or (None, error response)."""
    role_id = body.get('role_id') if isinstance(body, dict) else None
    if not _is_int(role_id) or _find_role(event_id, role_id) is None:
        return None, errors.ORGANISERS_INVALID('role_not_found', 'role_id must be a role of this event.',
                                             field='role_id')
    return role_id, None


class OrganiserEditorAPI(restful.Resource):
    @organiser_editor_required
    def get(self, event_id):
        committees = _ordered_committees(event_id)

        roles = OrganiserRole.query.filter_by(event_id=event_id).all()
        primary = g.organiser_event.primary_language
        roles.sort(key=lambda r: ((r.name or {}).get(primary) or '').lower())
        used = {role_id for (role_id,) in
                db.session.query(OrganiserMembership.role_id)
                .join(OrganiserCommittee, OrganiserMembership.committee_id == OrganiserCommittee.id)
                .filter(OrganiserCommittee.event_id == event_id).distinct()}

        return {
            'committees': [_committee_json(c) for c in committees],
            'roles': [_role_json(r, r.id in used) for r in roles],
            'organisers': _event_organisers_json(event_id),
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
            return errors.ORGANISERS_INVALID('invalid_request',
                                           'parent_id is required (use null for top-level committees).')
        parent_id = body['parent_id']
        ordered_ids = body.get('ordered_ids')
        if not isinstance(ordered_ids, list) or not all(_is_int(i) for i in ordered_ids):
            return errors.ORGANISERS_INVALID('invalid_request', 'ordered_ids must be a list of committee ids.')
        if parent_id is not None and (not _is_int(parent_id) or _find_committee(event_id, parent_id) is None):
            return errors.ORGANISERS_INVALID('list_changed', 'The parent committee must belong to this event.')

        siblings = {c.id: c for c in _event_committees(event_id, parent_id)}
        if len(ordered_ids) != len(set(ordered_ids)) or set(ordered_ids) != set(siblings):
            return errors.ORGANISERS_INVALID('list_changed', 'ordered_ids must contain each committee exactly once.')

        for index, committee_id in enumerate(ordered_ids):
            siblings[committee_id].sort_order = index
        db.session.commit()
        return [_committee_json(siblings[committee_id]) for committee_id in ordered_ids], 200


class OrganiserRoleListAPI(restful.Resource):
    @organiser_editor_required
    def post(self, event_id):
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            return errors.ORGANISERS_INVALID('invalid_request', 'A JSON body is required.')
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
            return errors.ORGANISERS_INVALID('invalid_request', 'A JSON body is required.')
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


class OrganiserCommitteeMemberListAPI(restful.Resource):
    @organiser_editor_required
    def post(self, event_id, committee_id):
        committee = _find_committee(event_id, committee_id)
        if committee is None:
            return errors.ORGANISER_COMMITTEE_NOT_FOUND

        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            return errors.ORGANISERS_INVALID('invalid_request', 'A JSON body is required.')
        role_id, error = _parse_role_id(event_id, body)
        if error:
            return error
        if ('organiser_id' in body) == ('name' in body):
            return errors.ORGANISERS_INVALID('invalid_request', 'Send either organiser_id or name.')

        if 'organiser_id' in body:
            organiser_id = body['organiser_id']
            if not _is_int(organiser_id):
                return errors.ORGANISERS_INVALID('invalid_request', 'organiser_id must be a person id.')
            organiser = Organiser.query.filter_by(id=organiser_id, event_id=event_id).first()
            if organiser is None:
                return errors.ORGANISER_NOT_FOUND
            if any(m.committee_id == committee.id for m in organiser.memberships):
                return errors.ORGANISER_ALREADY_MEMBER
        else:
            name, error = _clean_person_name(body['name'])
            if error:
                return error
            email, error = _clean_email(body.get('email'))
            if error:
                return error
            user = resolve_lookup_user(email, g.organiser_event.organisation_id) if email else None
            if user is not None:
                linked = _already_linked(event_id, user.id)
                if linked is not None:
                    return _already_linked_response(linked)
            organiser = Organiser(event_id=event_id, name=name, email=email,
                                  user_id=user.id if user else None)
            db.session.add(organiser)
            try:
                db.session.flush()
            except IntegrityError:
                # Another request linked the same account to someone on this event first.
                db.session.rollback()
                linked = _already_linked(event_id, user.id) if user is not None else None
                if linked is None:
                    raise
                return _already_linked_response(linked)

        members = committee.memberships
        membership = OrganiserMembership(
            organiser_id=organiser.id, committee_id=committee.id, role_id=role_id,
            sort_order=members[-1].sort_order + 1 if members else 0)
        db.session.add(membership)
        db.session.commit()
        return {'membership': _membership_json(membership),
                'organiser': _single_organiser_json(organiser)}, 201


class OrganiserCommitteeImportAPI(restful.Resource):
    """Adds people to a committee from CSV text. With dry_run, only reports what each row would do."""

    @organiser_editor_required
    def post(self, event_id, committee_id):
        committee = _find_committee(event_id, committee_id)
        if committee is None:
            return errors.ORGANISER_COMMITTEE_NOT_FOUND

        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            return errors.ORGANISERS_INVALID('invalid_request', 'A JSON body is required.')
        dry_run = body.get('dry_run', False)
        if not isinstance(dry_run, bool):
            return errors.ORGANISERS_INVALID('invalid_request', 'dry_run must be true or false.', field='dry_run')

        try:
            plan = plan_import(g.organiser_event, committee, body.get('csv'))
        except CsvImportError as error:
            return errors.ORGANISERS_INVALID(error.code, error.message, field='csv', **error.params)
        if dry_run:
            return plan, 200
        if plan['errors']:
            return dict(plan, message='Some rows have errors, so nobody was added.', code='csv_has_errors'), 400

        try:
            apply_import(g.organiser_event, committee, plan)
            db.session.commit()
        except IntegrityError:
            # Since the plan was made, someone else linked one of its accounts to a person on this
            # event, or added one of its people to the committee.
            db.session.rollback()
            return {'message': 'The organisers changed while importing. Nobody was added; try again.',
                    'code': 'list_changed'}, 409
        return plan, 201


class OrganiserCommitteeMemberOrderAPI(restful.Resource):
    @organiser_editor_required
    def put(self, event_id, committee_id):
        committee = _find_committee(event_id, committee_id)
        if committee is None:
            return errors.ORGANISER_COMMITTEE_NOT_FOUND

        body = request.get_json(silent=True)
        ordered_ids = body.get('ordered_ids') if isinstance(body, dict) else None
        if not isinstance(ordered_ids, list) or not all(_is_int(i) for i in ordered_ids):
            return errors.ORGANISERS_INVALID('invalid_request', 'ordered_ids must be a list of membership ids.')

        members = {m.id: m for m in committee.memberships}
        if len(ordered_ids) != len(set(ordered_ids)) or set(ordered_ids) != set(members):
            return errors.ORGANISERS_INVALID('list_changed', 'ordered_ids must contain each member exactly once.')

        for index, membership_id in enumerate(ordered_ids):
            members[membership_id].sort_order = index
        db.session.commit()
        return [_membership_json(members[membership_id]) for membership_id in ordered_ids], 200


class OrganiserMembershipAPI(restful.Resource):
    @organiser_editor_required
    def put(self, event_id, membership_id):
        membership = _find_membership(event_id, membership_id)
        if membership is None:
            return errors.ORGANISER_MEMBERSHIP_NOT_FOUND
        role_id, error = _parse_role_id(event_id, request.get_json(silent=True))
        if error:
            return error

        membership.role_id = role_id
        db.session.commit()
        return _membership_json(membership), 200

    @organiser_editor_required
    def delete(self, event_id, membership_id):
        membership = _find_membership(event_id, membership_id)
        if membership is None:
            return errors.ORGANISER_MEMBERSHIP_NOT_FOUND

        organiser = membership.organiser
        committee_id = membership.committee_id
        db.session.delete(membership)
        db.session.flush()
        db.session.expire(organiser, ['memberships'])

        remaining = (OrganiserMembership.query.filter_by(committee_id=committee_id)
                     .order_by(OrganiserMembership.sort_order, OrganiserMembership.id).all())
        for index, member in enumerate(remaining):
            member.sort_order = index

        organiser_removed = not organiser.memberships
        if organiser_removed:
            db.session.delete(organiser)
        db.session.commit()
        return {'organiser_removed': organiser_removed}, 200


class OrganiserAPI(restful.Resource):
    @organiser_editor_required
    def put(self, event_id, organiser_id):
        organiser = Organiser.query.filter_by(id=organiser_id, event_id=event_id).first()
        if organiser is None:
            return errors.ORGANISER_NOT_FOUND

        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            return errors.ORGANISERS_INVALID('invalid_request', 'A JSON body is required.')

        changes = {}
        if 'name' in body:
            name, error = _clean_person_name(body['name'])
            if error:
                return error
            changes['name'] = name
        if 'email' in body:
            email, error = _clean_email(body['email'])
            if error:
                return error
            changes['email'] = email
        if 'show_email' in body:
            if not isinstance(body['show_email'], bool):
                return errors.ORGANISERS_INVALID('invalid_request', 'show_email must be true or false.', field='show_email')
            changes['show_email'] = body['show_email']
        if 'gender' in body:
            if body['gender'] is not None and body['gender'] not in OrganiserGender.ALL:
                return errors.ORGANISERS_INVALID(
                    'invalid_request', 'gender must be one of: {}.'.format(', '.join(OrganiserGender.ALL)),
                    field='gender')
            changes['gender'] = body['gender']
        if 'user_id' in body:
            user_id = body['user_id']
            if user_id is not None and not _is_int(user_id):
                return errors.ORGANISERS_INVALID('invalid_request', 'user_id must be an account id or null.',
                                                 field='user_id')
            if user_id is not None and user_id != organiser.user_id:
                if not is_linkable_user(AppUser.query.get(user_id), g.organiser_event.organisation_id):
                    return errors.ORGANISER_ACCOUNT_NOT_ELIGIBLE
                linked = _already_linked(event_id, user_id, organiser.id)
                if linked is not None:
                    return _already_linked_response(linked)
            changes['user_id'] = user_id

        for key, value in changes.items():
            setattr(organiser, key, value)
        try:
            db.session.commit()
        except IntegrityError:
            # Another request linked the same account to someone else first.
            db.session.rollback()
            user_id = changes.get('user_id')
            linked = _already_linked(event_id, user_id, organiser_id) if user_id is not None else None
            if linked is None:
                raise
            return _already_linked_response(linked)
        return _single_organiser_json(organiser), 200


def _mask_email(email):
    local, _, domain = email.partition('@')
    visible = local[:2] if len(local) > 2 else local[:1]
    return '{}•••@{}'.format(visible, domain)


def _escape_like(word):
    return word.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')


class OrganiserAccountSearchAPI(restful.Resource):
    @organiser_editor_required
    def get(self, event_id):
        query_text = ' '.join((request.args.get('q') or '').split())
        # Spaces don't count, so "a b" can't become a search on two single letters.
        if len(query_text.replace(' ', '')) < SEARCH_MIN_LENGTH:
            return errors.ORGANISERS_INVALID(
                'search_too_short', 'Type at least {} characters.'.format(SEARCH_MIN_LENGTH),
                min=SEARCH_MIN_LENGTH)

        query = (linkable_users_query(g.organiser_event.organisation_id)
                 .options(joinedload(AppUser.residence_country)))
        by_email = '@' in query_text
        if by_email:
            query = query.filter(func.lower(AppUser.email) == query_text.lower())
        else:
            for word in query_text.split(' '):
                escaped = _escape_like(word)
                patterns = [escaped + '%', '% ' + escaped + '%', '%-' + escaped + '%']
                query = query.filter(or_(*[column.ilike(pattern, escape='\\')
                                           for column in (AppUser.firstname, AppUser.lastname)
                                           for pattern in patterns]))
        exact_name = case(
            [(func.lower(AppUser.firstname + ' ' + AppUser.lastname) == query_text.lower(), 0)], else_=1)
        users = (query.order_by(exact_name, AppUser.lastname, AppUser.firstname, AppUser.id)
                 .limit(SEARCH_LIMIT + 1).all())

        shown = users[:SEARCH_LIMIT]
        linked = {}
        if shown:
            for organiser in Organiser.query.filter(Organiser.event_id == event_id,
                                                    Organiser.user_id.in_([u.id for u in shown])):
                linked[organiser.user_id] = organiser.id
        return {
            'results': [{
                'user_id': u.id,
                'name': u.full_name,
                'email': u.email if by_email else _mask_email(u.email),
                'affiliation': u.affiliation,
                'country': u.residence_country.name if u.residence_country else None,
                'linked_organiser_id': linked.get(u.id),
            } for u in shown],
            'has_more': len(users) > SEARCH_LIMIT,
        }, 200


def _public_profile_json(profile):
    photo_url = None
    if profile.photo_url and FILE_ID_PATTERN.match(profile.photo_url):
        photo_url = '{}/api/v1/file?filename={}&disposition=inline'.format(
            request.url_root.rstrip('/'), profile.photo_url)
    linkedin = next((link.url for link in profile.links if link.link_type == 'linkedin'), None)
    if linkedin is not None and not LINKEDIN_URL_PATTERN.match(linkedin):
        linkedin = None
    return {
        'photo_url': photo_url,
        'affiliation': profile.affiliation,
        'country': profile.country,
        'pronouns': profile.pronouns,
        'linkedin': linkedin,
    }


class PublicOrganisersAPI(restful.Resource):
    # Intentionally unauthenticated: only fields meant to be public are returned, and never the
    # account email, user id, gender or the raw show_email flags.

    def get(self, event_key):
        event = Event.query.filter_by(key=event_key, organisation_id=g.organisation.id).first()
        if event is None:
            return errors.EVENT_WITH_KEY_NOT_FOUND

        language = event.resolve_language(request.args.get('language'))
        primary = event.primary_language

        committees = _ordered_committees(event.id)
        roles = {r.id: r for r in OrganiserRole.query.filter_by(event_id=event.id).all()}
        organisers = {o.id: o for o in (Organiser.query.filter_by(event_id=event.id)
                                        .options(joinedload(Organiser.user)).all())}
        profiles = {p.user_id: p for p in (
            MemberProfile.query
            .filter(MemberProfile.user_id.in_([o.user_id for o in organisers.values() if o.user_id]),
                    MemberProfile.visibility == 'public')
            .options(selectinload(MemberProfile.links)).all())} if organisers else {}

        result = []
        for committee in committees:
            members = []
            for membership in committee.memberships:
                organiser = organisers.get(membership.organiser_id)
                if organiser is None:
                    continue
                role = roles.get(membership.role_id)
                profile = profiles.get(organiser.user_id) if account_status(organiser) == 'active' else None
                members.append({
                    'organiser_id': organiser.id,
                    'name': display_name(organiser),
                    'role': localised(role.name, language, primary) if role else '',
                    'email': organiser.email if organiser.show_email else None,
                    'profile': _public_profile_json(profile) if profile else None,
                })
            result.append({
                'id': committee.id,
                'name': localised(committee.name, language, primary),
                'heading': localised(committee.heading, language, primary) or None,
                'parent_id': committee.parent_id,
                'email': committee.email if committee.show_email else None,
                'members': members,
            })
        return {'event_key': event.key, 'committees': result}, 200
