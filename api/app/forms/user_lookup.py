from app.users.models import AppUser
from app.users.repository import UserRepository


def linkable_users_query(organisation_id):
    """Accounts that can be linked to an organiser: same organisation, active, not deleted, verified email.

    Requiring a verified email stops someone linking an account that was registered with another
    person's address and never confirmed.
    """
    return AppUser.query.filter(
        AppUser.organisation_id == organisation_id,
        AppUser.active.is_(True),
        AppUser.is_deleted.is_(False),
        AppUser.verified_email.is_(True))


def is_linkable_user(user, organisation_id):
    return bool(user is not None and user.organisation_id == organisation_id and user.active
                and not user.is_deleted and user.verified_email)


def resolve_lookup_user(email, organisation_id):
    """Return the linkable account in the organisation with this email, or None."""
    email = (email or '').strip()
    if not email:
        return None
    user = UserRepository.get_by_email(email, organisation_id)
    return user if is_linkable_user(user, organisation_id) else None
