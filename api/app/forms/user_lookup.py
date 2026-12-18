"""Account lookup by exact email, shared by `user-lookup` questions and the organisers editor."""
import json
from datetime import datetime, timedelta

from sqlalchemy import func

from app import db
from app.forms.models import UserLookupAttempt
from app.users.models import AppUser
from app.users.repository import UserRepository as user_repository

USER_LOOKUP_LIMIT = 60
USER_LOOKUP_WINDOW_SECONDS = 3600


def linkable_users_query(organisation_id):
    """Accounts a lookup may return: same organisation, active, not deleted, verified email.

    Requiring a verified email stops someone being matched to an account that was registered
    with their address by someone else and never confirmed.
    """
    return AppUser.query.filter(
        AppUser.organisation_id == organisation_id,
        AppUser.active.is_(True),
        AppUser.is_deleted.is_(False),
        AppUser.verified_email.is_(True))


def is_linkable_user(user, organisation_id):
    """The same rule as `linkable_users_query`, for one account already loaded."""
    return bool(user is not None and user.organisation_id == organisation_id and user.active
                and not user.is_deleted and user.verified_email)


def resolve_lookup_user(email, organisation_id):
    """The account whose email exactly equals `email` (case-insensitive, trimmed)
    in the organisation, or None. Deleted, inactive and unverified accounts
    never match, so callers can't tell them apart from a missing account."""
    if not isinstance(email, str) or not email.strip():
        return None
    user = user_repository.get_by_email(email.strip(), organisation_id)
    return user if is_linkable_user(user, organisation_id) else None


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
    if entries is None or not all(
        isinstance(e, dict)
        and all(e.get(key) is None or isinstance(e.get(key), str)
                for key in ('firstname', 'lastname', 'email'))
        for e in entries
    ):
        return value
    people = []
    for entry in entries:
        name = ' '.join(p for p in (entry.get('firstname'), entry.get('lastname')) if p)
        email = entry.get('email') or ''
        people.append('{} <{}>'.format(name, email) if name else email)
    return separator.join(people)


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


def try_record_attempt(user_id):
    """Serialize a user's limit check and attempt until the caller commits or rolls back."""
    db.session.query(AppUser.id).filter_by(id=user_id).with_for_update().one()
    if is_rate_limited(user_id):
        return False
    record_attempt(user_id)
    return True
