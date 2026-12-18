"""Rules shared by the organisers API and the CSV import."""

ROLE_NAME_MAX_LENGTH = 60
EMAIL_MAX_LENGTH = 255
PERSON_NAME_MAX_LENGTH = 200


def is_valid_email(value):
    """One @ with text on both sides, no spaces, and at most EMAIL_MAX_LENGTH characters."""
    local, _, domain = value.partition('@')
    return (len(value) <= EMAIL_MAX_LENGTH and value.count('@') == 1 and bool(local) and bool(domain)
            and not any(c.isspace() for c in value))


def account_status(organiser):
    """'none' without a linked account, 'inactive' for a deactivated or deleted one, else 'active'."""
    user = organiser.user
    if user is None:
        return 'none'
    return 'active' if user.active and not user.is_deleted else 'inactive'


def display_name(organiser):
    """The account's name while it is usable, otherwise the name the admin typed."""
    return organiser.user.full_name if account_status(organiser) == 'active' else organiser.name
