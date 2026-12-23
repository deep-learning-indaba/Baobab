import json
from datetime import datetime, timedelta

from app import db
from app.forms.models import Form, FormResponse
from app.forms.tests.test_new_form_system import NewFormSystemTestCase
from app.invitedGuest.models import InvitedGuest, InvitedGuestStatus, GuestRegistration
from app.invoice.models import Invoice, PaymentStatus
from app.offer.models import Offer
from app.users.models import AppUser, PasswordReset
from app.events.models import Event
from app.email_template.service import check_email_renders, queue_email
from app.outbox.models import OutboxMessage
from app.utils.testing import ApiTestCase


class InvitationTestCase(NewFormSystemTestCase):
    """An event on the new form system with an event admin, an invited guest
    and some bystanders."""

    def setUp(self):
        super().setUp()
        self.guest = self.add_user('guest@test.com', 'Gu', 'Est')
        self.guest_id = self.guest.id
        self.other = self.add_user('other@test.com')
        self.other_id = self.other.id
        self.sysadmin = self.add_user('sysadmin@test.com', is_admin=True)
        self.invitation = self.add_invited_guest(self.guest_id, self.event_id)
        self.invitation_id = self.invitation.id
        self.token = self.invitation.invitation_token

    # --- helpers ---------------------------------------------------------

    def _post(self, url, body, email=None):
        kwargs = {'data': json.dumps(body), 'content_type': 'application/json'}
        if email:
            kwargs['headers'] = self.get_auth_header_for(email)
        response = self.app.post(url, **kwargs)
        return response, json.loads(response.data) if response.data else None

    def _get_invitation(self, token=None, **params):
        query = '&'.join('{}={}'.format(k, v) for k, v in dict(token=token or self.token, **params).items())
        response = self.app.get('/api/v1/guest-invitation?' + query)
        return response, json.loads(response.data)

    def _accept(self, **body):
        return self._post('/api/v1/guest-invitation/accept', dict(token=self.token, **body))

    def _reject(self, **body):
        return self._post('/api/v1/guest-invitation/reject', dict(token=self.token, **body))

    def _invitation(self):
        db.session.expire_all()
        return db.session.query(InvitedGuest).get(self.invitation_id)

    def _set_status(self, status):
        invitation = self._invitation()
        invitation.status = status
        db.session.commit()

    def _end_event(self):
        event = db.session.query(type(self.event)).get(self.event_id)
        event.end_date = datetime.now() - timedelta(days=1)
        db.session.commit()

    def _setup_required(self):
        invitation = self._invitation()
        invitation.account_setup_required = True
        db.session.commit()

    def _other_org_guest(self):
        org = self.add_organisation(name='Other', domain='otherorg')
        org_id = org.id
        user = self.add_user('foreign@test.com', organisation_id=org_id)
        user_id = user.id
        event = self.add_event(key='FOREIGN', organisation_id=org_id)
        event_id = event.id
        guest = self.add_invited_guest(user_id, event_id)
        return guest.invitation_token, event_id, user_id


class GuestInvitationGetTest(InvitationTestCase):

    def test_pending_invitation(self):
        response, data = self._get_invitation()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(data['status'], 'pending')
        self.assertEqual(data['role'], 'Guest')
        self.assertFalse(data['expired'])
        self.assertFalse(data['account_setup_required'])
        self.assertNotIn('user', data)
        self.assertIsNone(data['offer'])
        self.assertEqual(data['event']['key'], 'NEWFORMS')
        self.assertEqual(data['event']['registration_url'], '/NEWFORMS/forms/{}'.format(self.reg_form_id))

    def test_account_setup_includes_user(self):
        self._setup_required()
        _, data = self._get_invitation()
        self.assertTrue(data['account_setup_required'])
        self.assertEqual(data['user']['email'], 'guest@test.com')
        self.assertEqual(data['user']['firstname'], 'Gu')

    def test_unknown_token(self):
        response, _ = self._get_invitation(token='nope')
        self.assertEqual(response.status_code, 404)

    def test_token_from_another_organisation(self):
        token, _, _ = self._other_org_guest()
        response, _ = self._get_invitation(token=token)
        self.assertEqual(response.status_code, 404)

    def test_expired(self):
        self._end_event()
        response, data = self._get_invitation()
        self.assertEqual(response.status_code, 200)
        self.assertTrue(data['expired'])

    def test_event_without_end_date_does_not_expire(self):
        event = db.session.query(type(self.event)).get(self.event_id)
        event.end_date = None
        db.session.commit()
        _, data = self._get_invitation()
        self.assertFalse(data['expired'])

    def test_reports_open_offer_only(self):
        offer = self.add_offer(self.guest_id, self.event_id, candidate_response=None)
        offer_id = offer.id
        _, data = self._get_invitation()
        self.assertEqual(data['offer'], {'status': 'pending'})

        db.session.query(Offer).get(offer_id).candidate_response = True
        db.session.commit()
        _, data = self._get_invitation()
        self.assertEqual(data['offer'], {'status': 'accepted'})

        db.session.query(Offer).get(offer_id).candidate_response = False
        db.session.commit()
        _, data = self._get_invitation()
        self.assertIsNone(data['offer'])

    def test_expired_pending_offer_is_not_open(self):
        self.add_offer(self.guest_id, self.event_id, expiry_date=datetime.now() - timedelta(days=3))
        _, data = self._get_invitation()
        self.assertIsNone(data['offer'])


class GuestInvitationAcceptTest(InvitationTestCase):

    SETUP = {'firstname': 'New', 'lastname': 'Name', 'user_title': 'Dr',
             'password': 'chosen-pass', 'policy_agreed': True}

    def test_accept_existing_account_has_no_login(self):
        response, data = self._accept()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(data, {'status': 'accepted'})
        self.assertEqual(self._invitation().status, InvitedGuestStatus.ACCEPTED)
        self.assertIsNotNone(self._invitation().responded_at)

    def test_accept_twice_is_idempotent(self):
        self._accept()
        response, data = self._accept()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(data['status'], 'accepted')

    def test_accept_with_setup_sets_account_and_logs_in(self):
        self._setup_required()
        response, data = self._accept(**self.SETUP)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(data['status'], 'accepted')
        self.assertEqual(data['login']['id'], self.guest_id)

        db.session.expire_all()
        user = db.session.query(AppUser).get(self.guest_id)
        self.assertEqual((user.firstname, user.lastname, user.user_title), ('New', 'Name', 'Dr'))
        self.assertTrue(user.has_agreed())
        self.assertFalse(self._invitation().account_setup_required)

        # The returned token authenticates, and so does the chosen password.
        me = self.app.get('/api/v1/user', headers={'Authorization': data['login']['token']})
        self.assertEqual(me.status_code, 200)
        self.assertEqual(json.loads(me.data)['email'], 'guest@test.com')
        self.get_auth_header_for('guest@test.com', 'chosen-pass')

    def test_second_accept_cannot_change_password(self):
        self._setup_required()
        self._accept(**self.SETUP)
        response, data = self._accept(**dict(self.SETUP, password='hijacked'))
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('login', data)
        self.get_auth_header_for('guest@test.com', 'chosen-pass')
        with self.assertRaises(ValueError):
            self.get_auth_header_for('guest@test.com', 'hijacked')

    def test_setup_requires_every_field(self):
        self._setup_required()
        for missing in ('firstname', 'lastname', 'password', 'policy_agreed'):
            with self.subTest(missing=missing):
                body = {k: v for k, v in self.SETUP.items() if k != missing}
                response, _ = self._accept(**body)
                self.assertEqual(response.status_code, 400)
        response, _ = self._accept(**dict(self.SETUP, policy_agreed=False))
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self._invitation().status, InvitedGuestStatus.PENDING)
        self.assertTrue(self._invitation().account_setup_required)

    def test_accept_declined_is_conflict(self):
        self._set_status(InvitedGuestStatus.REJECTED)
        response, _ = self._accept()
        self.assertEqual(response.status_code, 409)
        self.assertEqual(self._invitation().status, InvitedGuestStatus.REJECTED)

    def test_accept_expired(self):
        self._end_event()
        response, _ = self._accept()
        self.assertEqual(response.status_code, 410)
        self.assertEqual(self._invitation().status, InvitedGuestStatus.PENDING)

    def test_accept_unknown_token(self):
        response, _ = self._post('/api/v1/guest-invitation/accept', {'token': 'nope'})
        self.assertEqual(response.status_code, 404)

    def test_accept_token_from_another_organisation(self):
        token, _, _ = self._other_org_guest()
        response, _ = self._post('/api/v1/guest-invitation/accept', {'token': token})
        self.assertEqual(response.status_code, 404)


class GuestInvitationRejectTest(InvitationTestCase):

    def test_reject_pending_stores_note(self):
        response, data = self._reject(note='Clashes with another conference')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(data, {'status': 'rejected', 'offer_status': None, 'registration_withdrawn': False})
        invitation = self._invitation()
        self.assertEqual(invitation.status, InvitedGuestStatus.REJECTED)
        self.assertEqual(invitation.rejection_note, 'Clashes with another conference')

    def test_reject_accepted(self):
        self._set_status(InvitedGuestStatus.ACCEPTED)
        response, _ = self._reject()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self._invitation().status, InvitedGuestStatus.REJECTED)

    def test_reject_without_account_setup(self):
        self._setup_required()
        response, _ = self._reject()
        self.assertEqual(response.status_code, 200)

    def test_reject_twice_keeps_first_note(self):
        self._reject(note='first')
        response, data = self._reject(note='second')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(data['status'], 'rejected')
        self.assertEqual(self._invitation().rejection_note, 'first')

    def test_note_length_limit(self):
        response, _ = self._reject(note='x' * 1001)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self._invitation().status, InvitedGuestStatus.PENDING)
        response, _ = self._reject(note='x' * 1000)
        self.assertEqual(response.status_code, 200)

    def test_reject_expired(self):
        self._end_event()
        response, _ = self._reject()
        self.assertEqual(response.status_code, 410)
        self.assertEqual(self._invitation().status, InvitedGuestStatus.PENDING)

    def test_reject_unknown_token_and_other_organisation(self):
        response, _ = self._post('/api/v1/guest-invitation/reject', {'token': 'nope'})
        self.assertEqual(response.status_code, 404)
        token, _, _ = self._other_org_guest()
        response, _ = self._post('/api/v1/guest-invitation/reject', {'token': token})
        self.assertEqual(response.status_code, 404)

    def test_declined_guest_cannot_register(self):
        self._reject()
        response, _ = self._post('/api/v1/forms/{}/responses'.format(self.reg_form_id),
                                 {'answers': [{'question_id': self.diet_q_id, 'value': 'x'}]},
                                 'guest@test.com')
        self.assertEqual(response.status_code, 403)


class InvitedGuestRespondTest(InvitationTestCase):

    URL = '/api/v1/invitedGuest/respond'

    def _respond(self, email='guest@test.com', **body):
        return self._post(self.URL, dict(event_id=self.event_id, **body), email)

    def test_accept(self):
        response, data = self._respond(response='accept')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(data['status'], 'accepted')
        self.assertEqual(self._invitation().status, InvitedGuestStatus.ACCEPTED)

    def test_reject_with_note(self):
        response, data = self._respond(response='reject', note='No thanks')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(data['status'], 'rejected')
        self.assertEqual(self._invitation().rejection_note, 'No thanks')

    def test_accept_declined_is_conflict(self):
        self._set_status(InvitedGuestStatus.REJECTED)
        response, _ = self._respond(response='accept')
        self.assertEqual(response.status_code, 409)

    def test_invalid_response_value(self):
        response, _ = self._respond(response='maybe')
        self.assertEqual(response.status_code, 400)

    def test_requires_login(self):
        response, _ = self._post(self.URL, {'event_id': self.event_id, 'response': 'reject'})
        self.assertEqual(response.status_code, 401)

    def test_only_acts_on_own_invitation(self):
        response, _ = self._respond('other@test.com', response='reject')
        self.assertEqual(response.status_code, 404)
        response, _ = self._respond('admin@test.com', response='reject')
        self.assertEqual(response.status_code, 404)
        response, _ = self._respond('sysadmin@test.com', response='reject')
        self.assertEqual(response.status_code, 404)
        self.assertEqual(self._invitation().status, InvitedGuestStatus.PENDING)

    def test_expired(self):
        self._end_event()
        response, _ = self._respond(response='reject')
        self.assertEqual(response.status_code, 410)

    def test_note_length_limit(self):
        response, _ = self._respond(response='reject', note='x' * 1001)
        self.assertEqual(response.status_code, 400)


class InvitedGuestResetTest(InvitationTestCase):

    URL = '/api/v1/invitedGuest/reset'

    def _reset(self, email, **overrides):
        body = dict(event_id=self.event_id, invited_guest_id=self.invitation_id)
        body.update(overrides)
        return self._post(self.URL, body, email)

    def _decline(self):
        self._reject(note='Not for me')

    def test_event_admin_resets_declined_guest(self):
        self._decline()
        old_token = self.token
        response, data = self._reset('admin@test.com')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(data['status'], 'pending')
        self.assertIsNone(data['rejection_note'])
        self.assertIsNone(data['responded_at'])
        invitation = self._invitation()
        self.assertEqual(invitation.status, InvitedGuestStatus.PENDING)
        self.assertNotEqual(invitation.invitation_token, old_token)
        response, _ = self._get_invitation(token=old_token)
        self.assertEqual(response.status_code, 404)

    def test_system_admin_can_reset(self):
        self._decline()
        response, _ = self._reset('sysadmin@test.com')
        self.assertEqual(response.status_code, 200)

    def test_not_declined_is_conflict(self):
        for status in (InvitedGuestStatus.PENDING, InvitedGuestStatus.ACCEPTED):
            with self.subTest(status=status):
                self._set_status(status)
                token = self._invitation().invitation_token
                response, _ = self._reset('admin@test.com')
                self.assertEqual(response.status_code, 409)
                self.assertEqual(self._invitation().invitation_token, token)

    def test_non_admins_are_forbidden(self):
        self._decline()
        for email in ('guest@test.com', 'other@test.com', 'applicant@test.com', 'reviewer@test.com'):
            with self.subTest(email=email):
                response, _ = self._reset(email)
                self.assertEqual(response.status_code, 403)
        self.assertEqual(self._invitation().status, InvitedGuestStatus.REJECTED)

    def test_requires_login(self):
        response, _ = self._post(self.URL, dict(event_id=self.event_id, invited_guest_id=self.invitation_id))
        self.assertEqual(response.status_code, 401)

    def test_admin_of_another_event_cannot_reset(self):
        self._decline()
        other_event = self.add_event(key='OTHEREVENT')
        other_event_id = other_event.id
        self.add_event_role('admin', self.applicant_id, other_event_id)
        response, _ = self._reset('applicant@test.com', event_id=other_event_id)
        self.assertEqual(response.status_code, 404)
        self.assertEqual(self._invitation().status, InvitedGuestStatus.REJECTED)

    def test_unknown_guest(self):
        response, _ = self._reset('admin@test.com', invited_guest_id=9999)
        self.assertEqual(response.status_code, 404)

    def _emails(self, key):
        return db.session.query(OutboxMessage).filter_by(template_key=key).all()

    def test_reset_resends_guest_invitation_with_new_link(self):
        self._decline()
        self._reset('admin@test.com')
        token = self._invitation().invitation_token
        emails = self._emails('guest-invitation')
        self.assertEqual(len(emails), 1)
        self.assertIn('/invitation/{}'.format(token), emails[0].body_text)
        self.assertNotIn(self.token, emails[0].body_text)
        self.assertEqual(self._emails('new-guest'), [])
        self.assertIsNotNone(self._invitation().invited_at)

    def test_reset_resends_new_guest_while_account_setup_required(self):
        invitation = self._invitation()
        invitation.account_setup_required = True
        db.session.commit()
        self._decline()
        self._reset('admin@test.com')
        token = self._invitation().invitation_token
        emails = self._emails('new-guest')
        self.assertEqual(len(emails), 1)
        self.assertIn('/invitation/{}'.format(token), emails[0].body_text)
        self.assertEqual(self._emails('guest-invitation'), [])

    def test_reset_of_pending_guest_sends_nothing(self):
        response, _ = self._reset('admin@test.com')
        self.assertEqual(response.status_code, 409)
        self.assertEqual(self._emails('guest-invitation'), [])

    def test_invite_queues_email_with_invitation_link(self):
        response, _ = self._post('/api/v1/invitedGuest',
                                 {'event_id': self.event_id, 'email': 'other@test.com', 'role': 'Speaker'},
                                 'admin@test.com')
        self.assertEqual(response.status_code, 201)
        invitation = db.session.query(InvitedGuest).filter_by(user_id=self.other_id).one()
        emails = self._emails('guest-invitation')
        self.assertEqual(len(emails), 1)
        self.assertIn('/invitation/{}'.format(invitation.invitation_token), emails[0].body_text)
        self.assertFalse(invitation.account_setup_required)
        self.assertIsNotNone(invitation.invited_at)

    def test_create_guest_queues_new_guest_email_without_password_reset(self):
        body = {'event_id': self.event_id, 'email': 'brand-new@test.com', 'firstname': 'B', 'lastname': 'N',
                'role': 'Guest', 'policy_agreed': True, 'language': 'en'}
        response, _ = self._post('/api/v1/invitedGuest/create', body, 'admin@test.com')
        self.assertEqual(response.status_code, 201)
        user = db.session.query(AppUser).filter_by(email='brand-new@test.com').one()
        invitation = db.session.query(InvitedGuest).filter_by(user_id=user.id).one()
        self.assertTrue(invitation.account_setup_required)
        self.assertIsNotNone(invitation.invited_at)
        emails = self._emails('new-guest')
        self.assertEqual(len(emails), 1)
        self.assertIn('/invitation/{}'.format(invitation.invitation_token), emails[0].body_text)
        self.assertNotIn('resetPassword', emails[0].body_text)
        self.assertEqual(self._emails('guest-invitation'), [])
        self.assertEqual(db.session.query(PasswordReset).filter_by(user_id=user.id).count(), 0)

    def test_guest_templates_render_with_sample_context(self):
        for key in ('guest-invitation', 'new-guest', 'guest-removal'):
            for language in ('en', 'fr'):
                with self.subTest(key=key, language=language):
                    self.assertIsNone(check_email_renders(key, self._invitation().event, language))

    def test_guest_removal_still_renders_from_a_bare_role(self):
        user = db.session.query(AppUser).get(self.guest_id)
        event = db.session.query(Event).get(self.event_id)
        row = queue_email('guest-removal', user, event=event, context={'guest': 'Speaker'})
        db.session.commit()
        self.assertIn('removed from the guest list', row.body_text)

    def test_reset_then_accept_then_resubmit_registration(self):
        response_id = self._response(self.reg_form_id, self.guest_id, {self.diet_q_id: 'None'}, submitted=True)
        _, data = self._reject()
        self.assertTrue(data['registration_withdrawn'])
        self._reset('admin@test.com')
        token = self._invitation().invitation_token
        response, _ = self._post('/api/v1/guest-invitation/accept', {'token': token})
        self.assertEqual(response.status_code, 200)

        response, data = self._post(
            '/api/v1/forms/{}/responses/{}/submit'.format(self.reg_form_id, response_id), {}, 'guest@test.com')
        self.assertEqual(response.status_code, 200)
        self.assertTrue(data['is_submitted'])
        self.assertFalse(data['is_withdrawn'])


class AddGuestPermissionTest(InvitationTestCase):

    def test_non_admin_cannot_invite(self):
        for email in ('guest@test.com', 'other@test.com', 'applicant@test.com', 'reviewer@test.com'):
            with self.subTest(email=email):
                response, _ = self._post('/api/v1/invitedGuest',
                                         {'event_id': self.event_id, 'email': 'other@test.com', 'role': 'Guest'},
                                         email)
                self.assertEqual(response.status_code, 403)

    def test_non_admin_cannot_create_guest(self):
        body = {'event_id': self.event_id, 'email': 'brand-new@test.com', 'firstname': 'B', 'lastname': 'N',
                'role': 'Guest', 'policy_agreed': True, 'language': 'en'}
        for email in ('guest@test.com', 'applicant@test.com'):
            with self.subTest(email=email):
                response, _ = self._post('/api/v1/invitedGuest/create', body, email)
                self.assertEqual(response.status_code, 403)
        self.assertIsNone(db.session.query(AppUser).filter_by(email='brand-new@test.com').first())

    def test_event_admin_and_system_admin_can_invite(self):
        self.add_email_template('guest-invitation')
        for email, target in (('admin@test.com', 'other@test.com'), ('sysadmin@test.com', 'applicant2@test.com')):
            with self.subTest(email=email):
                response, _ = self._post('/api/v1/invitedGuest',
                                         {'event_id': self.event_id, 'email': target, 'role': 'Guest'}, email)
                self.assertEqual(response.status_code, 201)

    def test_admin_listing_includes_response_fields(self):
        self._reject(note='Busy')
        headers = self.get_auth_header_for('admin@test.com')
        response = self.app.get('/api/v1/invitedGuestList?event_id={}&language=en'.format(self.event_id),
                                headers=headers)
        self.assertEqual(response.status_code, 200)
        row = json.loads(response.data)[0]
        self.assertEqual(row['status'], 'rejected')
        self.assertEqual(row['rejection_note'], 'Busy')
        self.assertIsNotNone(row['responded_at'])

        response = self.app.get('/api/v1/invitedGuest?event_id={}&invited_guest_id={}&language=en'.format(
            self.event_id, self.invitation_id), headers=headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(json.loads(response.data)['status'], 'rejected')


class ImplicitAcceptTest(InvitationTestCase):

    def _register(self, email='guest@test.com'):
        response, data = self._post('/api/v1/forms/{}/responses'.format(self.reg_form_id),
                                    {'answers': [{'question_id': self.diet_q_id, 'value': 'None'}]}, email)
        self.assertEqual(response.status_code, 201)
        return self._post('/api/v1/forms/{}/responses/{}/submit'.format(self.reg_form_id, data['id']), {}, email)

    def test_submitting_registration_accepts_pending(self):
        response, _ = self._register()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self._invitation().status, InvitedGuestStatus.ACCEPTED)

    def test_submitting_registration_keeps_accepted(self):
        self._set_status(InvitedGuestStatus.ACCEPTED)
        self._register()
        self.assertEqual(self._invitation().status, InvitedGuestStatus.ACCEPTED)

    def test_test_registration_leaves_invitation_pending(self):
        self.add_event_role('form-tester', self.guest_id, self.event_id)
        form = db.session.query(Form).filter_by(id=self.reg_form_id).first()
        form.is_open = False
        form.test_mode = True
        db.session.commit()

        response, _ = self._register()
        self.assertEqual(response.status_code, 200)
        self.assertTrue(db.session.query(FormResponse).filter_by(
            form_id=self.reg_form_id, user_id=self.guest_id).one().is_test)
        self.assertEqual(self._invitation().status, InvitedGuestStatus.PENDING)

    def test_declined_guest_with_accepted_offer_stays_declined_on_registering(self):
        self.add_offer(self.guest_id, self.event_id, candidate_response=True)
        self._set_status(InvitedGuestStatus.REJECTED)
        response, _ = self._register()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self._invitation().status, InvitedGuestStatus.REJECTED)


class DecliningTableTest(InvitationTestCase):
    """Each row of the table in the design's "Declining, offers and registrations"."""

    # offer, decline_offer, offer state afterwards, rejected_reason set, registration withdrawn
    CASES = [
        ('none', False, None, False, True),
        ('rejected', False, 'rejected', False, True),
        ('pending', False, 'pending', False, True),
        ('pending', True, 'rejected', True, True),
        ('accepted', False, 'accepted', False, False),
        ('accepted', True, 'rejected', True, True),
    ]

    def setUp(self):
        super().setUp()
        self.case_number = 0

    def _scenario(self, offer_kind, payment_required=True):
        """A guest with a submitted registration, the offer, and an unpaid invoice on it."""
        self.case_number += 1
        email = 'decliner{}@test.com'.format(self.case_number)
        user = self.add_user(email)
        user_id = user.id
        invitation = self.add_invited_guest(user_id, self.event_id)
        invitation_id, token = invitation.id, invitation.invitation_token
        response_id = self._response(self.reg_form_id, user_id, {self.diet_q_id: 'None'}, submitted=True)

        offer_id = invoice_id = None
        if offer_kind != 'none':
            candidate_response = {'rejected': False, 'pending': None, 'accepted': True}[offer_kind]
            offer = self.add_offer(user_id, self.event_id, candidate_response=candidate_response,
                                   payment_required=payment_required)
            offer_id = offer.id
            if payment_required:
                invoice = self.add_invoice(self.admin_id, user_id, self.get_default_line_items(), email=email)
                invoice_id = invoice.id
                self.add_offer_invoice(invoice_id, offer_id)
        return {'email': email, 'user_id': user_id, 'invitation_id': invitation_id, 'token': token,
                'response_id': response_id, 'offer_id': offer_id, 'invoice_id': invoice_id}

    def _check(self, scenario, expectation, data):
        _, decline_offer, offer_after, reason_set, withdrawn = expectation
        note = 'Cannot travel'
        db.session.expire_all()

        self.assertEqual(data['status'], 'rejected')
        self.assertEqual(data['offer_status'], offer_after)
        self.assertEqual(data['registration_withdrawn'], withdrawn)

        invitation = db.session.query(InvitedGuest).get(scenario['invitation_id'])
        self.assertEqual(invitation.status, InvitedGuestStatus.REJECTED)
        self.assertEqual(invitation.rejection_note, note)

        reg = db.session.query(FormResponse).get(scenario['response_id'])
        self.assertEqual(reg.is_withdrawn, withdrawn)
        self.assertEqual(reg.is_submitted, not withdrawn)

        if scenario['offer_id']:
            offer = db.session.query(Offer).get(scenario['offer_id'])
            self.assertEqual(offer.rejected_reason, note if reason_set else None)
            invoice = db.session.query(Invoice).get(scenario['invoice_id'])
            cancelled = invoice.current_payment_status.payment_status == PaymentStatus.CANCELED.value
            self.assertEqual(cancelled, reason_set)

    def test_token_reject(self):
        for case in self.CASES:
            with self.subTest(offer=case[0], decline_offer=case[1]):
                scenario = self._scenario(case[0])
                response, data = self._post('/api/v1/guest-invitation/reject',
                                            {'token': scenario['token'], 'note': 'Cannot travel',
                                             'decline_offer': case[1]})
                self.assertEqual(response.status_code, 200)
                self._check(scenario, case, data)

    def test_respond_reject(self):
        for case in self.CASES:
            with self.subTest(offer=case[0], decline_offer=case[1]):
                scenario = self._scenario(case[0])
                response, data = self._post('/api/v1/invitedGuest/respond',
                                            {'event_id': self.event_id, 'response': 'reject',
                                             'note': 'Cannot travel', 'decline_offer': case[1]},
                                            scenario['email'])
                self.assertEqual(response.status_code, 200)
                self._check(scenario, case, data)

    def test_decline_offer_flag_ignored_without_open_offer(self):
        scenario = self._scenario('none')
        response, data = self._post('/api/v1/guest-invitation/reject',
                                    {'token': scenario['token'], 'decline_offer': True})
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(data['offer_status'])

    def test_offer_without_payment_has_nothing_to_cancel(self):
        scenario = self._scenario('accepted', payment_required=False)
        response, data = self._post('/api/v1/guest-invitation/reject',
                                    {'token': scenario['token'], 'decline_offer': True})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(data['offer_status'], 'rejected')

    def test_paid_invoice_is_not_cancelled(self):
        scenario = self._scenario('accepted')
        invoice = db.session.query(Invoice).get(scenario['invoice_id'])
        invoice.mark_as_paid(self.admin_id)
        db.session.commit()
        response, data = self._post('/api/v1/guest-invitation/reject',
                                    {'token': scenario['token'], 'decline_offer': True})
        self.assertEqual(response.status_code, 200)
        db.session.expire_all()
        invoice = db.session.query(Invoice).get(scenario['invoice_id'])
        self.assertEqual(invoice.current_payment_status.payment_status, PaymentStatus.PAID.value)

    def test_declining_twice_changes_nothing(self):
        scenario = self._scenario('accepted')
        self._post('/api/v1/guest-invitation/reject',
                   {'token': scenario['token'], 'note': 'first', 'decline_offer': False})
        response, data = self._post('/api/v1/guest-invitation/reject',
                                    {'token': scenario['token'], 'note': 'second', 'decline_offer': True})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(data['offer_status'], 'accepted')
        db.session.expire_all()
        self.assertEqual(db.session.query(Offer).get(scenario['offer_id']).candidate_response, True)
        self.assertEqual(db.session.query(InvitedGuest).get(scenario['invitation_id']).rejection_note, 'first')
        self.assertTrue(db.session.query(FormResponse).get(scenario['response_id']).is_submitted)

    def test_legacy_guest_registration_is_untouched(self):
        self.add_guest_registration(self.guest_id, self.create_registration_form(self.event_id).id)
        response, _ = self._reject()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(db.session.query(GuestRegistration).filter_by(user_id=self.guest_id).count(), 1)

    def test_accepted_offer_event_status_after_declining(self):
        scenario = self._scenario('accepted', payment_required=False)
        self._post('/api/v1/guest-invitation/reject', {'token': scenario['token']})
        from app.events.status import get_event_status
        status = get_event_status(self.event_id, scenario['user_id'])
        self.assertEqual(status.invited_guest_status, 'rejected')
        self.assertEqual(status.offer_status, 'Accepted')
        self.assertTrue(status.has_open_offer)


class EventStatusOpenOfferTest(InvitationTestCase):

    def test_has_open_offer(self):
        from app.events.status import get_event_status
        self.assertFalse(get_event_status(self.event_id, self.guest_id).has_open_offer)
        offer = self.add_offer(self.guest_id, self.event_id, candidate_response=None)
        offer_id = offer.id
        self.assertTrue(get_event_status(self.event_id, self.guest_id).has_open_offer)
        db.session.query(Offer).get(offer_id).candidate_response = False
        db.session.commit()
        self.assertFalse(get_event_status(self.event_id, self.guest_id).has_open_offer)

    def test_serialised_in_event_status(self):
        self.add_offer(self.guest_id, self.event_id, candidate_response=True)
        response = self.app.get('/api/v1/event-by-key?event_key=NEWFORMS',
                                headers=self.get_auth_header_for('guest@test.com'))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(json.loads(response.data)['status']['has_open_offer'])
        self.assertEqual(json.loads(response.data)['status']['open_offer_status'], 'accepted')

    def test_open_offer_status_pending(self):
        from app.events.status import get_event_status
        self.add_offer(self.guest_id, self.event_id, candidate_response=None)
        self.assertEqual(get_event_status(self.event_id, self.guest_id).open_offer_status, 'pending')


class LegacyImplicitAcceptTest(ApiTestCase):

    def test_submitting_legacy_registration_accepts_pending(self):
        self.add_email_template('guest-registration-confirmation')
        user = self.add_user('legacy@test.com')
        user_id = user.id
        event = self.add_event(key='LEGACY')
        event_id = event.id
        invitation = self.add_invited_guest(user_id, event_id)
        invitation_id = invitation.id
        form = self.create_registration_form(event_id)
        form_id = form.id

        response = self.app.post('/api/v1/guest-registration',
                                 data=json.dumps({'registration_form_id': form_id, 'answers': []}),
                                 content_type='application/json',
                                 headers=self.get_auth_header_for('legacy@test.com'))
        self.assertEqual(response.status_code, 201)
        db.session.expire_all()
        self.assertEqual(db.session.query(InvitedGuest).get(invitation_id).status, InvitedGuestStatus.ACCEPTED)
