from app import db
from app.events.models import EventRole


def delete(sponsor):
    """Hard-deletes a sponsor with its links, documents, categories and
    representative roles. The roles are removed explicitly because SQLite only
    enforces the foreign key cascade when the pragma is on."""
    EventRole.query.filter_by(sponsor_id=sponsor.id).delete(synchronize_session=False)
    db.session.delete(sponsor)
    db.session.commit()
