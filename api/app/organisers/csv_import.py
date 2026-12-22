"""Adding many people to one committee from CSV text.

`plan_import` reads the file and works out what each row would do without writing anything, so the
page can show a preview. `apply_import` then writes a plan that has no errors.
"""
import csv
import io

from sqlalchemy.orm import joinedload

from app import db
from app.forms.user_lookup import resolve_lookup_user
from app.organisers.models import Organiser, OrganiserGender, OrganiserMembership, OrganiserRole
from app.organisers.rules import PERSON_NAME_MAX_LENGTH, ROLE_NAME_MAX_LENGTH, display_name, is_valid_email

COLUMNS = ('name', 'role', 'email', 'show_email', 'account_email', 'gender')
REQUIRED_COLUMNS = ('name', 'role')
MAX_CHARACTERS = 200000
MAX_ROWS = 500
YES = ('yes', 'y', 'true', '1', 'oui')
NO = ('no', 'n', 'false', '0', 'non', '')


class CsvImportError(Exception):
    """A problem with the file as a whole, as an error code and the values its message uses."""

    def __init__(self, code, message, **params):
        super().__init__(message)
        self.code = code
        self.message = message
        self.params = params


def _collapse(text):
    return ' '.join(text.split())


def _column_key(header):
    return '_'.join(header.strip().lower().replace('-', ' ').split())


def _delimiter(first_line):
    """The most frequent of comma, semicolon and tab in the header row; a comma if none appear."""
    counts = {d: first_line.count(d) for d in (',', ';', '\t')}
    best = max(counts, key=counts.get)
    return best if counts[best] else ','


def read_rows(text):
    """Returns (rows as {column: text, 'row_number': n}, ignored column names). Raises CsvImportError.

    `row_number` counts records the way a spreadsheet numbers its rows: blank lines count, and a
    quoted value spanning several lines is still one row.
    """
    if not isinstance(text, str):
        raise CsvImportError('invalid_request', 'csv must be the text of the file.')
    if len(text) > MAX_CHARACTERS:
        raise CsvImportError('csv_too_large', 'The file can be at most {} characters.'.format(MAX_CHARACTERS),
                             max=MAX_CHARACTERS)
    text = text.lstrip('﻿')
    if not text.strip():
        raise CsvImportError('csv_empty', 'The file is empty.')

    first_line = next(line for line in text.splitlines() if line.strip())
    records = enumerate(csv.reader(io.StringIO(text, newline=''), delimiter=_delimiter(first_line)), start=1)
    try:
        header = next((values for _, values in records if any(v.strip() for v in values)), None)
        if header is None:
            raise CsvImportError('csv_empty', 'The file is empty.')
        keys = [_column_key(h) for h in header]
        duplicates = sorted({k for k in keys if k and keys.count(k) > 1})
        if duplicates:
            raise CsvImportError('csv_duplicate_columns', 'Columns appear more than once: {}.'.format(
                ', '.join(duplicates)), columns=', '.join(duplicates))
        missing = [c for c in REQUIRED_COLUMNS if c not in keys]
        if missing:
            raise CsvImportError('csv_missing_columns', 'The first row must name the columns, including: {}.'
                                 .format(', '.join(missing)), columns=', '.join(missing))
        ignored = [h.strip() for h, k in zip(header, keys) if k and k not in COLUMNS]

        rows = []
        for number, values in records:
            if not any(v.strip() for v in values):
                continue
            if len(rows) == MAX_ROWS:
                raise CsvImportError('csv_too_many_rows', 'The file can have at most {} people.'.format(MAX_ROWS),
                                     max=MAX_ROWS)
            row = {key: (values[i] if i < len(values) else '') for i, key in enumerate(keys) if key in COLUMNS}
            row['row_number'] = number
            rows.append(row)
    except csv.Error as error:
        raise CsvImportError('csv_unreadable', 'The file could not be read as CSV: {}.'.format(error))
    if not rows:
        raise CsvImportError('csv_empty', 'The file has no people in it.')
    return rows, ignored


def _parse_row(row):
    """Returns (cleaned values, errors as {code, field[, max]})."""
    errors = []
    values = {}

    for field, limit in (('name', PERSON_NAME_MAX_LENGTH), ('role', ROLE_NAME_MAX_LENGTH)):
        text = _collapse(row.get(field, ''))
        if not text:
            errors.append({'code': 'required', 'field': field})
        elif len(text) > limit:
            errors.append({'code': 'too_long', 'field': field, 'max': limit})
        values[field] = text

    for field in ('email', 'account_email'):
        text = row.get(field, '').strip()
        if text and not is_valid_email(text):
            errors.append({'code': 'invalid_email', 'field': field})
        values[field] = text or None

    show_email = row.get('show_email', '').strip().lower()
    if show_email not in YES + NO:
        errors.append({'code': 'invalid_yes_no', 'field': 'show_email'})
    values['show_email'] = show_email in YES

    gender = _column_key(row.get('gender', ''))
    if gender and gender not in OrganiserGender.ALL:
        errors.append({'code': 'invalid_gender', 'field': 'gender'})
    values['gender'] = gender or None
    return values, errors


def _norm(text):
    return _collapse(text or '').lower()


def plan_import(event, committee, text):
    """What each row of the file would do. Writes nothing.

    A row matches someone already on the event's organisers by linked account first, then by
    name. The account comes from account_email when the row has one, otherwise from the contact
    email. A name shared by several organisers is an error, since the row could be any of them.

    A row is skipped when its person is already on the committee or on an earlier row: the same
    account or organiser, or the same name where either row has no account. Details of people who
    are already organisers are left as they are.
    """
    rows, ignored = read_rows(text)
    primary = event.primary_language
    organisers = Organiser.query.filter_by(event_id=event.id).options(joinedload(Organiser.user)).all()
    by_user = {o.user_id: o for o in organisers if o.user_id is not None}
    roles = {_norm((r.name or {}).get(primary)): r for r in OrganiserRole.query.filter_by(event_id=event.id)}
    on_committee = {m.organiser_id for m in committee.memberships}

    planned = []
    seen_people = set()
    seen_names = set()
    names_without_account = set()
    for row in rows:
        values, row_errors = _parse_row(row)
        result = {'row_number': row['row_number'], 'name': values['name'], 'role': values['role'],
                  'email': values['email'], 'show_email': values['show_email'], 'gender': values['gender'],
                  'account': None, 'organiser_id': None, 'organiser_name': None, 'role_id': None,
                  'new_role': False, 'links_account': False, 'notes': [], 'errors': row_errors}
        planned.append(result)
        if row_errors:
            result['status'] = 'error'
            continue

        user = None
        if values['account_email']:
            user = resolve_lookup_user(values['account_email'], event.organisation_id)
            if user is None:
                result['notes'].append('account_not_found')
        elif values['email']:
            user = resolve_lookup_user(values['email'], event.organisation_id)
        if user is not None:
            result['account'] = {'user_id': user.id, 'name': user.full_name, 'email': user.email}

        name = _norm(values['name'])
        organiser = by_user.get(user.id) if user is not None else None
        if organiser is None:
            # A namesake who is linked to a different account is someone else.
            namesakes = [o for o in organisers if name in (_norm(o.name), _norm(display_name(o)))
                         and (user is None or o.user_id is None)]
            if len(namesakes) > 1:
                result['errors'].append({'code': 'ambiguous_name', 'field': 'name'})
                result['status'] = 'error'
                continue
            organiser = namesakes[0] if namesakes else None
        role = roles.get(_norm(values['role']))
        result['role_id'] = role.id if role is not None else None
        result['new_role'] = role is None

        people = {('user', user.id)} if user is not None else set()
        if organiser is not None:
            people.add(('organiser', organiser.id))
            result['organiser_name'] = display_name(organiser)
        if user is None:
            repeated = bool(people & seen_people) or name in seen_names
        else:
            repeated = bool(people & seen_people) or name in names_without_account

        if organiser is not None and organiser.id in on_committee:
            result['status'] = 'already_member'
        elif repeated:
            result['status'] = 'duplicate'
        elif organiser is not None:
            result['status'] = 'existing'
            result['organiser_id'] = organiser.id
            result['links_account'] = user is not None and organiser.user_id is None
        else:
            result['status'] = 'new'
        seen_people |= people
        seen_names.add(name)
        if user is None:
            names_without_account.add(name)

    return {
        'rows': planned,
        'ignored_columns': ignored,
        'to_add': sum(1 for r in planned if r['status'] in ('new', 'existing')),
        'skipped': sum(1 for r in planned if r['status'] in ('already_member', 'duplicate')),
        'errors': sum(1 for r in planned if r['status'] == 'error'),
    }


def apply_import(event, committee, plan):
    """Adds the planned rows to the committee in file order. The caller commits."""
    primary = event.primary_language
    new_roles = {}
    members = committee.memberships
    next_order = members[-1].sort_order + 1 if members else 0
    for row in plan['rows']:
        if row['status'] not in ('new', 'existing'):
            continue
        role_id = row['role_id']
        if role_id is None:
            key = _norm(row['role'])
            if key not in new_roles:
                role = OrganiserRole(event_id=event.id, name={primary: row['role']})
                db.session.add(role)
                db.session.flush()
                new_roles[key] = role.id
            role_id = new_roles[key]

        account = row['account']
        if row['status'] == 'existing':
            organiser = Organiser.query.get(row['organiser_id'])
            if row['links_account']:
                organiser.user_id = account['user_id']
        else:
            organiser = Organiser(event_id=event.id, name=row['name'], email=row['email'],
                                  show_email=row['show_email'], gender=row['gender'],
                                  user_id=account['user_id'] if account else None)
            db.session.add(organiser)
        db.session.flush()
        db.session.add(OrganiserMembership(organiser_id=organiser.id, committee_id=committee.id,
                                           role_id=role_id, sort_order=next_order))
        next_order += 1
    db.session.flush()
