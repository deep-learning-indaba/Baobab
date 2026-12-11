from app.users.repository import UserRepository


def resolve_lookup_user(email, organisation_id):
    """Return the active, verified, non-deleted account in the organisation with this email, or None.

    Requiring a verified email stops someone linking an account that was registered with another
    person's address and never confirmed.
    """
    email = (email or '').strip()
    if not email:
        return None
    user = UserRepository.get_by_email(email, organisation_id)
    if user is None or not user.active or user.is_deleted or not user.verified_email:
        return None
    return user
