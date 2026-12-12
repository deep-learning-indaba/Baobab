"""Exact-email lookup of accounts for `user-lookup` questions."""
import json
from datetime import datetime, timedelta

from sqlalchemy import func

from app import db
from app.forms.models import UserLookupAttempt
from app.users.repository import UserRepository as user_repository

USER_LOOKUP_LIMIT = 60
USER_LOOKUP_WINDOW_SECONDS = 3600


def resolve_lookup_user(email, organisation_id):
    """The account whose email exactly equals `email` (case-insensitive, trimmed)
    in the organisation, or None. Deleted, inactive and unverified accounts
    never match, so callers can't tell them apart from a missing account."""
    if not isinstance(email, str):
        return None
    user = user_repository.get_by_email(email.strip(), organisation_id)
    if user is None or user.is_deleted or not user.active or not user.verified_email:
        return None
    return user


def _parse_entries(value):
    """The list stored or submitted as a user-lookup answer, or None if it isn't one."""
    if isinstance(value, str):
        if value.strip() == '':
            return []
        try:
            value = json.loads(value)
        except ValueError:
            return None
    return value if isinstance(value, list) else None


def format_user_lookup_entries(value, separator):
    """Each stored person as `Firstname Lastname <email>`, joined by `separator`.
    A value that isn't a JSON list of people is returned unchanged."""
    entries = _parse_entries(value)
    if entries is None or not all(isinstance(e, dict) for e in entries):
        return value
    people = []
    for entry in entries:
        name = ' '.join(p for p in (entry.get('firstname'), entry.get('lastname')) if p)
        email = entry.get('email') or ''
        people.append('{} <{}>'.format(name, email) if name else email)
    return separator.join(people)


def normalise_user_lookup_answer(question, raw_value, previous_value, caller_id, organisation_id):
    """Rebuild a user-lookup answer from the emails in `raw_value`.

    Only each entry's email is read; ids and names are taken from the matched
    accounts. Emails already present in `previous_value` keep their stored
    entry at no lookup cost. Returns `(canonical_json, None)` or
    `(None, error_code)` with error_code one of 'invalid_user', 'user_not_found',
    'self_not_allowed' or 'rate_limited'. Attempts are added to the session;
    the caller commits them.
    """
    entries = _parse_entries(raw_value)
    if entries is None:
        return None, 'invalid_user'
    emails = []
    for entry in entries:
        email = entry.get('email') if isinstance(entry, dict) else None
        if not isinstance(email, str) or not email.strip():
            return None, 'invalid_user'
        emails.append(email.strip())

    stored = {}
    for entry in _parse_entries(previous_value) or []:
        if isinstance(entry, dict) and isinstance(entry.get('email'), str):
            stored.setdefault(entry['email'].strip().lower(), entry)

    resolved = {}
    looked_up = set()
    failure = None
    for email in emails:
        key = email.lower()
        if key in stored or key in looked_up:
            continue
        # Checked per email so one save can't resolve more emails than the limit allows.
        if is_rate_limited(caller_id):
            return None, 'rate_limited'
        looked_up.add(key)
        record_attempt(caller_id)
        match = resolve_lookup_user(email, organisation_id)
        if match is None:
            failure = failure or 'user_not_found'
        elif match.id == caller_id:
            failure = failure or 'self_not_allowed'
        else:
            resolved[key] = {
                'user_id': match.id,
                'email': match.email,
                'firstname': match.firstname,
                'lastname': match.lastname,
            }
    if failure:
        return None, failure

    result = []
    seen_ids = set()
    for email in emails:
        entry = stored.get(email.lower()) or resolved[email.lower()]
        if entry.get('user_id') in seen_ids:
            continue
        seen_ids.add(entry.get('user_id'))
        result.append(entry)
    return json.dumps(result), None


def is_rate_limited(user_id):
    cutoff = datetime.utcnow() - timedelta(seconds=USER_LOOKUP_WINDOW_SECONDS)
    count = (db.session.query(func.count(UserLookupAttempt.id))
             .filter(UserLookupAttempt.user_id == user_id,
                     UserLookupAttempt.created_at > cutoff)
             .scalar())
    return count >= USER_LOOKUP_LIMIT


def record_attempt(user_id):
    """Add an attempt row to the session; the caller commits."""
    db.session.add(UserLookupAttempt(user_id))
    db.session.flush()
