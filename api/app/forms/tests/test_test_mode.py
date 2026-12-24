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


class TestResponseExclusionTestCase(TestModeTestCase):
    """One real and one test response per form, plus a real and a test review
    of the real application."""

    def setUp(self):
        super().setUp()
        self.set_state(self.app_form_id, is_open=True, test_mode=False)
        answers = {self.identifier_q_id: 'x'}
        self.real_app_id = self._response(self.app_form_id, self.applicant_id, answers, submitted=True)
        self.test_app_id = self._response(self.app_form_id, self.tester_id, answers, submitted=True)
        self.mark_test(self.test_app_id)
        score = {self.score_q_id: '4'}
        self.real_review_id = self._response(self.review_form_id, self.reviewer_id, score,
                                             submitted=True, linked_response_id=self.real_app_id)
        self.test_review_id = self._response(self.review_form_id, self.tester_id, {self.score_q_id: '10'},
                                             submitted=True, linked_response_id=self.real_app_id)
        self.mark_test(self.test_review_id)

    def mark_test(self, response_id):
        db.session.query(FormResponse).filter_by(id=response_id).update({'is_test': True})
        db.session.commit()


class TestExcludedFromStatsTest(TestResponseExclusionTestCase):

    def test_application_stats_count_real_only(self):
        from app.forms.stats import application_stats
        app_form = db.session.query(Form).get(self.app_form_id)
        stats = application_stats(app_form)
        self.assertEqual(stats['total'], 1)
        self.assertEqual(stats['submitted'], 1)

    def test_review_stats_count_real_reviews_only(self):
        from app.forms.stats import count_unallocated_reviews, review_stats
        review_form = db.session.query(Form).get(self.review_form_id)
        stats = review_stats(review_form)
        self.assertEqual(stats['completed'], 1)
        # Two reviews are required and only the real one counts as allocated.
        self.assertEqual(count_unallocated_reviews(review_form), 1)
        self.assertEqual(stats['unallocated'], 1)

    def test_registration_stats_count_real_only(self):
        from app.forms.stats import registration_stats
        self._response(self.reg_form_id, self.applicant_id, {self.diet_q_id: 'x'}, submitted=True)
        test_reg = self._response(self.reg_form_id, self.tester_id, {self.diet_q_id: 'x'}, submitted=True)
        self.mark_test(test_reg)
        reg_form = db.session.query(Form).get(self.reg_form_id)
        self.assertEqual(registration_stats(self.event_id, reg_form)['registrations'], 1)

    def test_review_dashboard_uses_real_reviews_only(self):
        from app.forms.review_dashboard import ReviewDashboard
        review_form = db.session.query(Form).get(self.review_form_id)
        dashboard = ReviewDashboard(review_form, 'en')
        self.assertEqual(len(dashboard.review_rows), 1)
        self.assertEqual(dashboard.summary()['applications'], 1)
        self.assertEqual(dashboard.summary()['reviews_submitted'], 1)
        row = dashboard.application_rows[0]
        self.assertEqual(row['application_response_id'], self.real_app_id)
        self.assertEqual(row['reviews_submitted'], 1)
        self.assertEqual(row['average_total'], 8.0)

    def test_review_assignment_summary_ignores_test_reviews(self):
        response, data = self._json(
            'get', '/api/v1/forms/{}/review-summary?event_id={}'.format(self.review_form_id, self.event_id),
            'admin@test.com')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(data['reviews_unallocated'], 1)

    def test_review_assignment_list_counts_real_reviews_only(self):
        response, data = self._json(
            'get', '/api/v1/forms/{}/review-assignments?event_id={}'.format(self.review_form_id, self.event_id),
            'admin@test.com')
        self.assertEqual(response.status_code, 200)
        by_id = {r['reviewer_user_id']: r for r in data}
        self.assertEqual(by_id[self.reviewer_id]['reviews_allocated'], 1)
        self.assertNotIn(self.tester_id, by_id)

    def test_bulk_assignment_skips_test_applications_and_test_reviews(self):
        # The tester's own test review no longer blocks assigning the real
        # application, and the test application is never a candidate.
        response, data = self._json(
            'post', '/api/v1/forms/{}/review-assignments?event_id={}'.format(self.review_form_id, self.event_id),
            'admin@test.com', {'reviewer_user_email': 'tester@test.com', 'num_reviews': 5,
                               'event_id': self.event_id})
        self.assertEqual(response.status_code, 201)
        linked = {r.linked_response_id for r in db.session.query(FormResponse).filter_by(
            form_id=self.review_form_id, user_id=self.tester_id, is_test=False)}
        self.assertEqual(linked, {self.real_app_id})

    def test_responses_stats_endpoint(self):
        response, data = self._json(
            'get', '/api/v1/forms/{}/responses/stats?event_id={}'.format(self.app_form_id, self.event_id),
            'admin@test.com')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(data['total'], 1)
        self.assertEqual(data['submitted'], 1)
        self.assertEqual(data['test'], 1)

    def test_responses_summary_counts_real_only(self):
        response, data = self._json('get', '/api/v1/form-responses-summary?event_id={}'.format(self.event_id),
                                    'admin@test.com')
        self.assertEqual(response.status_code, 200)
        form = next(f for f in data['forms'] if f['id'] == self.app_form_id)
        self.assertEqual(form['response_count'], 1)
        self.assertEqual(form['submitted_count'], 1)


class TestExcludedFromListsTest(TestResponseExclusionTestCase):

    def test_offer_candidates_exclude_test_applicants(self):
        response, data = self._json('get', '/api/v1/offerCandidates?event_id={}'.format(self.event_id),
                                    'admin@test.com')
        self.assertEqual(response.status_code, 200)
        self.assertEqual([c['user_id'] for c in data['candidates']], [self.applicant_id])

    def test_unsubmitted_reminder_ignores_test_response(self):
        from app.users.repository import UserRepository
        self.mark_test(self._response(self.app_form_id, self.plain_id, {self.identifier_q_id: 'x'}))
        real_draft = self._response(self.app_form_id, self.applicant2_id, {self.identifier_q_id: 'x'})
        users = UserRepository.get_all_with_unsubmitted_response_for(self.event_id)
        self.assertEqual([u.id for u in users], [self.applicant2_id])
        self.assertTrue(real_draft)

    def test_document_recipients_exclude_test_respondents(self):
        from app.documents.recipients import resolve_recipient_user_ids
        event = db.session.query(Event).get(self.event_id)
        selection = {'type': 'form_submitted', 'form_id': self.app_form_id}
        self.assertEqual(resolve_recipient_user_ids(event, selection), [self.applicant_id])

    def test_document_eligibility_ignores_test_submissions(self):
        from app.documents.eligibility import build_eligibility_context
        tester_ctx = build_eligibility_context(self.tester_id, self.event_id)
        real_ctx = build_eligibility_context(self.applicant_id, self.event_id)
        self.assertNotIn(self.app_form_id, tester_ctx.submitted_form_ids)
        self.assertIn(self.app_form_id, real_ctx.submitted_form_ids)


class TestAdminListAndExportTest(TestResponseExclusionTestCase):

    def list(self, query=''):
        response, data = self._json(
            'get', '/api/v1/forms/{}/responses/admin?event_id={}{}'.format(self.app_form_id, self.event_id, query),
            'admin@test.com')
        self.assertEqual(response.status_code, 200)
        return data['responses']

    def test_list_includes_both_with_is_test(self):
        rows = {r['id']: r['is_test'] for r in self.list()}
        self.assertEqual(rows, {self.real_app_id: False, self.test_app_id: True})

    def test_list_filters_on_is_test(self):
        self.assertEqual([r['id'] for r in self.list('&is_test=true')], [self.test_app_id])
        self.assertEqual([r['id'] for r in self.list('&is_test=false')], [self.real_app_id])

    def export_rows(self, query=''):
        import csv
        import io
        headers = self.get_auth_header_for('admin@test.com')
        response = self.app.get('/api/v1/forms/{}/responses/export?event_id={}{}'.format(
            self.app_form_id, self.event_id, query), headers=headers)
        self.assertEqual(response.status_code, 200)
        return list(csv.reader(io.StringIO(response.data.decode())))

    def test_export_excludes_test_by_default(self):
        rows = self.export_rows()
        self.assertEqual(len(rows), 2)
        self.assertNotIn('Is Test', rows[0])

    def test_export_include_test_adds_column(self):
        rows = self.export_rows('&include_test=true')
        self.assertEqual(len(rows), 3)
        column = rows[0].index('Is Test')
        self.assertEqual(sorted(r[column] for r in rows[1:]), ['No', 'Yes'])


class TestTestResponseCountTest(TestResponseExclusionTestCase):

    def test_admin_serialisers_return_test_response_count(self):
        _, forms = self._json('get', '/api/v1/forms?event_id={}'.format(self.event_id), 'admin@test.com')
        counts = {f['id']: f['test_response_count'] for f in forms}
        self.assertEqual(counts[self.app_form_id], 1)
        self.assertEqual(counts[self.review_form_id], 1)
        self.assertEqual(counts[self.reg_form_id], 0)
        _, config = self._json('get', '/api/v1/form-config?event_id={}'.format(self.event_id), 'admin@test.com')
        self.assertEqual(config['application']['test_response_count'], 1)

    def test_form_config_counts_exclude_test_responses(self):
        _, config = self._json('get', '/api/v1/form-config?event_id={}'.format(self.event_id), 'admin@test.com')
        real_apps = db.session.query(FormResponse).filter_by(
            form_id=self.app_form_id, is_submitted=True, is_test=False).count()
        self.assertEqual(config['application']['response_count'], real_apps)
        stage = next(s for s in config['review']['stages'] if s['form_id'] == self.review_form_id)
        real_reviews = db.session.query(FormResponse).filter_by(form_id=self.review_form_id, is_test=False)
        self.assertEqual(stage['total_count'], real_reviews.count())
        self.assertEqual(stage['completed_count'], real_reviews.filter_by(is_submitted=True).count())
        self.assertLess(stage['total_count'], db.session.query(FormResponse).filter_by(
            form_id=self.review_form_id).count())

    def test_structure_returns_count_to_admins_only(self):
        _, admin_data = self.structure(self.app_form_id, 'admin@test.com')
        self.assertEqual(admin_data['test_response_count'], 1)
        _, applicant_data = self.structure(self.app_form_id, 'applicant@test.com')
        self.assertNotIn('test_response_count', applicant_data)

    def test_form_updates_return_test_response_count(self):
        for url in ('/api/v1/forms/{}', '/api/v1/forms/{}/structure'):
            _, data = self._json('put', url.format(self.app_form_id),
                                 'admin@test.com', {'is_open': True})
            self.assertEqual(data['test_response_count'], 1, url)


class TestReviewAssignmentTest(TestModeTestCase):
    """The review form is in Testing; one real and one test application."""

    def setUp(self):
        super().setUp()
        self.set_state(self.app_form_id, is_open=True, test_mode=False)
        self.set_state(self.review_form_id, is_open=False, test_mode=True)
        self.real_app_id = self._application(self.applicant_id)
        self.test_app_id = self._application(self.plain_id)
        db.session.query(FormResponse).filter_by(id=self.test_app_id).update({'is_test': True})
        db.session.commit()

    def set_required(self, count):
        form = db.session.query(Form).get(self.review_form_id)
        form.settings = {**(form.settings or {}), 'num_reviews_required': count}
        db.session.commit()

    def bulk(self, email, num=5, test=False):
        body = {'reviewer_user_email': email, 'num_reviews': num, 'test': test}
        return self._json(
            'post', '/api/v1/forms/{}/review-assignments?event_id={}'.format(self.review_form_id, self.event_id),
            'admin@test.com', body)

    def reviews_url(self, app_id):
        return '/api/v1/forms/{}/responses/{}/reviews?event_id={}'.format(self.app_form_id, app_id, self.event_id)

    def assign(self, app_id, email, test=False):
        return self._json('post', self.reviews_url(app_id), 'admin@test.com',
                          {'reviewer_email': email, 'test': test})

    def remove(self, app_id, user_id, is_test=False):
        return self._json('delete', self.reviews_url(app_id), 'admin@test.com',
                          {'reviewer_user_id': user_id, 'is_test': is_test})

    def reviews_of(self, user_id, is_test):
        return {r.linked_response_id for r in db.session.query(FormResponse).filter_by(
            form_id=self.review_form_id, user_id=user_id, is_test=is_test)}

    def test_non_test_assignment_never_assigns_test_application(self):
        response, data = self.bulk('reviewer@test.com')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(data['reviews_assigned'], 1)
        self.assertEqual(self.reviews_of(self.reviewer_id, False), {self.real_app_id})

    def test_test_review_does_not_use_up_a_real_slot(self):
        self.set_required(1)
        self.assertEqual(self.bulk('tester@test.com', test=True)[0].status_code, 201)
        response, data = self.bulk('reviewer@test.com')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(data['reviews_assigned'], 1)
        self.assertEqual(self.reviews_of(self.reviewer_id, False), {self.real_app_id})

    def test_real_review_after_test_review_by_same_reviewer(self):
        self.assertEqual(self.bulk('tester@test.com', test=True)[0].status_code, 201)
        response, data = self.bulk('tester@test.com')
        self.assertEqual(data['reviews_assigned'], 1)
        self.assertEqual(self.reviews_of(self.tester_id, False), {self.real_app_id})

        response, data = self.assign(self.real_app_id, 'admin@test.com', test=True)
        self.assertEqual(response.status_code, 201)
        response, data = self.assign(self.real_app_id, 'admin@test.com')
        self.assertEqual(response.status_code, 201)
        self.assertFalse(data['is_test'])

    def test_bulk_test_assignment_draws_real_and_test_applications(self):
        response, data = self.bulk('tester@test.com', test=True)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(data['reviews_assigned'], 2)
        self.assertEqual(self.reviews_of(self.tester_id, True), {self.real_app_id, self.test_app_id})
        self.assertEqual(len(self._emails('reviews-assigned')), 1)
        # Nothing left that this tester hasn't reviewed
        self.assertEqual(self.bulk('tester@test.com', test=True)[1]['reviews_assigned'], 0)

    def test_bulk_test_assignment_with_only_real_applications(self):
        db.session.delete(db.session.query(FormResponse).get(self.test_app_id))
        db.session.commit()
        response, data = self.bulk('tester@test.com', test=True)
        self.assertEqual(data['reviews_assigned'], 1)
        self.assertEqual(self.reviews_of(self.tester_id, True), {self.real_app_id})

    def test_bulk_test_assignment_skips_own_application(self):
        own = self._application(self.tester_id)
        db.session.query(FormResponse).filter_by(id=own).update({'is_test': True})
        db.session.commit()
        self.bulk('tester@test.com', test=True)
        self.assertNotIn(own, self.reviews_of(self.tester_id, True))

    def test_test_assignment_to_non_tester_is_400(self):
        response, data = self.bulk('reviewer@test.com', test=True)
        self.assertEqual(response.status_code, 400)
        self.assertIn('form-tester', data['message'])
        response, _ = self.assign(self.real_app_id, 'plain@test.com', test=True)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(db.session.query(FormResponse).filter_by(form_id=self.review_form_id).count(), 0)

    def test_test_assignment_while_review_form_open_is_400(self):
        self.set_state(self.review_form_id, is_open=True, test_mode=False)
        response, data = self.bulk('tester@test.com', test=True)
        self.assertEqual(response.status_code, 400)
        self.assertIn('Testing', data['message'])
        response, _ = self.assign(self.real_app_id, 'tester@test.com', test=True)
        self.assertEqual(response.status_code, 400)

    def test_two_testers_can_review_the_same_application(self):
        self.set_required(1)
        self.assertEqual(self.bulk('tester@test.com', test=True)[1]['reviews_assigned'], 2)
        self.assertEqual(self.bulk('admin@test.com', test=True)[1]['reviews_assigned'], 2)

    def test_per_application_assignment_flags_and_duplicates(self):
        response, data = self.assign(self.real_app_id, 'tester@test.com', test=True)
        self.assertEqual(response.status_code, 201)
        self.assertTrue(data['is_test'])
        response, _ = self.assign(self.real_app_id, 'tester@test.com', test=True)
        self.assertEqual(response.status_code, 400)

        response, data = self._json('get', self.reviews_url(self.real_app_id), 'admin@test.com')
        self.assertEqual([r['is_test'] for r in data], [True])

    def test_tester_submits_test_review_and_non_test_reviewer_cannot(self):
        _, data = self.assign(self.real_app_id, 'tester@test.com', test=True)
        test_review_id = data['review_response_id']
        # A real reviewer assigned while the form was Open is shut out in Testing
        real_review_id = self._response(self.review_form_id, self.reviewer_id, linked_response_id=self.real_app_id)
        answers = [{'question_id': self.score_q_id, 'value': '5'}]

        response, _ = self.edit(self.review_form_id, test_review_id, 'tester@test.com', answers)
        self.assertEqual(response.status_code, 200)
        response, data = self.submit(self.review_form_id, test_review_id, 'tester@test.com')
        self.assertEqual(response.status_code, 200)
        self.assertTrue(data['is_submitted'])
        self.assertTrue(data['is_test'])

        response, _ = self.edit(self.review_form_id, real_review_id, 'reviewer@test.com', answers)
        self.assertEqual(response.status_code, 403)
        response, _ = self.submit(self.review_form_id, real_review_id, 'reviewer@test.com')
        self.assertEqual(response.status_code, 403)

    def test_remove_submitted_test_review_but_not_submitted_real_review(self):
        test_review = self._response(self.review_form_id, self.tester_id, {self.score_q_id: '3'},
                                     submitted=True, linked_response_id=self.real_app_id)
        db.session.query(FormResponse).filter_by(id=test_review).update({'is_test': True})
        self._response(self.review_form_id, self.reviewer_id, {self.score_q_id: '3'},
                       submitted=True, linked_response_id=self.real_app_id)

        response, _ = self.remove(self.real_app_id, self.reviewer_id)
        self.assertEqual(response.status_code, 400)
        # Without is_test the tester's test review is not what is being removed
        response, _ = self.remove(self.real_app_id, self.tester_id)
        self.assertEqual(response.status_code, 404)
        response, _ = self.remove(self.real_app_id, self.tester_id, is_test=True)
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(db.session.query(FormResponse).get(test_review))

    def test_reviewer_endpoints_return_test_flags(self):
        _, data = self.assign(self.real_app_id, 'tester@test.com', test=True)
        review_id = data['review_response_id']
        self.assign(self.test_app_id, 'tester@test.com', test=False)

        response, data = self._json('get', '/api/v1/reviews/assigned?event_id={}'.format(self.event_id),
                                    'tester@test.com')
        self.assertEqual(response.status_code, 200)
        self.assertTrue(data['test_access'])
        self.assertEqual({a['review_response_id']: a['is_test'] for a in data['assignments']}[review_id], True)

        response, data = self._json(
            'get', '/api/v1/reviews/assigned/{}?event_id={}'.format(review_id, self.event_id), 'tester@test.com')
        self.assertEqual(response.status_code, 200)
        self.assertTrue(data['test_access'])
        self.assertTrue(data['review_response']['is_test'])

        self.edit(self.review_form_id, review_id, 'tester@test.com', [{'question_id': self.score_q_id, 'value': '5'}])
        self.submit(self.review_form_id, review_id, 'tester@test.com')
        response, data = self._json('get', '/api/v1/reviews/history?event_id={}'.format(self.event_id),
                                    'tester@test.com')
        self.assertEqual([r['is_test'] for r in data['reviews']], [True])

        self.set_state(self.review_form_id, is_open=True, test_mode=False)
        _, data = self._json('get', '/api/v1/reviews/assigned?event_id={}'.format(self.event_id), 'tester@test.com')
        self.assertFalse(data['test_access'])


class TestDeleteTestResponsesTest(TestResponseExclusionTestCase):

    def setUp(self):
        super().setUp()
        self.test_review_of_test_app_id = self._response(
            self.review_form_id, self.tester_id, {self.score_q_id: '1'},
            submitted=True, linked_response_id=self.test_app_id)
        self.mark_test(self.test_review_of_test_app_id)
        self.real_review_of_test_app_id = self._response(
            self.review_form_id, self.reviewer_id, {self.score_q_id: '1'},
            submitted=True, linked_response_id=self.test_app_id)
        self.real_reg_id = self._response(self.reg_form_id, self.applicant_id, {self.diet_q_id: 'x'},
                                          linked_response_id=self.test_app_id)
        self.add_email_template('form-response-deleted', subject='form-response-deleted')

    def delete_bulk(self, form_id, email='admin@test.com', event_id=None):
        return self._json('delete', '/api/v1/forms/{}/test-responses?event_id={}'.format(
            form_id, event_id or self.event_id), email)

    def exists(self, response_id):
        return db.session.query(FormResponse).get(response_id) is not None

    def test_bulk_delete_application_form(self):
        response, data = self.delete_bulk(self.app_form_id)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(data, {'deleted': 1})
        self.assertFalse(self.exists(self.test_app_id))
        self.assertFalse(self.exists(self.test_review_of_test_app_id))
        self.assertFalse(self.exists(self.real_review_of_test_app_id))
        self.assertTrue(self.exists(self.real_app_id))
        self.assertTrue(self.exists(self.real_review_id))
        self.assertTrue(self.exists(self.test_review_id))
        self.assertTrue(self.exists(self.real_reg_id))
        self.assertIsNone(db.session.query(FormResponse).get(self.real_reg_id).linked_response_id)
        self.assertEqual(self._emails('form-response-deleted'), [])

    def test_bulk_delete_review_form_keeps_applications_and_real_reviews(self):
        response, data = self.delete_bulk(self.review_form_id)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(data, {'deleted': 2})
        self.assertFalse(self.exists(self.test_review_id))
        self.assertFalse(self.exists(self.test_review_of_test_app_id))
        for kept in (self.real_app_id, self.test_app_id, self.real_review_id, self.real_review_of_test_app_id):
            self.assertTrue(self.exists(kept))
        self.assertEqual(self._emails('form-response-deleted'), [])

    def test_bulk_delete_with_nothing_to_delete(self):
        response, data = self.delete_bulk(self.reg_form_id)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(data, {'deleted': 0})

    def test_bulk_delete_forbidden_for_non_admins_and_other_events(self):
        other_event = self.add_event(key='OTHER')
        other_admin = self.add_user('otheradmin@test.com', 'Other', 'Admin')
        self.add_event_role('admin', other_admin.id, other_event.id)
        other_event_id = other_event.id
        for email in ('tester@test.com', 'viewer@test.com', 'reviewer@test.com', 'plain@test.com'):
            response, _ = self.delete_bulk(self.app_form_id, email)
            self.assertEqual(response.status_code, 403, email)
        response, _ = self.delete_bulk(self.app_form_id, 'otheradmin@test.com')
        self.assertEqual(response.status_code, 403)
        response, _ = self.delete_bulk(self.app_form_id, 'otheradmin@test.com', event_id=other_event_id)
        self.assertEqual(response.status_code, 403)
        self.assertTrue(self.exists(self.test_app_id))

    def single_delete(self, form_id, response_id):
        return self._json('delete', '/api/v1/forms/{}/responses/{}/admin?event_id={}'.format(
            form_id, response_id, self.event_id), 'admin@test.com')

    def test_single_delete_of_test_response_sends_no_email(self):
        response, data = self.single_delete(self.app_form_id, self.test_app_id)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(data, {'email_sent': False, 'is_test': True})
        self.assertFalse(self.exists(self.test_app_id))
        self.assertFalse(self.exists(self.test_review_of_test_app_id))
        self.assertEqual(self._emails('form-response-deleted'), [])

    def test_single_delete_of_real_response_still_sends_email(self):
        response, data = self.single_delete(self.app_form_id, self.real_app_id)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(data['email_sent'])
        self.assertEqual(len(self._emails('form-response-deleted')), 1)

    def test_single_delete_of_test_review_allowed_and_real_review_refused(self):
        response, _ = self.single_delete(self.review_form_id, self.test_review_id)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(self.exists(self.test_review_id))
        response, _ = self.single_delete(self.review_form_id, self.real_review_id)
        self.assertEqual(response.status_code, 400)
        self.assertTrue(self.exists(self.real_review_id))
        self.assertEqual(self._emails('form-response-deleted'), [])
