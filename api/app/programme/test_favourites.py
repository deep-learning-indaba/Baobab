import json
from datetime import datetime

from app import db
from app.programme.models import (Session, SessionFavourite, ProgrammeReminderPreference,
                                  DEFAULT_REMINDER_MINUTES)
from app.programme.repository import ProgrammeRepository
from app.invitedGuest.models import InvitedGuest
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


class ProgrammeFavouriteApiTest(ApiTestCase):

    def setUp(self):
        super(ProgrammeFavouriteApiTest, self).setUp()
        self.add_organisation('Deep Learning Indaba', 'blah.png', 'blah_big.png', 'deeplearningindaba')
        event = self.add_event(
            name={'en': 'Indaba 2026'}, description={'en': 'The Deep Learning Indaba 2026'},
            start_date=datetime(2026, 8, 2), end_date=datetime(2026, 8, 7), key='INDABA2026')
        self.event_id = event.id
        other_event = self.add_event(
            name={'en': 'Indaba 2027'}, description={'en': 'The Deep Learning Indaba 2027'},
            start_date=datetime(2027, 8, 2), end_date=datetime(2027, 8, 7), key='INDABA2027')
        self.other_event_id = other_event.id

        guest = self.add_user('guest@test.com')
        non_guest = self.add_user('nonguest@test.com')
        other_guest = self.add_user('otherguest@test.com')
        self.guest_id = guest.id
        self.add_to_db(InvitedGuest(event_id=self.event_id, user_id=self.guest_id, role='Guest'))
        self.add_to_db(InvitedGuest(event_id=self.other_event_id, user_id=other_guest.id, role='Guest'))

        self.session_id = self._add_session(self.event_id)
        self.session2_id = self._add_session(self.event_id)

        self.guest_header = self.get_auth_header_for('guest@test.com')
        self.non_guest_header = self.get_auth_header_for('nonguest@test.com')
        self.other_guest_header = self.get_auth_header_for('otherguest@test.com')

    def _add_session(self, event_id):
        session = Session()
        session.event_id = event_id
        session.start_time = datetime(2026, 8, 2, 9, 0)
        session.end_time = datetime(2026, 8, 2, 10, 0)
        return ProgrammeRepository.create_session(session).id

    def _favourites(self, header, event_id=None):
        return self.app.get('/api/v1/programme/favourites?event_id=%d' % (event_id or self.event_id),
                            headers=header)

    def _put_prefs(self, header, minutes, event_id=None):
        return self.app.put('/api/v1/programme/reminder-preferences',
                            data=json.dumps({'event_id': event_id or self.event_id,
                                             'reminder_minutes': minutes}),
                            headers=header, content_type='application/json')

    def test_favourite_round_trip_and_idempotency(self):
        url = '/api/v1/programme/sessions/%d/favourite' % self.session_id
        for _ in range(2):
            response = self.app.put(url, headers=self.guest_header)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(json.loads(response.data), {'session_id': self.session_id, 'favourite': True})

        data = json.loads(self._favourites(self.guest_header).data)
        self.assertEqual(data, {'session_ids': [self.session_id], 'reminder_minutes': [15]})

        for _ in range(2):
            response = self.app.delete(url, headers=self.guest_header)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(json.loads(response.data), {'session_id': self.session_id, 'favourite': False})

        data = json.loads(self._favourites(self.guest_header).data)
        self.assertEqual(data['session_ids'], [])

    def test_non_guest_forbidden_everywhere(self):
        url = '/api/v1/programme/sessions/%d/favourite' % self.session_id
        self.assertEqual(self.app.put(url, headers=self.non_guest_header).status_code, 403)
        self.assertEqual(self.app.delete(url, headers=self.non_guest_header).status_code, 403)
        self.assertEqual(self._favourites(self.non_guest_header).status_code, 403)
        self.assertEqual(self._put_prefs(self.non_guest_header, [15]).status_code, 403)

    def test_guest_of_other_event_forbidden(self):
        url = '/api/v1/programme/sessions/%d/favourite' % self.session_id
        self.assertEqual(self.app.put(url, headers=self.other_guest_header).status_code, 403)
        self.assertEqual(self._favourites(self.other_guest_header).status_code, 403)
        self.assertEqual(self._put_prefs(self.other_guest_header, [15]).status_code, 403)

    def test_unknown_session_404(self):
        url = '/api/v1/programme/sessions/9999/favourite'
        self.assertEqual(self.app.put(url, headers=self.guest_header).status_code, 404)
        self.assertEqual(self.app.delete(url, headers=self.guest_header).status_code, 404)

    def test_unauthenticated_rejected(self):
        url = '/api/v1/programme/sessions/%d/favourite' % self.session_id
        self.assertEqual(self.app.put(url).status_code, 401)
        self.assertEqual(self.app.get('/api/v1/programme/favourites?event_id=%d' % self.event_id).status_code, 401)

    def test_favourites_missing_event_id_400(self):
        response = self.app.get('/api/v1/programme/favourites', headers=self.guest_header)
        self.assertEqual(response.status_code, 400)

    def test_favourites_are_per_user(self):
        self.app.put('/api/v1/programme/sessions/%d/favourite' % self.session_id, headers=self.guest_header)
        other = self.add_user('second@test.com')
        self.add_to_db(InvitedGuest(event_id=self.event_id, user_id=other.id, role='Guest'))
        header = self.get_auth_header_for('second@test.com')
        self.assertEqual(json.loads(self._favourites(header).data)['session_ids'], [])

    def test_reminder_preferences_validation(self):
        for bad in ([60, 7], 15, 'abc', [True], [15.5], ['15'], None):
            self.assertEqual(self._put_prefs(self.guest_header, bad).status_code, 400, bad)
        response = self.app.put('/api/v1/programme/reminder-preferences', data=json.dumps({'event_id': self.event_id}),
                                headers=self.guest_header, content_type='application/json')
        self.assertEqual(response.status_code, 400)
        response = self.app.put('/api/v1/programme/reminder-preferences', data=json.dumps({'reminder_minutes': [15]}),
                                headers=self.guest_header, content_type='application/json')
        self.assertEqual(response.status_code, 400)
        data = json.loads(self._favourites(self.guest_header).data)
        self.assertEqual(data['reminder_minutes'], [15])

    def test_reminder_preferences_round_trip(self):
        response = self._put_prefs(self.guest_header, [15, 60, 15])
        self.assertEqual(response.status_code, 200)
        self.assertEqual(json.loads(response.data), {'reminder_minutes': [15, 60]})
        self.assertEqual(json.loads(self._favourites(self.guest_header).data)['reminder_minutes'], [15, 60])

        response = self._put_prefs(self.guest_header, [])
        self.assertEqual(response.status_code, 200)
        self.assertEqual(json.loads(response.data), {'reminder_minutes': []})
        self.assertEqual(json.loads(self._favourites(self.guest_header).data)['reminder_minutes'], [])

    def test_session_list_output_unchanged(self):
        self.app.put('/api/v1/programme/sessions/%d/favourite' % self.session_id, headers=self.guest_header)
        response = self.app.get('/api/v1/programme/sessions?event_id=%d' % self.event_id, headers=self.guest_header)
        self.assertEqual(response.status_code, 200)
        for item in json.loads(response.data):
            self.assertNotIn('favourite', item)
