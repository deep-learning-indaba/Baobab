from datetime import datetime, timedelta

from app import db
from app.utils.testing import ApiTestCase
from app.invitedGuest.models import InvitedGuestStatus
from app.invitedGuest.repository import InvitedGuestRepository
from app.events.status import get_event_status
from app.events.repository import EventRepository
from app.forms.lifecycle import _is_eligible_to_register, _registration_confirmed
from app.forms.stats import registration_stats
from app.attendance.repository import AttendanceRepository
from app.documents.recipients import resolve_recipient_user_ids
from app.users.repository import UserRepository

ACTIVE = (InvitedGuestStatus.PENDING, InvitedGuestStatus.ACCEPTED)
ALL_STATUSES = ACTIVE + (InvitedGuestStatus.REJECTED,)


class InvitedGuestStatusTest(ApiTestCase):
    """Declined guests drop out of every check that treats an InvitedGuest row as attending."""

    def setUp(self):
        super().setUp()
        self.user = self.add_user('guest@test.com')
        self.user_id = self.user.id
        self.event = self.add_event(key='GUESTSTATUS', end_date=datetime.now() - timedelta(days=1))
        self.event_id = self.event.id
        self.organisation_id = self.event.organisation_id
        self.tag = self.add_tag(event_id=self.event_id)
        self.tag_id = self.tag.id

    def _guest(self, status):
        guest = self.add_invited_guest(self.user_id, self.event_id, status=status, tags=[self.tag])
        return guest.id

    def test_event_status(self):
        for status in ALL_STATUSES:
            with self.subTest(status=status):
                self._guest(status)
                result = get_event_status(self.event_id, self.user_id)
                self.assertEqual(result.invited_guest_status, status.value)
                if status == InvitedGuestStatus.REJECTED:
                    self.assertIsNone(result.invited_guest)
                    self.assertFalse(result.is_event_attendee)
                else:
                    self.assertEqual(result.invited_guest, 'Guest')
                    self.assertTrue(result.is_event_attendee)
                self._cleanup()

    def test_no_invitation_has_no_status(self):
        self.assertIsNone(get_event_status(self.event_id, self.user_id).invited_guest_status)

    def test_eligible_to_register(self):
        for status in ALL_STATUSES:
            with self.subTest(status=status):
                self._cleanup()
                self._guest(status)
                self.assertEqual(_is_eligible_to_register(self.user_id, self.event_id), status in ACTIVE)
                self.assertEqual(_registration_confirmed(self.user_id, self.event_id), status in ACTIVE)

    def test_attendance_audience_and_tags(self):
        for status in ALL_STATUSES:
            with self.subTest(status=status):
                self._cleanup()
                self._guest(status)
                expected = status in ACTIVE
                self.assertEqual(
                    self.user_id in AttendanceRepository.get_all_guest_user_ids_for_event(self.event_id), expected)
                self.assertEqual(
                    self.user_id in {u.id for u, _ in AttendanceRepository.get_all_guests_for_event(self.event_id)},
                    expected)
                self.assertEqual(
                    self.user_id in AttendanceRepository.get_user_ids_with_tag(self.event_id, self.tag_id), expected)
                self.assertEqual(AttendanceRepository.is_confirmed_guest(self.event_id, self.user_id), expected)

    def test_document_recipients(self):
        for status in ALL_STATUSES:
            with self.subTest(status=status):
                self._cleanup()
                self._guest(status)
                expected = status in ACTIVE
                self.assertEqual(
                    self.user_id in resolve_recipient_user_ids(self.event, {'type': 'everyone'}), expected)
                self.assertEqual(
                    self.user_id in resolve_recipient_user_ids(self.event, {'type': 'tag', 'tag_id': self.tag_id}),
                    expected)

    def test_registration_stats_guest_count(self):
        for status in ALL_STATUSES:
            with self.subTest(status=status):
                self._cleanup()
                self._guest(status)
                self.assertEqual(registration_stats(self.event_id, None)['guests'], 1 if status in ACTIVE else 0)

    def test_attended_events(self):
        for status in ALL_STATUSES:
            with self.subTest(status=status):
                self._cleanup()
                self._guest(status)
                attended = EventRepository.get_attended_by_user_for_organisation(self.organisation_id, self.user_id)
                self.assertEqual(self.event_id in [e.id for e in attended], status in ACTIVE)

    def test_without_response_list(self):
        for status in ALL_STATUSES:
            with self.subTest(status=status):
                self._cleanup()
                self._guest(status)
                users = UserRepository.get_all_without_response_for(self.event)
                self.assertEqual(self.user_id in [u.id for u in users], status == InvitedGuestStatus.REJECTED)

    def test_rejected_guest_with_accepted_offer_stays_attendee(self):
        self._guest(InvitedGuestStatus.REJECTED)
        self.add_offer(self.user_id, self.event_id, candidate_response=True)

        result = get_event_status(self.event_id, self.user_id)
        self.assertIsNone(result.invited_guest)
        self.assertEqual(result.offer_status, 'Accepted')
        self.assertEqual(result.invited_guest_status, 'rejected')
        self.assertTrue(result.is_event_attendee)

        self.assertTrue(_is_eligible_to_register(self.user_id, self.event_id))
        self.assertIn(self.user_id, AttendanceRepository.get_all_guest_user_ids_for_event(self.event_id))
        self.assertIn(self.user_id, {u.id for u, _ in AttendanceRepository.get_all_guests_for_event(self.event_id)})
        self.assertTrue(AttendanceRepository.is_confirmed_guest(self.event_id, self.user_id))

    def test_rejected_guest_registration_confirmed_follows_offer(self):
        self._guest(InvitedGuestStatus.REJECTED)
        self.assertFalse(_registration_confirmed(self.user_id, self.event_id))
        self.add_offer(self.user_id, self.event_id, candidate_response=True, payment_required=True)
        self.assertFalse(_registration_confirmed(self.user_id, self.event_id))

    def test_repository_helpers(self):
        guest_id = self._guest(InvitedGuestStatus.PENDING)
        guest = InvitedGuestRepository.get_by_id(guest_id)
        token = guest.invitation_token
        self.assertTrue(token)
        self.assertEqual(InvitedGuestRepository.get_by_token(token).id, guest_id)
        self.assertIsNone(InvitedGuestRepository.get_by_token('missing'))
        self.assertIsNotNone(InvitedGuestRepository.get_active_for_event_and_user(self.event_id, self.user_id))

        InvitedGuestRepository.set_status(guest, InvitedGuestStatus.REJECTED, 'No thanks')
        guest = InvitedGuestRepository.get_by_id(guest_id)
        self.assertFalse(guest.is_active)
        self.assertEqual(guest.rejection_note, 'No thanks')
        self.assertIsNotNone(guest.responded_at)
        self.assertIsNone(InvitedGuestRepository.get_active_for_event_and_user(self.event_id, self.user_id))

        InvitedGuestRepository.set_status(guest, InvitedGuestStatus.ACCEPTED, 'ignored')
        self.assertIsNone(InvitedGuestRepository.get_by_id(guest_id).rejection_note)

        InvitedGuestRepository.set_status(guest, InvitedGuestStatus.REJECTED, 'Again')
        InvitedGuestRepository.reset(guest)
        guest = InvitedGuestRepository.get_by_id(guest_id)
        self.assertEqual(guest.status, InvitedGuestStatus.PENDING)
        self.assertIsNone(guest.rejection_note)
        self.assertIsNone(guest.responded_at)
        self.assertNotEqual(guest.invitation_token, token)

    def test_tokens_are_unique(self):
        other = self.add_user('other@test.com')
        first = self._guest(InvitedGuestStatus.PENDING)
        second = self.add_invited_guest(other.id, self.event_id).id
        self.assertNotEqual(InvitedGuestRepository.get_by_id(first).invitation_token,
                            InvitedGuestRepository.get_by_id(second).invitation_token)

    def test_link_expires_at_with_end_date(self):
        guest = InvitedGuestRepository.get_by_id(self._guest(InvitedGuestStatus.PENDING))
        expires = guest.link_expires_at()
        self.assertEqual(expires.date(), self.event.end_date.date())
        self.assertEqual((expires.hour, expires.minute), (23, 59))

    def test_link_expires_at_without_end_date(self):
        guest = InvitedGuestRepository.get_by_id(self._guest(InvitedGuestStatus.PENDING))
        guest.event.end_date = None
        db.session.commit()
        self.assertIsNone(InvitedGuestRepository.get_by_id(guest.id).link_expires_at())

    def _cleanup(self):
        from app.invitedGuest.models import InvitedGuest, InvitedGuestTag
        db.session.query(InvitedGuestTag).delete()
        db.session.query(InvitedGuest).delete()
        db.session.commit()
