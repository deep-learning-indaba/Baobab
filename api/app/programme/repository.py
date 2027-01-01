from app import db
from app.programme.models import (Session, SessionTranslation, Speaker, SessionSpeaker, SessionTag,
                                    SessionFavourite, ProgrammeReminderPreference, DEFAULT_REMINDER_MINUTES)
from app.tags.models import Tag, TagType
from app.users.models import AppUser
from app.attendance.repository import AttendanceRepository
from sqlalchemy.sql import func


class ProgrammeRepository:

    @staticmethod
    def list_sessions(event_id):
        return (db.session.query(Session)
                .filter_by(event_id=event_id)
                .order_by(Session.start_time)
                .all())

    @staticmethod
    def get_session(session_id):
        return db.session.query(Session).filter_by(id=session_id).first()

    @staticmethod
    def list_parallel_sessions(event_id, start_time):
        return (db.session.query(Session)
                .filter_by(event_id=event_id, start_time=start_time)
                .order_by(Session.sort_order, Session.id)
                .all())

    @staticmethod
    def create_session(session, commit=True):
        db.session.add(session)
        if commit:
            db.session.commit()
        else:
            db.session.flush()
        return session

    @staticmethod
    def delete_session(session):
        db.session.delete(session)
        db.session.commit()

    @staticmethod
    def commit():
        db.session.commit()

    @staticmethod
    def list_speakers(event_id):
        return db.session.query(Speaker).filter_by(event_id=event_id).all()

    @staticmethod
    def get_speaker(speaker_id):
        return db.session.query(Speaker).filter_by(id=speaker_id).first()

    @staticmethod
    def create_speaker(speaker):
        db.session.add(speaker)
        db.session.commit()
        return speaker

    @staticmethod
    def find_speaker_by_name(event_id, name, exclude_speaker_id=None):
        query = (db.session.query(Speaker)
                 .filter(Speaker.event_id == event_id)
                 .filter(func.lower(Speaker.name) == name.lower()))
        if exclude_speaker_id is not None:
            query = query.filter(Speaker.id != exclude_speaker_id)
        return query.first()

    @staticmethod
    def find_linked_user(event_id, name, email):
        if email:
            u = db.session.query(AppUser).filter(func.lower(AppUser.email) == email.lower()).first()
            if u:
                return u.id
        if name:
            for row in AttendanceRepository.get_all_guests_for_event(event_id):
                user = row[0]
                if user.full_name.lower() == name.lower():
                    return user.id
        return None

    @staticmethod
    def list_session_types(event_id):
        return (db.session.query(Tag)
                .filter_by(event_id=event_id, tag_type=TagType.SESSION_TYPE, active=True)
                .all())

    @staticmethod
    def list_tracks(event_id):
        return (db.session.query(Tag)
                .filter_by(event_id=event_id, tag_type=TagType.TRACK, active=True)
                .all())

    @staticmethod
    def list_favourite_session_ids(event_id, user_id):
        rows = (db.session.query(SessionFavourite.session_id)
                .join(Session, Session.id == SessionFavourite.session_id)
                .filter(Session.event_id == event_id, SessionFavourite.user_id == user_id)
                .order_by(SessionFavourite.session_id)
                .all())
        return [r[0] for r in rows]

    @staticmethod
    def add_favourite(session_id, user_id):
        existing = db.session.query(SessionFavourite).filter_by(session_id=session_id, user_id=user_id).first()
        if existing is None:
            db.session.add(SessionFavourite(session_id, user_id))
            db.session.commit()

    @staticmethod
    def remove_favourite(session_id, user_id):
        db.session.query(SessionFavourite).filter_by(session_id=session_id, user_id=user_id).delete()
        db.session.commit()

    @staticmethod
    def get_reminder_minutes(event_id, user_id):
        pref = db.session.query(ProgrammeReminderPreference).filter_by(event_id=event_id, user_id=user_id).first()
        if pref is None:
            return list(DEFAULT_REMINDER_MINUTES)
        return list(pref.reminder_minutes)

    @staticmethod
    def set_reminder_minutes(event_id, user_id, minutes):
        pref = db.session.query(ProgrammeReminderPreference).filter_by(event_id=event_id, user_id=user_id).first()
        if pref is None:
            db.session.add(ProgrammeReminderPreference(event_id, user_id, list(minutes)))
        else:
            pref.reminder_minutes = list(minutes)
        db.session.commit()
