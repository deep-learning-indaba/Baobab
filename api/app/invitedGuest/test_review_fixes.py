"""Edge cases around declined invitations, account setup and invitation resets."""
import json
from unittest import mock

from app import db
from app.invitedGuest.models import GuestRegistration, InvitedGuest, InvitedGuestStatus
from app.invitedGuest.repository import InvitedGuestRepository
from app.invitedGuest.test_invitation_api import InvitationTestCase
from app.guestRegistrations.repository import GuestRegistrationRepository
from app.registration.models import RegistrationForm, RegistrationQuestion, RegistrationSection
from app.email_template.registry import EMAIL_TYPES
from app.users.models import AppUser, PasswordReset
from app.events.models import Event


class SensitiveInvitationEmailTest(InvitationTestCase):

    def test_guest_invitation_is_sensitive(self):
        self.assertTrue(EMAIL_TYPES['guest-invitation'].sensitive)
        self.assertTrue(EMAIL_TYPES['new-guest'].sensitive)


class AccountSetupTest(InvitationTestCase):

    SETUP = {'firstname': 'New', 'lastname': 'Name', 'user_title': 'Dr',
             'password': 'chosen-pass', 'policy_agreed': True}

    def test_password_reset_clears_account_setup(self):
        self._setup_required()
        reset = PasswordReset(user=db.session.query(AppUser).get(self.guest_id))
        db.session.add(reset)
        db.session.commit()
        code = reset.code
        response = self.app.post('/api/v1/password-reset/confirm', data={'code': code, 'password': 'mine-now'})
        self.assertEqual(response.status_code, 201)
        self.assertFalse(self._invitation().account_setup_required)

        response, data = self._accept(**dict(self.SETUP, password='hijacked'))
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('login', data)
        self.get_auth_header_for('guest@test.com', 'mine-now')
        with self.assertRaises(ValueError):
            self.get_auth_header_for('guest@test.com', 'hijacked')

    def test_deleted_user_cannot_be_set_up(self):
        self._setup_required()
        user = db.session.query(AppUser).get(self.guest_id)
        user.is_deleted = True
        db.session.commit()
        response, data = self._accept(**self.SETUP)
        self.assertEqual(response.status_code, 404)
        self.assertNotIn('login', data)
        self.assertTrue(self._invitation().account_setup_required)
        self.assertEqual(self._invitation().status, InvitedGuestStatus.PENDING)

    def test_lost_race_does_not_set_password(self):
        self._setup_required()
        with mock.patch.object(InvitedGuestRepository, 'consume_account_setup', return_value=False):
            response, data = self._accept(**self.SETUP)
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('login', data)
        with self.assertRaises(ValueError):
            self.get_auth_header_for('guest@test.com', 'chosen-pass')

    def test_consume_account_setup_succeeds_once(self):
        self._setup_required()
        self.assertTrue(InvitedGuestRepository.consume_account_setup(self.invitation_id))
        db.session.commit()
        self.assertFalse(InvitedGuestRepository.consume_account_setup(self.invitation_id))

    def test_setup_and_acceptance_are_atomic(self):
        self._setup_required()
        with mock.patch('app.invitedGuest.responses.invited_guest_repository.set_status',
                        side_effect=RuntimeError('boom')):
            with self.assertRaises(RuntimeError):
                self._accept(**self.SETUP)
        db.session.rollback()
        self.assertTrue(self._invitation().account_setup_required)
        with self.assertRaises(ValueError):
            self.get_auth_header_for('guest@test.com', 'chosen-pass')


class ResetAtomicityTest(InvitationTestCase):

    def test_failed_queue_keeps_declined_invitation_and_token(self):
        self._reject(note='no')
        old_token = self._invitation().invitation_token
        with mock.patch('app.invitedGuest.responses.queue_email', side_effect=RuntimeError('boom')):
            response, _ = self._post('/api/v1/invitedGuest/reset',
                                     dict(event_id=self.event_id, invited_guest_id=self.invitation_id),
                                     'admin@test.com')
        self.assertEqual(response.status_code, 500)
        invitation = self._invitation()
        self.assertEqual(invitation.status, InvitedGuestStatus.REJECTED)
        self.assertEqual(invitation.invitation_token, old_token)
        self.assertEqual(invitation.rejection_note, 'no')


class CrossEventAdminTest(InvitationTestCase):

    def setUp(self):
        super().setUp()
        other_event = self.add_event(key='OTHEREVENT')
        self.other_event_id = other_event.id
        self.add_event_role('admin', self.other_id, self.other_event_id)

    def test_admin_of_another_event_cannot_read_guest(self):
        self._reject(note='private')
        response = self.app.get('/api/v1/invitedGuest?event_id={}&invited_guest_id={}&language=en'.format(
            self.other_event_id, self.invitation_id), headers=self.get_auth_header_for('other@test.com'))
        self.assertEqual(response.status_code, 404)
        self.assertNotIn(b'private', response.data)

    def test_event_admin_can_read_guest(self):
        response = self.app.get('/api/v1/invitedGuest?event_id={}&invited_guest_id={}&language=en'.format(
            self.event_id, self.invitation_id), headers=self.get_auth_header_for('admin@test.com'))
        self.assertEqual(response.status_code, 200)

    def test_admin_of_another_event_cannot_delete_guest(self):
        response = self.app.delete('/api/v1/invitedGuest', data=json.dumps(
            {'event_id': self.other_event_id, 'invited_guest_id': self.invitation_id}),
            content_type='application/json', headers=self.get_auth_header_for('other@test.com'))
        self.assertEqual(response.status_code, 404)
        self.assertIsNotNone(self._invitation())


class LegacyRegistrationTest(InvitationTestCase):

    def setUp(self):
        super().setUp()
        form = RegistrationForm(event_id=self.event_id)
        db.session.add(form)
        db.session.commit()
        self.legacy_form_id = form.id
        section = RegistrationSection(self.legacy_form_id, 'S', 'd', 1)
        db.session.add(section)
        db.session.commit()
        question = RegistrationQuestion(self.legacy_form_id, section.id, 'q', '', 1, 'short-text', '',
                                        is_required=False)
        db.session.add(question)
        db.session.commit()
        self.legacy_question_id = question.id

    def _body(self, **extra):
        body = {'registration_form_id': self.legacy_form_id,
                'answers': [{'registration_question_id': self.legacy_question_id, 'value': 'x'}]}
        body.update(extra)
        return json.dumps(body)

    def _registrations(self):
        db.session.expire_all()
        return db.session.query(GuestRegistration).filter_by(user_id=self.guest_id).count()

    def test_declined_guest_cannot_create_registration(self):
        self._reject()
        response = self.app.post('/api/v1/guest-registration', data=self._body(),
                                 content_type='application/json',
                                 headers=self.get_auth_header_for('guest@test.com'))
        self.assertEqual(response.status_code, 404)
        self.assertEqual(self._registrations(), 0)

    def test_active_guest_can_create_registration(self):
        response = self.app.post('/api/v1/guest-registration', data=self._body(),
                                 content_type='application/json',
                                 headers=self.get_auth_header_for('guest@test.com'))
        self.assertEqual(response.status_code, 201)
        self.assertEqual(self._registrations(), 1)

    def test_declined_guest_cannot_update_registration(self):
        registration = GuestRegistration(registration_form_id=self.legacy_form_id, user_id=self.guest_id,
                                         confirmed=False)
        db.session.add(registration)
        db.session.commit()
        registration_id = registration.id
        self._reject()
        response = self.app.put('/api/v1/guest-registration', data=self._body(guest_registration_id=registration_id),
                                content_type='application/json',
                                headers=self.get_auth_header_for('guest@test.com'))
        self.assertEqual(response.status_code, 404)

    def test_check_if_invited_guest_ignores_declined(self):
        headers = self.get_auth_header_for('guest@test.com')
        url = '/api/v1/checkIfInvitedGuest?event_id={}&language=en'.format(self.event_id)
        self.assertEqual(self.app.get(url, headers=headers).status_code, 200)
        self._reject()
        self.assertEqual(self.app.get(url, headers=headers).status_code, 404)

    def test_declined_guest_is_not_listed_or_counted(self):
        registration = GuestRegistration(registration_form_id=self.legacy_form_id, user_id=self.guest_id,
                                         confirmed=True)
        db.session.add(registration)
        db.session.commit()
        event_id = self.event_id
        self.assertEqual(GuestRegistrationRepository.count_guests(event_id), 1)
        self.assertEqual(GuestRegistrationRepository.count_registered_guests(event_id), 1)
        self.assertEqual(len(GuestRegistrationRepository.get_all_guests(event_id)), 1)
        self.assertEqual(len(GuestRegistrationRepository.get_all_unsigned_guests(event_id)), 1)
        self.assertEqual(len(GuestRegistrationRepository.get_confirmed_guest_for_event(event_id, True)), 1)

        self._reject()
        self.assertEqual(GuestRegistrationRepository.count_guests(event_id), 0)
        self.assertEqual(GuestRegistrationRepository.count_registered_guests(event_id), 0)
        self.assertEqual(GuestRegistrationRepository.get_all_guests(event_id), [])
        self.assertEqual(GuestRegistrationRepository.get_all_unsigned_guests(event_id), [])
        self.assertEqual(GuestRegistrationRepository.get_confirmed_guest_for_event(event_id, True), [])


class AttendanceDeclinedGuestTest(InvitationTestCase):

    def test_declined_guest_without_offer_is_not_a_guest(self):
        self._reject()
        self.add_event_role('registration-admin', self.other_id, self.event_id)
        response = self.app.get('/api/v1/attendance?event_id={}&user_id={}'.format(self.event_id, self.guest_id),
                                headers=self.get_auth_header_for('other@test.com'))
        self.assertEqual(response.status_code, 403)
