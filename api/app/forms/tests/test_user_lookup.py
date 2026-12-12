"""Tests for the user-lookup question endpoint."""
import json
from datetime import datetime, timedelta
from unittest.mock import patch

from app import db
from app.forms.models import (
    Form, FormSection, FormSectionTranslation,
    FormQuestion, FormQuestionTranslation, FormResponse, FormAnswer,
    UserLookupAttempt,
)
from app.invitedGuest.models import InvitedGuest
from app.users.models import AppUser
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


class UserLookupSaveTest(ApiTestCase):
    """Save normalisation (POST/PUT response) and submit validation."""

    def setUp(self):
        super().setUp()
        self.event_id = self.add_event(key='LOOKUPSAVE', uses_new_forms=True).id
        self.admin_id = self.add_user('admin@example.com', 'Event', 'Admin', password='pw').id
        self.add_event_role('admin', self.admin_id, self.event_id)
        self.caller_id = self.add_user('caller@example.com', 'Caller', 'User', password='pw').id
        self.ada_id = self.add_user('Ada@Example.com', 'Ada', 'Lovelace', password='pw').id
        self.alan_id = self.add_user('alan@example.com', 'Alan', 'Turing', password='pw').id
        self.headers = self.get_auth_header_for('caller@example.com', 'pw')
        self.form_id, self.question_id, self.text_question_id = self._make_form()

    def _make_form(self, is_required=False, settings=None):
        form = Form(event_id=self.event_id, created_by_user_id=self.admin_id,
                    is_open=True, allow_edits=True)
        db.session.add(form)
        db.session.flush()
        section = FormSection(form_id=form.id, order=1)
        db.session.add(section)
        db.session.flush()
        db.session.add(FormSectionTranslation(
            form_section_id=section.id, language='en', name='Section'))
        ids = []
        for order, (qtype, required, qsettings) in enumerate(
                [('user-lookup', is_required, settings), ('short-text', False, None)], start=1):
            question = FormQuestion(form_id=form.id, section_id=section.id, order=order,
                                    question_type=qtype, is_required=required,
                                    settings=qsettings)
            db.session.add(question)
            db.session.flush()
            db.session.add(FormQuestionTranslation(
                form_question_id=question.id, language='en', headline='Q%d' % order))
            ids.append(question.id)
        db.session.commit()
        return form.id, ids[0], ids[1]

    def _post(self, answers):
        return self.app.post(
            '/api/v1/forms/{}/response'.format(self.form_id),
            data=json.dumps({'language': 'en', 'answers': answers}),
            content_type='application/json', headers=self.headers)

    def _put(self, response_id, answers):
        return self.app.put(
            '/api/v1/forms/{}/response'.format(self.form_id),
            data=json.dumps({'response_id': response_id, 'answers': answers}),
            content_type='application/json', headers=self.headers)

    def _submit(self, response_id):
        return self.app.post(
            '/api/v1/forms/{}/responses/{}/submit'.format(self.form_id, response_id),
            data=json.dumps({}), content_type='application/json', headers=self.headers)

    def _lookup_answer(self, emails):
        return {'question_id': self.question_id,
                'value': json.dumps([{'email': e} for e in emails])}

    def _stored(self, response_id):
        answer = db.session.query(FormAnswer).filter_by(
            response_id=response_id, question_id=self.question_id).first()
        return json.loads(answer.value) if answer else None

    def _attempts(self):
        return db.session.query(UserLookupAttempt).filter_by(user_id=self.caller_id).count()

    def _create(self, emails):
        response = self._post([self._lookup_answer(emails)])
        self.assertEqual(response.status_code, 201)
        return json.loads(response.data)['id']

    def _error_of(self, response):
        return json.loads(response.data)['details'][0]['error']

    def test_post_stores_server_side_identity_not_client_values(self):
        raw = [{'email': 'ADA@example.com', 'user_id': 999, 'firstname': 'Fake'}]
        response = self._post([{'question_id': self.question_id, 'value': json.dumps(raw)}])
        self.assertEqual(response.status_code, 201)
        response_id = json.loads(response.data)['id']
        self.assertEqual(self._stored(response_id), [{
            'user_id': self.ada_id, 'email': 'Ada@Example.com',
            'firstname': 'Ada', 'lastname': 'Lovelace'}])

    def test_put_stores_server_side_identity(self):
        response_id = self._create([])
        raw = [{'email': ' alan@example.com ', 'user_id': 1, 'lastname': 'Fake'}]
        response = self._put(response_id, [
            {'question_id': self.question_id, 'value': json.dumps(raw)}])
        self.assertEqual(response.status_code, 200)
        stored = self._stored(response_id)
        self.assertEqual(stored[0]['user_id'], self.alan_id)
        self.assertEqual(stored[0]['lastname'], 'Turing')

    def test_empty_values_store_empty_list(self):
        for raw in ('', '[]'):
            response = self._post([{'question_id': self.question_id, 'value': raw}])
            self.assertEqual(response.status_code, 201)
            self.assertEqual(self._stored(json.loads(response.data)['id']), [])
            db.session.query(FormAnswer).delete()
            db.session.query(FormResponse).delete()
            db.session.commit()

    def test_unknown_email_returns_400_and_stores_nothing_on_post(self):
        response = self._post([
            self._lookup_answer(['nobody@example.com']),
            {'question_id': self.text_question_id, 'value': 'hello'}])
        self.assertEqual(response.status_code, 400)
        self.assertEqual(json.loads(response.data)['details'], [
            {'question_id': self.question_id, 'error': 'user_not_found'}])
        self.assertEqual(db.session.query(FormResponse).count(), 0)
        self.assertEqual(db.session.query(FormAnswer).count(), 0)

    def test_unknown_email_returns_400_and_stores_nothing_on_put(self):
        response_id = self._create(['ada@example.com'])
        response = self._put(response_id, [
            {'question_id': self.text_question_id, 'value': 'changed'},
            self._lookup_answer(['ada@example.com', 'nobody@example.com'])])
        self.assertEqual(response.status_code, 400)
        self.assertEqual([e['user_id'] for e in self._stored(response_id)], [self.ada_id])
        self.assertIsNone(db.session.query(FormAnswer).filter_by(
            response_id=response_id, question_id=self.text_question_id).first())

    def test_self_email_rejected(self):
        response = self._post([self._lookup_answer(['caller@example.com'])])
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self._error_of(response), 'self_not_allowed')

    def test_malformed_values_return_400_invalid_user(self):
        for raw in ('not json', '{"email": "ada@example.com"}', '[1]',
                    '[{"user_id": 3}]', '[{"email": 5}]'):
            response = self._post([{'question_id': self.question_id, 'value': raw}])
            self.assertEqual(response.status_code, 400, raw)
            self.assertEqual(self._error_of(response), 'invalid_user')

    def test_resave_unchanged_writes_no_attempts_and_new_email_writes_one(self):
        response_id = self._create(['ada@example.com'])
        self.assertEqual(self._attempts(), 1)
        self.assertEqual(self._put(response_id, [
            self._lookup_answer(['ADA@example.com'])]).status_code, 200)
        self.assertEqual(self._attempts(), 1)
        self.assertEqual(self._put(response_id, [
            self._lookup_answer(['ada@example.com', 'alan@example.com'])]).status_code, 200)
        self.assertEqual(self._attempts(), 2)
        self.assertEqual(len(self._stored(response_id)), 2)

    def test_rate_limited_only_when_save_has_new_emails(self):
        with patch('app.forms.user_lookup.USER_LOOKUP_LIMIT', 1):
            response_id = self._create(['ada@example.com'])
            unchanged = self._put(response_id, [self._lookup_answer(['ada@example.com'])])
            self.assertEqual(unchanged.status_code, 200)
            removal = self._put(response_id, [self._lookup_answer([])])
            self.assertEqual(removal.status_code, 200)
            blocked = self._put(response_id, [self._lookup_answer(['alan@example.com'])])
            self.assertEqual(blocked.status_code, 429)
            self.assertEqual(json.loads(blocked.data)['error'], 'rate_limited')
            self.assertEqual(self._attempts(), 1)
            self.assertEqual(self._stored(response_id), [])

    def test_one_save_cannot_resolve_more_emails_than_the_limit(self):
        with patch('app.forms.user_lookup.USER_LOOKUP_LIMIT', 1):
            blocked = self._post([self._lookup_answer(['ada@example.com', 'alan@example.com'])])
            self.assertEqual(blocked.status_code, 429)
            self.assertEqual(self._attempts(), 1)

    def test_duplicates_collapse_to_one_entry(self):
        response_id = self._create(['ada@example.com', 'ADA@example.com', ' ada@example.com'])
        self.assertEqual([e['user_id'] for e in self._stored(response_id)], [self.ada_id])
        self.assertEqual(self._attempts(), 1)

    def test_other_question_types_are_stored_unchanged(self):
        response = self._post([{'question_id': self.text_question_id,
                                'value': '[{"email": "x"}]'}])
        self.assertEqual(response.status_code, 201)
        answer = db.session.query(FormAnswer).filter_by(
            question_id=self.text_question_id).first()
        self.assertEqual(answer.value, '[{"email": "x"}]')

    def test_submit_fails_too_few_users(self):
        self.form_id, self.question_id, _ = self._make_form(
            settings={'min_users': 2, 'max_users': 3})
        response_id = self._create(['ada@example.com'])
        result = self._submit(response_id)
        self.assertEqual(result.status_code, 400)
        self.assertEqual(self._error_of(result), 'too_few_users')

    def test_submit_passes_within_bounds(self):
        self.form_id, self.question_id, _ = self._make_form(
            settings={'min_users': 2, 'max_users': 2})
        response_id = self._create(['ada@example.com', 'alan@example.com'])
        self.assertEqual(self._submit(response_id).status_code, 200)

    def test_submit_fails_too_many_when_max_lowered_after_save(self):
        response_id = self._create(['ada@example.com', 'alan@example.com'])
        question = db.session.query(FormQuestion).get(self.question_id)
        question.settings = {'max_users': 1}
        db.session.commit()
        result = self._submit(response_id)
        self.assertEqual(result.status_code, 400)
        self.assertEqual(self._error_of(result), 'too_many_users')

    def test_submit_optional_empty_passes(self):
        response_id = self._create([])
        self.assertEqual(self._submit(response_id).status_code, 200)

    def test_submit_required_empty_fails(self):
        self.form_id, self.question_id, _ = self._make_form(is_required=True)
        response_id = self._create([])
        result = self._submit(response_id)
        self.assertEqual(result.status_code, 400)
        self.assertEqual(self._error_of(result), 'required')

    def test_submit_fails_invalid_user_when_account_deleted_after_save(self):
        response_id = self._create(['ada@example.com'])
        db.session.query(AppUser).get(self.ada_id).delete()
        db.session.commit()
        result = self._submit(response_id)
        self.assertEqual(result.status_code, 400)
        self.assertEqual(self._error_of(result), 'invalid_user')

    def test_submit_fails_invalid_user_for_unparseable_value(self):
        response_id = self._create([])
        answer = db.session.query(FormAnswer).filter_by(
            response_id=response_id, question_id=self.question_id).first()
        answer.value = '[{"user_id": "x"}]'
        db.session.commit()
        self.assertEqual(self._error_of(self._submit(response_id)), 'invalid_user')


class UserLookupDisplayTest(ApiTestCase):
    """How stored user-lookup answers render in emails, review views and exports."""

    PEOPLE = [
        {'user_id': 1, 'email': 'ada@example.org', 'firstname': 'Ada', 'lastname': 'Lovelace'},
        {'user_id': 2, 'email': 'alan@example.org', 'firstname': 'Alan', 'lastname': 'Turing'},
    ]

    def setUp(self):
        super().setUp()
        self.event_id = self.add_event(key='LOOKUPDISP', uses_new_forms=True).id
        self.admin_id = self.add_user('admin@example.com', 'Event', 'Admin', password='pw').id
        self.add_event_role('admin', self.admin_id, self.event_id)
        self.applicant_id = self.add_user('applicant@example.com', 'App', 'Licant', password='pw').id
        self.admin_headers = self.get_auth_header_for('admin@example.com', 'pw')

        form = Form(event_id=self.event_id, created_by_user_id=self.admin_id, is_open=True)
        db.session.add(form)
        db.session.flush()
        section = FormSection(form_id=form.id, order=1)
        db.session.add(section)
        db.session.flush()
        db.session.add(FormSectionTranslation(
            form_section_id=section.id, language='en', name='Section'))
        question = FormQuestion(form_id=form.id, section_id=section.id, order=1,
                                question_type='user-lookup', is_required=False)
        db.session.add(question)
        db.session.flush()
        db.session.add(FormQuestionTranslation(
            form_question_id=question.id, language='en', headline='Collaborators'))
        db.session.commit()
        self.form_id = form.id
        self.question_id = question.id

    def _response(self, value):
        response = FormResponse(form_id=self.form_id, user_id=self.applicant_id)
        response.is_submitted = True
        db.session.add(response)
        db.session.flush()
        db.session.add(FormAnswer(
            response_id=response.id, question_id=self.question_id, value=value))
        db.session.commit()
        return response.id

    def _display(self, value):
        from app.forms.lifecycle import display_value
        question = db.session.query(FormQuestion).get(self.question_id)
        translation = db.session.query(FormQuestionTranslation).filter_by(
            form_question_id=self.question_id).first()
        return display_value(question, translation, value)

    def _export_cell(self):
        resp = self.app.get(
            '/api/v1/forms/{}/responses/export?event_id={}&format=csv'.format(
                self.form_id, self.event_id), headers=self.admin_headers)
        self.assertEqual(resp.status_code, 200)
        import csv
        import io
        rows = list(csv.reader(io.StringIO(resp.data.decode('utf-8'))))
        return dict(zip(rows[0], rows[1]))['Collaborators']

    def test_csv_export_joins_people_with_semicolons(self):
        self._response(json.dumps(self.PEOPLE))
        self.assertEqual(
            self._export_cell(),
            'Ada Lovelace <ada@example.org> ; Alan Turing <alan@example.org>')

    def test_csv_export_empty_list_is_blank(self):
        self._response('[]')
        self.assertEqual(self._export_cell(), '')

    def test_csv_export_malformed_value_is_raw(self):
        self._response('not json')
        self.assertEqual(self._export_cell(), 'not json')

    def test_answer_sections_list_people_one_per_line(self):
        from app.forms.lifecycle import answer_sections
        response = db.session.query(FormResponse).get(self._response(json.dumps(self.PEOPLE)))
        sections = answer_sections(response, 'en')
        self.assertEqual(
            sections[0]['answers'][0]['answer'],
            'Ada Lovelace <ada@example.org>\nAlan Turing <alan@example.org>')

    def test_review_serialiser_shows_name_and_email_lines(self):
        from app.forms.review_serializers import _review_answers
        response = db.session.query(FormResponse).get(self._response(json.dumps(self.PEOPLE)))
        answers = _review_answers(response, 'en')
        self.assertEqual(
            answers[0]['display_value'],
            'Ada Lovelace <ada@example.org>\nAlan Turing <alan@example.org>')

    def test_display_value_malformed_falls_back_to_raw(self):
        for raw in ('not json', '{"a": 1}', '["x"]'):
            self.assertEqual(self._display(raw), raw)

    def test_display_value_empty_list_is_blank(self):
        self.assertEqual(self._display('[]'), '')
