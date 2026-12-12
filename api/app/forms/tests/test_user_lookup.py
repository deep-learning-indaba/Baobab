"""Tests for the user-lookup question endpoint."""
import json
from datetime import datetime, timedelta
from unittest.mock import patch

from app import db
from app.forms.models import (
    Form, FormSection, FormSectionTranslation,
    FormQuestion, FormQuestionTranslation, UserLookupAttempt,
)
from app.invitedGuest.models import InvitedGuest
from app.utils.testing import ApiTestCase


class UserLookupApiTest(ApiTestCase):

    def setUp(self):
        super().setUp()
        # Ids are plain integers: ORM instances detach once a request is made.
        self.event_id = self.add_event(key='LOOKUP2025', uses_new_forms=True).id
        self.admin_id = self.add_user('admin@example.com', 'Event', 'Admin', password='pw').id
        self.add_event_role('admin', self.admin_id, self.event_id)
        self.caller_id = self.add_user('caller@example.com', 'Caller', 'User', password='pw').id
        self.target_id = self.add_user('Ada@Example.com', 'Ada', 'Lovelace', password='pw').id

        self.caller_headers = self.get_auth_header_for('caller@example.com', 'pw')
        self.admin_headers = self.get_auth_header_for('admin@example.com', 'pw')

        self.form_id, self.question_id = self._make_form()

    def _make_form(self, question_type='user-lookup', **form_kwargs):
        form = Form(event_id=self.event_id, created_by_user_id=self.admin_id,
                    is_open=True, **form_kwargs)
        db.session.add(form)
        db.session.flush()
        section = FormSection(form_id=form.id, order=1)
        db.session.add(section)
        db.session.flush()
        db.session.add(FormSectionTranslation(
            form_section_id=section.id, language='en', name='Section'))
        question = FormQuestion(form_id=form.id, section_id=section.id, order=1,
                                question_type=question_type, is_required=False)
        db.session.add(question)
        db.session.flush()
        db.session.add(FormQuestionTranslation(
            form_question_id=question.id, language='en', headline='Who?'))
        db.session.commit()
        return form.id, question.id

    def _lookup(self, email, headers=None, form_id=None, question_id=None):
        return self.app.post(
            '/api/v1/forms/{}/questions/{}/user-lookup'.format(
                form_id or self.form_id, question_id or self.question_id),
            data=json.dumps({'email': email}), content_type='application/json',
            headers=headers or self.caller_headers)

    def _attempt_count(self):
        return db.session.query(UserLookupAttempt).filter_by(user_id=self.caller_id).count()

    def test_match_returns_only_id_and_names(self):
        response = self._lookup('ada@example.com')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(json.loads(response.data), {
            'user_id': self.target_id, 'firstname': 'Ada', 'lastname': 'Lovelace'})

    def test_case_and_whitespace_insensitive(self):
        response = self._lookup('  ADA@example.COM  ')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(json.loads(response.data)['user_id'], self.target_id)

    def test_partial_email_not_found(self):
        response = self._lookup('ada@example.co')
        self.assertEqual(response.status_code, 404)
        response = self._lookup('ada@example')
        self.assertEqual(response.status_code, 400)

    def test_non_matching_accounts_get_identical_404(self):
        deleted = self.add_user('deleted@example.com', password='pw')
        deleted.delete()
        inactive = self.add_user('inactive@example.com', password='pw')
        inactive.deactivate()
        unverified = self.add_user('unverified@example.com', password='pw')
        unverified.verified_email = False
        org2 = self.add_organisation(name='Other Org', system_name='Other', domain='org')
        self.add_user('other@example.com', password='pw', organisation_id=org2.id)
        db.session.commit()

        bodies = set()
        for email in ('deleted@example.com', 'inactive@example.com', 'unverified@example.com',
                      'other@example.com', 'nobody@example.com'):
            response = self._lookup(email)
            self.assertEqual(response.status_code, 404, email)
            bodies.add(response.data)
        self.assertEqual(len(bodies), 1)
        self.assertEqual(json.loads(bodies.pop()), {'error': 'user_not_found'})

    def test_self_lookup_rejected(self):
        response = self._lookup('Caller@Example.com')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(json.loads(response.data), {'error': 'self_not_allowed'})

    def test_invalid_email_rejected_without_attempt(self):
        for email in ('', 'not-an-email', 'a' * 250 + '@example.com'):
            response = self._lookup(email)
            self.assertEqual(response.status_code, 400)
            self.assertEqual(json.loads(response.data), {'error': 'invalid_email'})
        self.assertEqual(self._attempt_count(), 0)

    def test_question_must_be_active_user_lookup_of_this_form(self):
        _, text_question_id = self._make_form(question_type='short-text')
        self.assertEqual(
            self._lookup('ada@example.com', question_id=text_question_id,
                         form_id=self.form_id).status_code, 404)

        other_form_id, other_question_id = self._make_form()
        self.assertEqual(
            self._lookup('ada@example.com', form_id=self.form_id,
                         question_id=other_question_id).status_code, 404)
        self.assertEqual(
            self._lookup('ada@example.com', form_id=other_form_id,
                         question_id=other_question_id).status_code, 200)

        question = db.session.query(FormQuestion).get(self.question_id)
        question.is_active = False
        db.session.commit()
        self.assertEqual(self._lookup('ada@example.com').status_code, 404)

    def test_unknown_form_404(self):
        self.assertEqual(self._lookup('ada@example.com', form_id=99999).status_code, 404)

    def test_unauthenticated_rejected(self):
        response = self.app.post(
            '/api/v1/forms/{}/questions/{}/user-lookup'.format(self.form_id, self.question_id),
            data=json.dumps({'email': 'ada@example.com'}), content_type='application/json')
        self.assertIn(response.status_code, (401, 403))

    def test_closed_form_matches_response_endpoint_error(self):
        form = db.session.query(Form).get(self.form_id)
        form.is_open = False
        db.session.commit()
        response = self._lookup('ada@example.com')
        expected = self.app.post(
            '/api/v1/forms/{}/responses'.format(self.form_id),
            data=json.dumps({'answers': []}), content_type='application/json',
            headers=self.caller_headers)
        self.assertEqual(response.status_code, expected.status_code)
        self.assertEqual(json.loads(response.data), json.loads(expected.data))

    def test_event_admin_can_look_up_on_closed_form(self):
        form = db.session.query(Form).get(self.form_id)
        form.is_open = False
        db.session.commit()
        response = self._lookup('ada@example.com', headers=self.admin_headers)
        self.assertEqual(response.status_code, 200)

    def test_form_not_visible_to_caller(self):
        form = db.session.query(Form).get(self.form_id)
        form.visibility_expression = {'tag': 'vip'}
        db.session.commit()
        response = self._lookup('ada@example.com')
        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            self._lookup('ada@example.com', headers=self.admin_headers).status_code, 200)

    def test_registration_ineligible_user_rejected(self):
        form_id, question_id = self._make_form(form_type='registration')
        response = self._lookup('ada@example.com', form_id=form_id, question_id=question_id)
        self.assertEqual(response.status_code, 403)

        db.session.add(InvitedGuest(self.event_id, self.caller_id, 'attendee'))
        db.session.commit()
        response = self._lookup('ada@example.com', form_id=form_id, question_id=question_id)
        self.assertEqual(response.status_code, 200)

    def test_rate_limit_and_attempt_rows(self):
        with patch('app.forms.user_lookup.USER_LOOKUP_LIMIT', 2):
            self.assertEqual(self._lookup('ada@example.com').status_code, 200)
            self.assertEqual(self._lookup('nobody@example.com').status_code, 404)
            self.assertEqual(self._attempt_count(), 2)
            response = self._lookup('ada@example.com')
            self.assertEqual(response.status_code, 429)
            self.assertEqual(json.loads(response.data)['error'], 'rate_limited')
            self.assertEqual(self._attempt_count(), 2)

    def test_old_attempts_outside_window_not_counted(self):
        with patch('app.forms.user_lookup.USER_LOOKUP_LIMIT', 1):
            old = UserLookupAttempt(self.caller_id)
            old.created_at = datetime.utcnow() - timedelta(hours=2)
            db.session.add(old)
            db.session.commit()
            self.assertEqual(self._lookup('ada@example.com').status_code, 200)
            self.assertEqual(self._lookup('ada@example.com').status_code, 429)

    def test_default_limit_is_60_per_hour(self):
        from app.forms import user_lookup
        self.assertEqual(user_lookup.USER_LOOKUP_LIMIT, 60)
        self.assertEqual(user_lookup.USER_LOOKUP_WINDOW_SECONDS, 3600)
