import json
import warnings
from unittest import mock

from datetime import datetime, date, timedelta
from app import app, db, LOGGER
from app.events.models import Event, EventFee, EventGroup, EventResourceLink
from app.utils.testing import ApiTestCase
from app.responses.models import Response, Answer
from app.outbox.models import OutboxMessage
from app.events.models import Event, EventRole
from app.users.models import AppUser, Country, UserCategory
from app.applicationModel.models import ApplicationForm, Section, Question
from app.utils.errors import FORBIDDEN, EVENT_NOT_FOUND, EVENT_FEE_NOT_FOUND
from app.organisation.models import Organisation
from app.events.models import EventType
from app.outcome.models import Outcome
from app.outcome.models import Status as OutcomeStatus
from app.invitedGuest.models import InvitedGuest, GuestRegistration
import app.events.status as event_status
from app.registration.models import Registration
from app.offer.models import Offer
from app.forms.models import Form, FormResponse
from app.attendance.repository import AttendanceRepository
from app.attendance.models import Attendance, Checkin
from app.announcements.models import Announcement, AnnouncementReceipt, PushSubscription
from app.discussion.models import DiscussionSpace, DiscussionThread, DiscussionMessage
from app.engagement.models import EngagementEvent

class EventsAPITest(ApiTestCase):

    def seed_static_data(self):
        self.test_user = self.add_user('something@email.com')
        self.add_organisation('Deep Learning Indaba',
                              'blah.png', 'blah_big.png', 'deeplearningindaba')
        test_country = Country('Indaba Land')
        db.session.add(test_country)
        db.session.commit()

        test_category = UserCategory('Category1')
        db.session.add(test_category)
        db.session.commit()

        self.test_user.verified_email = True
        db.session.add(self.test_user)
        db.session.commit()

        test_event = self.add_event({'en': 'Test Event'}, {'en': 'Event Description'},
                           datetime.now() + timedelta(days=30), datetime.now() + timedelta(days=60),
                           'SPEEDNET', 1, 'abx@indaba.deeplearning')
        db.session.add(test_event)
        db.session.commit()

        self.test_form = self.create_application_form(
            test_event.id, True, False)
        db.session.add(self.test_form)
        db.session.commit()

    def test_get_events_applied(self):
        self.seed_static_data()

        self.add_response(self.test_form.id, self.test_user.id, is_submitted=True)

        response = self.app.post('/api/v1/authenticate', data={
            'email': 'something@email.com',
            'password': 'abc'
        })

        self.assertEqual(response.status_code, 200)

        data = json.loads(response.data)

        response = self.app.get(
            '/api/v1/events',
            headers={'Authorization': data["token"]},
            query_string={'language': 'en'}
        )
        data = json.loads(response.data)

        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["id"], 1)
        self.assertEqual(data[0]["description"], 'Event Description')
        self.assertEqual(data[0]["status"]['application_status'], 'Submitted')

    def test_get_events_withdrawn(self):
        self.seed_static_data()

        self.add_response(self.test_form.id, self.test_user.id, is_withdrawn=True)

        response = self.app.post('/api/v1/authenticate', data={
            'email': 'something@email.com',
            'password': 'abc'
        })

        self.assertEqual(response.status_code, 200)

        data = json.loads(response.data)

        response = self.app.get(
            '/api/v1/events',
            headers={'Authorization': data["token"]},
            query_string={'language': 'en'}
        )
        data = json.loads(response.data)

        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["id"], 1)
        self.assertEqual(data[0]["description"], 'Event Description')
        self.assertEqual(data[0]["status"]['application_status'], 'Withdrawn')

    def test_unsubmitted_response(self):
        self.seed_static_data()
        self.add_response(self.test_form.id, self.test_user.id)

        response = self.app.post('/api/v1/authenticate', data={
            'email': 'something@email.com',
            'password': 'abc'
        })

        self.assertEqual(response.status_code, 200)

        data = json.loads(response.data)

        response = self.app.get(
            '/api/v1/events',
            headers={'Authorization': data["token"]},
            query_string={'language': 'en'})
        data = json.loads(response.data)

        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["id"], 1)
        self.assertEqual(data[0]["description"], 'Event Description')
        self.assertEqual(data[0]["status"]['application_status'], 'Not Submitted')

    def test_get_event_type(self):
        self.seed_static_data()
        db.session.delete(self.test_form)
        db.session.commit()

        response = self.app.get('/api/v1/events')
        self.assertEqual(response.status_code, 401)  # Unauthorized

    def test_past_event_offer_accepted(self):
        """API should return past events that user had an accepted offer for."""
        self.seed_static_data()

        past_event = self.add_event(start_date=datetime.now() - timedelta(days=30), 
                       end_date=datetime.now() - timedelta(days=30),
                       key='PAST12')
        self.add_offer(self.test_user.id, past_event.id, candidate_response=True)
        
        response = self.app.get(
            '/api/v1/events',
            headers=self.get_auth_header_for('something@email.com'),
            query_string={'language': 'en'})
        data = json.loads(response.data)

        self.assertEqual(len(data), 2)
        self.assertEqual(data[0]["event_type"], 'EVENT')
        self.assertTrue(data[1]["status"]['is_event_attendee'])
        
    def test_past_event_offer_rejected(self):
        """API should not return past events where the user rejected an offer."""
        self.seed_static_data()

        past_event = self.add_event(start_date=datetime.now() - timedelta(days=30), 
                       end_date=datetime.now() - timedelta(days=30),
                       key='PAST12')
        self.add_offer(self.test_user.id, past_event.id, candidate_response=False)
        
        response = self.app.get(
            '/api/v1/events',
            headers=self.get_auth_header_for('something@email.com'),
            query_string={'language': 'en'})
        data = json.loads(response.data)

        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["event_type"], 'EVENT')

    def test_past_event_guest(self):
        """API should return past events where user was an invited guest."""
        self.seed_static_data()

        past_event = self.add_event(start_date=datetime.now() - timedelta(days=30), 
                       end_date=datetime.now() - timedelta(days=30),
                       key='PAST12')
        self.add_invited_guest(self.test_user.id, past_event.id)
        
        response = self.app.get(
            '/api/v1/events',
            headers=self.get_auth_header_for('something@email.com'),
            query_string={'language': 'en'})
        data = json.loads(response.data)

        self.assertEqual(len(data), 2)
        self.assertEqual(data[0]["event_type"], 'EVENT')
        self.assertTrue(data[1]["status"]['is_event_attendee'])

    def test_past_event_non_attendee(self):
        """API should not return past events where the user was not an attendee."""
        self.seed_static_data()

        past_event1 = self.add_event(start_date=datetime.now() - timedelta(days=30), 
                       end_date=datetime.now() - timedelta(days=30),
                       key='PAST1')

        past_event2 = self.add_event(start_date=datetime.now() - timedelta(days=30), 
                       end_date=datetime.now() - timedelta(days=30),
                       key='PAST2')

        # Add a different user who attended these events
        other_user = self.add_user(email='other@user.com')
        self.add_invited_guest(other_user.id, event_id=past_event1.id)
        self.add_offer(other_user.id, event_id=past_event2.id, candidate_response=True)
        
        response = self.app.get(
            '/api/v1/events',
            headers=self.get_auth_header_for('something@email.com'),
            query_string={'language': 'en'})
        data = json.loads(response.data)

        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["event_type"], 'EVENT')


class EventsStatsAPITest(ApiTestCase):

    user_data_dict = {
        'email': 'something@email.com',
        'firstname': 'Some',
        'lastname': 'Thing',
        'user_title': 'Mr',
        'password': 'abc',
        'policy_agreed': True,
        'language': 'en'
    }

    def seed_static_data(self):
        self.add_organisation('Deep Learning Indaba',
                              'blah.png', 'blah_big.png', 'deeplearningindaba')

        test_country = Country('Indaba Land')
        db.session.add(test_country)
        db.session.commit()

        test_category = UserCategory('Category1')
        db.session.add(test_category)
        db.session.commit()

        self.add_email_template('verify-email')

        response = self.app.post('/api/v1/user', data=self.user_data_dict)
        self.test_user1 = json.loads(response.data)

        other_user_data = self.user_data_dict.copy()
        other_user_data['email'] = 'other@user.com'
        response = self.app.post('/api/v1/user', data=other_user_data)
        self.test_user2 = json.loads(response.data)

        self.test_event = self.add_event({'en': 'Test Event'}, {'en': 'Event Description'},
                                datetime.now() + timedelta(days=30), datetime.now() + timedelta(days=60),
                                'KONNET', 1, 'abx@indaba.deeplearning', 'indaba.deeplearning',
                                datetime.now(), datetime.now() + timedelta(days=30))
        db.session.add(self.test_event)
        db.session.commit()

        self.test_form = self.create_application_form(
            self.test_event.id, True, False)
        db.session.add(self.test_form)
        db.session.commit()

        self.test_response = self.add_response(self.test_form.id, self.test_user1['id'])
        self.test_response2 = self.add_response(self.test_form.id, self.test_user2['id'], is_submitted=True)

        self.user_role1 = EventRole(
            'admin', self.test_user1['id'], self.test_event.id)
        db.session.add(self.user_role1)
        db.session.commit()

        db.session.flush()

    def test_get_stats_forbidden(self):
        self.seed_static_data()
        response = self.app.get('/api/v1/eventstats',
                                headers={
                                    'Authorization': self.test_user2['token']},
                                query_string={'event_id': self.test_event.id})
        self.assertEqual(response.status_code, 403)

    def test_event_id_required(self):
        self.seed_static_data()
        response = self.app.get('/api/v1/eventstats',
                                headers={
                                    'Authorization': self.test_user2['token']},
                                query_string={'someparam': self.test_event.id})
        self.assertEqual(response.status_code, 400)


class LegacyEventStatsCountsTest(ApiTestCase):
    """Application, review, offer and registration counts on the event
    dashboard for an event on the legacy form system."""

    def test_counts(self):
        admin = self.add_user('admin@test.com')
        applicants = [self.add_user('applicant{}@test.com'.format(i)) for i in range(4)]
        reviewer1 = self.add_user('reviewer1@test.com')
        reviewer2 = self.add_user('reviewer2@test.com')
        guest1 = self.add_user('guest1@test.com')
        guest2 = self.add_user('guest2@test.com')
        event = self.add_event(key='LEGACYSTATS')
        event_id = event.id
        self.add_event_role('admin', admin.id, event_id)

        app_form = self.create_application_form(event_id)
        submitted1 = self.add_response(app_form.id, applicants[0].id, is_submitted=True)
        submitted2 = self.add_response(app_form.id, applicants[1].id, is_submitted=True)
        self.add_response(app_form.id, applicants[2].id)
        withdrawn = self.add_response(app_form.id, applicants[3].id, is_withdrawn=True)

        review_form = self.add_review_form(app_form.id)
        self.add_review_config(review_form.id, num_reviews_required=2, num_optional_reviews=0)
        self.add_response_reviewer(submitted1.id, reviewer1.id)
        self.add_response_reviewer(submitted1.id, reviewer2.id)
        self.add_response_reviewer(submitted2.id, reviewer1.id)
        # Withdrawn applications leave reviewers' queues, so this assignment
        # can never be completed and isn't counted as incomplete.
        self.add_response_reviewer(withdrawn.id, reviewer2.id)
        self.add_review_response(reviewer1.id, submitted1.id, review_form.id, is_submitted=True)
        self.add_review_response(reviewer2.id, submitted1.id, review_form.id)

        accepted = self.add_offer(applicants[0].id, event_id, candidate_response=True)
        self.add_offer(applicants[1].id, event_id, candidate_response=False)
        self.add_offer(applicants[2].id, event_id)

        registration_form = self.create_registration_form(event_id)
        self.add_registration_response(accepted.id, registration_form.id)
        self.add_invited_guest(guest1.id, event_id)
        self.add_invited_guest(guest2.id, event_id)
        self.add_guest_registration(guest1.id, registration_form.id)

        response = self.app.get('/api/v1/eventstats', headers=self.get_auth_header_for('admin@test.com'),
                                query_string={'event_id': event_id})
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertEqual(
            {k: data[k] for k in (
                'num_responses', 'num_submitted_responses', 'num_withdrawn_responses',
                'reviews_completed', 'review_incomplete', 'reviews_unallocated',
                'offers_allocated', 'offers_accepted', 'offers_confirmed', 'offers_rejected',
                'num_registrations', 'num_guests', 'num_registered_guests')},
            {
                'num_responses': 4, 'num_submitted_responses': 2, 'num_withdrawn_responses': 1,
                'reviews_completed': 1, 'review_incomplete': 2, 'reviews_unallocated': 1,
                'offers_allocated': 3, 'offers_accepted': 1, 'offers_confirmed': 1, 'offers_rejected': 1,
                'num_registrations': 1, 'num_guests': 2, 'num_registered_guests': 1,
            })
        self.assertEqual(len(data['submitted_timeseries']), 1)
        self.assertEqual(len(data['reviews_complete_timeseries']), 1)
        # Legacy events keep using the event's open/close dates.
        self.assertIsNone(data['form_statuses'])


class EventEngagementStatsAPITest(ApiTestCase):
    """Covers the engagement/attendance/discussion/announcement fields added
    to EventStatsAPI. Kept separate from EventsStatsAPITest (and free of any
    submitted Response rows) because ResponseRepository.get_submitted_timeseries_by_event
    errors on cast(submitted_timestamp, Date) against Postgres — a pre-existing
    bug, unrelated to these fields, that only reproduces when a submitted
    response actually exists for the event."""

    def seed_static_data(self):
        self.add_organisation('Deep Learning Indaba', 'blah.png', 'blah_big.png', 'deeplearningindaba')
        self.admin = self.add_user('admin@test.com')
        self.guest1 = self.add_user('guest1@test.com', 'Guest', 'One')
        self.guest2 = self.add_user('guest2@test.com', 'Guest', 'Two')

        self.test_event = self.add_event({'en': 'Test Event'}, {'en': 'Event Description'},
                                datetime.now() + timedelta(days=30), datetime.now() + timedelta(days=60),
                                'KONNET', 1, 'abx@indaba.deeplearning', 'indaba.deeplearning',
                                datetime.now(), datetime.now() + timedelta(days=30))
        db.session.add(self.test_event)
        db.session.commit()

        db.session.add(EventRole('admin', self.admin.id, self.test_event.id))
        db.session.commit()

        # Attendee pool: guest1 is a confirmed, checked-in, indemnity-signed,
        # notification-opted-in attendee; guest2 is merely invited.
        db.session.add(InvitedGuest(user_id=self.guest1.id, event_id=self.test_event.id, role='Guest'))
        db.session.add(InvitedGuest(user_id=self.guest2.id, event_id=self.test_event.id, role='Guest'))
        db.session.commit()

        attendance1 = Attendance(self.test_event.id, self.guest1.id, self.admin.id)
        attendance1.confirm()
        attendance1.sign_indemnity()
        db.session.add(attendance1)
        db.session.commit()

        db.session.add(Checkin(event_id=self.test_event.id, user_id=self.guest1.id, day=None))
        db.session.commit()

        db.session.add(PushSubscription(
            user_id=self.guest1.id, endpoint='https://push.example/guest1',
            p256dh='key', auth='auth',
        ))
        db.session.commit()

        db.session.add(EngagementEvent(
            organisation_id=self.test_event.organisation_id, event_id=self.test_event.id,
            user_id=self.guest1.id, event_type='app_installed',
        ))
        db.session.commit()

        space = DiscussionSpace(event_id=self.test_event.id, created_by_user_id=self.guest1.id, name='General')
        db.session.add(space)
        db.session.commit()
        thread = DiscussionThread(event_id=self.test_event.id, space_id=space.id,
                                   created_by_user_id=self.guest1.id, subject='Hello')
        db.session.add(thread)
        db.session.commit()
        root_message = DiscussionMessage(thread_id=thread.id, event_id=self.test_event.id,
                                          user_id=self.guest1.id, body_markdown='root')
        db.session.add(root_message)
        db.session.commit()
        reply_message = DiscussionMessage(thread_id=thread.id, event_id=self.test_event.id,
                                           user_id=self.guest2.id, parent_message_id=root_message.id,
                                           body_markdown='reply')
        db.session.add(reply_message)
        db.session.commit()

        announcement = Announcement(event_id=self.test_event.id, created_by_user_id=self.admin.id,
                                     sent_at=datetime.now())
        db.session.add(announcement)
        db.session.commit()
        db.session.add(AnnouncementReceipt(announcement_id=announcement.id, user_id=self.guest1.id,
                                            delivered_at=datetime.now(), opened_at=datetime.now()))
        db.session.commit()

        db.session.flush()

        # Capture plain ids: the ORM objects above get detached once the test
        # client makes a request (get_auth_header_for), since that goes through
        # a separate request/session lifecycle.
        self.test_event_id = self.test_event.id
        self.admin_id = self.admin.id
        self.guest1_id = self.guest1.id
        self.guest2_id = self.guest2.id

    def test_get_stats_includes_engagement_and_attendance_stats(self):
        self.seed_static_data()
        header = self.get_auth_header_for('admin@test.com')
        response = self.app.get('/api/v1/eventstats', headers=header,
                                query_string={'event_id': self.test_event_id})
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)

        self.assertEqual(data['attendee_pool_size'], 2)
        self.assertEqual(data['num_confirmed_attendees'], 1)
        self.assertEqual(data['num_app_installs'], 1)
        self.assertEqual(data['num_notifications_enabled_people'], 1)
        self.assertEqual(data['num_notifications_enabled_attendees'], 1)
        self.assertEqual(data['num_indemnity_signed'], 1)
        self.assertFalse(data['is_daily_checkin'])
        self.assertEqual(data['num_checked_in'], 1)
        self.assertIsNone(data['checkin_by_day'])
        self.assertEqual(data['discussion_threads'], 1)
        self.assertEqual(data['discussion_replies'], 1)
        self.assertEqual(data['discussion_participants'], 2)
        self.assertEqual(data['announcements_sent'], 1)
        self.assertEqual(data['announcements_delivered'], 1)
        self.assertEqual(data['announcements_opened'], 1)

    def test_get_stats_daily_checkin_breakdown(self):
        self.seed_static_data()
        daily_event = self.add_event({'en': 'Daily Event'}, {'en': 'Desc'},
                                      datetime.now() + timedelta(days=30), datetime.now() + timedelta(days=60),
                                      'DAILYEV', 1, 'abx@indaba.deeplearning', 'indaba.deeplearning',
                                      datetime.now(), datetime.now() + timedelta(days=30))
        daily_event.checkin_mode = 'daily'
        db.session.add(daily_event)
        db.session.commit()
        daily_event_id = daily_event.id
        db.session.add(EventRole('admin', self.admin_id, daily_event_id))
        db.session.add(Checkin(event_id=daily_event_id, user_id=self.guest1_id, day=date(2025, 6, 1)))
        db.session.add(Checkin(event_id=daily_event_id, user_id=self.guest2_id, day=date(2025, 6, 1)))
        db.session.add(Checkin(event_id=daily_event_id, user_id=self.guest1_id, day=date(2025, 6, 2)))
        db.session.commit()

        header = self.get_auth_header_for('admin@test.com')
        response = self.app.get('/api/v1/eventstats', headers=header,
                                query_string={'event_id': daily_event_id})
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)

        self.assertTrue(data['is_daily_checkin'])
        self.assertEqual(data['num_checked_in'], 2)
        self.assertEqual(data['checkin_by_day'], [
            {'day': '2025-06-01', 'count': 2},
            {'day': '2025-06-02', 'count': 1},
        ])


class RemindersAPITest(ApiTestCase):
    def seed_static_data(self):
        inactive_user = self.add_user(
            'inactive@mail.co.za', 'inactive', post_create_fn=lambda u: u.deactivate())
        deleted_user = self.add_user(
            'deleted@mail.co.za', 'deleted', post_create_fn=lambda u: u.delete())

        event_admin = self.add_user('event@admin.co.za', 'event', 'admin')
        self.add_user('applicant@mail.co.za', 'applicant')
        self.add_user('notstarted@mail.co.za', 'notstarted')
        self.add_user('applicant2@mail.co.za', 'applicant')

        db.session.commit()
        self.add_organisation('Deep Learning Indaba',
                              'blah.png', 'blah_big.png', 'deeplearningindaba')
        country = Country('South Africa')
        db.session.add(country)

        user_category = UserCategory('Post Doc')
        db.session.add(user_category)

        event = self.add_event(
            {'en': 'Indaba 2019'}, {'en': 'Deep Learning Indaba'}, 
            datetime(2019, 8, 25), datetime(2019, 8, 31),
            'COOLER', 1, 'abx@indaba.deeplearning', 'indaba.deeplearning'
        )
        db.session.add(event)
        db.session.commit()

        event_role = EventRole('admin', event_admin.id, event.id)
        db.session.add(event_role)

        application_form = self.create_application_form(1, True, False)
        db.session.add(application_form)
        db.session.commit()

        submitted_response = self.add_response(application_form.id, self.test_users[0].id, is_submitted=True)
        withdrawn_response = self.add_response(application_form.id, self.test_users[3].id, is_withdrawn=True)
        self.add_response(application_form.id, self.test_users[1].id)
        self.add_response(application_form.id, self.test_users[4].id)

    def _reminders_queued(self, key):
        return db.session.query(OutboxMessage).filter_by(template_key=key).count()

    def get_auth_header_for(self, email):
        body = {
            'email': email,
            'password': 'abc'
        }
        response = self.app.post('api/v1/authenticate', data=body)
        data = json.loads(response.data)
        header = {'Authorization': data['token']}
        return header

    def test_not_submitted_reminder(self):
        self.seed_static_data()
        header = self.get_auth_header_for('event@admin.co.za')
        params = {'event_id': 1}

        response = self.app.post(
            '/api/v1/reminder-unsubmitted', headers=header, data=params)
        data = json.loads(response.data)
        LOGGER.warning(data)
        self.assertEqual(data['unsubmitted_responses'], 1)
        self.assertEqual(self._reminders_queued('application-not-submitted'), 1)

    def test_not_started_reminder(self):
        self.seed_static_data()
        header = self.get_auth_header_for('event@admin.co.za')
        params = {'event_id': 1}

        response = self.app.post(
            '/api/v1/reminder-not-started', headers=header, data=params)
        data = json.loads(response.data)
        LOGGER.warning(data)
        self.assertEqual(data['not_started_responses'], 2)
        self.assertEqual(self._reminders_queued('application-not-started'), 2)

    def test_non_event_admin_blocked_from_sending_reminders(self):
        self.seed_static_data()
        header = self.get_auth_header_for('applicant@mail.co.za')
        params = {'event_id': 1}

        response_unsubmitted = self.app.post(
            '/api/v1/reminder-unsubmitted', headers=header, data=params)
        response_not_started = self.app.post(
            '/api/v1/reminder-not-started', headers=header, data=params)

        self.assertEqual(response_unsubmitted.status_code, FORBIDDEN[1])
        self.assertEqual(response_not_started.status_code, FORBIDDEN[1])


class EventAPITest(ApiTestCase):

    test_event_data_dict = {
        'name': {
            'en': 'Test Event',
            'fr': 'evenement de test'
        },
        'description': {
            'en': 'Test Event Description',
            'fr': "Description de l'evenement de test"
        },
        'start_date': datetime(2020, 6, 1).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'end_date': datetime(2020, 6, 6).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'key': 'testevent',
        'organisation_id': 1,
        'email_from': 'test@testindaba.com',
        'url': 'testindaba.com',
        'application_open': datetime(2020, 1, 1).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'application_close': datetime(2020, 2, 1).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'review_open': datetime(2020, 2, 1).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'review_close': datetime(2020, 3, 1).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'selection_open': datetime(2020, 3, 1).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'selection_close': datetime(2020, 5, 1).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'offer_open': datetime(2020, 5, 1).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'offer_close': datetime(2020, 5, 30).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'registration_open': datetime(2020, 5, 30).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'registration_close': datetime(2020, 6, 1).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'event_type':'EVENT',
        'travel_grant': False
    }
    
    test_journal_data_dict = {
        'name': {
            'en': 'Test Journal',
            'fr': 'evenement de test'
        },
        'description': {
            'en': 'Test Journal Description',
            'fr': "Description de l'evenement de test"
        },
        'start_date': datetime(2020, 6, 1).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'end_date': None,
        'key': 'testjournalevent',
        'organisation_id': 1,
        'email_from': 'test@testindaba.com',
        'url': 'testindaba.com',
        'application_open': None,
        'application_close': datetime(2020, 6, 1).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'review_open': None,
        'review_close': None,
        'selection_open': None,
        'selection_close': None,
        'offer_open': None,
        'offer_close': None,
        'registration_open': None,
        'registration_close': None,
        'event_type':'JOURNAL',
        'travel_grant': False
    }

    def seed_static_data(self):
        organisation = db.session.query(Organisation).get(1)
        organisation.languages = [{'code': 'en', 'description': 'English'},
                                  {'code': 'fr', 'description': 'French'}]
        self.add_organisation('Test Indaba', 'blah.png',
                              'blah_big.png', 'testindaba')

        test_country = Country('Test Land')
        db.session.add(test_country)
        db.session.commit()

        test_category = UserCategory('TestYear')
        db.session.add(test_category)
        db.session.commit()

        self.test_admin_user = AppUser(email='someoneadmin@email.com', firstname='Some',
                                       lastname='One', user_title='Mr', password='abc', organisation_id=1, is_admin=True)
        self.test_admin_user.verify()
        db.session.add(self.test_admin_user)
        db.session.commit()
        self.test_user = AppUser(email='someone@email.com', firstname='Some',
                                 lastname='One', user_title='Mr', password='abc', organisation_id=1)
        self.test_user.verify()
        db.session.add(self.test_user)
        db.session.commit()

        event = self.add_event({'en': 'Indaba 2019'}, {'en': 'Deep Learning Indaba'}, datetime(2019, 8, 25), datetime(2019, 8, 31), 'COOLER', languages=['en'])
        db.session.commit()

        db.session.flush()

    def get_auth_header_for(self, email):
        body = {
            'email': email,
            'password': 'abc'
        }
        response = self.app.post('api/v1/authenticate', data=body)
        data = json.loads(response.data)
        header = {'Authorization': data['token']}
        return header

    def test_post_event_unauthed(self):
        self.seed_static_data()
        response = self.app.post(
            'api/v1/event',
            data=json.dumps(self.test_event_data_dict),
            content_type='application/json')
        self.assertEqual(response.status_code, 401)

    def test_put_event_unauthed(self):
        self.seed_static_data()
        response = self.app.put(
            'api/v1/event',
            data=json.dumps(self.test_event_data_dict),
            content_type='application/json')
        self.assertEqual(response.status_code, 401)

    def test_post_event_not_admin(self):
        self.seed_static_data()
        header = self.get_auth_header_for(self.test_user.email)
        response = self.app.post(
            'api/v1/event',
            headers=header,
            data=json.dumps(self.test_event_data_dict),
            content_type='application/json')
        self.assertEqual(response.status_code, 403)

    def test_post_event_is_admin(self):
        self.seed_static_data()
        header = self.get_auth_header_for(self.test_admin_user.email)
        response = self.app.post(
            'api/v1/event',
            headers=header, 
            data=json.dumps(self.test_event_data_dict),
            content_type='application/json')
        data = json.loads(response.data)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(len(data['name']), 2)
        self.assertEqual(len(data['description']), 2)
        self.assertEqual(data['name']['en'], 'Test Event')
        self.assertEqual(data['name']['fr'], 'evenement de test')
        self.assertEqual(data['description']['en'], 'Test Event Description')
        self.assertEqual(data['description']['fr'], "Description de l'evenement de test")


    def test_post_event_eventrole_added(self):
        self.seed_static_data()
        header = self.get_auth_header_for(self.test_admin_user.email)
        event_response = self.app.post(
            'api/v1/event',
            headers=header,
            data=json.dumps(self.test_event_data_dict),
            content_type='application/json')
        event_data = json.loads(event_response.data)
        self.assertEqual(event_response.status_code, 201)

        body = {
            'email': self.test_admin_user.email,
            'password': 'abc'
        }
        response = self.app.post('api/v1/authenticate', data=body)
        data = json.loads(response.data)
        self.assertEqual(len(data['roles']), 1)
        for event_role in data['roles']:
            if event_role['event_id'] == event_data['id']:
                self.assertEqual(data['roles'][0]['role'], 'admin')
                
    def test_post_event_missing_date(self):
        self.seed_static_data()
        header = self.get_auth_header_for(self.test_admin_user.email)
        current_end = self.test_event_data_dict['end_date']
        self.test_event_data_dict['end_date'] = None
        response = self.app.post(
            'api/v1/event',
            headers=header, 
            data=json.dumps(self.test_event_data_dict),
            content_type='application/json')
        self.test_event_data_dict['end_date'] = current_end
        self.assertEqual(response.status_code, 400)
        
    def test_post_event_journal(self):
        self.seed_static_data()
        header = self.get_auth_header_for(self.test_admin_user.email)
        response = self.app.post(
            'api/v1/event',
            headers=header, 
            data=json.dumps(self.test_journal_data_dict),
            content_type='application/json')
        data = json.loads(response.data)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(data['end_date'], None)
        self.assertEqual(data['application_open'], None)
        self.assertEqual(data['application_close'], None)
        self.assertEqual(data['review_open'], None)
        self.assertEqual(data['review_close'], None)
        self.assertEqual(data['selection_open'], None)
        self.assertEqual(data['selection_close'], None)
        self.assertEqual(data['offer_open'], None)
        self.assertEqual(data['offer_close'], None)
        self.assertEqual(data['registration_open'], None)
        self.assertEqual(data['registration_close'], None)

    def test_put_event_is_admin(self):
        self.seed_static_data()
        header = self.get_auth_header_for(self.test_admin_user.email)
        # update(put) event
        self.test_event_data_dict['id'] = 1
        self.test_event_data_dict['name'] = {'en': 'Test Event Name Updated'}
        self.test_event_data_dict['description'] = {'en': 'Test Event Description Updated'}
        response = self.app.put(
            'api/v1/event',
            headers=header,
            data=json.dumps(self.test_event_data_dict),
            content_type='application/json')
        data = json.loads(response.data)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(data['name']), 1)
        self.assertEqual(len(data['description']), 1)
        self.assertEqual(data['name']['en'], 'Test Event Name Updated')
        self.assertEqual(data['description']['en'], 'Test Event Description Updated')

    def test_put_event_not_admin(self):
        self.seed_static_data()

        # update(put) event by non-admin user
        # get auth header for non admin user
        header = self.get_auth_header_for(self.test_user.email)

        self.test_event_data_dict['id'] = 1
        self.test_event_data_dict['name'] = {'en': 'Test Event Updated'}
        self.test_event_data_dict['description'] = {'en': 'Test Event Description Updated'}

        response = self.app.put(
            'api/v1/event',
            headers=header,
            data=json.dumps(self.test_event_data_dict),
            content_type='application/json')
        self.assertEqual(response.status_code, 403)
    
    def test_post_event_must_contain_translation(self):
        self.seed_static_data()
        header = self.get_auth_header_for(self.test_admin_user.email)
        self.test_event_data_dict['name'] = {}
        self.test_event_data_dict['description'] = {}

        response = self.app.post(
            'api/v1/event',
            headers=header,
            data=json.dumps(self.test_event_data_dict),
            content_type='application/json'
        )
        
        self.assertEqual(response.status_code, 400)
    
    def test_post_event_translation_mismatch(self):
        self.seed_static_data()
        header = self.get_auth_header_for(self.test_admin_user.email)
        self.test_event_data_dict['name'] = {'en': 'English Translation'}
        self.test_event_data_dict['description'] = {'fr': 'French Translation'}

        response = self.app.post(
            'api/v1/event',
            headers=header,
            data=json.dumps(self.test_event_data_dict),
            content_type='application/json'
        )
        
        self.assertEqual(response.status_code, 400)
    
    def test_put_event_must_contain_translation(self):
        self.seed_static_data()
        header = self.get_auth_header_for(self.test_admin_user.email)
        self.test_event_data_dict['id'] = 1
        self.test_event_data_dict['name'] = {}
        self.test_event_data_dict['description'] = {}

        response = self.app.put(
            'api/v1/event',
            headers=header,
            data=json.dumps(self.test_event_data_dict),
            content_type='application/json'
        )
        
        self.assertEqual(response.status_code, 400)
    
    def test_put_event_must_contain_translation(self):
        self.seed_static_data()
        header = self.get_auth_header_for(self.test_admin_user.email)
        self.test_event_data_dict['id'] = 1
        self.test_event_data_dict['name'] = {'en': 'English Translation'}
        self.test_event_data_dict['description'] = {'fr': 'French Translation'}

        response = self.app.put(
            'api/v1/event',
            headers=header,
            data=json.dumps(self.test_event_data_dict),
            content_type='application/json'
        )

        self.assertEqual(response.status_code, 400)
        
    def test_put_event_journal(self):
        self.seed_static_data()
        header = self.get_auth_header_for(self.test_admin_user.email)
        # update(put) event
        self.test_journal_data_dict['id'] = 2
        self.test_journal_data_dict['name'] = {'en': 'Test Journal'}
        self.test_journal_data_dict['description'] = {'en': 'Test Journal Description'}
        self.test_journal_data_dict['end_date'] = datetime(2020, 1, 1).strftime('%Y-%m-%dT%H:%M:%SZ')
        
        response = self.app.post(
            'api/v1/event',
            headers=header, 
            data=json.dumps(self.test_journal_data_dict),
            content_type='application/json')
        data = json.loads(response.data)
        self.assertEqual(response.status_code, 201)
        
        response = self.app.put(
            'api/v1/event',
            headers=header,
            data=json.dumps(self.test_journal_data_dict),
            content_type='application/json')
        data = json.loads(response.data)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(data['end_date'], None)
        self.assertEqual(data['application_open'], None)
        self.assertEqual(data['application_close'], None)
        self.assertEqual(data['review_open'], None)
        self.assertEqual(data['review_close'], None)
        self.assertEqual(data['selection_open'], None)
        self.assertEqual(data['selection_close'], None)
        self.assertEqual(data['offer_open'], None)
        self.assertEqual(data['offer_close'], None)
        self.assertEqual(data['registration_open'], None)
        self.assertEqual(data['registration_close'], None)
        
    def test_put_event_journal_naive_date(self):
        self.seed_static_data()
        header = self.get_auth_header_for(self.test_admin_user.email)
        self.test_journal_data_dict['id'] = 2
        self.test_journal_data_dict['name'] = {'en': 'Test Journal'}
        self.test_journal_data_dict['description'] = {'en': 'Test Journal Description'}
        self.test_journal_data_dict['start_date'] = '2099-12-31T00:00:00'
        self.test_journal_data_dict['end_date'] = '2099-12-31T00:00:00'
        self.test_journal_data_dict['application_open'] = '2000-12-31T00:00:00'
        self.test_journal_data_dict['application_close'] = '2099-12-31T00:00:00'
        self.test_journal_data_dict['review_open'] = '2099-12-31T00:00:00'
        self.test_journal_data_dict['review_close'] = '2099-12-31T00:00:00'
        self.test_journal_data_dict['selection_open'] = '2099-12-31T00:00:00'
        self.test_journal_data_dict['selection_close'] = '2099-12-31T00:00:00'
        self.test_journal_data_dict['offer_open'] = '2099-12-31T00:00:00'
        self.test_journal_data_dict['offer_close'] = '2099-12-31T00:00:00'
        self.test_journal_data_dict['registration_open'] = '2099-12-31T00:00:00'
        self.test_journal_data_dict['registration_close'] = '2099-12-31T00:00:00'
        
        response = self.app.post(
            'api/v1/event',
            headers=header, 
            data=json.dumps(self.test_journal_data_dict),
            content_type='application/json')
        self.assertEqual(response.status_code, 201)
        
        self.test_journal_data_dict['name'] = {'en': 'Updated Test Journal'}
        response = self.app.put(
            'api/v1/event',
            headers=header,
            data=json.dumps(self.test_journal_data_dict),
            content_type='application/json')
        data = json.loads(response.data)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(data['name']['en'], 'Updated Test Journal')
        
    def test_put_event_missing_date(self):
        self.seed_static_data()
        header = self.get_auth_header_for(self.test_admin_user.email)
        self.test_event_data_dict['id'] = 1
        self.test_event_data_dict['name'] = {'en': 'Update Test Continuous Journal'}
        self.test_event_data_dict['description'] = {'en': 'Update Test Continuous Journal Description'}
        self.test_event_data_dict['end_date'] = None
        response = self.app.post(
            'api/v1/event',
            headers=header, 
            data=json.dumps(self.test_event_data_dict),
            content_type='application/json')
        self.assertEqual(response.status_code, 400)


class EventStatusTest(ApiTestCase):
    def seed_static_data(self):
        self.event_admin = self.add_user('event@admin.co.za', 'event', 'admin')
        self.user1 = self.add_user('applicant@mail.co.za', 'applicant')
        self.user2 = self.add_user('applicant2@mail.co.za', 'applicant2')
        self.event = self.add_event()
        self.event2 = self.add_event({'en': 'Second event'}, key='second_event')

        self.application_form = self.create_application_form()

        self.registration_form = self.create_registration_form(self.event.id) 
        db.session.add(self.registration_form)
        db.session.commit()


    def test_invited_guest_unregistered(self):
        """Check that un-registred invited guest statuses are correct."""
        self.seed_static_data()
        invited = InvitedGuest(event_id=self.event.id, user_id=self.user1.id, role='Mentor')
        db.session.add(invited)
        db.session.commit()

        status = event_status.get_event_status(self.event.id, self.user1.id)
        self.assertEqual(status.invited_guest, 'Mentor')
        self.assertIsNone(status.registration_status)
        self.assertIsNone(status.application_status)
        self.assertIsNone(status.outcome_status)
        self.assertIsNone(status.offer_status)

        # Check no interference with other user and other event
        status = event_status.get_event_status(self.event.id, self.user2.id)
        self.assertIsNone(status.invited_guest)

        status = event_status.get_event_status(self.event2.id, self.user1.id)
        self.assertIsNone(status.invited_guest)

    def test_registered_invited_guest(self):
        """Check that statuses are correct for a registered invited guest."""
        self.seed_static_data()
        invited = InvitedGuest(event_id=self.event.id, user_id=self.user1.id, role='Mentor')
        db.session.add(invited)

        # Check un-confirmed guest registration
        guest_registration = GuestRegistration(
            user_id=self.user1.id, 
            registration_form_id=self.registration_form.id,
            confirmed=False)

        db.session.add(guest_registration)
        db.session.commit()

        status = event_status.get_event_status(self.event.id, self.user1.id)
        self.assertEqual(status.invited_guest, 'Mentor')
        self.assertEqual(status.registration_status, 'Not Confirmed')
        self.assertIsNone(status.application_status)
        self.assertIsNone(status.outcome_status)
        self.assertIsNone(status.offer_status)

        # Check confirmed guest registration
        guest_registration.confirm(datetime.now())
        db.session.commit()

        status = event_status.get_event_status(self.event.id, self.user1.id)
        self.assertEqual(status.invited_guest, 'Mentor')
        self.assertEqual(status.registration_status, 'Confirmed')
        self.assertIsNone(status.application_status)
        self.assertIsNone(status.outcome_status)
        self.assertIsNone(status.offer_status)

    def test_invited_guest_and_applied(self):
        """Check invited guest status when the user also applied."""
        self.seed_static_data()
        invited = InvitedGuest(event_id=self.event.id, user_id=self.user1.id, role='Mentor')
        db.session.add(invited)

        self.add_response(self.application_form.id, self.user1.id)

        status = event_status.get_event_status(self.event.id, self.user1.id)

        self.assertEqual(status.invited_guest, 'Mentor')
        self.assertIsNone(status.registration_status)
        self.assertIsNone(status.application_status)
        self.assertIsNone(status.outcome_status)
        self.assertIsNone(status.offer_status)

    def test_applied(self):
        """Test statuses when the user has applied."""
        self.seed_static_data()
        # Candidate has not submitted or withdrawn
        response = self.add_response(self.application_form.id, self.user1.id)

        status = event_status.get_event_status(self.event.id, self.user1.id)

        self.assertIsNone(status.invited_guest)
        self.assertIsNone(status.registration_status)
        self.assertEqual(status.application_status, 'Not Submitted')
        self.assertIsNone(status.outcome_status)
        self.assertIsNone(status.offer_status)

        # Submitted
        response.submit()
        db.session.commit()

        status = event_status.get_event_status(self.event.id, self.user1.id)

        self.assertIsNone(status.invited_guest)
        self.assertIsNone(status.registration_status)
        self.assertEqual(status.application_status, 'Submitted')
        self.assertIsNone(status.outcome_status)
        self.assertIsNone(status.offer_status)

        # Withdrawn
        response.withdraw()
        db.session.commit()

        status = event_status.get_event_status(self.event.id, self.user1.id)

        self.assertIsNone(status.invited_guest)
        self.assertIsNone(status.registration_status)
        self.assertEqual(status.application_status, 'Withdrawn')
        self.assertIsNone(status.outcome_status)
        self.assertIsNone(status.offer_status)

        status = event_status.get_event_status(self.event.id, self.user2.id)
        self.assertIsNone(status.invited_guest)
        self.assertIsNone(status.registration_status)
        self.assertIsNone(status.application_status)
        self.assertIsNone(status.outcome_status)
        self.assertIsNone(status.offer_status)

        status = event_status.get_event_status(self.event2.id, self.user1.id)
        self.assertIsNone(status.invited_guest)
        self.assertIsNone(status.registration_status)
        self.assertIsNone(status.application_status)
        self.assertIsNone(status.outcome_status)
        self.assertIsNone(status.offer_status)

    def test_outcome(self):
        """Check statuses when the user has an outcome."""
        self.seed_static_data()

        # Check that status is invalid if there is an outcome with not application (response)
        outcome = Outcome(self.event.id, self.user1.id, OutcomeStatus.ACCEPTED, self.user2.id)
        db.session.add(outcome)

        with self.assertRaises(ValueError):
            event_status.get_event_status(self.event.id, self.user1.id)
        
        # Check status when user has applied and has an outcome
        self.add_response(self.application_form.id, self.user1.id, is_submitted=True)

        status = event_status.get_event_status(self.event.id, self.user1.id)
        self.assertIsNone(status.invited_guest)
        self.assertIsNone(status.registration_status)
        self.assertEqual(status.application_status, 'Submitted')
        self.assertEqual(status.outcome_status, outcome.status.name)
        self.assertIsNone(status.offer_status)

    def test_offer(self):
        """Test statuses when offer."""
        self.seed_static_data()

        outcome = Outcome(self.event.id, self.user1.id, OutcomeStatus.ACCEPTED, self.user2.id)
        db.session.add(outcome)

        self.add_response(self.application_form.id, self.user1.id, is_submitted=True)

        # Test pending offer
        offer = Offer(
            user_id=self.user1.id, 
            event_id=self.event.id, 
            offer_date=date.today(), 
            expiry_date=date.today() + timedelta(days=1),
            payment_required=False)
        db.session.add(offer)
        db.session.commit()

        status = event_status.get_event_status(self.event.id, self.user1.id)
        self.assertIsNone(status.invited_guest)
        self.assertIsNone(status.registration_status)
        self.assertEqual(status.application_status, 'Submitted')
        self.assertEqual(status.outcome_status, outcome.status.name)
        self.assertEqual(status.offer_status, 'Pending')

        # Test accepted offer
        offer.candidate_response = True
        db.session.commit()
        status = event_status.get_event_status(self.event.id, self.user1.id)
        self.assertIsNone(status.invited_guest)
        self.assertIsNone(status.registration_status)
        self.assertEqual(status.application_status, 'Submitted')
        self.assertEqual(status.outcome_status, outcome.status.name)
        self.assertEqual(status.offer_status, 'Accepted')

        # Should still be accepted when past the expiry date
        offer.expiry_date = date.today() - timedelta(days=2)
        db.session.commit()
        status = event_status.get_event_status(self.event.id, self.user1.id)
        self.assertEqual(status.offer_status, 'Accepted')

        # Test expired offer
        offer.candidate_response = None
        db.session.commit()
        status = event_status.get_event_status(self.event.id, self.user1.id)
        self.assertEqual(status.offer_status, 'Expired')

        # Test rejected offer
        offer.candidate_response = False
        db.session.commit()
        status = event_status.get_event_status(self.event.id, self.user1.id)
        self.assertEqual(status.offer_status, 'Rejected')

    def test_registered(self):
        """Test statusess for registered attendees."""
        self.seed_static_data()

        outcome = Outcome(self.event.id, self.user1.id, OutcomeStatus.ACCEPTED, self.user2.id)
        db.session.add(outcome)

        self.add_response(self.application_form.id, self.user1.id, is_submitted=True)

        offer = Offer(
            user_id=self.user1.id, 
            event_id=self.event.id, 
            offer_date=date.today(), 
            expiry_date=date.today() + timedelta(days=1),
            payment_required=False,
            candidate_response=True)
        db.session.add(offer)
        db.session.commit()

        registration = Registration(offer.id, self.registration_form.id)
        db.session.add(registration)
        db.session.commit()

        status = event_status.get_event_status(self.event.id, self.user1.id)
        self.assertIsNone(status.invited_guest)
        self.assertEqual(status.registration_status, 'Not Confirmed')
        self.assertEqual(status.application_status, 'Submitted')
        self.assertEqual(status.outcome_status, outcome.status.name)
        self.assertEqual(status.offer_status, 'Accepted')

        registration.confirm()
        db.session.commit()

        status = event_status.get_event_status(self.event.id, self.user1.id)
        self.assertEqual(status.registration_status, 'Confirmed')

class EventFeeAPITest(ApiTestCase):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.url = "/api/v1/eventfee"
        
        # we don't mind this since this warning is specific to sqlite
        warnings.filterwarnings('ignore', r"^Dialect sqlite\+pysqlite does \*not\* support Decimal objects natively")

    def seed_static_data(self):
        self.event = self.add_event()

        self.treasurer_email = "treasurer@user.com"
        self.treasurer = self.add_user(self.treasurer_email)
        self.add_event_role("treasurer", self.treasurer.id, self.event.id)
     
    def test_get_event_fee_not_found(self):
        self.seed_static_data()
        header = self.get_auth_header_for(self.treasurer.email)

        params = {'event_id': 2}
        response = self.app.get(self.url, headers=header, data=params)
        
        self.assertEqual(response.status_code, EVENT_NOT_FOUND[1])

    def test_get_event_fee_without_being_treasurer(self):
        self.seed_static_data()
        applicant = self.add_user("applicant@user.com")
        header = self.get_auth_header_for(applicant.email)

        params = {'event_id': 1}
        response = self.app.get(self.url, headers=header, data=params)

        self.assertEqual(response.status_code, FORBIDDEN[1])

    def test_get_event_fee_success(self):
        self.seed_static_data()
        header = self.get_auth_header_for(self.treasurer_email)
        self.add_event_fee(1, 1, "Registration", amount=250.00, description="Fee to attend")
        self.add_event_fee(1, 1, "Accommodation", amount=100.00, description="Fee for 1 bed")
        self.add_event(key="EEML")
        self.add_event_fee(2, 1, "Flights")

        params = {'event_id': 1}
        response = self.app.get(self.url, headers=header, data=params)
        data = json.loads(response.data)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(data), 2)
        
        self.assertEqual(data[0]['name'], "Registration")
        self.assertEqual(data[0]['description'], "Fee to attend")
        self.assertEqual(data[0]['iso_currency_code'], 'usd')
        self.assertEqual(data[0]['amount'], 250.00)
        self.assertEqual(data[0]['is_active'], True)
        self.assertEqual(data[0]['created_by_user_id'], 1)
        self.assertEqual(data[0]['created_by'], 'User Lastname')
        self.assertIsNotNone(data[0]['created_at'])
        self.assertIsNone(data[0]['updated_by_user_id'])
        self.assertIsNone(data[0]['updated_by'])
        self.assertIsNone(data[0]['updated_at'])

        self.assertEqual(data[1]['name'], "Accommodation")
        self.assertEqual(data[1]['description'], "Fee for 1 bed")
        self.assertEqual(data[1]['iso_currency_code'], 'usd')
        self.assertEqual(data[1]['amount'], 100.00)
        self.assertEqual(data[1]['is_active'], True)
        self.assertEqual(data[1]['created_by_user_id'], 1)
        self.assertEqual(data[1]['created_by'], 'User Lastname')
        self.assertIsNotNone(data[1]['created_at'])
        self.assertIsNone(data[1]['updated_by_user_id'])
        self.assertIsNone(data[1]['updated_by'])
        self.assertIsNone(data[1]['updated_at'])

    def test_post_event_fee_not_found(self):
        self.seed_static_data()
        header = self.get_auth_header_for(self.treasurer.email)

        params = {
            'event_id': 42,
            'name': 'Registration',
            'amount': 199.99,
            'description': 'Fee to attend'
        }
        response = self.app.post(self.url, headers=header, data=params)
        
        self.assertEqual(response.status_code, EVENT_NOT_FOUND[1])

    def test_post_event_fee_without_being_treasurer(self):
        self.seed_static_data()
        applicant = self.add_user("applicant@user.com")
        header = self.get_auth_header_for(applicant.email)

        params = {
            'event_id': 1,
            'name': 'Registration',
            'amount': 199.99,
            'description': 'Fee to attend'
        }
        response = self.app.post(self.url, headers=header, data=params)

        self.assertEqual(response.status_code, FORBIDDEN[1])

    def test_post_event_fee_without_stripe_setup(self):
        self.seed_static_data()
        organisaton = db.session.query(Organisation).get(self.dummy_org_id)
        organisaton.iso_currency_code = None
        db.session.merge(organisaton)
        db.session.commit()
        header = self.get_auth_header_for(self.treasurer_email)

        params = {
            'event_id': 1,
            'name': 'Registration',
            'amount': 199.99,
            'description': 'Fee to attend'
        }
        response = self.app.post(self.url, headers=header, data=params)

        self.assertEqual(response.status_code, 400)

    def test_post_event_fee_success(self):
        self.seed_static_data()
        header = self.get_auth_header_for(self.treasurer_email)

        params = {
            'event_id': 1,
            'name': 'Registration',
            'amount': 199.99,
            'description': 'Fee to attend'
        }
        response = self.app.post(self.url, headers=header, data=params)
        
        data = json.loads(response.data)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(data['name'], "Registration")
        self.assertEqual(data['description'], "Fee to attend")
        self.assertEqual(data['iso_currency_code'], 'usd')
        self.assertEqual(data['amount'], 199.99)
        self.assertEqual(data['is_active'], True)
        self.assertEqual(data['created_by_user_id'], 1)
        self.assertEqual(data['created_by'], 'User Lastname')
        self.assertIsNotNone(data['created_at'])
        self.assertIsNone(data['updated_by_user_id'])
        self.assertIsNone(data['updated_by'])
        self.assertIsNone(data['updated_at'])

    def test_delete_event_fee_not_found(self):
        self.seed_static_data()
        self.add_event_fee(1, 1)
        self.add_event(key="EEML")
        self.add_event_fee(2, 1)
        header = self.get_auth_header_for(self.treasurer_email)

        params={'event_id': 1, 'event_fee_id': 2}
        response = self.app.delete(self.url, headers=header, data=params)

        self.assertEqual(response.status_code, EVENT_FEE_NOT_FOUND[1])

    def test_delete_event_fee_without_being_treasurer(self):
        self.seed_static_data()
        applicant = self.add_user("applicant@user.com")
        self.add_event_fee(1, 1)
        header = self.get_auth_header_for(applicant.email)

        params = {'event_id': 1, 'event_fee_id': 1}
        response = self.app.delete(self.url, headers=header, data=params)

        self.assertEqual(response.status_code, FORBIDDEN[1])

    def test_delete_fee_success(self):
        self.seed_static_data()
        self.add_event_fee(1, 1)
        header = self.get_auth_header_for(self.treasurer_email)

        params = {'event_id': 1, 'event_fee_id': 1}
        response = self.app.delete(self.url, headers=header, data=params)

        data = json.loads(response.data)
        self.assertEqual(data['is_active'], False)
        self.assertEqual(data['updated_by_user_id'], 1)
        self.assertEqual(data['updated_by'], 'User Lastname')
        self.assertIsNotNone(data['updated_at'])


class EventsByKeyRegistrationFormIdTest(ApiTestCase):
    """Tests that event_info includes registration_form_id for the new forms system."""

    def seed_static_data(self):
        self.user = self.add_user('user@test.com', 'Test', 'User')
        self.event = self.add_event(key='TESTEVENT', uses_new_forms=True)

    def _get_event_by_key(self):
        header = self.get_auth_header_for('user@test.com')
        return self.app.get(
            '/api/v1/event-by-key?event_key=TESTEVENT&language=en',
            headers=header
        )

    def test_registration_form_id_is_none_when_no_new_form(self):
        """registration_form_id is None when no new-system registration form exists."""
        self.seed_static_data()
        response = self._get_event_by_key()
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertIsNone(data['registration_form_id'])

    def test_registration_form_id_is_set_when_new_form_exists(self):
        """registration_form_id returns the Form id when a registration Form exists."""
        self.seed_static_data()
        reg_form = Form(
            event_id=self.event.id,
            created_by_user_id=self.user.id,
            form_type='registration',
            is_open=True
        )
        db.session.add(reg_form)
        db.session.commit()
        reg_form_id = reg_form.id

        response = self._get_event_by_key()
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertEqual(data['registration_form_id'], reg_form_id)

    def test_registration_form_id_not_set_for_other_form_types(self):
        """registration_form_id is None when only non-registration typed forms exist."""
        self.seed_static_data()
        app_form = Form(
            event_id=self.event.id,
            created_by_user_id=self.user.id,
            form_type='application',
            is_open=True
        )
        db.session.add(app_form)
        db.session.commit()

        response = self._get_event_by_key()
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertIsNone(data['registration_form_id'])

    def test_application_form_id_is_none_when_no_new_form(self):
        """application_form_id is None when no new-system application form exists."""
        self.seed_static_data()
        response = self._get_event_by_key()
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertIsNone(data['application_form_id'])

    def test_application_form_id_is_set_when_new_form_exists(self):
        """application_form_id returns the Form id when an application Form exists."""
        self.seed_static_data()
        app_form = Form(
            event_id=self.event.id,
            created_by_user_id=self.user.id,
            form_type='application',
            is_open=True
        )
        db.session.add(app_form)
        db.session.commit()
        app_form_id = app_form.id

        response = self._get_event_by_key()
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertEqual(data['application_form_id'], app_form_id)

    def test_application_form_id_not_set_for_other_form_types(self):
        """application_form_id is None when only non-application typed forms exist."""
        self.seed_static_data()
        reg_form = Form(
            event_id=self.event.id,
            created_by_user_id=self.user.id,
            form_type='registration',
            is_open=True
        )
        db.session.add(reg_form)
        db.session.commit()

        response = self._get_event_by_key()
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertIsNone(data['application_form_id'])

    def test_review_form_id_is_none_when_no_new_form(self):
        """review_form_id is None when no new-system review form exists."""
        self.seed_static_data()
        response = self._get_event_by_key()
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertIsNone(data['review_form_id'])

    def test_review_form_id_is_set_when_new_form_exists(self):
        """review_form_id returns the Form id when a review Form exists."""
        self.seed_static_data()
        review_form = Form(
            event_id=self.event.id,
            created_by_user_id=self.user.id,
            form_type='review',
            is_open=True
        )
        db.session.add(review_form)
        db.session.commit()
        review_form_id = review_form.id

        response = self._get_event_by_key()
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertEqual(data['review_form_id'], review_form_id)

    def test_review_form_id_not_set_for_other_form_types(self):
        """review_form_id is None when only non-review typed forms exist."""
        self.seed_static_data()
        app_form = Form(
            event_id=self.event.id,
            created_by_user_id=self.user.id,
            form_type='application',
            is_open=True
        )
        db.session.add(app_form)
        db.session.commit()

        response = self._get_event_by_key()
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertIsNone(data['review_form_id'])


class EventTimezoneCheckinModeTest(ApiTestCase):
    """Tests for timezone and checkin_mode on event create/update."""

    def seed_static_data(self):
        self.add_organisation('Test Indaba', 'blah.png', 'blah_big.png', 'testindaba')
        country = Country('Test Land')
        db.session.add(country)
        db.session.commit()
        category = UserCategory('TestYear')
        db.session.add(category)
        db.session.commit()
        self.admin_user = AppUser(
            email='admin@test.com', firstname='Admin', lastname='User',
            user_title='Mr', password='abc', organisation_id=1, is_admin=True
        )
        self.admin_user.verify()
        db.session.add(self.admin_user)
        db.session.commit()
        self.event = self.add_event(
            {'en': 'TZ Test'}, {'en': 'TZ Test Desc'},
            datetime(2025, 6, 1), datetime(2025, 6, 10), 'TZTEST'
        )

    def _base_payload(self):
        return {
            'name': {'en': 'TZ Event'},
            'description': {'en': 'TZ Event Desc'},
            'start_date': datetime(2025, 6, 1).strftime('%Y-%m-%dT%H:%M:%SZ'),
            'end_date': datetime(2025, 6, 10).strftime('%Y-%m-%dT%H:%M:%SZ'),
            'key': 'tzev001',
            'organisation_id': 1,
            'email_from': 'test@test.com',
            'url': 'test.com',
            'application_open': datetime(2025, 1, 1).strftime('%Y-%m-%dT%H:%M:%SZ'),
            'application_close': datetime(2025, 2, 1).strftime('%Y-%m-%dT%H:%M:%SZ'),
            'review_open': datetime(2025, 2, 1).strftime('%Y-%m-%dT%H:%M:%SZ'),
            'review_close': datetime(2025, 3, 1).strftime('%Y-%m-%dT%H:%M:%SZ'),
            'selection_open': datetime(2025, 3, 1).strftime('%Y-%m-%dT%H:%M:%SZ'),
            'selection_close': datetime(2025, 4, 1).strftime('%Y-%m-%dT%H:%M:%SZ'),
            'offer_open': datetime(2025, 4, 1).strftime('%Y-%m-%dT%H:%M:%SZ'),
            'offer_close': datetime(2025, 5, 1).strftime('%Y-%m-%dT%H:%M:%SZ'),
            'registration_open': datetime(2025, 5, 1).strftime('%Y-%m-%dT%H:%M:%SZ'),
            'registration_close': datetime(2025, 5, 25).strftime('%Y-%m-%dT%H:%M:%SZ'),
            'event_type': 'EVENT',
            'travel_grant': False,
        }

    def test_create_event_with_valid_timezone(self):
        self.seed_static_data()
        payload = self._base_payload()
        payload['timezone'] = 'Africa/Nairobi'
        payload['checkin_mode'] = 'daily'
        header = self.get_auth_header_for('admin@test.com')
        response = self.app.post(
            'api/v1/event',
            headers=header,
            data=json.dumps(payload),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 201)
        data = json.loads(response.data)
        self.assertEqual(data['timezone'], 'Africa/Nairobi')
        self.assertEqual(data['checkin_mode'], 'daily')

    def test_create_event_with_invalid_timezone(self):
        self.seed_static_data()
        payload = self._base_payload()
        payload['timezone'] = 'Not/ATimezone'
        header = self.get_auth_header_for('admin@test.com')
        response = self.app.post(
            'api/v1/event',
            headers=header,
            data=json.dumps(payload),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 400)
        data = json.loads(response.data)
        self.assertIn('timezone', data['message'].lower())

    def test_create_event_with_invalid_checkin_mode(self):
        self.seed_static_data()
        payload = self._base_payload()
        payload['timezone'] = 'UTC'
        payload['checkin_mode'] = 'invalid_mode'
        header = self.get_auth_header_for('admin@test.com')
        response = self.app.post(
            'api/v1/event',
            headers=header,
            data=json.dumps(payload),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 400)
        data = json.loads(response.data)
        self.assertIn('check-in mode', data['message'].lower())

    def test_create_event_defaults_to_utc_and_per_event(self):
        self.seed_static_data()
        payload = self._base_payload()
        header = self.get_auth_header_for('admin@test.com')
        response = self.app.post(
            'api/v1/event',
            headers=header,
            data=json.dumps(payload),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 201)
        data = json.loads(response.data)
        self.assertEqual(data['timezone'], 'UTC')
        self.assertEqual(data['checkin_mode'], 'per_event')

    def test_is_daily_checkin_property(self):
        self.seed_static_data()
        self.event.checkin_mode = 'daily'
        db.session.commit()
        self.assertTrue(self.event.is_daily_checkin)

        self.event.checkin_mode = 'per_event'
        db.session.commit()
        self.assertFalse(self.event.is_daily_checkin)


class IsConfirmedGuestTest(ApiTestCase):
    """Tests for AttendanceRepository.is_confirmed_guest."""

    def seed_static_data(self):
        self.add_organisation('Test Org', 'a.png', 'b.png', 'testorg')
        country = Country('Test Land')
        db.session.add(country)
        db.session.commit()
        category = UserCategory('TestYear')
        db.session.add(category)
        db.session.commit()
        self.guest_user = self.add_user('guest@test.com')
        self.other_user = self.add_user('other@test.com')
        self.event = self.add_event(
            {'en': 'Guest Event'}, {'en': 'Desc'},
            datetime(2025, 6, 1), datetime(2025, 6, 10), 'GUESTEV'
        )

    def test_invited_guest_is_confirmed(self):
        self.seed_static_data()
        invited = InvitedGuest(event_id=self.event.id, user_id=self.guest_user.id, role='Guest')
        db.session.add(invited)
        db.session.commit()
        self.assertTrue(AttendanceRepository.is_confirmed_guest(self.event.id, self.guest_user.id))

    def test_non_guest_is_not_confirmed(self):
        self.seed_static_data()
        invited = InvitedGuest(event_id=self.event.id, user_id=self.guest_user.id, role='Guest')
        db.session.add(invited)
        db.session.commit()
        self.assertFalse(AttendanceRepository.is_confirmed_guest(self.event.id, self.other_user.id))

    def test_offer_accepted_is_confirmed(self):
        self.seed_static_data()
        self.add_offer(self.guest_user.id, self.event.id, candidate_response=True)
        self.assertTrue(AttendanceRepository.is_confirmed_guest(self.event.id, self.guest_user.id))

    def test_offer_rejected_is_not_confirmed(self):
        self.seed_static_data()
        self.add_offer(self.guest_user.id, self.event.id, candidate_response=False)
        self.assertFalse(AttendanceRepository.is_confirmed_guest(self.event.id, self.guest_user.id))


class EventResourceLinkAPITest(ApiTestCase):
    """Tests for EventResourceLink CRUD API."""

    def seed_static_data(self):
        self.add_organisation('Test Org', 'a.png', 'b.png', 'testorg')
        country = Country('Test Land')
        db.session.add(country)
        db.session.commit()
        category = UserCategory('TestYear')
        db.session.add(category)
        db.session.commit()
        self.admin_user = AppUser(
            email='admin@test.com', firstname='Admin', lastname='User',
            user_title='Mr', password='abc', organisation_id=1, is_admin=True
        )
        self.admin_user.verify()
        db.session.add(self.admin_user)
        self.regular_user = self.add_user('user@test.com')
        db.session.commit()
        self.event = self.add_event(
            {'en': 'Resource Event'}, {'en': 'Desc'},
            datetime(2025, 6, 1), datetime(2025, 6, 10), 'RESEV',
            languages=['en', 'fr']
        )
        self.event_id = self.event.id
        self.add_event_role('admin', self.admin_user.id, self.event_id)
        self.admin_email = self.admin_user.email

    def test_get_resource_links_empty(self):
        self.seed_static_data()
        response = self.app.get(
            '/api/v1/event-resource-links',
            query_string={'event_id': self.event_id}
        )
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertEqual(data, [])

    def test_create_resource_link_as_admin(self):
        self.seed_static_data()
        payload = {
            'event_id': self.event_id,
            'title_en': 'Schedule PDF',
            'url': 'https://example.com/schedule.pdf',
            'category': 'schedule',
            'icon': 'pdf',
            'sort_order': 1
        }
        header = self.get_auth_header_for('admin@test.com')
        response = self.app.post(
            '/api/v1/event-resource-links',
            headers=header,
            data=json.dumps(payload),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 201)
        data = json.loads(response.data)
        self.assertEqual(data['title_en'], 'Schedule PDF')
        self.assertEqual(data['category'], 'schedule')

    def test_create_resource_link_forbidden_for_non_admin(self):
        self.seed_static_data()
        payload = {
            'event_id': self.event_id,
            'title_en': 'Schedule PDF',
            'url': 'https://example.com/schedule.pdf',
        }
        header = self.get_auth_header_for('user@test.com')
        response = self.app.post(
            '/api/v1/event-resource-links',
            headers=header,
            data=json.dumps(payload),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 403)

    def test_update_resource_link(self):
        self.seed_static_data()
        link = EventResourceLink(
            event_id=self.event_id,
            title_en='Old Title',
            url='https://example.com/old.pdf'
        )
        db.session.add(link)
        db.session.commit()
        link_id = link.id

        payload = {
            'id': link_id,
            'event_id': self.event_id,
            'title_en': 'New Title',
            'url': 'https://example.com/new.pdf',
        }
        header = self.get_auth_header_for('admin@test.com')
        response = self.app.put(
            '/api/v1/event-resource-links',
            headers=header,
            data=json.dumps(payload),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertEqual(data['title_en'], 'New Title')

    def test_delete_resource_link(self):
        self.seed_static_data()
        link = EventResourceLink(
            event_id=self.event_id,
            title_en='To Delete',
            url='https://example.com/delete.pdf'
        )
        db.session.add(link)
        db.session.commit()
        link_id = link.id

        header = self.get_auth_header_for('admin@test.com')
        response = self.app.delete(
            '/api/v1/event-resource-links',
            headers=header,
            query_string={'event_id': self.event_id, 'id': link_id}
        )
        self.assertEqual(response.status_code, 200)
        remaining = db.session.query(EventResourceLink).filter_by(id=link_id).first()
        self.assertIsNone(remaining)

    def test_delete_resource_link_not_found(self):
        self.seed_static_data()
        header = self.get_auth_header_for('admin@test.com')
        response = self.app.delete(
            '/api/v1/event-resource-links',
            headers=header,
            query_string={'event_id': self.event_id, 'id': 99999}
        )
        self.assertEqual(response.status_code, 404)

    def test_get_resource_links_language(self):
        self.seed_static_data()
        link = EventResourceLink(
            event_id=self.event_id,
            title_en='English Title',
            title_fr='French Title',
            url='https://example.com/doc.pdf'
        )
        db.session.add(link)
        db.session.commit()

        response = self.app.get(
            '/api/v1/event-resource-links',
            query_string={'event_id': self.event_id, 'language': 'fr'}
        )
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]['title'], 'French Title')


    def _single_language_event(self, key, language):
        event_id = self.add_event({language: 'Event'}, {language: 'Desc'}, key=key, languages=[language]).id
        self.add_event_role('admin', self.admin_user.id, event_id)
        return event_id

    def test_english_only_event_serves_english_title_to_french_viewer(self):
        self.seed_static_data()
        event_id = self._single_language_event('ENLINKS', 'en')
        db.session.add(EventResourceLink(event_id=event_id, title_en='English Title',
                                         title_fr='Stray French', url='https://example.com'))
        db.session.commit()
        response = self.app.get('/api/v1/event-resource-links',
                                query_string={'event_id': event_id, 'language': 'fr'})
        self.assertEqual(json.loads(response.data)[0]['title'], 'English Title')

    def test_french_only_event_link_needs_only_french_title(self):
        self.seed_static_data()
        event_id = self._single_language_event('FRLINKS', 'fr')
        header = self.get_auth_header_for(self.admin_email)
        response = self.app.post('/api/v1/event-resource-links', headers=header, data=json.dumps({
            'event_id': event_id, 'title_fr': 'Titre', 'title_en': 'Ignored', 'url': 'https://example.com'
        }), content_type='application/json')
        self.assertEqual(response.status_code, 201)
        data = json.loads(response.data)
        self.assertEqual(data['title'], 'Titre')
        self.assertIsNone(data['title_en'])

        response = self.app.get('/api/v1/event-resource-links',
                                query_string={'event_id': event_id, 'language': 'en'})
        self.assertEqual(json.loads(response.data)[0]['title'], 'Titre')

    def test_link_requires_primary_language_title(self):
        self.seed_static_data()
        event_id = self._single_language_event('FRLINKS2', 'fr')
        header = self.get_auth_header_for(self.admin_email)
        response = self.app.post('/api/v1/event-resource-links', headers=header, data=json.dumps({
            'event_id': event_id, 'title_en': 'Only English', 'url': 'https://example.com'
        }), content_type='application/json')
        self.assertEqual(response.status_code, 400)

class EventSurveyTimeTest(ApiTestCase):
    """Tests for Event.is_survey_time: true once the admin-configured survey_open moment (event-local) has passed."""

    def seed_static_data(self):
        self.event = self.add_event(
            start_date=datetime(2026, 1, 1),
            end_date=datetime(2026, 1, 10)
        )

    def test_false_without_survey_open(self):
        self.seed_static_data()
        self.assertFalse(self.event.is_survey_time)

    def test_false_before_survey_open_utc(self):
        self.seed_static_data()
        self.event.timezone = 'UTC'
        self.event.survey_open = datetime(2026, 1, 10, 17, 0)
        db.session.commit()
        with mock.patch('app.events.models.datetime') as mock_dt:
            mock_dt.utcnow.return_value = datetime(2026, 1, 10, 16, 59)
            self.assertFalse(self.event.is_survey_time)

    def test_true_at_survey_open_utc(self):
        self.seed_static_data()
        self.event.timezone = 'UTC'
        self.event.survey_open = datetime(2026, 1, 10, 17, 0)
        db.session.commit()
        with mock.patch('app.events.models.datetime') as mock_dt:
            mock_dt.utcnow.return_value = datetime(2026, 1, 10, 17, 0)
            self.assertTrue(self.event.is_survey_time)

    def test_threshold_shifts_with_event_timezone(self):
        """A survey_open of 17:00 in Africa/Johannesburg (UTC+2, no DST) is 15:00 UTC."""
        self.seed_static_data()
        self.event.timezone = 'Africa/Johannesburg'
        self.event.survey_open = datetime(2026, 1, 10, 17, 0)
        db.session.commit()
        with mock.patch('app.events.models.datetime') as mock_dt:
            mock_dt.utcnow.return_value = datetime(2026, 1, 10, 14, 59)
            self.assertFalse(self.event.is_survey_time)
            mock_dt.utcnow.return_value = datetime(2026, 1, 10, 15, 0)
            self.assertTrue(self.event.is_survey_time)

    def test_true_long_after_survey_open(self):
        self.seed_static_data()
        self.event.timezone = 'UTC'
        self.event.survey_open = datetime(2026, 1, 10, 17, 0)
        db.session.commit()
        with mock.patch('app.events.models.datetime') as mock_dt:
            mock_dt.utcnow.return_value = datetime(2026, 1, 20, 9, 0)
            self.assertTrue(self.event.is_survey_time)

    def test_independent_of_end_date(self):
        """is_survey_time depends only on survey_open, not on end_date."""
        self.seed_static_data()
        self.event.timezone = 'UTC'
        self.event.end_date = None
        self.event.survey_open = datetime(2026, 1, 10, 17, 0)
        db.session.commit()
        with mock.patch('app.events.models.datetime') as mock_dt:
            mock_dt.utcnow.return_value = datetime(2026, 1, 10, 17, 0)
            self.assertTrue(self.event.is_survey_time)


class EventPhaseWindowTimezoneTest(ApiTestCase):
    """Phase open/close datetimes are event-local wall times, compared against the current UTC time."""

    def seed_static_data(self, timezone):
        self.event = self.add_event(
            application_open=datetime(2026, 6, 1, 0, 0, 0),
            application_close=datetime(2026, 6, 30, 23, 59, 59),
        )
        self.event.timezone = timezone
        db.session.commit()

    def _at_utc(self, utc_now):
        """Patches the clock to a server running in UTC, where now() and utcnow() agree."""
        patcher = mock.patch('app.events.models.datetime')
        mock_dt = patcher.start()
        self.addCleanup(patcher.stop)
        mock_dt.now.return_value = utc_now
        mock_dt.utcnow.return_value = utc_now

    def test_utc_event_closes_at_utc_close_time(self):
        self.seed_static_data('UTC')
        self._at_utc(datetime(2026, 6, 30, 23, 59, 58))
        self.assertTrue(self.event.is_application_open)
        self._at_utc(datetime(2026, 7, 1, 0, 0, 0))
        self.assertFalse(self.event.is_application_open)

    def test_close_follows_event_timezone_ahead_of_utc(self):
        """23:59:59 in Africa/Johannesburg (UTC+2) is 21:59:59 UTC."""
        self.seed_static_data('Africa/Johannesburg')
        self._at_utc(datetime(2026, 6, 30, 21, 59, 58))
        self.assertTrue(self.event.is_application_open)
        self._at_utc(datetime(2026, 6, 30, 22, 0, 0))
        self.assertFalse(self.event.is_application_open)

    def test_close_follows_anywhere_on_earth(self):
        """23:59:59 Anywhere on Earth (UTC-12) is 11:59:59 UTC the next day."""
        self.seed_static_data('Etc/GMT+12')
        self._at_utc(datetime(2026, 7, 1, 11, 59, 58))
        self.assertTrue(self.event.is_application_open)
        self._at_utc(datetime(2026, 7, 1, 12, 0, 0))
        self.assertFalse(self.event.is_application_open)

    def test_open_follows_event_timezone(self):
        """00:00 in Africa/Johannesburg (UTC+2) is 22:00 UTC the previous day."""
        self.seed_static_data('Africa/Johannesburg')
        self._at_utc(datetime(2026, 5, 31, 21, 59, 59))
        self.assertTrue(self.event.is_application_opening)
        self.assertFalse(self.event.is_application_open)
        self._at_utc(datetime(2026, 5, 31, 22, 0, 0))
        self.assertFalse(self.event.is_application_opening)
        self.assertTrue(self.event.is_application_open)


class EventStatusSurveyTest(ApiTestCase):
    """Tests for EventStatus.survey_status."""

    def seed_static_data(self):
        self.admin = self.add_user('admin@test.com', 'Admin', 'User')
        self.user1 = self.add_user('applicant@mail.co.za', 'applicant')
        self.event = self.add_event()

    def test_none_when_no_survey_form_configured(self):
        self.seed_static_data()
        status = event_status.get_event_status(self.event.id, self.user1.id)
        self.assertIsNone(status.survey_status)

    def test_not_submitted_when_survey_form_configured_but_no_response(self):
        self.seed_static_data()
        survey_form = Form(event_id=self.event.id, created_by_user_id=self.admin.id)
        db.session.add(survey_form)
        db.session.flush()
        self.event.survey_form_id = survey_form.id
        db.session.commit()

        status = event_status.get_event_status(self.event.id, self.user1.id)
        self.assertEqual(status.survey_status, 'Not Submitted')

    def test_not_submitted_when_response_started_but_not_submitted(self):
        self.seed_static_data()
        survey_form = Form(event_id=self.event.id, created_by_user_id=self.admin.id)
        db.session.add(survey_form)
        db.session.flush()
        self.event.survey_form_id = survey_form.id
        db.session.commit()

        response = FormResponse(form_id=survey_form.id, user_id=self.user1.id)
        db.session.add(response)
        db.session.commit()

        status = event_status.get_event_status(self.event.id, self.user1.id)
        self.assertEqual(status.survey_status, 'Not Submitted')

    def test_submitted_when_response_is_submitted(self):
        self.seed_static_data()
        survey_form = Form(event_id=self.event.id, created_by_user_id=self.admin.id)
        db.session.add(survey_form)
        db.session.flush()
        self.event.survey_form_id = survey_form.id
        db.session.commit()

        response = FormResponse(form_id=survey_form.id, user_id=self.user1.id)
        response.is_submitted = True
        db.session.add(response)
        db.session.commit()

        status = event_status.get_event_status(self.event.id, self.user1.id)
        self.assertEqual(status.survey_status, 'Submitted')

    def test_survey_status_does_not_interfere_with_other_user(self):
        self.seed_static_data()
        survey_form = Form(event_id=self.event.id, created_by_user_id=self.admin.id)
        db.session.add(survey_form)
        db.session.flush()
        self.event.survey_form_id = survey_form.id
        db.session.commit()

        response = FormResponse(form_id=survey_form.id, user_id=self.user1.id)
        response.is_submitted = True
        db.session.add(response)
        db.session.commit()

        other_user = self.add_user('other@mail.co.za', 'Other')
        status = event_status.get_event_status(self.event.id, other_user.id)
        self.assertEqual(status.survey_status, 'Not Submitted')


class EventSurveyFormAPITest(ApiTestCase):
    """Tests for PUT /api/v1/event-survey-form and its effect on event_info."""

    def seed_static_data(self):
        self.admin = self.add_user('admin@test.com', 'Admin', 'User')
        self.regular_user = self.add_user('user@test.com', 'Regular', 'User')
        self.event = self.add_event(key='SURVEYEVENT')
        self.other_event = self.add_event({'en': 'Other event'}, key='OTHEREVENT')
        self.add_event_role('admin', self.admin.id, self.event.id)
        self.admin_headers = self.get_auth_header_for('admin@test.com')
        self.user_headers = self.get_auth_header_for('user@test.com')
        self.admin = db.session.merge(self.admin)
        self.event = db.session.merge(self.event)
        self.other_event = db.session.merge(self.other_event)

    def _assign_survey_form(self, form_id, event_id=None, headers=None, survey_open=None):
        payload = {'event_id': event_id if event_id is not None else self.event.id, 'form_id': form_id}
        if survey_open is not None:
            payload['survey_open'] = survey_open
        return self.app.put(
            '/api/v1/event-survey-form',
            data=json.dumps(payload),
            headers=headers if headers is not None else self.admin_headers,
            content_type='application/json'
        )

    def _get_event_by_key(self, key='SURVEYEVENT'):
        header = self.get_auth_header_for('user@test.com')
        return self.app.get(
            '/api/v1/event-by-key?event_key={}&language=en'.format(key),
            headers=header
        )

    def test_requires_event_admin(self):
        self.seed_static_data()
        form = Form(event_id=self.event.id, created_by_user_id=self.admin.id)
        db.session.add(form)
        db.session.commit()

        response = self._assign_survey_form(form.id, headers=self.user_headers)
        self.assertEqual(response.status_code, 403)

    def test_assigns_existing_form_as_survey(self):
        self.seed_static_data()
        form = Form(event_id=self.event.id, created_by_user_id=self.admin.id)
        db.session.add(form)
        db.session.commit()
        form_id = form.id

        response = self._assign_survey_form(form_id)
        self.assertEqual(response.status_code, 200)

        event = db.session.query(Event).filter_by(id=self.event.id).first()
        self.assertEqual(event.survey_form_id, form_id)

        by_key = self._get_event_by_key()
        data = json.loads(by_key.data)
        self.assertEqual(data['survey_form_id'], form_id)

    def test_rejects_form_belonging_to_another_event(self):
        self.seed_static_data()
        other_form = Form(event_id=self.other_event.id, created_by_user_id=self.admin.id)
        db.session.add(other_form)
        db.session.commit()

        response = self._assign_survey_form(other_form.id)
        self.assertEqual(response.status_code, 404)

    def test_can_clear_survey_form(self):
        self.seed_static_data()
        form = Form(event_id=self.event.id, created_by_user_id=self.admin.id)
        db.session.add(form)
        db.session.commit()

        self._assign_survey_form(form.id)
        response = self._assign_survey_form(None)
        self.assertEqual(response.status_code, 200)

        event = db.session.query(Event).filter_by(id=self.event.id).first()
        self.assertIsNone(event.survey_form_id)

    def test_assigns_survey_open_with_form(self):
        self.seed_static_data()
        form = Form(event_id=self.event.id, created_by_user_id=self.admin.id)
        db.session.add(form)
        db.session.commit()
        form_id = form.id

        response = self._assign_survey_form(form_id, survey_open='2026-08-10T17:00:00')
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertEqual(data['survey_open'], '2026-08-10T17:00:00')

        event = db.session.query(Event).filter_by(id=self.event.id).first()
        self.assertEqual(event.survey_open, datetime(2026, 8, 10, 17, 0, 0))

        by_key = self._get_event_by_key()
        by_key_data = json.loads(by_key.data)
        self.assertEqual(by_key_data['survey_open'], '2026-08-10T17:00:00')

    def test_accepts_survey_open_without_seconds(self):
        """The frontend's <input type=datetime-local> sends minute precision."""
        self.seed_static_data()
        form = Form(event_id=self.event.id, created_by_user_id=self.admin.id)
        db.session.add(form)
        db.session.commit()

        response = self._assign_survey_form(form.id, survey_open='2026-08-10T17:00')
        self.assertEqual(response.status_code, 200)

        event = db.session.query(Event).filter_by(id=self.event.id).first()
        self.assertEqual(event.survey_open, datetime(2026, 8, 10, 17, 0, 0))

    def test_rejects_invalid_survey_open_format(self):
        self.seed_static_data()
        form = Form(event_id=self.event.id, created_by_user_id=self.admin.id)
        db.session.add(form)
        db.session.commit()

        response = self._assign_survey_form(form.id, survey_open='not-a-date')
        self.assertEqual(response.status_code, 400)

    def test_can_clear_survey_open(self):
        self.seed_static_data()
        form = Form(event_id=self.event.id, created_by_user_id=self.admin.id)
        db.session.add(form)
        db.session.commit()
        form_id = form.id

        self._assign_survey_form(form_id, survey_open='2026-08-10T17:00:00')
        response = self._assign_survey_form(form_id, survey_open='')
        self.assertEqual(response.status_code, 200)

        event = db.session.query(Event).filter_by(id=self.event.id).first()
        self.assertIsNone(event.survey_open)

class EventPayloadTestCase(ApiTestCase):
    """An en/fr organisation with one English and one French event, and helpers
    to POST and PUT events as an admin."""

    def seed_static_data(self):
        organisation = db.session.query(Organisation).get(1)
        organisation.languages = [
            {'code': 'en', 'description': 'English'},
            {'code': 'fr', 'description': 'French'},
        ]
        db.session.commit()
        self.admin = self.add_user('admin@org.com', is_admin=True)
        self.admin_email = self.admin.email
        self.user_email = self.add_user('user@org.com').email
        self.english_event_id = self.add_event(
            {'en': 'English Event'}, {'en': 'English only'},
            key='ENONLY', languages=['en']).id
        self.french_event_id = self.add_event(
            {'fr': 'Evenement'}, {'fr': 'Francais seulement'},
            key='FRONLY', languages=['fr']).id

    def _event_payload(self, key, names, descriptions, languages=None, event_id=None):
        payload = {
            'key': key,
            'name': names,
            'description': descriptions,
            'start_date': '2030-06-01T00:00:00Z',
            'end_date': '2030-06-06T00:00:00Z',
            'organisation_id': 1,
            'email_from': 'test@testindaba.com',
            'url': 'testindaba.com',
            'application_open': '2030-01-01T00:00:00Z',
            'application_close': '2030-02-01T00:00:00Z',
            'review_open': '2030-02-01T00:00:00Z',
            'review_close': '2030-03-01T00:00:00Z',
            'selection_open': '2030-03-01T00:00:00Z',
            'selection_close': '2030-05-01T00:00:00Z',
            'offer_open': '2030-05-01T00:00:00Z',
            'offer_close': '2030-05-30T00:00:00Z',
            'registration_open': '2030-05-30T00:00:00Z',
            'registration_close': '2030-06-01T00:00:00Z',
            'event_type': 'EVENT',
            'travel_grant': False,
        }
        if languages is not None:
            payload['languages'] = languages
        if event_id is not None:
            payload['id'] = event_id
        return payload

    def _post(self, payload):
        return self.app.post('api/v1/event', headers=self.get_auth_header_for(self.admin_email),
                             data=json.dumps(payload), content_type='application/json')

    def _put(self, payload):
        return self.app.put('api/v1/event', headers=self.get_auth_header_for(self.admin_email),
                            data=json.dumps(payload), content_type='application/json')


class EventLanguagesTest(EventPayloadTestCase):
    """Events choose a subset of their organisation's languages at creation and
    serve content in the viewer's language only when the event supports it."""

    def test_create_single_language_event(self):
        self.seed_static_data()
        response = self._post(self._event_payload(
            'newen', {'en': 'Only English'}, {'en': 'Desc'}, languages=['en']))
        self.assertEqual(response.status_code, 201)
        self.assertEqual(json.loads(response.data)['languages'], ['en'])

    def test_create_infers_languages_from_translations(self):
        self.seed_static_data()
        response = self._post(self._event_payload(
            'newboth', {'fr': 'F', 'en': 'E'}, {'fr': 'F', 'en': 'E'}))
        self.assertEqual(response.status_code, 201)
        self.assertEqual(json.loads(response.data)['languages'], ['en', 'fr'])
        response = self._post(self._event_payload('newfr', {'fr': 'F'}, {'fr': 'F'}))
        self.assertEqual(response.status_code, 201)
        self.assertEqual(json.loads(response.data)['languages'], ['fr'])
        response = self._post(self._event_payload('newpt2', {'pt': 'P'}, {'pt': 'P'}))
        self.assertEqual(response.status_code, 400)

    def test_create_preserves_primary_language_order(self):
        self.seed_static_data()
        response = self._post(self._event_payload(
            'frfirst', {'en': 'E', 'fr': 'F'}, {'en': 'E', 'fr': 'F'}, languages=['fr', 'en']))
        self.assertEqual(response.status_code, 201)
        self.assertEqual(json.loads(response.data)['languages'], ['fr', 'en'])

    def test_create_rejects_language_outside_organisation(self):
        self.seed_static_data()
        response = self._post(self._event_payload(
            'newpt', {'pt': 'P'}, {'pt': 'P'}, languages=['pt']))
        self.assertEqual(response.status_code, 400)

    def test_create_rejects_duplicate_languages(self):
        self.seed_static_data()
        response = self._post(self._event_payload(
            'newdup', {'en': 'E'}, {'en': 'E'}, languages=['en', 'en']))
        self.assertEqual(response.status_code, 400)

    def test_create_rejects_translations_not_matching_languages(self):
        self.seed_static_data()
        response = self._post(self._event_payload(
            'newmis', {'en': 'E', 'fr': 'F'}, {'en': 'E', 'fr': 'F'}, languages=['en']))
        self.assertEqual(response.status_code, 400)
        response = self._post(self._event_payload(
            'newmis2', {'en': 'E'}, {'en': 'E'}, languages=['en', 'fr']))
        self.assertEqual(response.status_code, 400)

    def test_update_cannot_change_languages(self):
        self.seed_static_data()
        response = self._put(self._event_payload(
            'ENONLY', {'en': 'E', 'fr': 'F'}, {'en': 'E', 'fr': 'F'},
            languages=['en', 'fr'], event_id=self.english_event_id))
        self.assertEqual(response.status_code, 400)
        event = db.session.query(Event).get(self.english_event_id)
        self.assertEqual(event.languages, ['en'])

    def test_update_with_unchanged_languages(self):
        self.seed_static_data()
        response = self._put(self._event_payload(
            'ENONLY', {'en': 'Renamed'}, {'en': 'Desc'},
            languages=['en'], event_id=self.english_event_id))
        self.assertEqual(response.status_code, 200)
        response = self._put(self._event_payload(
            'ENONLY', {'en': 'Renamed again'}, {'en': 'Desc'}, event_id=self.english_event_id))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(json.loads(response.data)['name'], {'en': 'Renamed again'})

    def test_update_rejects_translation_outside_event_languages(self):
        self.seed_static_data()
        response = self._put(self._event_payload(
            'ENONLY', {'en': 'E', 'fr': 'F'}, {'en': 'E', 'fr': 'F'}, event_id=self.english_event_id))
        self.assertEqual(response.status_code, 400)

    def test_by_key_serves_english_only_event_to_french_user(self):
        self.seed_static_data()
        response = self.app.get('api/v1/event-by-key?event_key=ENONLY&language=fr',
                                headers=self.get_auth_header_for(self.user_email))
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertEqual(data['name'], 'English Event')
        self.assertEqual(data['languages'], ['en'])
        self.assertEqual(data['content_language'], 'en')

    def test_by_key_serves_french_only_event_to_english_user(self):
        self.seed_static_data()
        response = self.app.get('api/v1/event-by-key?event_key=FRONLY&language=en',
                                headers=self.get_auth_header_for(self.user_email))
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertEqual(data['name'], 'Evenement')
        self.assertEqual(data['content_language'], 'fr')

    def test_events_list_resolves_each_event_language(self):
        self.seed_static_data()
        response = self.app.get('api/v1/events?language=fr',
                                headers=self.get_auth_header_for(self.user_email))
        self.assertEqual(response.status_code, 200)
        by_key = {e['key']: e for e in json.loads(response.data)}
        self.assertEqual(by_key['ENONLY']['name'], 'English Event')
        self.assertEqual(by_key['ENONLY']['content_language'], 'en')
        self.assertEqual(by_key['FRONLY']['name'], 'Evenement')
        self.assertEqual(by_key['FRONLY']['content_language'], 'fr')

    def test_resolve_language(self):
        self.seed_static_data()
        event = db.session.query(Event).get(self.english_event_id)
        self.assertEqual(event.resolve_language('fr'), 'en')
        self.assertEqual(event.resolve_language('en'), 'en')
        self.assertEqual(event.resolve_language(None), 'en')
        self.assertEqual(event.resolve_language('en-GB'), 'en')

    def test_null_languages_inherit_organisation(self):
        self.seed_static_data()
        event_id = self.add_event(key='INHERIT').id
        event = db.session.query(Event).get(event_id)
        self.assertEqual(event.effective_languages, ['en', 'fr'])
        self.assertEqual(event.primary_language, 'en')


class EventScopedRemindersTest(ApiTestCase):
    """Reminders reach only this event's organisation and this event's applicants."""

    def setUp(self):
        super().setUp()
        other_org = self.add_organisation(name='Other Org', domain='otherorg')
        self.event_id = self.add_event(key='MAIN').id
        self.other_event_id = self.add_event(key='OTHERMAIN').id

        self.admin_id = self.add_user('admin@x.org').id
        self.add_event_role('admin', self.admin_id, self.event_id)
        self.unsubmitted_id = self.add_user('unsubmitted@x.org').id
        self.submitted_id = self.add_user('submitted@x.org').id
        self.both_id = self.add_user('both@x.org').id
        self.other_event_only_id = self.add_user('otherevent@x.org').id
        self.guest_id = self.add_user('guest@x.org').id
        self.add_invited_guest(self.guest_id, event_id=self.event_id)
        self.other_org_user_id = self.add_user('elsewhere@x.org', organisation_id=other_org.id).id

        form_id = self.create_application_form(self.event_id, True, False).id
        other_form_id = self.create_application_form(self.other_event_id, True, False).id
        self.add_response(form_id, self.unsubmitted_id)
        self.add_response(form_id, self.submitted_id, is_submitted=True)
        self.add_response(form_id, self.both_id, is_submitted=True)
        self.add_response(form_id, self.both_id)
        self.add_response(other_form_id, self.other_event_only_id)
        self.headers = self.get_auth_header_for('admin@x.org')

    def _recipients(self, key):
        return {m.user_id for m in db.session.query(OutboxMessage).filter_by(template_key=key)}

    def test_not_submitted_only_this_events_unfinished_applications(self):
        response = self.app.post('/api/v1/reminder-unsubmitted', headers=self.headers,
                                 data={'event_id': self.event_id})
        self.assertEqual(json.loads(response.data)['unsubmitted_responses'], 1)
        self.assertEqual(self._recipients('application-not-submitted'), {self.unsubmitted_id})

    def test_not_started_only_this_organisation_without_an_application(self):
        response = self.app.post('/api/v1/reminder-not-started', headers=self.headers,
                                 data={'event_id': self.event_id})
        recipients = self._recipients('application-not-started')
        self.assertEqual(json.loads(response.data)['not_started_responses'], len(recipients))
        # Someone who applied only to another event hasn't started this one.
        self.assertIn(self.other_event_only_id, recipients)
        self.assertIn(self.admin_id, recipients)
        for excluded in (self.unsubmitted_id, self.submitted_id, self.both_id, self.guest_id,
                         self.other_org_user_id):
            self.assertNotIn(excluded, recipients)

    def test_forms_system_applications_are_used_when_the_event_uses_new_forms(self):
        from app.forms.models import Form, FormResponse
        db.session.query(Event).get(self.event_id).uses_new_forms = True
        form = Form(event_id=self.event_id, created_by_user_id=self.admin_id, form_type='application',
                    is_open=True)
        db.session.add(form)
        db.session.flush()
        new_user_id = self.add_user('newsystem@x.org').id
        db.session.add(FormResponse(form_id=form.id, user_id=new_user_id))
        db.session.commit()

        self.app.post('/api/v1/reminder-unsubmitted', headers=self.headers, data={'event_id': self.event_id})
        self.assertEqual(self._recipients('application-not-submitted'), {new_user_id})


class EventGroupModelTest(ApiTestCase):

    def test_get_name_returns_requested_language(self):
        self.add_organisation()
        group = self.add_event_group({'en': 'English', 'fr': 'Francais'})
        self.assertEqual(group.get_name('fr'), 'Francais')

    def test_get_name_falls_back_to_first_non_empty(self):
        self.add_organisation()
        group = self.add_event_group({'en': '', 'fr': 'Francais'})
        self.assertEqual(group.get_name('en'), 'Francais')
        self.assertEqual(group.get_name('pt'), 'Francais')

    def test_get_name_empty_dict(self):
        self.add_organisation()
        group = self.add_event_group({})
        self.assertEqual(group.get_name('en'), '')

    def test_event_can_be_assigned_to_group(self):
        self.add_organisation()
        group = self.add_event_group({'en': 'Group'})
        group_id = group.id
        event = self.add_event()
        event.event_group_id = group_id
        db.session.commit()
        group = EventGroup.query.get(group_id)
        self.assertEqual([e.id for e in group.events], [event.id])
        self.assertEqual(event.event_group.id, group_id)


class EventGroupEndpointsTest(EventPayloadTestCase):
    """The event group on GET/POST/PUT /api/v1/event and GET /api/v1/events."""

    def seed_groups(self):
        self.seed_static_data()
        self.add_organisation(name='Other Org', domain='other')
        self.own_group_id = self.add_event_group({'en': 'Own', 'fr': 'Propre'}, 1, 3).id
        self.other_group_id = self.add_event_group({'en': 'Other'}, 2).id
        event = self.add_event({'en': 'Grouped'}, {'en': 'Desc'}, key='GROUPED', languages=['en'])
        event.event_group_id = self.own_group_id
        db.session.commit()
        self.grouped_event_id = event.id

    def _group_payload(self, key, event_id=None, **extra):
        payload = self._event_payload(key, {'en': 'E'}, {'en': 'D'}, languages=['en'], event_id=event_id)
        payload.update(extra)
        return payload

    def _get_event(self, event_id):
        return json.loads(self.app.get(
            'api/v1/event', headers=self.get_auth_header_for(self.admin_email),
            query_string={'id': event_id}).data)

    def test_get_event_includes_group_id(self):
        self.seed_groups()
        self.assertEqual(self._get_event(self.grouped_event_id)['event_group_id'], self.own_group_id)
        self.assertIsNone(self._get_event(self.english_event_id)['event_group_id'])

    def test_events_list_includes_group_and_iso_date(self):
        self.seed_groups()
        response = self.app.get(
            'api/v1/events', headers=self.get_auth_header_for(self.user_email),
            query_string={'language': 'fr'})
        self.assertEqual(response.status_code, 200)
        by_id = {e['id']: e for e in json.loads(response.data)}
        self.assertEqual(by_id[self.grouped_event_id]['event_group'],
                         {'id': self.own_group_id, 'name': 'Propre', 'sort_order': 3})
        for event in by_id.values():
            self.assertTrue(event['start_date_iso'])
        ungrouped = [e for i, e in by_id.items() if i != self.grouped_event_id]
        self.assertTrue(ungrouped)
        for event in ungrouped:
            self.assertIsNone(event['event_group'])

    def test_put_without_key_keeps_group(self):
        self.seed_groups()
        response = self._put(self._group_payload('GROUPED', self.grouped_event_id))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(json.loads(response.data)['event_group_id'], self.own_group_id)

    def test_put_null_clears_group(self):
        self.seed_groups()
        response = self._put(self._group_payload('GROUPED', self.grouped_event_id, event_group_id=None))
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(json.loads(response.data)['event_group_id'])

    def test_put_sets_group(self):
        self.seed_groups()
        response = self._put(self._group_payload(
            'ENONLY', self.english_event_id, event_group_id=self.own_group_id))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(json.loads(response.data)['event_group_id'], self.own_group_id)

    def test_put_other_organisation_group_is_404_and_unchanged(self):
        self.seed_groups()
        response = self._put(self._group_payload(
            'GROUPED', self.grouped_event_id, event_group_id=self.other_group_id, url='changed.com'))
        self.assertEqual(response.status_code, 404)
        event = self._get_event(self.grouped_event_id)
        self.assertEqual(event['event_group_id'], self.own_group_id)
        self.assertNotEqual(event['url'], 'changed.com')

    def test_put_unknown_group_is_404(self):
        self.seed_groups()
        response = self._put(self._group_payload(
            'GROUPED', self.grouped_event_id, event_group_id=9999))
        self.assertEqual(response.status_code, 404)

    def test_post_with_group(self):
        self.seed_groups()
        response = self._post(self._group_payload('NEWGRP', event_group_id=self.own_group_id))
        self.assertEqual(response.status_code, 201)
        self.assertEqual(json.loads(response.data)['event_group_id'], self.own_group_id)

    def test_post_without_group_is_ungrouped(self):
        self.seed_groups()
        response = self._post(self._group_payload('NEWNOGRP'))
        self.assertEqual(response.status_code, 201)
        self.assertIsNone(json.loads(response.data)['event_group_id'])

    def test_post_other_organisation_group_is_404_and_creates_nothing(self):
        self.seed_groups()
        before = Event.query.count()
        response = self._post(self._group_payload('NEWBAD', event_group_id=self.other_group_id))
        self.assertEqual(response.status_code, 404)
        self.assertEqual(Event.query.count(), before)


class EventCreatorCreateEventTest(EventPayloadTestCase):
    """POST/PUT /api/v1/event as an event creator of an event group."""

    def setUp(self):
        super().setUp()
        self.seed_static_data()
        self.add_organisation(name='Other Org', domain='other')
        self.own_group_id = self.add_event_group({'en': 'Own'}, 1).id
        self.second_group_id = self.add_event_group({'en': 'Second'}, 1).id
        self.other_group_id = self.add_event_group({'en': 'Other'}, 2).id
        creator = self.add_user('creator@org.com')
        self.creator_id = creator.id
        self.creator_email = creator.email
        self.add_event_group_role(self.creator_id, self.own_group_id)
        self.event_count = Event.query.count()

    def _payload(self, key, **extra):
        payload = self._event_payload(key, {'en': 'E'}, {'en': 'D'}, languages=['en'])
        payload.update(extra)
        return payload

    def _creator_request(self, method, payload, email=None):
        return getattr(self.app, method)(
            'api/v1/event', headers=self.get_auth_header_for(email or self.creator_email),
            data=json.dumps(payload), content_type='application/json')

    def _assert_forbidden_and_nothing_created(self, payload, email=None):
        response = self._creator_request('post', payload, email)
        self.assertEqual(response.status_code, 403)
        self.assertEqual(Event.query.count(), self.event_count)

    def test_creator_creates_event_in_own_group(self):
        response = self._creator_request('post', self._payload('CRE1', event_group_id=self.own_group_id))
        self.assertEqual(response.status_code, 201)
        data = json.loads(response.data)
        self.assertEqual(data['event_group_id'], self.own_group_id)
        role = EventRole.query.filter_by(event_id=data['id'], user_id=self.creator_id).first()
        self.assertIsNotNone(role)
        self.assertEqual(role.role, 'admin')

    def test_creator_can_edit_created_event(self):
        response = self._creator_request('post', self._payload('CRE2', event_group_id=self.own_group_id))
        event_id = json.loads(response.data)['id']
        payload = self._payload('CRE2', event_group_id=self.own_group_id, url='changed.com')
        payload['id'] = event_id
        response = self._creator_request('put', payload)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(json.loads(response.data)['url'], 'changed.com')

    def test_creator_forbidden_without_group(self):
        self._assert_forbidden_and_nothing_created(self._payload('CRE3'))

    def test_creator_forbidden_with_null_group(self):
        self._assert_forbidden_and_nothing_created(self._payload('CRE4', event_group_id=None))

    def test_creator_forbidden_in_group_not_theirs(self):
        self._assert_forbidden_and_nothing_created(
            self._payload('CRE5', event_group_id=self.second_group_id))

    def test_creator_forbidden_in_other_organisation_group(self):
        self._assert_forbidden_and_nothing_created(
            self._payload('CRE6', event_group_id=self.other_group_id))

    def test_creator_forbidden_with_other_organisation_id(self):
        self._assert_forbidden_and_nothing_created(
            self._payload('CRE7', event_group_id=self.other_group_id, organisation_id=2))

    def test_user_without_creator_role_forbidden(self):
        self._assert_forbidden_and_nothing_created(
            self._payload('CRE8', event_group_id=self.own_group_id), email=self.user_email)

    def test_org_admin_creates_with_and_without_group(self):
        response = self._post(self._payload('CRE9', event_group_id=self.second_group_id))
        self.assertEqual(response.status_code, 201)
        response = self._post(self._payload('CRE10'))
        self.assertEqual(response.status_code, 201)


class ApplicationWindowTest(ApiTestCase):
    """application_window and the application ISO dates on GET /api/v1/events."""

    def seed_static_data(self):
        self.user_email = self.add_user('user@org.com').email

    def _add(self, key, application_open, application_close):
        now = datetime.utcnow()
        event = self.add_event(
            key=key,
            start_date=now + timedelta(days=30), end_date=now + timedelta(days=60),
            application_open=application_open, application_close=application_close)
        return event.id

    def test_application_window_states(self):
        self.seed_static_data()
        now = datetime.utcnow()
        day = timedelta(days=1)
        cases = {
            'OPEN': (now - day, now + day, 'open'),
            'OPENING': (now + day, now + 5 * day, 'opening'),
            'CLOSED': (now - 5 * day, now - day, 'closed'),
            'NODATES': (None, None, None),
            'NOOPENFUT': (None, now + day, 'open'),
            'NOOPENPAST': (None, now - day, 'closed'),
        }
        ids = {key: self._add(key, o, c) for key, (o, c, _) in cases.items()}

        response = self.app.get(
            'api/v1/events', headers=self.get_auth_header_for(self.user_email),
            query_string={'language': 'en'})
        self.assertEqual(response.status_code, 200)
        by_id = {e['id']: e for e in json.loads(response.data)}

        for key, (opens, closes, window) in cases.items():
            event = by_id[ids[key]]
            self.assertEqual(event['application_window'], window, key)
            self.assertEqual(event['application_open_iso'], opens.isoformat() if opens else None, key)
            self.assertEqual(event['application_close_iso'], closes.isoformat() if closes else None, key)


class EventVenueMapTest(EventPayloadTestCase):
    """The venue map file id on GET/POST/PUT /api/v1/event and GET /api/v1/event-by-key."""

    FILE_ID = 'a' * 32
    OTHER_FILE_ID = 'b' * 32

    def setUp(self):
        super().setUp()
        self.seed_static_data()
        self.bucket_patch = mock.patch('app.events.api.storage.get_storage_bucket')
        self.bucket = self.bucket_patch.start().return_value
        self.addCleanup(self.bucket_patch.stop)
        self.blobs = {}
        self.bucket.blob.side_effect = self._blob

        self.guest_email = self.add_user('guest@org.com').email
        guest_id = AppUser.query.filter_by(email=self.guest_email).one().id
        self.add_invited_guest(guest_id, self.english_event_id)
        self.applicant_email = self.add_user('applicant@org.com').email

    def _blob(self, file_id):
        blob = mock.Mock()
        if file_id in self.blobs:
            blob.content_type = self.blobs[file_id]
        else:
            from google.cloud.exceptions import NotFound
            blob.reload.side_effect = NotFound('missing')
        return blob

    def _payload(self, **extra):
        payload = self._event_payload('ENONLY', {'en': 'E'}, {'en': 'D'},
                                      languages=['en'], event_id=self.english_event_id)
        payload.update(extra)
        return payload

    def _get(self, email):
        return json.loads(self.app.get(
            'api/v1/event', headers=self.get_auth_header_for(email),
            query_string={'id': self.english_event_id}).data)

    def _by_key(self, email):
        response = self.app.get(
            'api/v1/event-by-key', headers=self.get_auth_header_for(email),
            query_string={'event_key': 'ENONLY', 'language': 'en'})
        self.assertEqual(response.status_code, 200)
        return json.loads(response.data)

    def _store(self, content_type='application/pdf'):
        self.blobs[self.FILE_ID] = content_type
        response = self._put(self._payload(venue_map_file_id=self.FILE_ID))
        self.assertEqual(response.status_code, 200)

    def test_put_valid_file_stored_and_visible_to_admin_only(self):
        for content_type in ('application/pdf', 'image/png'):
            self._store(content_type)
            self.assertEqual(self._get(self.admin_email)['venue_map_file_id'], self.FILE_ID)
            self.assertIsNone(self._get(self.user_email)['venue_map_file_id'])

    def test_put_without_key_keeps_value(self):
        self._store()
        response = self._put(self._payload())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(json.loads(response.data)['venue_map_file_id'], self.FILE_ID)

    def test_put_null_or_empty_clears_value(self):
        for cleared in (None, ''):
            self._store()
            response = self._put(self._payload(venue_map_file_id=cleared))
            self.assertEqual(response.status_code, 200)
            self.assertIsNone(json.loads(response.data)['venue_map_file_id'])

    def test_put_invalid_file_rejected_and_value_unchanged(self):
        self._store()
        self.blobs[self.OTHER_FILE_ID] = 'image/svg+xml'
        self.blobs['c' * 32] = 'text/html'
        for bad in ('not-hex', 'A' * 32, 'd' * 32, self.OTHER_FILE_ID, 'c' * 32, 123):
            response = self._put(self._payload(venue_map_file_id=bad, url='changed.com'))
            self.assertEqual(response.status_code, 400, bad)
            self.assertEqual(json.loads(response.data)['message'],
                             'The venue map must be a PDF, PNG, JPEG, WebP or GIF file.')
        self.assertEqual(self._get(self.admin_email)['venue_map_file_id'], self.FILE_ID)
        self.assertNotEqual(self._get(self.admin_email)['url'], 'changed.com')

    def test_put_non_admin_forbidden(self):
        self.blobs[self.FILE_ID] = 'application/pdf'
        response = self.app.put(
            'api/v1/event', headers=self.get_auth_header_for(self.user_email),
            data=json.dumps(self._payload(venue_map_file_id=self.FILE_ID)),
            content_type='application/json')
        self.assertEqual(response.status_code, 403)

    def test_post_validates_and_stores(self):
        self.blobs[self.FILE_ID] = 'image/png'
        response = self._post(self._event_payload(
            'newmap', {'en': 'E'}, {'en': 'D'}, languages=['en']) | {'venue_map_file_id': self.FILE_ID})
        self.assertEqual(response.status_code, 201)
        self.assertEqual(json.loads(response.data)['venue_map_file_id'], self.FILE_ID)

        response = self._post(self._event_payload(
            'newmap2', {'en': 'E'}, {'en': 'D'}, languages=['en']) | {'venue_map_file_id': 'd' * 32})
        self.assertEqual(response.status_code, 400)

    def test_event_by_key_visibility(self):
        self._store()
        self.assertEqual(self._by_key(self.guest_email)['venue_map_file_id'], self.FILE_ID)
        self.assertEqual(self._by_key(self.admin_email)['venue_map_file_id'], self.FILE_ID)
        self.assertIsNone(self._by_key(self.applicant_email)['venue_map_file_id'])


class EventHierarchyTest(EventPayloadTestCase):
    """Calls and awards as sub-events of a main event (`parent_event_id`)."""

    def setUp(self):
        super().setUp()
        self.seed_static_data()
        self.add_organisation(name='Other Org', domain='other')
        self.parent_id = self.english_event_id
        self.other_parent_id = self.french_event_id
        self.call_id = self.add_event(
            {'en': 'Call'}, {'en': 'Desc'}, key='CALL1', languages=['en'],
            event_type=EventType.CALL).id
        self.other_org_event_id = self.add_event(
            {'en': 'Other'}, {'en': 'Desc'}, key='OTHERORG', languages=['en'],
            organisation_id=2).id
        self.call_admin_email = self.add_user('calladmin@org.com').email
        self.both_admin_email = self.add_user('both@org.com').email
        call_admin_id = AppUser.query.filter_by(email=self.call_admin_email).one().id
        both_admin_id = AppUser.query.filter_by(email=self.both_admin_email).one().id
        self.add_event_role('admin', call_admin_id, self.call_id)
        self.add_event_role('admin', both_admin_id, self.call_id)
        self.add_event_role('admin', both_admin_id, self.parent_id)

    def _link(self, event_id, parent_id):
        event = Event.query.get(event_id)
        event.parent_event_id = parent_id
        db.session.commit()

    def _call_payload(self, key='CALL1', event_type='CALL', event_id=None, **extra):
        payload = self._event_payload(
            key, {'en': 'E'}, {'en': 'D'}, languages=['en'],
            event_id=self.call_id if event_id is None else event_id)
        payload['event_type'] = event_type
        payload.update(extra)
        return payload

    def _put_as(self, email, payload):
        return self.app.put('api/v1/event', headers=self.get_auth_header_for(email),
                            data=json.dumps(payload), content_type='application/json')

    def _get_event(self, event_id):
        return json.loads(self.app.get(
            'api/v1/event', headers=self.get_auth_header_for(self.admin_email),
            query_string={'id': event_id}).data)

    def _by_key(self, key, email=None):
        response = self.app.get(
            'api/v1/event-by-key', headers=self.get_auth_header_for(email or self.user_email),
            query_string={'event_key': key, 'language': 'en'})
        self.assertEqual(response.status_code, 200)
        return json.loads(response.data)

    def _options(self, email):
        response = self.app.get(
            'api/v1/events/parent-options', headers=self.get_auth_header_for(email),
            query_string={'language': 'en'})
        self.assertEqual(response.status_code, 200)
        return json.loads(response.data)

    # Model

    def test_call_with_parent_appears_in_sub_events(self):
        self._link(self.call_id, self.parent_id)
        call = Event.query.get(self.call_id)
        parent = Event.query.get(self.parent_id)
        self.assertEqual(call.parent_event.id, self.parent_id)
        self.assertEqual([e.id for e in parent.sub_events], [self.call_id])
        self.assertEqual(Event.query.get(self.other_parent_id).sub_events, [])

    # PUT: link, clear, omit

    def test_put_links_clears_and_omits(self):
        response = self._put(self._call_payload(parent_event_id=self.parent_id))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(json.loads(response.data)['parent_event_id'], self.parent_id)

        response = self._put(self._call_payload())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(json.loads(response.data)['parent_event_id'], self.parent_id)

        response = self._put(self._call_payload(parent_event_id=None))
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(json.loads(response.data)['parent_event_id'])

    def test_put_awards_can_be_linked(self):
        response = self._put(self._call_payload(event_type='AWARD', parent_event_id=self.parent_id))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self._get_event(self.call_id)['parent_event_id'], self.parent_id)

    # PUT: invalid rows

    def test_put_nonexistent_parent_is_404(self):
        response = self._put(self._call_payload(parent_event_id=99999))
        self.assertEqual(response.status_code, 404)

    def test_put_non_integer_parent_is_404(self):
        for bad in ('abc', True, 1.5):
            response = self._put(self._call_payload(parent_event_id=bad))
            self.assertEqual(response.status_code, 404, bad)

    def test_put_other_organisation_parent_is_404(self):
        response = self._put(self._call_payload(parent_event_id=self.other_org_event_id))
        self.assertEqual(response.status_code, 404)
        self.assertIsNone(self._get_event(self.call_id)['parent_event_id'])

    def test_put_self_as_parent_is_400(self):
        response = self._put(self._call_payload(parent_event_id=self.call_id))
        self.assertEqual(response.status_code, 400)
        self.assertEqual(json.loads(response.data)['message'], "An event can't be its own main event.")

    def test_put_parent_must_be_an_event(self):
        other_call_id = self.add_event(
            {'en': 'C2'}, {'en': 'D'}, key='CALL2', languages=['en'], event_type=EventType.CALL).id
        response = self._put(self._call_payload(parent_event_id=other_call_id))
        self.assertEqual(response.status_code, 400)
        self.assertEqual(json.loads(response.data)['message'],
                         'Only events can have calls and awards under them.')

    def test_put_parent_with_parent_is_400(self):
        self._link(self.other_parent_id, self.parent_id)
        response = self._put(self._call_payload(parent_event_id=self.other_parent_id))
        self.assertEqual(response.status_code, 400)

    def test_put_event_type_cannot_have_parent(self):
        response = self._put(self._call_payload(event_type='EVENT', parent_event_id=self.parent_id))
        self.assertEqual(response.status_code, 400)
        self.assertEqual(json.loads(response.data)['message'],
                         'Only calls and awards can be part of a main event.')

    def test_put_event_with_sub_events_cannot_get_parent(self):
        self._link(self.call_id, self.other_parent_id)
        response = self._put(self._payload_for_event(self.other_parent_id, parent_event_id=self.parent_id))
        self.assertEqual(response.status_code, 400)

    def _payload_for_event(self, event_id, key='FRONLY', **extra):
        payload = self._event_payload(key, {'fr': 'E'}, {'fr': 'D'}, languages=['fr'], event_id=event_id)
        payload.update(extra)
        return payload

    def test_put_event_with_invited_guests_cannot_get_parent(self):
        guest_id = self.add_user('guest@org.com').id
        db.session.add(InvitedGuest(self.call_id, guest_id, 'Guest'))
        db.session.commit()
        response = self._put(self._call_payload(parent_event_id=self.parent_id))
        self.assertEqual(response.status_code, 400)
        self.assertIn('invited guests', json.loads(response.data)['message'])
        self.assertIsNone(self._get_event(self.call_id)['parent_event_id'])

    def test_put_call_admin_who_is_not_parent_admin_is_forbidden(self):
        response = self._put_as(self.call_admin_email, self._call_payload(parent_event_id=self.parent_id))
        self.assertEqual(response.status_code, 403)
        self.assertIsNone(self._get_event(self.call_id)['parent_event_id'])

    def test_put_admin_of_both_can_link(self):
        response = self._put_as(self.both_admin_email, self._call_payload(parent_event_id=self.parent_id))
        self.assertEqual(response.status_code, 200)

    def test_put_call_admin_can_save_without_parent_key(self):
        response = self._put_as(self.call_admin_email, self._call_payload())
        self.assertEqual(response.status_code, 200)

    # PUT: type changes when the key is absent

    def test_put_linked_call_to_event_without_clearing_is_400(self):
        self._link(self.call_id, self.parent_id)
        response = self._put(self._call_payload(event_type='EVENT'))
        self.assertEqual(response.status_code, 400)
        self.assertEqual(json.loads(response.data)['message'],
                         'Remove the main event before changing the type.')
        self.assertEqual(self._get_event(self.call_id)['parent_event_id'], self.parent_id)

    def test_put_linked_call_to_event_with_null_clears(self):
        self._link(self.call_id, self.parent_id)
        response = self._put(self._call_payload(event_type='EVENT', parent_event_id=None))
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(json.loads(response.data)['parent_event_id'])

    def test_put_linked_call_to_award_is_allowed(self):
        self._link(self.call_id, self.parent_id)
        response = self._put(self._call_payload(event_type='AWARD'))
        self.assertEqual(response.status_code, 200)

    def test_put_event_with_sub_events_to_call_is_400(self):
        self._link(self.call_id, self.other_parent_id)
        response = self._put(self._payload_for_event(self.other_parent_id, event_type='CALL'))
        self.assertEqual(response.status_code, 400)
        self.assertEqual(json.loads(response.data)['message'],
                         'This event has calls or awards under it.')

    # POST

    def test_post_creates_call_with_parent(self):
        payload = self._event_payload('NEWCALL', {'en': 'E'}, {'en': 'D'}, languages=['en'])
        payload.update({'event_type': 'CALL', 'parent_event_id': self.parent_id})
        response = self._post(payload)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(json.loads(response.data)['parent_event_id'], self.parent_id)

    def test_post_invalid_parent_creates_nothing(self):
        payload = self._event_payload('NEWEVENT', {'en': 'E'}, {'en': 'D'}, languages=['en'])
        payload['parent_event_id'] = self.parent_id
        response = self._post(payload)
        self.assertEqual(response.status_code, 400)
        self.assertIsNone(Event.query.filter_by(key='NEWEVENT').first())

        payload.update({'event_type': 'CALL', 'parent_event_id': self.other_org_event_id})
        self.assertEqual(self._post(payload).status_code, 404)
        self.assertIsNone(Event.query.filter_by(key='NEWEVENT').first())

    # Payloads

    def test_by_key_includes_upcoming_sub_events_and_parent(self):
        ended_id = self.add_event(
            {'en': 'Ended'}, {'en': 'D'}, key='ENDED', languages=['en'],
            start_date=datetime.now() - timedelta(days=60),
            end_date=datetime.now() - timedelta(days=30),
            event_type=EventType.AWARD).id
        self._link(self.call_id, self.parent_id)
        self._link(ended_id, self.parent_id)

        parent = self._by_key('ENONLY')
        self.assertEqual([s['id'] for s in parent['sub_events']], [self.call_id])
        self.assertIn('status', parent['sub_events'][0])
        self.assertEqual(parent['sub_events'][0]['event_type'], 'CALL')
        self.assertEqual(parent['sub_event_count'], 1)
        self.assertIsNone(parent['parent_event'])

        child = self._by_key('CALL1')
        self.assertEqual(child['parent_event'], {'id': self.parent_id, 'key': 'ENONLY', 'name': 'English Event'})
        self.assertEqual(child['sub_events'], [])
        self.assertEqual(child['sub_event_count'], 0)

    def test_events_list_includes_parent_and_count(self):
        self._link(self.call_id, self.parent_id)
        response = self.app.get(
            'api/v1/events', headers=self.get_auth_header_for(self.user_email),
            query_string={'language': 'en'})
        by_id = {e['id']: e for e in json.loads(response.data)}
        self.assertEqual(by_id[self.call_id]['parent_event']['id'], self.parent_id)
        self.assertEqual(by_id[self.parent_id]['sub_event_count'], 1)
        self.assertNotIn('sub_events', by_id[self.parent_id])

    # Parent options

    def test_parent_options_for_org_admin(self):
        self._link(self.other_parent_id, None)
        options = self._options(self.admin_email)
        self.assertEqual({o['id'] for o in options}, {self.parent_id, self.other_parent_id})
        by_id = {o['id']: o for o in options}
        self.assertEqual(set(by_id[self.parent_id]), {'id', 'key', 'name', 'start_date'})
        self.assertEqual(by_id[self.parent_id]['key'], 'ENONLY')
        self.assertEqual(by_id[self.parent_id]['name'], 'English Event')
        datetime.fromisoformat(by_id[self.parent_id]['start_date'])

    def test_parent_options_excludes_calls_children_and_other_orgs(self):
        self._link(self.other_parent_id, self.parent_id)
        ids = {o['id'] for o in self._options(self.admin_email)}
        self.assertEqual(ids, {self.parent_id})
        self.assertNotIn(self.call_id, ids)
        self.assertNotIn(self.other_org_event_id, ids)

    def test_parent_options_only_events_user_administers(self):
        self.assertEqual({o['id'] for o in self._options(self.both_admin_email)}, {self.parent_id})
        self.assertEqual(self._options(self.call_admin_email), [])
        self.assertEqual(self._options(self.user_email), [])

    def test_parent_options_requires_auth(self):
        response = self.app.get('api/v1/events/parent-options', query_string={'language': 'en'})
        self.assertEqual(response.status_code, 401)
