from app import db
from app.invitedGuest.models import InvitedGuest, GuestRegistration, GuestRegistrationAnswer, InvitedGuestStatus
from app.users.models import AppUser
from app.events.models import Event
from app.registration.models import RegistrationForm, RegistrationQuestion
from app.attendance.models import Attendance
from sqlalchemy.sql import exists
from app import LOGGER
from sqlalchemy import and_, func, cast, Date


def _active_guest():
    """Excludes guests who declined their invitation."""
    return InvitedGuest.status != InvitedGuestStatus.REJECTED


class GuestRegistrationRepository():
    @staticmethod
    def get_all_unsigned_guests(event_id):
        """Get all guests who have not signed in"""
        stmt = ~ exists().where(Attendance.user_id == AppUser.id)
        return db.session.query(InvitedGuest, AppUser,GuestRegistration).join(
            AppUser, InvitedGuest.user_id == AppUser.id
        ).filter(
            InvitedGuest.event_id == event_id
        ).filter(
            _active_guest()
        ).outerjoin(
            GuestRegistration, InvitedGuest.user_id == GuestRegistration.user_id
        ).filter(stmt).all()

    @staticmethod
    def get_all_guests(event_id):
        """Get all guests, with their registration if the event has a registration form and they completed it."""
        registration_form = db.session.query(RegistrationForm).filter_by(event_id=event_id).first()
        registration_form_id = registration_form.id if registration_form else None

        return db.session.query(InvitedGuest, AppUser, GuestRegistration).join(
            AppUser, InvitedGuest.user_id == AppUser.id
        ).filter(
            InvitedGuest.event_id == event_id
        ).filter(
            _active_guest()
        ).outerjoin(
            GuestRegistration, and_(InvitedGuest.user_id == GuestRegistration.user_id, GuestRegistration.registration_form_id == registration_form_id)
        ).all()

    @staticmethod
    def get_confirmed_guest_for_event(event_id, confirmed):
        """Get confirmed guests."""
        registration_form_id = db.session.query(RegistrationForm).filter_by(event_id=event_id).first().id

        return db.session.query(GuestRegistration, InvitedGuest, AppUser).filter(
            GuestRegistration.confirmed == confirmed
        ).filter(
            GuestRegistration.registration_form_id == registration_form_id
        ).join(
            InvitedGuest, InvitedGuest.user_id == GuestRegistration.user_id
        ).filter(
            InvitedGuest.event_id == event_id
        ).filter(
            _active_guest()
        ).join(
            AppUser, InvitedGuest.user_id == AppUser.id
        ).all()

    @staticmethod
    def get_unsigned_in_comfirmed_guest_attendees(event_id, confirmed):
        """Get guests who have confirmed they will attend and have not already signed in."""
        stmt = ~ exists().where(Attendance.user_id == AppUser.user_id)
        registration_form_id = db.session.query(RegistrationForm).filter_by(event_id=event_id).first().id

        return db.session.query(GuestRegistration, InvitedGuest, AppUser).filter(
            GuestRegistration.confirmed == confirmed
        ).filter(
            GuestRegistration.registration_form_id == registration_form_id
        ).join(
            InvitedGuest, InvitedGuest.user_id == GuestRegistration.user_id
        ).filter(
            InvitedGuest.event_id == event_id
        ).filter(
            _active_guest()
        ).join(
            AppUser, InvitedGuest.user_id == AppUser.id
        ).filter(stmt).all()

    @staticmethod
    def count_guests(event_id):
        count = (db.session.query(InvitedGuest)
                        .filter_by(event_id=event_id)
                        .filter(_active_guest())
                        .count())
        return count

    @staticmethod
    def count_registered_guests(event_id):
        count = (db.session.query(GuestRegistration)
                        .join(RegistrationForm, GuestRegistration.registration_form_id == RegistrationForm.id)
                        .filter_by(event_id=event_id)
                        .join(InvitedGuest, and_(InvitedGuest.user_id == GuestRegistration.user_id,
                                                 InvitedGuest.event_id == event_id))
                        .filter(_active_guest())
                        .count())
        return count
    
    @staticmethod
    def timeseries_guest_registrations(event_id):
        timeseries = (db.session.query(cast(GuestRegistration.created_at, Date), func.count(GuestRegistration.created_at))
                        .join(RegistrationForm, GuestRegistration.registration_form_id == RegistrationForm.id)
                        .filter_by(event_id=event_id)
                        .join(InvitedGuest, and_(InvitedGuest.user_id == GuestRegistration.user_id,
                                                 InvitedGuest.event_id == event_id))
                        .filter(_active_guest())
                        .group_by(cast(GuestRegistration.created_at, Date))
                        .order_by(cast(GuestRegistration.created_at, Date))
                        .all())
        return timeseries
    
    @staticmethod
    def get_guest_registration_answer_by_question_id(user_id, event_id, question_id):
        answer = (
            db.session.query(GuestRegistrationAnswer)
            .filter_by(is_active=True)
            .join(GuestRegistration, GuestRegistrationAnswer.guest_registration_id == GuestRegistration.id)
            .filter_by(user_id=user_id)
            .join(RegistrationForm, GuestRegistration.registration_form_id == RegistrationForm.id)
            .filter_by(event_id=event_id)
            .join(RegistrationQuestion, GuestRegistrationAnswer.registration_question_id == RegistrationQuestion.id)
            .filter_by(id=question_id)
            .first())
        return answer
    
    @staticmethod
    def get_guest_registration(user_id, event_id):
        registration = (db.session.query(GuestRegistration)
                        .filter_by(user_id=user_id)
                        .join(RegistrationForm)
                        .filter_by(event_id=event_id)
                        .first())
        return registration

    @staticmethod
    def get_answers(registration_id):
        answers = db.session.query(GuestRegistrationAnswer).filter_by(guest_registration_id=registration_id, is_active=True).all()
        return answers
