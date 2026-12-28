from app import db
from app.events.models import EventRole
from app.sponsors.models import Sponsor, SponsorStatus
from app.tags.models import Tag, TagTranslation, TagType
from app.users.models import AppUser

SPONSOR_REP_ROLE = 'sponsor-rep'


def get_by_id(sponsor_id):
    return db.session.query(Sponsor).get(sponsor_id)


def has_published(event_id):
    return db.session.query(
        Sponsor.query.filter_by(event_id=event_id, status=SponsorStatus.PUBLISHED).exists()).scalar()


def list_for_event(event_id, include_drafts):
    query = Sponsor.query.filter_by(event_id=event_id)
    if not include_drafts:
        query = query.filter_by(status=SponsorStatus.PUBLISHED)
    return query.all()


def save(sponsor):
    db.session.add(sponsor)
    db.session.commit()
    return sponsor


def delete(sponsor):
    """Hard-deletes a sponsor with its links, documents, categories and
    representative roles. The roles are removed explicitly because SQLite only
    enforces the foreign key cascade when the pragma is on."""
    EventRole.query.filter_by(sponsor_id=sponsor.id).delete(synchronize_session=False)
    db.session.delete(sponsor)
    db.session.commit()


def active_categories(event_id):
    return Tag.query.filter_by(event_id=event_id, tag_type=TagType.SPONSOR_CATEGORY, active=True).all()


def categories_by_ids(event_id, tag_ids):
    """The active sponsor categories of the event among `tag_ids`."""
    if not tag_ids:
        return []
    return (Tag.query
            .filter(Tag.id.in_(tag_ids), Tag.event_id == event_id, Tag.active.is_(True),
                    Tag.tag_type == TagType.SPONSOR_CATEGORY)
            .all())


def add_category(event_id, names):
    tag = Tag(event_id, TagType.SPONSOR_CATEGORY, True)
    db.session.add(tag)
    db.session.flush()
    for language, name in names.items():
        db.session.add(TagTranslation(tag.id, language, name))
    db.session.commit()
    return tag


def representatives(sponsor_id):
    """[(EventRole, AppUser)] for the sponsor's representatives."""
    return (db.session.query(EventRole, AppUser)
            .join(AppUser, AppUser.id == EventRole.user_id)
            .filter(EventRole.sponsor_id == sponsor_id, EventRole.role == SPONSOR_REP_ROLE)
            .order_by(EventRole.id)
            .all())


def representative_counts(event_id):
    """{sponsor_id: number of representatives} for the event's sponsors that have any."""
    rows = (db.session.query(EventRole.sponsor_id, db.func.count(EventRole.id))
            .filter(EventRole.event_id == event_id, EventRole.role == SPONSOR_REP_ROLE,
                    EventRole.sponsor_id.isnot(None))
            .group_by(EventRole.sponsor_id)
            .all())
    return dict(rows)
