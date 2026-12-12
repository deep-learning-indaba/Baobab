"""Exact-email lookup of accounts for `user-lookup` questions."""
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
