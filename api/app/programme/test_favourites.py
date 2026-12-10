from datetime import datetime

from app import db
from app.programme.models import (Session, SessionFavourite, ProgrammeReminderPreference,
                                  DEFAULT_REMINDER_MINUTES)
from app.programme.repository import ProgrammeRepository
from app.utils.testing import ApiTestCase


class ProgrammeFavouriteRepositoryTest(ApiTestCase):

    def _add_session(self, event_id):
        session = Session()
        session.event_id = event_id
        session.start_time = datetime(2026, 8, 2, 9, 0)
        session.end_time = datetime(2026, 8, 2, 10, 0)
        return ProgrammeRepository.create_session(session).id

    def setUp(self):
        super(ProgrammeFavouriteRepositoryTest, self).setUp()
        self.add_organisation('Deep Learning Indaba', 'blah.png', 'blah_big.png', 'deeplearningindaba')
        event = self.add_event(
            name={'en': 'Indaba 2026'}, description={'en': 'The Deep Learning Indaba 2026'},
            start_date=datetime(2026, 8, 2), end_date=datetime(2026, 8, 7), key='INDABA2026')
        self.event_id = event.id
        other_event = self.add_event(
            name={'en': 'Indaba 2027'}, description={'en': 'The Deep Learning Indaba 2027'},
            start_date=datetime(2027, 8, 2), end_date=datetime(2027, 8, 7), key='INDABA2027')
        self.other_event_id = other_event.id
        self.user_id = self.add_user('a@test.com', 'A', 'User').id
        self.other_user_id = self.add_user('b@test.com', 'B', 'User').id
        self.session_id = self._add_session(self.event_id)
        self.other_event_session_id = self._add_session(self.other_event_id)

    def test_add_favourite_is_idempotent(self):
        ProgrammeRepository.add_favourite(self.session_id, self.user_id)
        ProgrammeRepository.add_favourite(self.session_id, self.user_id)
        self.assertEqual(db.session.query(SessionFavourite).count(), 1)
        self.assertEqual(ProgrammeRepository.list_favourite_session_ids(self.event_id, self.user_id),
                         [self.session_id])

    def test_remove_favourite_is_idempotent(self):
        ProgrammeRepository.add_favourite(self.session_id, self.user_id)
        ProgrammeRepository.remove_favourite(self.session_id, self.user_id)
        ProgrammeRepository.remove_favourite(self.session_id, self.user_id)
        self.assertEqual(ProgrammeRepository.list_favourite_session_ids(self.event_id, self.user_id), [])

    def test_list_scoped_to_user_and_event(self):
        ProgrammeRepository.add_favourite(self.session_id, self.user_id)
        ProgrammeRepository.add_favourite(self.other_event_session_id, self.user_id)
        ProgrammeRepository.add_favourite(self.session_id, self.other_user_id)

        self.assertEqual(ProgrammeRepository.list_favourite_session_ids(self.event_id, self.user_id),
                         [self.session_id])
        self.assertEqual(ProgrammeRepository.list_favourite_session_ids(self.other_event_id, self.user_id),
                         [self.other_event_session_id])
        self.assertEqual(ProgrammeRepository.list_favourite_session_ids(self.event_id, self.other_user_id),
                         [self.session_id])

    def test_delete_session_removes_favourites(self):
        ProgrammeRepository.add_favourite(self.session_id, self.user_id)
        ProgrammeRepository.add_favourite(self.session_id, self.other_user_id)
        ProgrammeRepository.delete_session(ProgrammeRepository.get_session(self.session_id))
        self.assertEqual(db.session.query(SessionFavourite).count(), 0)

    def test_default_reminder_minutes_without_row(self):
        minutes = ProgrammeRepository.get_reminder_minutes(self.event_id, self.user_id)
        self.assertEqual(minutes, DEFAULT_REMINDER_MINUTES)
        minutes.append(60)
        self.assertEqual(DEFAULT_REMINDER_MINUTES, [15])

    def test_set_reminder_minutes_upserts(self):
        ProgrammeRepository.set_reminder_minutes(self.event_id, self.user_id, [15, 1])
        self.assertEqual(ProgrammeRepository.get_reminder_minutes(self.event_id, self.user_id), [15, 1])

        ProgrammeRepository.set_reminder_minutes(self.event_id, self.user_id, [60])
        self.assertEqual(ProgrammeRepository.get_reminder_minutes(self.event_id, self.user_id), [60])
        self.assertEqual(db.session.query(ProgrammeReminderPreference).count(), 1)

        ProgrammeRepository.set_reminder_minutes(self.event_id, self.user_id, [])
        self.assertEqual(ProgrammeRepository.get_reminder_minutes(self.event_id, self.user_id), [])

    def test_reminder_minutes_scoped_to_user_and_event(self):
        ProgrammeRepository.set_reminder_minutes(self.event_id, self.user_id, [60])
        self.assertEqual(ProgrammeRepository.get_reminder_minutes(self.event_id, self.other_user_id), [15])
        self.assertEqual(ProgrammeRepository.get_reminder_minutes(self.other_event_id, self.user_id), [15])
