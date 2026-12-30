import re

from google.api_core.exceptions import NotFound

from app import db
from app.profiles.models import MemberProfile, MemberProfileLink, MemberProfileInterest
from app.tags.models import Tag, TagTranslation
from app.users.models import UserConsent
from app.attendance.repository import AttendanceRepository
from app.utils.language import translation_for
from app.utils import storage

PROFILE_PHOTO_MAX_BYTES = 2 * 1024 * 1024
PROFILE_PHOTO_CONTENT_TYPES = ('image/jpeg', 'image/png', 'image/webp')
PROFILE_PHOTO_ERROR = 'Profile photo must be a JPEG, PNG or WebP image under 2 MB'
_FILE_ID_PATTERN = re.compile(r'^[0-9a-f]{32}$')


def _has_image_signature(header):
    """True if the leading bytes are a JPEG, PNG or WebP signature."""
    header = header or b''
    return (header.startswith(b'\xff\xd8\xff')
            or header.startswith(b'\x89PNG\r\n\x1a\n')
            or (header[:4] == b'RIFF' and header[8:12] == b'WEBP'))


def validate_profile_photo(file_id):
    """Returns an error message if file_id is not an acceptable profile photo, otherwise None."""
    if not _FILE_ID_PATTERN.match(file_id or ''):
        return PROFILE_PHOTO_ERROR
    bucket = storage.get_storage_bucket()
    blob = bucket.blob(file_id)
    try:
        blob.reload()
    except NotFound:
        return PROFILE_PHOTO_ERROR
    if blob.content_type not in PROFILE_PHOTO_CONTENT_TYPES:
        return PROFILE_PHOTO_ERROR
    if blob.size is None or blob.size > PROFILE_PHOTO_MAX_BYTES:
        return PROFILE_PHOTO_ERROR
    # Download through a fresh Blob: reload() populates media_link, which the
    # download then prefers over the configured endpoint, and the local storage
    # emulator's media_link isn't reachable from the API container.
    try:
        header = bucket.blob(file_id).download_as_bytes(start=0, end=15)
    except Exception:  # noqa: BLE001
        return PROFILE_PHOTO_ERROR
    if not _has_image_signature(header):
        return PROFILE_PHOTO_ERROR
    return None


class ProfileRepository:
    @staticmethod
    def get_or_create(user_id, commit=True):
        p = db.session.query(MemberProfile).filter_by(user_id=user_id).first()
        if p is None:
            p = MemberProfile(user_id=user_id)
            db.session.add(p)
            if commit:
                db.session.commit()
            else:
                db.session.flush()
        return p

    @staticmethod
    def get(user_id):
        return db.session.query(MemberProfile).filter_by(user_id=user_id).first()

    @staticmethod
    def set_interests(user_id, tag_ids, commit=True):
        db.session.query(MemberProfileInterest).filter_by(user_id=user_id).delete()
        for tid in set(tag_ids):
            db.session.add(MemberProfileInterest(user_id=user_id, tag_id=tid))
        if commit:
            db.session.commit()

    @staticmethod
    def set_links(profile, links, commit=True):
        allowed = {'linkedin', 'twitter', 'scholar', 'website'}
        db.session.query(MemberProfileLink).filter_by(profile_id=profile.id).delete()
        for link_type, url in (links or {}).items():
            if link_type in allowed and url:
                db.session.add(MemberProfileLink(
                    profile_id=profile.id, link_type=link_type, url=url))
        if commit:
            db.session.commit()

    @staticmethod
    def get_interests_for_user(user_id):
        rows = (db.session.query(MemberProfileInterest, Tag)
                .join(Tag, Tag.id == MemberProfileInterest.tag_id)
                .filter(MemberProfileInterest.user_id == user_id)
                .all())
        interests = []
        for _, tag in rows:
            tr = translation_for(tag, tag.event.primary_language if tag.event else 'en')
            interests.append({'id': tag.id, 'name': tr.name if tr else str(tag.id)})
        return interests

    @staticmethod
    def list_community(event_id):
        guests = AttendanceRepository.get_all_guests_for_event(event_id)
        user_ids = [row[0].id for row in guests]
        profiles = db.session.query(MemberProfile).filter(
            MemberProfile.user_id.in_(user_ids)).all()
        by_uid = {p.user_id: p for p in profiles}
        result = []
        for row in guests:
            user = row[0]
            profile = by_uid.get(user.id)
            if profile is None or profile.visibility != 'hidden':
                result.append((user, profile))
        return result


class ConsentRepository:
    @staticmethod
    def get_latest(user_id, consent_type, event_id=None):
        q = db.session.query(UserConsent).filter_by(
            user_id=user_id, consent_type=consent_type)
        if event_id is not None:
            q = q.filter_by(event_id=event_id)
        return q.order_by(UserConsent.timestamp.desc()).first()

    @staticmethod
    def get_all_latest(user_id, event_id=None):
        q = db.session.query(UserConsent).filter_by(user_id=user_id)
        if event_id is not None:
            q = q.filter_by(event_id=event_id)
        rows = q.order_by(UserConsent.timestamp.desc()).all()
        seen = {}
        for row in rows:
            if row.consent_type not in seen:
                seen[row.consent_type] = row
        return list(seen.values())

    @staticmethod
    def append(user_id, event_id, consent_type, consent_version, granted):
        row = UserConsent()
        row.user_id = user_id
        row.event_id = event_id
        row.consent_type = consent_type
        row.consent_version = consent_version
        row.granted = granted
        db.session.add(row)
        db.session.commit()
        return row
