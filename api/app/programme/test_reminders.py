import json
from datetime import datetime, timedelta
from unittest.mock import patch

from app import db
from app.announcements.models import PushSubscription
from app.outbox.models import OutboxMessage
from app.programme.models import Session, SessionTranslation
from app.programme.repository import ProgrammeRepository
from app.programme.reminders import enqueue_due_session_reminders
from app.utils.testing import ApiTestCase

START = datetime(2026, 8, 2, 14, 0)


class SessionReminderTest(ApiTestCase):

    def setUp(self):
        super(SessionReminderTest, self).setUp()
        self.add_organisation('Deep Learning Indaba', 'blah.png', 'blah_big.png', 'deeplearningindaba')
        self.event_id = self.add_event(
            name={'en': 'Indaba 2026'}, description={'en': 'The Deep Learning Indaba 2026'},
            start_date=datetime(2026, 8, 2), end_date=datetime(2026, 8, 7), key='INDABA2026',
            languages=['en', 'fr']).id
        self.user_id = self.add_user('a@test.com', 'A', 'User').id
        self._subscribe(self.user_id)

        session = Session()
        session.event_id = self.event_id
        session.venue = 'Main Hall'
        session.start_time = START
        session.end_time = START + timedelta(hours=1)
        session.translations = [SessionTranslation(None, 'en', 'Opening remarks'),
                                SessionTranslation(None, 'fr', 'Mot d\'ouverture')]
        self.session_id = ProgrammeRepository.create_session(session).id
        ProgrammeRepository.add_favourite(self.session_id, self.user_id)

    def _subscribe(self, user_id):
        db.session.add(PushSubscription(
            user_id=user_id, endpoint='https://push.example.com/{}'.format(user_id),
            p256dh='p', auth='a'))
        db.session.commit()

    def _rows(self):
        return db.session.query(OutboxMessage).filter_by(source_type='session_reminder').all()

    def test_queues_one_reminder_at_default_lead(self):
        self.assertEqual(enqueue_due_session_reminders(now=START - timedelta(minutes=15)), 1)
        rows = self._rows()
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row.channel, 'push')
        self.assertEqual(row.user_id, self.user_id)
        self.assertEqual(row.source_id, self.session_id)
        self.assertEqual(row.scheduled_at, START - timedelta(minutes=15))
        self.assertEqual(row.payload['tag'], 'session-{}'.format(self.session_id))
        self.assertEqual(row.payload['title'], 'Starting in 15 min: Opening remarks')
        self.assertEqual(row.payload['body'], '14:00 · Main Hall')
        self.assertEqual(row.payload['url'], '/INDABA2026/event-app/programme?session={}'.format(self.session_id))

    def test_rerun_queues_nothing(self):
        now = START - timedelta(minutes=15)
        enqueue_due_session_reminders(now=now)
        self.assertEqual(enqueue_due_session_reminders(now=now), 0)
        self.assertEqual(len(self._rows()), 1)

    def test_nothing_without_push_subscription(self):
        db.session.query(PushSubscription).delete()
        db.session.commit()
        self.assertEqual(enqueue_due_session_reminders(now=START - timedelta(minutes=15)), 0)

    def test_nothing_after_unstar(self):
        ProgrammeRepository.remove_favourite(self.session_id, self.user_id)
        self.assertEqual(enqueue_due_session_reminders(now=START - timedelta(minutes=15)), 0)

    def test_nothing_with_empty_preferences(self):
        ProgrammeRepository.set_reminder_minutes(self.event_id, self.user_id, [])
        self.assertEqual(enqueue_due_session_reminders(now=START - timedelta(minutes=15)), 0)

    def test_preference_selects_lead_times(self):
        ProgrammeRepository.set_reminder_minutes(self.event_id, self.user_id, [60, 1])
        self.assertEqual(enqueue_due_session_reminders(now=START - timedelta(minutes=15)), 0)
        self.assertEqual(enqueue_due_session_reminders(now=START - timedelta(minutes=60)), 1)
        self.assertEqual(self._rows()[0].payload['title'], 'Starting in 1 hour: Opening remarks')

    def test_nothing_when_due_time_is_too_old(self):
        self.assertEqual(enqueue_due_session_reminders(now=START - timedelta(minutes=9, seconds=30)), 0)

    def test_late_tick_within_lookback_reports_remaining_minutes(self):
        self.assertEqual(enqueue_due_session_reminders(now=START - timedelta(minutes=12)), 1)
        self.assertEqual(self._rows()[0].payload['title'], 'Starting in 12 min: Opening remarks')

    def test_nothing_once_session_has_started(self):
        self.assertEqual(enqueue_due_session_reminders(now=START + timedelta(seconds=1)), 0)

    def test_early_tick_catches_one_minute_reminder(self):
        ProgrammeRepository.set_reminder_minutes(self.event_id, self.user_id, [1])
        self.assertEqual(enqueue_due_session_reminders(now=START - timedelta(minutes=1, seconds=20)), 1)
        self.assertEqual(self._rows()[0].payload['title'], 'Starting in 1 min: Opening remarks')

    def test_moved_session_gets_new_reminder(self):
        enqueue_due_session_reminders(now=START - timedelta(minutes=15))
        session = db.session.query(Session).get(self.session_id)
        new_start = START + timedelta(hours=2)
        session.start_time = new_start
        db.session.commit()
        self.assertEqual(enqueue_due_session_reminders(now=new_start - timedelta(minutes=15)), 1)
        self.assertEqual(len(self._rows()), 2)

    def test_french_user_gets_french_text(self):
        user = self.add_user('fr@test.com', 'F', 'User')
        user.user_primaryLanguage = 'fr'
        db.session.commit()
        fr_id = user.id
        self._subscribe(fr_id)
        ProgrammeRepository.add_favourite(self.session_id, fr_id)

        self.assertEqual(enqueue_due_session_reminders(now=START - timedelta(minutes=15)), 2)
        row = db.session.query(OutboxMessage).filter_by(
            source_type='session_reminder', user_id=fr_id).one()
        self.assertEqual(row.payload['title'], "Commence dans 15 min : Mot d'ouverture")

    def test_worker_reports_reminder_count(self):
        response = self.app.get('/api/v1/tasks/outbox', headers={'X-Appengine-Cron': 'true'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(json.loads(response.data)['session_reminders_queued'], 0)

    def test_sweep_failure_does_not_stop_delivery(self):
        with patch('app.outbox.api.enqueue_due_session_reminders', side_effect=RuntimeError('boom')), \
                patch('app.outbox.api.deliver_pending', return_value={'claimed': 0}) as deliver:
            response = self.app.get('/api/v1/tasks/outbox', headers={'X-Appengine-Cron': 'true'})
        self.assertEqual(response.status_code, 200)
        deliver.assert_called_once()
        self.assertEqual(json.loads(response.data)['session_reminders_queued'], 0)
