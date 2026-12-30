# -*- coding: utf-8 -*-

import json
from datetime import datetime, timedelta
from unittest import mock

from app import db
from app.announcements.models import Announcement
from app.attendance.models import Attendance, Checkin
from app.connections.models import Connection, ConnectionStatus
from app.discussion.models import (
    DiscussionMessage,
    DiscussionSpace,
    DiscussionSubscription,
    DiscussionThread,
)
from app.events.models import EventRole
from app.forms.models import Form, FormQuestion, FormResponse, FormSection, FormTranslation
from app.invitedGuest.models import InvitedGuest
from app.invoice.models import Invoice
from app.offer.models import Offer, OfferTag
from app.outbox.models import OutboxChannel, OutboxMessage, OutboxStatus
from app.outcome.models import Outcome, Status
from app.profiles.models import MemberProfile
from app.references.models import ReferenceRequest
from app.reviews.models import ReviewSection
from app.tags.models import Tag, TagTranslation
from app.users.models import AppUser, PasswordReset
from app.utils.testing import ApiTestCase


class TransactionAtomicityTest(ApiTestCase):

    def setUp(self):
        super().setUp()
        self.admin = self.add_user(
            email='admin@example.com',
            firstname='Admin',
            lastname='User',
            is_admin=True,
        )
        self.admin_id = self.admin.id
        self.user = self.add_user(
            email='member@example.com',
            firstname='Member',
            lastname='One',
        )
        self.user_id = self.user.id
        self.other = self.add_user(
            email='other@example.com',
            firstname='Member',
            lastname='Two',
        )
        self.other_id = self.other.id
        self.event = self.add_event(key='TXTEST2026')
        self.event_id = self.event.id
        self.add_event_role('admin', self.admin_id, self.event_id)

        self.admin_headers = self.get_auth_header_for('admin@example.com')
        self.user_headers = self.get_auth_header_for('member@example.com')
        self.other_headers = self.get_auth_header_for('other@example.com')

    def test_user_signup_rolls_back_when_email_queue_fails(self):
        payload = {
            'email': 'newsignup@example.com',
            'firstname': 'New',
            'lastname': 'User',
            'user_title': 'Dr',
            'password': 'password123',
            'policy_agreed': True,
            'language': 'en',
        }
        with mock.patch('app.users.api.queue_email', side_effect=RuntimeError('mail down')):
            with self.assertRaises(RuntimeError):
                self.app.post(
                    '/api/v1/user',
                    data=json.dumps(payload),
                    content_type='application/json',
                )
        self.assertIsNone(
            db.session.query(AppUser).filter_by(email='newsignup@example.com').first()
        )

    def test_password_reset_rolls_back_when_email_queue_fails(self):
        with mock.patch('app.users.api.queue_email', side_effect=RuntimeError('mail down')):
            with self.assertRaises(RuntimeError):
                self.app.post(
                    '/api/v1/password-reset/request',
                    data=json.dumps({'email': 'member@example.com'}),
                    content_type='application/json',
                )
        self.assertEqual(
            db.session.query(PasswordReset).filter_by(user_id=self.user_id).count(),
            0,
        )

    def test_tag_put_rolls_back_when_commit_fails(self):
        tag = self.add_tag(
            event_id=self.event_id,
            names={'en': 'Grant', 'fr': 'Bourse'},
            descriptions={'en': 'Grant desc', 'fr': 'Bourse desc'},
        )
        tag_id = tag.id
        payload = {
            'id': tag_id,
            'event_id': self.event_id,
            'tag_type': 'RESPONSE',
            'active': True,
            'name': {'en': 'Grant Updated'},
            'description': {'en': 'Grant desc updated'},
        }
        with mock.patch('app.tags.api.tag_repository.commit', side_effect=RuntimeError('commit failed')):
            with self.assertRaises(RuntimeError):
                self.app.put(
                    '/api/v1/tag',
                    data=json.dumps(payload),
                    content_type='application/json',
                    headers=self.admin_headers,
                )
        langs = {
            t.language
            for t in db.session.query(TagTranslation).filter_by(tag_id=tag_id).all()
        }
        self.assertEqual(langs, {'en', 'fr'})
        en_trans = db.session.query(TagTranslation).filter_by(tag_id=tag_id, language='en').first()
        self.assertEqual(en_trans.name, 'Grant')

    def test_outcome_post_rolls_back_when_email_queue_fails(self):
        prior = Outcome(self.event_id, self.user_id, Status.WAITLIST, self.admin_id)
        self.add_to_db(prior)
        prior_id = prior.id

        with mock.patch('app.outcome.api.queue_email', side_effect=RuntimeError('template broken')):
            response = self.app.post(
                '/api/v1/outcome',
                data=json.dumps({
                    'event_id': self.event_id,
                    'user_id': self.user_id,
                    'outcome': 'REJECTED',
                }),
                content_type='application/json',
                headers=self.admin_headers,
            )
        self.assertEqual(response.status_code, 500)
        outcomes = db.session.query(Outcome).filter_by(user_id=self.user_id, event_id=self.event_id).all()
        self.assertEqual(len(outcomes), 1)
        self.assertEqual(outcomes[0].id, prior_id)
        self.assertTrue(outcomes[0].latest)

    def test_offer_post_rolls_back_when_email_queue_fails(self):
        tag = self.add_tag(event_id=self.event_id, tag_type='GRANT')
        tag_id = tag.id
        now = datetime.utcnow()
        payload = {
            'event_id': self.event_id,
            'user_id': self.user_id,
            'offer_date': now.strftime('%Y-%m-%dT%H:%M:%S.%fZ'),
            'expiry_date': (now + timedelta(days=10)).strftime('%Y-%m-%dT%H:%M:%S.%fZ'),
            'payment_required': False,
            'grant_tags': [{'id': tag_id}],
            'note_tags': [],
        }
        with mock.patch('app.offer.api.queue_email', side_effect=RuntimeError('template broken')):
            with self.assertRaises(RuntimeError):
                self.app.post(
                    '/api/v1/offer',
                    data=json.dumps(payload),
                    content_type='application/json',
                    headers=self.admin_headers,
                )
        self.assertEqual(db.session.query(Offer).count(), 0)
        self.assertEqual(db.session.query(OfferTag).count(), 0)
        self.assertEqual(db.session.query(Outcome).count(), 0)

    def test_offer_put_paid_rolls_back_when_invoice_fails(self):
        fee = self.add_event_fee(self.event_id, self.admin_id, amount=150.00)
        fee_id = fee.id
        offer = self.add_offer(
            self.user_id,
            event_id=self.event_id,
            payment_required=True,
        )
        offer.event_fee_id = fee_id
        db.session.commit()
        offer_id = offer.id

        with mock.patch(
            'app.invoice.service.generator.from_invoice_model',
            side_effect=RuntimeError('invoice generator down'),
        ):
            response = self.app.put(
                '/api/v1/offer',
                data=json.dumps({
                    'offer_id': offer_id,
                    'candidate_response': True,
                    'grant_tags': [],
                }),
                content_type='application/json',
                headers=self.user_headers,
            )
        self.assertEqual(response.status_code, 500)
        reloaded = db.session.query(Offer).get(offer_id)
        self.assertIsNone(reloaded.candidate_response)
        self.assertEqual(db.session.query(Invoice).count(), 0)

    def test_invited_guest_create_user_rolls_back_when_email_fails(self):
        payload = {
            'event_id': self.event_id,
            'email': 'brandnewguest@example.com',
            'firstname': 'Brand',
            'lastname': 'Guest',
            'user_title': 'Prof',
            'policy_agreed': True,
            'language': 'en',
            'role': 'Speaker',
        }
        with mock.patch(
            'app.invitedGuest.responses.queue_email',
            side_effect=RuntimeError('template broken'),
        ):
            response = self.app.post(
                '/api/v1/invitedGuest/create',
                data=json.dumps(payload),
                content_type='application/json',
                headers=self.admin_headers,
            )
        self.assertEqual(response.status_code, 500)
        self.assertIsNone(
            db.session.query(AppUser).filter_by(email='brandnewguest@example.com').first()
        )
        self.assertEqual(db.session.query(InvitedGuest).count(), 0)

    def test_checkin_post_rolls_back_when_email_queue_fails(self):
        self.add_invited_guest(self.user_id, event_id=self.event_id)
        with mock.patch('app.attendance.api.queue_email', side_effect=RuntimeError('mail down')):
            with self.assertRaises(RuntimeError):
                self.app.post(
                    '/api/v1/checkin',
                    data=json.dumps({
                        'event_id': self.event_id,
                        'user_id': self.user_id,
                        'indemnity_signed': True,
                    }),
                    content_type='application/json',
                    headers=self.admin_headers,
                )
        self.assertEqual(
            db.session.query(Checkin).filter_by(event_id=self.event_id, user_id=self.user_id).count(),
            0,
        )
        self.assertEqual(
            db.session.query(Attendance).filter_by(event_id=self.event_id, user_id=self.user_id).count(),
            0,
        )

    def test_attendance_delete_rolls_back_when_save_fails(self):
        self.add_invited_guest(self.user_id, event_id=self.event_id)
        attendance = Attendance(self.event_id, self.user_id, self.admin_id)
        attendance.sign_indemnity()
        attendance.confirm()
        checkin = Checkin(
            event_id=self.event_id,
            user_id=self.user_id,
            checked_in_by_user_id=self.admin_id,
            method='manual',
            day=None,
        )
        db.session.add_all([attendance, checkin])
        db.session.commit()

        with mock.patch('app.attendance.api.attendance_repository.save', side_effect=RuntimeError('db error')):
            with self.assertRaises(RuntimeError):
                self.app.delete(
                    '/api/v1/attendance',
                    data=json.dumps({
                        'event_id': self.event_id,
                        'user_id': self.user_id,
                    }),
                    content_type='application/json',
                    headers=self.admin_headers,
                )
        self.assertEqual(
            db.session.query(Checkin).filter_by(event_id=self.event_id, user_id=self.user_id).count(),
            1,
        )
        reloaded = db.session.query(Attendance).filter_by(event_id=self.event_id, user_id=self.user_id).first()
        self.assertTrue(reloaded.confirmed)

    def test_profile_put_public_rejected_does_not_create_profile(self):
        response = self.app.put(
            '/api/v1/profile',
            data=json.dumps({'visibility': 'public', 'headline': 'Should Not Save'}),
            content_type='application/json',
            headers=self.user_headers,
        )
        self.assertEqual(response.status_code, 400)
        self.assertIsNone(
            db.session.query(MemberProfile).filter_by(user_id=self.user_id).first()
        )

    def test_profile_put_rolls_back_scalars_when_links_fail(self):
        with mock.patch(
            'app.profiles.api.profile_repository.set_links',
            side_effect=RuntimeError('link write failed'),
        ):
            with self.assertRaises(RuntimeError):
                self.app.put(
                    '/api/v1/profile',
                    data=json.dumps({
                        'headline': 'Partial Headline',
                        'links': {'website': 'https://example.com'},
                    }),
                    content_type='application/json',
                    headers=self.user_headers,
                )
        self.assertIsNone(
            db.session.query(MemberProfile).filter_by(user_id=self.user_id).first()
        )

    def test_announcement_post_rolls_back_when_enqueue_fails(self):
        payload = {
            'event_id': self.event_id,
            'translations': [{'language': 'en', 'title': 'Alert', 'body_markdown': 'Details'}],
            'target_audience': 'guest_list',
        }
        with mock.patch('app.announcements.api._enqueue', side_effect=RuntimeError('enqueue failed')):
            with self.assertRaises(RuntimeError):
                self.app.post(
                    '/api/v1/announcement',
                    data=json.dumps(payload),
                    content_type='application/json',
                    headers=self.admin_headers,
                )
        self.assertEqual(db.session.query(Announcement).count(), 0)

    def test_announcement_resend_commits_retry_when_audience_empty(self):
        ann = Announcement(
            event_id=self.event_id,
            created_by_user_id=self.admin_id,
            sent_at=datetime.utcnow(),
            expiry_at=None,
            critical=True,
            target_audience='checked_in',
            tag_id=None,
        )
        db.session.add(ann)
        db.session.flush()
        ann_id = ann.id

        msg = OutboxMessage(
            organisation_id=self.dummy_org_id,
            event_id=self.event_id,
            user_id=self.user_id,
            channel=OutboxChannel.EMAIL,
            recipient='member@example.com',
            subject='Alert',
            body_text='Body',
            sender_name='Org',
            sender_email='org@example.com',
            status=OutboxStatus.FAILED,
            attempts=3,
            source_type='announcement',
            source_id=ann_id,
            idempotency_key=f'announcement:{ann_id}:email:{self.user_id}',
        )
        db.session.add(msg)
        db.session.commit()
        msg_id = msg.id

        response = self.app.post(
            f'/api/v1/announcement/{ann_id}/resend',
            data=json.dumps({'event_id': self.event_id}),
            content_type='application/json',
            headers=self.admin_headers,
        )
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertEqual(data['retried_count'], 1)
        self.assertEqual(data['audience_count'], 0)

        reloaded = db.session.query(OutboxMessage).get(msg_id)
        self.assertEqual(reloaded.status, OutboxStatus.PENDING)
        self.assertEqual(reloaded.attempts, 0)

    def test_connection_accept_is_atomic(self):
        self.add_invited_guest(self.user_id, event_id=self.event_id)
        self.add_invited_guest(self.other_id, event_id=self.event_id)
        req = Connection(
            event_id=self.event_id,
            from_user_id=self.user_id,
            to_user_id=self.other_id,
            method='scan',
            status=ConnectionStatus.PENDING,
        )
        self.add_to_db(req)

        with mock.patch('app.connections.api.db.session.commit', side_effect=RuntimeError('commit failed')):
            with self.assertRaises(RuntimeError):
                self.app.post(
                    '/api/v1/connection/respond',
                    data=json.dumps({
                        'event_id': self.event_id,
                        'from_user_id': self.user_id,
                        'action': 'accept',
                    }),
                    content_type='application/json',
                    headers=self.other_headers,
                )
        forward = db.session.query(Connection).filter_by(
            event_id=self.event_id, from_user_id=self.user_id, to_user_id=self.other_id
        ).first()
        reverse = db.session.query(Connection).filter_by(
            event_id=self.event_id, from_user_id=self.other_id, to_user_id=self.user_id
        ).first()
        self.assertEqual(forward.status, ConnectionStatus.PENDING)
        self.assertIsNone(reverse)

    def test_discussion_thread_post_rolls_back_when_mark_read_fails(self):
        self.add_invited_guest(self.user_id, event_id=self.event_id)
        space = DiscussionSpace(
            event_id=self.event_id,
            name='General',
            subscribe_on_reply=True,
            created_by_user_id=self.admin_id,
        )
        self.add_to_db(space)
        space_id = space.id

        with mock.patch(
            'app.discussion.api.repo.mark_read',
            side_effect=RuntimeError('mark_read failed'),
        ):
            with self.assertRaises(RuntimeError):
                self.app.post(
                    '/api/v1/discussion/thread',
                    data=json.dumps({
                        'event_id': self.event_id,
                        'space_id': space_id,
                        'subject': 'Atomic Thread',
                        'body_markdown': 'Hello world',
                    }),
                    content_type='application/json',
                    headers=self.user_headers,
                )
        self.assertEqual(db.session.query(DiscussionThread).count(), 0)
        self.assertEqual(db.session.query(DiscussionMessage).count(), 0)
        self.assertEqual(db.session.query(DiscussionSubscription).count(), 0)

    def test_reference_request_rolls_back_on_bad_configuration(self):
        form = self.create_application_form(event_id=self.event_id, is_open=True, nominations=True)
        resp = self.add_response(form.id, self.user_id, is_submitted=False)
        resp_id = resp.id

        response = self.app.post(
            '/api/v1/reference-request',
            data=json.dumps({
                'response_id': resp_id,
                'title': 'Prof',
                'firstname': 'Ref',
                'lastname': 'Eree',
                'relation': 'Supervisor',
                'email': 'referee@example.com',
            }),
            content_type='application/json',
            headers=self.user_headers,
        )
        self.assertEqual(response.status_code, 500)
        self.assertEqual(db.session.query(ReferenceRequest).count(), 0)

    def test_review_form_put_rolls_back_on_missing_section(self):
        app_form = self.create_application_form(event_id=self.event_id)
        review_form = self.add_review_form(application_form_id=app_form.id)
        self.add_review_config(review_form_id=review_form.id)
        sec = self.add_review_section(review_form.id)
        self.add_review_section_translation(sec.id, 'en')
        q = self.add_review_question(sec.id)
        self.add_review_question_translation(q.id, 'en')
        review_form_id = review_form.id
        app_form_id = app_form.id
        sec_id = sec.id

        payload = {
            'id': review_form_id,
            'event_id': self.event_id,
            'application_form_id': app_form_id,
            'stage': 1,
            'is_open': True,
            'deadline': (datetime.utcnow() + timedelta(days=5)).strftime('%Y-%m-%dT%H:%M:%S'),
            'num_reviews': 2,
            'sections': [{
                'id': 999999,
                'order': 1,
                'name': {'en': 'Missing'},
                'description': {'en': 'Missing'},
                'questions': [],
            }],
        }
        response = self.app.put(
            '/api/v1/review-form-detail',
            data=json.dumps(payload),
            content_type='application/json',
            headers=self.admin_headers,
        )
        self.assertEqual(response.status_code, 404)
        self.assertIsNotNone(db.session.query(ReviewSection).get(sec_id))

    def test_invoice_admin_batch_post_rolls_back_all_on_second_failure(self):
        fee = self.add_event_fee(self.event_id, self.admin_id, amount=100.00)
        fee_id = fee.id
        offer1 = self.add_offer(self.user_id, event_id=self.event_id, payment_required=True)
        offer2 = self.add_offer(self.other_id, event_id=self.event_id, payment_required=True)
        offer1_id, offer2_id = offer1.id, offer2.id

        from app.invoice import generator as invoice_generator
        real_from_invoice_model = invoice_generator.from_invoice_model
        calls = {'n': 0}

        def fail_on_second(invoice, org):
            calls['n'] += 1
            if calls['n'] == 2:
                raise RuntimeError('generator failed on second invoice')
            return real_from_invoice_model(invoice, org)

        due_date = (datetime.utcnow() + timedelta(days=10)).strftime('%Y-%m-%dT%H:%M:%SZ')
        with mock.patch('app.utils.storage.get_storage_bucket'), mock.patch(
            'app.invoice.service.generator.from_invoice_model', side_effect=fail_on_second
        ):
            with self.assertRaises(RuntimeError):
                self.app.post(
                    '/api/v1/invoice-admin',
                    data=json.dumps({
                        'event_id': self.event_id,
                        'due_date': due_date,
                        'offer_ids': [offer1_id, offer2_id],
                        'event_fee_ids': [fee_id],
                    }),
                    content_type='application/json',
                    headers=self.admin_headers,
                )
        self.assertEqual(db.session.query(Invoice).count(), 0)

    def test_forms_review_assignment_rolls_back_when_email_fails(self):
        app_form = Form(
            event_id=self.event_id,
            created_by_user_id=self.admin_id,
            is_open=True,
            form_type='application',
        )
        db.session.add(app_form)
        db.session.flush()
        db.session.add(FormTranslation(form_id=app_form.id, language='en', name='App'))

        review_form = Form(
            event_id=self.event_id,
            created_by_user_id=self.admin_id,
            is_open=True,
            form_type='review',
            linked_form_id=app_form.id,
        )
        db.session.add(review_form)
        db.session.flush()
        db.session.add(FormTranslation(form_id=review_form.id, language='en', name='Review'))

        app_resp = FormResponse(
            form_id=app_form.id,
            user_id=self.user_id,
            language='en',
        )
        app_resp.is_submitted = True
        db.session.add(app_resp)
        db.session.commit()
        review_form_id = review_form.id

        with mock.patch('app.forms.api.queue_email', side_effect=RuntimeError('mail down')):
            response = self.app.post(
                f'/api/v1/forms/{review_form_id}/review-assignments',
                data=json.dumps({
                    'event_id': self.event_id,
                    'reviewer_user_email': 'other@example.com',
                    'num_reviews': 1,
                }),
                content_type='application/json',
                headers=self.admin_headers,
            )
        self.assertEqual(response.status_code, 500)
        self.assertEqual(
            db.session.query(FormResponse).filter_by(form_id=review_form_id).count(),
            0,
        )
        self.assertIsNone(
            db.session.query(EventRole)
            .filter_by(user_id=self.other_id, event_id=self.event_id, role='reviewer')
            .first()
        )
