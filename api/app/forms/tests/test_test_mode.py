"""Test mode: a form that is closed to the public but open to testers."""
import json

from app import db
from app.events.models import Event, EventType
from app.forms.models import Form, FormResponse
from app.forms.tests.test_new_form_system import NewFormSystemTestCase
from app.outbox.models import OutboxMessage
from app.utils import errors


class TestModeTestCase(NewFormSystemTestCase):

    def setUp(self):
        super().setUp()
        tester = self.add_user('tester@test.com', 'Test', 'Er')
        plain = self.add_user('plain@test.com', 'Plain', 'User')
        viewer = self.add_user('viewer@test.com', 'View', 'Er')
        site_admin = self.add_user('site@test.com', 'Site', 'Admin', is_admin=True)
        self.add_event_role('form-tester', tester.id, self.event_id)
        self.add_event_role('form-viewer', viewer.id, self.event_id)
        self.tester_id = tester.id
        self.plain_id = plain.id
        self.viewer_id = viewer.id
        self.site_admin_id = site_admin.id
        self.set_state(self.app_form_id, is_open=False, test_mode=True)
        self.set_state(self.reg_form_id, is_open=False, test_mode=True)

    def set_state(self, form_id, is_open, test_mode):
        form = db.session.query(Form).filter_by(id=form_id).first()
        form.is_open = is_open
        form.test_mode = test_mode
        db.session.commit()

    def create(self, form_id, email, answers=None):
        return self._json('post', '/api/v1/forms/{}/responses'.format(form_id), email,
                          {'answers': answers or []})

    def edit(self, form_id, response_id, email, answers):
        return self._json('put', '/api/v1/forms/{}/responses'.format(form_id), email,
                          {'response_id': response_id, 'answers': answers})

    def submit(self, form_id, response_id, email):
        return self._json('post', '/api/v1/forms/{}/responses/{}/submit'.format(form_id, response_id), email)

    def app_answers(self, value='Title'):
        return [{'question_id': self.identifier_q_id, 'value': value}]

    def structure(self, form_id, email):
        return self._json('get', '/api/v1/forms/{}/structure'.format(form_id), email)


class TestAccessTest(TestModeTestCase):

    def test_tester_and_admin_can_create_edit_submit_in_testing(self):
        for email in ('tester@test.com', 'admin@test.com', 'site@test.com'):
            with self.subTest(email=email):
                response, data = self.create(self.app_form_id, email, self.app_answers())
                self.assertEqual(response.status_code, 201)
                self.assertTrue(data['is_test'])
                response_id = data['id']

                response, data = self.edit(self.app_form_id, response_id, email, self.app_answers('Edited'))
                self.assertEqual(response.status_code, 200)
                self.assertTrue(data['is_test'])

                response, data = self.submit(self.app_form_id, response_id, email)
                self.assertEqual(response.status_code, 200)
                self.assertTrue(data['is_submitted'])
                self.assertTrue(data['is_test'])

    def test_user_without_role_gets_closed_in_testing(self):
        response, data = self.create(self.app_form_id, 'plain@test.com', self.app_answers())
        self.assertEqual(response.status_code, 403)
        self.assertEqual(data, errors.APPLICATIONS_CLOSED[0])
        for email in ('viewer@test.com', 'reviewer@test.com'):
            response, _ = self.create(self.app_form_id, email, self.app_answers())
            self.assertEqual(response.status_code, 403)

    def test_non_tester_cannot_edit_or_submit_in_testing(self):
        response_id = self._response(self.app_form_id, self.plain_id, {self.identifier_q_id: 'x'})
        response, _ = self.edit(self.app_form_id, response_id, 'plain@test.com', self.app_answers('y'))
        self.assertEqual(response.status_code, 403)
        response, _ = self.submit(self.app_form_id, response_id, 'plain@test.com')
        self.assertEqual(response.status_code, 403)

    def test_closed_form_blocks_testers_and_admins(self):
        own = self._response(self.app_form_id, self.tester_id, {self.identifier_q_id: 'x'})
        admin_own = self._response(self.app_form_id, self.admin_id, {self.identifier_q_id: 'x'})
        self.set_state(self.app_form_id, is_open=False, test_mode=False)
        for email in ('tester@test.com', 'admin@test.com', 'site@test.com'):
            response, _ = self.create(self.app_form_id, email, self.app_answers())
            self.assertEqual(response.status_code, 403, email)
        for email, response_id in (('tester@test.com', own), ('admin@test.com', admin_own)):
            response, _ = self.edit(self.app_form_id, response_id, email, self.app_answers('y'))
            self.assertEqual(response.status_code, 403, email)
            response, _ = self.submit(self.app_form_id, response_id, email)
            self.assertEqual(response.status_code, 403, email)

    def test_response_created_while_open_is_not_test(self):
        self.set_state(self.app_form_id, is_open=True, test_mode=False)
        response, data = self.create(self.app_form_id, 'tester@test.com', self.app_answers())
        self.assertEqual(response.status_code, 201)
        self.assertFalse(data['is_test'])

    def test_open_form_ignores_stale_test_mode(self):
        self.set_state(self.app_form_id, is_open=True, test_mode=True)
        response, data = self.create(self.app_form_id, 'tester@test.com', self.app_answers())
        self.assertEqual(response.status_code, 201)
        self.assertFalse(data['is_test'])

    def test_test_response_stays_editable_by_tester_once_open(self):
        _, data = self.create(self.app_form_id, 'tester@test.com', self.app_answers())
        response_id = data['id']
        self.set_state(self.app_form_id, is_open=True, test_mode=False)
        response, data = self.edit(self.app_form_id, response_id, 'tester@test.com', self.app_answers('y'))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(data['is_test'])

    def test_registration_without_offer_for_tester_only(self):
        response, data = self.create(self.reg_form_id, 'tester@test.com')
        self.assertEqual(response.status_code, 201)
        self.assertTrue(data['is_test'])

        response, _ = self.create(self.reg_form_id, 'plain@test.com')
        self.assertEqual(response.status_code, 403)

        self.set_state(self.reg_form_id, is_open=True, test_mode=False)
        response, data = self.create(self.reg_form_id, 'plain@test.com')
        self.assertEqual(response.status_code, 403)
        self.assertEqual(data['message'], 'Only invited guests and applicants who have accepted an offer can register.')
        response, _ = self.create(self.reg_form_id, 'admin@test.com')
        self.assertEqual(response.status_code, 403)

    def test_review_forms_still_cannot_be_created(self):
        self.set_state(self.review_form_id, is_open=False, test_mode=True)
        response, _ = self.create(self.review_form_id, 'tester@test.com')
        self.assertEqual(response.status_code, 403)

    def test_tester_bypasses_form_visibility_only_in_testing(self):
        form = db.session.query(Form).filter_by(id=self.app_form_id).first()
        form.visibility_expression = {'tag_id': 99999}
        db.session.commit()

        response, data = self.create(self.app_form_id, 'tester@test.com', self.app_answers())
        self.assertEqual(response.status_code, 201)
        response_id = data['id']
        response, _ = self.edit(self.app_form_id, response_id, 'tester@test.com', self.app_answers('y'))
        self.assertEqual(response.status_code, 200)
        response, _ = self._json('get', '/api/v1/forms/{}/responses'.format(self.app_form_id), 'tester@test.com')
        self.assertEqual(response.status_code, 200)
        response, _ = self.structure(self.app_form_id, 'tester@test.com')
        self.assertEqual(response.status_code, 200)

        self.set_state(self.app_form_id, is_open=True, test_mode=False)
        response, _ = self._json('get', '/api/v1/forms/{}/responses'.format(self.app_form_id), 'tester@test.com')
        self.assertEqual(response.status_code, 403)
        response, _ = self.edit(self.app_form_id, response_id, 'tester@test.com', self.app_answers('z'))
        self.assertEqual(response.status_code, 403)
        response, _ = self.structure(self.app_form_id, 'tester@test.com')
        self.assertEqual(response.status_code, 403)

    def test_non_tester_is_still_blocked_by_visibility_when_open(self):
        form = db.session.query(Form).filter_by(id=self.app_form_id).first()
        form.visibility_expression = {'tag_id': 99999}
        form.is_open = True
        form.test_mode = False
        db.session.commit()
        response, _ = self.create(self.app_form_id, 'plain@test.com', self.app_answers())
        self.assertEqual(response.status_code, 403)


class TestModeStructureTest(TestModeTestCase):

    def test_test_access_flag(self):
        expected = {
            'tester@test.com': True,
            'admin@test.com': True,
            'site@test.com': True,
            'plain@test.com': False,
            'viewer@test.com': False,
            'reviewer@test.com': False,
        }
        for email, flag in expected.items():
            response, data = self.structure(self.app_form_id, email)
            self.assertEqual(response.status_code, 200, email)
            self.assertEqual(data['test_access'], flag, email)
            self.assertTrue(data['test_mode'])

    def test_test_access_false_when_closed_or_open(self):
        for is_open, test_mode in ((False, False), (True, False)):
            self.set_state(self.app_form_id, is_open=is_open, test_mode=test_mode)
            response, data = self.structure(self.app_form_id, 'tester@test.com')
            self.assertEqual(response.status_code, 200)
            self.assertFalse(data['test_access'])


class TestModeStateTest(TestModeTestCase):

    def put(self, url, body):
        return self._json('put', url, 'admin@test.com', body)

    def test_open_clears_test_mode_on_form_put(self):
        response, data = self.put('/api/v1/forms/{}'.format(self.app_form_id),
                                  {'is_open': True, 'test_mode': True})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(data['is_open'])
        self.assertFalse(data['test_mode'])
        self.assertFalse(db.session.query(Form).get(self.app_form_id).test_mode)

    def test_open_clears_test_mode_on_structure_put(self):
        response, data = self.put('/api/v1/forms/{}/structure'.format(self.app_form_id),
                                  {'is_open': True, 'test_mode': True})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(db.session.query(Form).get(self.app_form_id).test_mode)

    def test_opening_an_existing_testing_form_clears_test_mode(self):
        response, _ = self.put('/api/v1/forms/{}'.format(self.app_form_id), {'is_open': True})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(db.session.query(Form).get(self.app_form_id).test_mode)

    def test_set_testing_via_form_put_and_structure_put(self):
        self.set_state(self.app_form_id, is_open=False, test_mode=False)
        response, data = self.put('/api/v1/forms/{}'.format(self.app_form_id), {'test_mode': True})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(data['test_mode'])
        self.set_state(self.app_form_id, is_open=False, test_mode=False)
        self.put('/api/v1/forms/{}/structure'.format(self.app_form_id), {'test_mode': True})
        self.assertTrue(db.session.query(Form).get(self.app_form_id).test_mode)

    def test_form_create_accepts_test_mode(self):
        response, data = self._json('post', '/api/v1/forms?event_id={}'.format(self.event_id), 'admin@test.com',
                                    {'test_mode': True})
        self.assertEqual(response.status_code, 201)
        self.assertTrue(db.session.query(Form).get(data['id']).test_mode)

        response, data = self._json('post', '/api/v1/forms?event_id={}'.format(self.event_id), 'admin@test.com',
                                    {'test_mode': True, 'is_open': True})
        self.assertEqual(response.status_code, 201)
        form = db.session.query(Form).get(data['id'])
        self.assertTrue(form.is_open)
        self.assertFalse(form.test_mode)

    def test_form_config_returns_test_mode(self):
        response, data = self._json('get', '/api/v1/form-config?event_id={}'.format(self.event_id), 'admin@test.com')
        self.assertEqual(response.status_code, 200, data)
        self.assertTrue(data['application']['test_mode'])

    def test_summary_returns_test_mode_and_response_is_test(self):
        response, data = self._json('get', '/api/v1/forms?event_id={}'.format(self.event_id), 'admin@test.com')
        self.assertEqual(response.status_code, 200)
        by_id = {f['id']: f for f in data}
        self.assertTrue(by_id[self.app_form_id]['test_mode'])
        self.assertFalse(by_id[self.review_form_id]['test_mode'])

        self.create(self.app_form_id, 'tester@test.com', self.app_answers())
        response, data = self._json('get', '/api/v1/forms/{}/responses/admin?event_id={}'.format(
            self.app_form_id, self.event_id), 'admin@test.com')
        self.assertEqual(response.status_code, 200)
        self.assertTrue(data['responses'][0]['is_test'])


class TestModeJournalEmailTest(TestModeTestCase):

    def admin_copies(self):
        return db.session.query(OutboxMessage).filter_by(
            channel='email', subject='application-submitted').count()

    def test_journal_admin_copy_skipped_for_test_submission(self):
        event = db.session.query(Event).filter_by(id=self.event_id).first()
        event.event_type = EventType.JOURNAL
        db.session.commit()

        _, data = self.create(self.app_form_id, 'tester@test.com', self.app_answers())
        self.submit(self.app_form_id, data['id'], 'tester@test.com')
        # Only the tester's own confirmation, no copy for the event admin
        self.assertEqual(self.admin_copies(), 1)

    def test_journal_admin_copy_sent_for_real_submission(self):
        event = db.session.query(Event).filter_by(id=self.event_id).first()
        event.event_type = EventType.JOURNAL
        db.session.commit()
        self.set_state(self.app_form_id, is_open=True, test_mode=False)

        _, data = self.create(self.app_form_id, 'plain@test.com', self.app_answers())
        self.submit(self.app_form_id, data['id'], 'plain@test.com')
        self.assertEqual(self.admin_copies(), 2)

    def test_test_submission_still_emails_the_tester(self):
        _, data = self.create(self.app_form_id, 'tester@test.com', self.app_answers())
        self.submit(self.app_form_id, data['id'], 'tester@test.com')
        self.assertEqual(self.admin_copies(), 1)
