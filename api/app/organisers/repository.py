from app import db
from app.events.models import Event
from app.organisers.models import Organiser


def is_organiser_in_organisation(user_id, organisation_id):
    """Whether the account is linked to an organiser of any of the organisation's events."""
    return db.session.query(Organiser.id).join(Event, Organiser.event_id == Event.id).filter(
        Organiser.user_id == user_id, Event.organisation_id == organisation_id).first() is not None
