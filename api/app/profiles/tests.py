import json
import mock
from google.api_core.exceptions import NotFound
from datetime import datetime, timedelta

from app import db
from app.profiles.models import MemberProfile, MemberProfileLink, MemberProfileInterest
from app.profiles.repository import ProfileRepository as profile_repository
from app.profiles.repository import ConsentRepository as consent_repository
from app.users.models import UserConsent
from app.attendance.repository import AttendanceRepository as attendance_repository
from app.tags.models import Tag, TagTranslation, TagType
from app.offer.models import Offer
from app.utils.testing import ApiTestCase


class ProfileAPITest(ApiTestCase):

    def seed_static_data(self):
        self.add_organisation('Deep Learning Indaba', 'blah.png', 'blah_big.png', 'deeplearningindaba')
        self.guest = self.add_user('guest@test.com', 'Guest', 'User')
        self.non_guest = self.add_user('nonguesttest@test.com', 'NonGuest', 'User')
        self.guest_id = self.guest.id
        self.non_guest_id = self.non_guest.id
        self.event = self.add_event(
            {'en': 'Profile Event'}, {'en': 'Desc'},
            datetime(2025, 6, 1), datetime(2025, 6, 10), 'PROFEV'
        )
        self.event_id = self.event.id
        offer = Offer(
            user_id=self.guest_id,
            event_id=self.event_id,
            offer_date=datetime.now(),
            expiry_date=datetime.now() + timedelta(days=15),
            payment_required=False,
            candidate_response=True,
        )
        db.session.add(offer)
        db.session.commit()

        interest_tag = Tag(event_id=self.event_id, tag_type=TagType.INTEREST)
        db.session.add(interest_tag)
        db.session.flush()
        db.session.add(TagTranslation(tag_id=interest_tag.id, language='en', name='Machine Learning'))
        db.session.add(TagTranslation(tag_id=interest_tag.id, language='fr', name='Apprentissage automatique'))
        db.session.commit()
        self.interest_tag_id = interest_tag.id

    def test_get_own_profile_creates_if_missing(self):
        self.seed_static_data()
        header = self.get_auth_header_for('guest@test.com')
        response = self.app.get('/api/v1/profile?event_id={}'.format(self.event_id), headers=header)
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertEqual(data['user_id'], self.guest_id)
        self.assertEqual(data['visibility'], 'community')
        profile = db.session.query(MemberProfile).filter_by(user_id=self.guest_id).first()
        self.assertIsNotNone(profile)

    def test_update_own_profile(self):
        self.seed_static_data()
        header = self.get_auth_header_for('guest@test.com')
        payload = {
            'event_id': self.event_id,
            'headline': 'PhD student in NLP',
            'about': 'Researcher at Univ X',
            'city': 'Lagos',
            'visibility': 'community',
            'interest_ids': [self.interest_tag_id],
            'links': {'linkedin': 'https://linkedin.com/in/test'},
        }
        response = self.app.put(
            '/api/v1/profile',
            data=json.dumps(payload),
            headers=dict(header, **{'Content-Type': 'application/json'}),
        )
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertEqual(data['headline'], 'PhD student in NLP')
        self.assertEqual(data['city'], 'Lagos')
        self.assertEqual(len(data['interests']), 1)
        self.assertEqual(data['interests'][0]['name'], 'Machine Learning')
        self.assertEqual(data['links'].get('linkedin'), 'https://linkedin.com/in/test')

    def test_update_profile_creates_interest_tag(self):
        self.seed_static_data()
        header = self.get_auth_header_for('guest@test.com')
        create_payload = {'event_id': self.event_id, 'name': 'New Interest'}
        response = self.app.post(
            '/api/v1/profile/interests',
            data=json.dumps(create_payload),
            headers=dict(header, **{'Content-Type': 'application/json'}),
        )
        self.assertEqual(response.status_code, 201)
        data = json.loads(response.data)
        self.assertEqual(data['name'], 'New Interest')

        response2 = self.app.post(
            '/api/v1/profile/interests',
            data=json.dumps(create_payload),
            headers=dict(header, **{'Content-Type': 'application/json'}),
        )
        self.assertEqual(response2.status_code, 200)
        data2 = json.loads(response2.data)
        self.assertEqual(data2['id'], data['id'])

    def test_update_visibility_to_hidden(self):
        self.seed_static_data()
        header = self.get_auth_header_for('guest@test.com')
        payload = {'event_id': self.event_id, 'visibility': 'hidden'}
        response = self.app.put(
            '/api/v1/profile',
            data=json.dumps(payload),
            headers=dict(header, **{'Content-Type': 'application/json'}),
        )
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertEqual(data['visibility'], 'hidden')

    def make_guest_an_organiser(self, event_id=None):
        self.add_organiser(event_id or self.event_id, user_id=self.guest_id)

    def get_own_profile(self):
        header = self.get_auth_header_for('guest@test.com')
        response = self.app.get('/api/v1/profile?event_id={}'.format(self.event_id), headers=header)
        return json.loads(response.data)

    def test_update_visibility_to_public_and_back(self):
        self.seed_static_data()
        self.make_guest_an_organiser()
        for visibility in ('public', 'community'):
            response = self._put_profile({'visibility': visibility})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(json.loads(response.data)['visibility'], visibility)
            self.assertEqual(self.get_own_profile()['visibility'], visibility)

    def test_only_organisers_can_be_public(self):
        self.seed_static_data()
        self.assertFalse(self.get_own_profile()['can_be_public'])
        response = self._put_profile({'visibility': 'public', 'headline': 'Unchanged'})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(json.loads(response.data)['code'], 'public_not_allowed')
        profile = self.get_own_profile()
        self.assertEqual(profile['visibility'], 'community')
        self.assertIsNone(profile['headline'])

        self.make_guest_an_organiser()
        self.assertTrue(self.get_own_profile()['can_be_public'])
        self.assertEqual(self._put_profile({'visibility': 'public'}).status_code, 200)

    def test_organiser_of_another_organisations_event_cannot_be_public(self):
        self.seed_static_data()
        other_org = self.add_organisation(name='Other Org', domain='other')
        other_event = self.add_event({'en': 'Other'}, {'en': 'Desc'}, datetime(2025, 6, 1),
                                     datetime(2025, 6, 10), 'OTHEREV', organisation_id=other_org.id)
        self.make_guest_an_organiser(other_event.id)
        self.assertFalse(self.get_own_profile()['can_be_public'])

    def test_public_profile_stays_allowed_until_a_non_organiser_leaves_it(self):
        self.seed_static_data()
        db.session.add(MemberProfile(user_id=self.guest_id, visibility='public'))
        db.session.commit()
        self.assertTrue(self.get_own_profile()['can_be_public'])
        self.assertEqual(self._put_profile({'visibility': 'public'}).status_code, 200)

        self.assertEqual(self._put_profile({'visibility': 'community'}).status_code, 200)
        self.assertFalse(self.get_own_profile()['can_be_public'])
        response = self._put_profile({'visibility': 'public'})
        self.assertEqual((response.status_code, json.loads(response.data)['code']), (400, 'public_not_allowed'))

    def test_unknown_visibility_is_ignored(self):
        self.seed_static_data()
        self.make_guest_an_organiser()
        self._put_profile({'visibility': 'public'})
        response = self._put_profile({'visibility': 'everyone'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(json.loads(response.data)['visibility'], 'public')

    PHOTO_ID = 'a' * 32

    def _put_profile(self, payload):
        header = self.get_auth_header_for('guest@test.com')
        payload = dict(payload, event_id=self.event_id)
        return self.app.put(
            '/api/v1/profile',
            data=json.dumps(payload),
            headers=dict(header, **{'Content-Type': 'application/json'}),
        )

    def _stored_photo(self):
        profile = db.session.query(MemberProfile).filter_by(user_id=self.guest_id).first()
        return profile.photo_url

    def _set_photo(self, photo_url, removed_at=None):
        profile = profile_repository.get_or_create(self.guest_id)
        profile.photo_url = photo_url
        profile.photo_removed_at = removed_at
        db.session.commit()

    def _put_with_blob(self, payload, content_type='image/jpeg', size=1000,
                       header=b'\xff\xd8\xff\xe0' + b'\x00' * 12):
        with mock.patch('app.profiles.repository.storage.get_storage_bucket') as mock_bucket:
            blob = mock_bucket.return_value.blob.return_value
            blob.content_type = content_type
            blob.size = size
            blob.download_as_bytes.return_value = header
            return self._put_profile(payload)

    def test_put_valid_photo_stores_and_returns_it(self):
        self.seed_static_data()
        response = self._put_with_blob({'photo_url': self.PHOTO_ID})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(json.loads(response.data)['photo_url'], self.PHOTO_ID)
        self.assertEqual(self._stored_photo(), self.PHOTO_ID)

    def test_put_empty_photo_clears_it(self):
        self.seed_static_data()
        self._set_photo(self.PHOTO_ID)
        response = self._put_profile({'photo_url': ''})
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(json.loads(response.data)['photo_url'])
        self.assertIsNone(self._stored_photo())

    def _assert_photo_rejected(self, response):
        self.assertEqual(response.status_code, 400)
        data = json.loads(response.data)
        self.assertEqual(data['field'], 'photo_url')
        self.assertEqual(data['message'], 'Profile photo must be a JPEG, PNG or WebP image under 2 MB')
        self.assertEqual(self._stored_photo(), 'b' * 32)
        profile = db.session.query(MemberProfile).filter_by(user_id=self.guest_id).first()
        self.assertIsNone(profile.headline)

    def test_put_photo_pdf_bytes_under_image_type_rejected(self):
        self.seed_static_data()
        self._set_photo('b' * 32)
        response = self._put_with_blob({'photo_url': self.PHOTO_ID, 'headline': 'Changed'},
                                       header=b'%PDF-1.7\n' + b'\x00' * 7)
        self._assert_photo_rejected(response)

    def test_put_photo_png_signature_accepted(self):
        self.seed_static_data()
        response = self._put_with_blob({'photo_url': self.PHOTO_ID}, content_type='image/png',
                                       header=b'\x89PNG\r\n\x1a\n' + b'\x00' * 8)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self._stored_photo(), self.PHOTO_ID)

    def test_put_photo_webp_signature_accepted(self):
        self.seed_static_data()
        response = self._put_with_blob({'photo_url': self.PHOTO_ID}, content_type='image/webp',
                                       header=b'RIFF\x10\x00\x00\x00WEBPVP8 ')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self._stored_photo(), self.PHOTO_ID)

    def test_put_photo_riff_without_webp_rejected(self):
        self.seed_static_data()
        self._set_photo('b' * 32)
        response = self._put_with_blob({'photo_url': self.PHOTO_ID, 'headline': 'Changed'},
                                       content_type='image/webp',
                                       header=b'RIFF\x10\x00\x00\x00WAVEfmt ')
        self._assert_photo_rejected(response)

    def test_put_photo_url_rejected(self):
        self.seed_static_data()
        self._set_photo('b' * 32)
        response = self._put_profile({'photo_url': 'https://example.com/me.png', 'headline': 'Changed'})
        self._assert_photo_rejected(response)

    def test_put_photo_bad_format_rejected(self):
        self.seed_static_data()
        self._set_photo('b' * 32)
        response = self._put_profile({'photo_url': 'not-a-hex-id', 'headline': 'Changed'})
        self._assert_photo_rejected(response)

    def test_put_photo_missing_blob_rejected(self):
        self.seed_static_data()
        self._set_photo('b' * 32)
        with mock.patch('app.profiles.repository.storage.get_storage_bucket') as mock_bucket:
            mock_bucket.return_value.blob.return_value.reload.side_effect = NotFound('missing')
            response = self._put_profile({'photo_url': self.PHOTO_ID, 'headline': 'Changed'})
        self._assert_photo_rejected(response)

    def test_put_photo_wrong_type_rejected(self):
        self.seed_static_data()
        self._set_photo('b' * 32)
        with mock.patch('app.profiles.repository.storage.get_storage_bucket') as mock_bucket:
            blob = mock_bucket.return_value.blob.return_value
            blob.content_type = 'application/pdf'
            blob.size = 1000
            response = self._put_profile({'photo_url': self.PHOTO_ID, 'headline': 'Changed'})
        self._assert_photo_rejected(response)

    def test_put_photo_too_large_rejected(self):
        self.seed_static_data()
        self._set_photo('b' * 32)
        with mock.patch('app.profiles.repository.storage.get_storage_bucket') as mock_bucket:
            blob = mock_bucket.return_value.blob.return_value
            blob.content_type = 'image/png'
            blob.size = 3 * 1024 * 1024
            response = self._put_profile({'photo_url': self.PHOTO_ID, 'headline': 'Changed'})
        self._assert_photo_rejected(response)

    def test_put_without_photo_key_leaves_it_unchanged(self):
        self.seed_static_data()
        self._set_photo(self.PHOTO_ID)
        response = self._put_profile({'headline': 'Hello'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self._stored_photo(), self.PHOTO_ID)

    def test_put_null_photo_leaves_it_unchanged(self):
        self.seed_static_data()
        self._set_photo(self.PHOTO_ID)
        response = self._put_profile({'photo_url': None, 'headline': 'Hello'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self._stored_photo(), self.PHOTO_ID)

    def test_put_valid_photo_resets_photo_removed_at(self):
        self.seed_static_data()
        self._set_photo(None, removed_at=datetime(2026, 11, 1, 12, 0, 0))
        header = self.get_auth_header_for('guest@test.com')
        response = self.app.get('/api/v1/profile?event_id={}'.format(self.event_id), headers=header)
        self.assertEqual(json.loads(response.data)['photo_removed_at'], '2026-11-01T12:00:00Z')

        response = self._put_with_blob({'photo_url': self.PHOTO_ID})
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(json.loads(response.data)['photo_removed_at'])
        profile = db.session.query(MemberProfile).filter_by(user_id=self.guest_id).first()
        self.assertIsNone(profile.photo_removed_at)

    def test_photo_removed_at_not_in_view_response(self):
        self.seed_static_data()
        self._set_photo(None, removed_at=datetime(2026, 11, 1, 12, 0, 0))
        header = self.get_auth_header_for('guest@test.com')
        response = self.app.get(
            '/api/v1/profile/view?event_id={}&user_id={}'.format(self.event_id, self.guest_id), headers=header)
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('photo_removed_at', json.loads(response.data))

    def test_list_community_excludes_hidden_profiles(self):
        self.seed_static_data()
        second_guest = self.add_user('guest2@test.com', 'Second', 'Guest')
        second_guest_id = second_guest.id
        offer2 = Offer(
            user_id=second_guest_id,
            event_id=self.event_id,
            offer_date=datetime.now(),
            expiry_date=datetime.now() + timedelta(days=15),
            payment_required=False,
            candidate_response=True,
        )
        db.session.add(offer2)
        db.session.commit()
        hidden_profile = MemberProfile(user_id=second_guest_id)
        hidden_profile.visibility = 'hidden'
        db.session.add(hidden_profile)
        db.session.commit()

        header = self.get_auth_header_for('guest@test.com')
        response = self.app.get('/api/v1/profile/list?event_id={}'.format(self.event_id), headers=header)
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        user_ids = [p['user_id'] for p in data]
        self.assertIn(self.guest_id, user_ids)
        self.assertNotIn(second_guest_id, user_ids)

    def test_public_profiles_are_visible_to_attendees(self):
        self.seed_static_data()
        second_guest_id = self.add_user('guest2@test.com', 'Second', 'Guest').id
        db.session.add(Offer(
            user_id=second_guest_id,
            event_id=self.event_id,
            offer_date=datetime.now(),
            expiry_date=datetime.now() + timedelta(days=15),
            payment_required=False,
            candidate_response=True,
        ))
        db.session.add(MemberProfile(user_id=second_guest_id, visibility='public', headline='Hi'))
        db.session.commit()

        header = self.get_auth_header_for('guest@test.com')
        response = self.app.get('/api/v1/profile/list?event_id={}'.format(self.event_id), headers=header)
        self.assertIn(second_guest_id, [p['user_id'] for p in json.loads(response.data)])
        response = self.app.get(
            '/api/v1/profile/view?event_id={}&user_id={}'.format(self.event_id, second_guest_id),
            headers=header,
        )
        data = json.loads(response.data)
        self.assertEqual(data['headline'], 'Hi')
        self.assertFalse(data.get('hidden', False))

    def test_view_another_profile(self):
        self.seed_static_data()
        profile = MemberProfile(user_id=self.guest_id)
        profile.headline = 'Hello'
        db.session.add(profile)
        db.session.commit()

        second_guest = self.add_user('guest2@test.com', 'Second', 'Guest')
        second_guest_id = second_guest.id
        offer2 = Offer(
            user_id=second_guest_id,
            event_id=self.event_id,
            offer_date=datetime.now(),
            expiry_date=datetime.now() + timedelta(days=15),
            payment_required=False,
            candidate_response=True,
        )
        db.session.add(offer2)
        db.session.commit()

        header = self.get_auth_header_for('guest2@test.com')
        response = self.app.get(
            '/api/v1/profile/view?event_id={}&user_id={}'.format(self.event_id, self.guest_id),
            headers=header,
        )
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertEqual(data['headline'], 'Hello')
        self.assertFalse(data.get('hidden', False))

    def test_view_hidden_profile_returns_minimal(self):
        self.seed_static_data()
        hidden_profile = MemberProfile(user_id=self.guest_id)
        hidden_profile.visibility = 'hidden'
        db.session.add(hidden_profile)
        db.session.commit()

        second_guest = self.add_user('guest2@test.com', 'Second', 'Guest')
        second_guest_id = second_guest.id
        offer2 = Offer(
            user_id=second_guest_id,
            event_id=self.event_id,
            offer_date=datetime.now(),
            expiry_date=datetime.now() + timedelta(days=15),
            payment_required=False,
            candidate_response=True,
        )
        db.session.add(offer2)
        db.session.commit()

        header = self.get_auth_header_for('guest2@test.com')
        response = self.app.get(
            '/api/v1/profile/view?event_id={}&user_id={}'.format(self.event_id, self.guest_id),
            headers=header,
        )
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertTrue(data['hidden'])
        self.assertNotIn('headline', data)
        self.assertNotIn('about', data)

    def test_non_guest_cannot_list_profiles(self):
        self.seed_static_data()
        header = self.get_auth_header_for('nonguesttest@test.com')
        response = self.app.get('/api/v1/profile/list?event_id={}'.format(self.event_id), headers=header)
        self.assertEqual(response.status_code, 403)

    def test_non_guest_cannot_view_profile(self):
        self.seed_static_data()
        header = self.get_auth_header_for('nonguesttest@test.com')
        response = self.app.get(
            '/api/v1/profile/view?event_id={}&user_id={}'.format(self.event_id, self.guest_id),
            headers=header,
        )
        self.assertEqual(response.status_code, 403)

    def test_profile_put_public_rejected_does_not_create_profile(self):
        self.seed_static_data()
        header = self.get_auth_header_for('guest@test.com')
        response = self.app.put(
            '/api/v1/profile',
            data=json.dumps({'visibility': 'public', 'headline': 'Should Not Save'}),
            content_type='application/json',
            headers=header,
        )
        self.assertEqual(response.status_code, 400)
        self.assertIsNone(
            db.session.query(MemberProfile).filter_by(user_id=self.guest_id).first()
        )

    def test_profile_put_rolls_back_scalars_when_links_fail(self):
        self.seed_static_data()
        header = self.get_auth_header_for('guest@test.com')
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
                    headers=header,
                )
        self.assertIsNone(
            db.session.query(MemberProfile).filter_by(user_id=self.guest_id).first()
        )


class ConsentAPITest(ApiTestCase):

    def seed_static_data(self):
        self.add_organisation('Deep Learning Indaba', 'blah.png', 'blah_big.png', 'deeplearningindaba')
        self.user = self.add_user('user@test.com', 'Test', 'User')
        self.user_id = self.user.id
        self.event = self.add_event(
            {'en': 'Consent Event'}, {'en': 'Desc'},
            datetime(2025, 6, 1), datetime(2025, 6, 10), 'CONEV'
        )
        self.event_id = self.event.id

    def test_record_consent_appends_row(self):
        self.seed_static_data()
        header = self.get_auth_header_for('user@test.com')
        payload = {'event_id': self.event_id, 'consent_type': 'longitudinal_use', 'granted': True}
        response = self.app.post(
            '/api/v1/consent',
            data=json.dumps(payload),
            headers=dict(header, **{'Content-Type': 'application/json'}),
        )
        self.assertEqual(response.status_code, 201)
        data = json.loads(response.data)
        self.assertTrue(data['granted'])
        self.assertEqual(data['consent_type'], 'longitudinal_use')

        rows = db.session.query(UserConsent).filter_by(user_id=self.user_id).all()
        self.assertEqual(len(rows), 1)

    def test_record_consent_twice_appends_both_rows(self):
        self.seed_static_data()
        header = self.get_auth_header_for('user@test.com')
        payload = {'event_id': self.event_id, 'consent_type': 'longitudinal_use', 'granted': True}
        self.app.post(
            '/api/v1/consent',
            data=json.dumps(payload),
            headers=dict(header, **{'Content-Type': 'application/json'}),
        )
        payload2 = {'event_id': self.event_id, 'consent_type': 'longitudinal_use', 'granted': False}
        self.app.post(
            '/api/v1/consent',
            data=json.dumps(payload2),
            headers=dict(header, **{'Content-Type': 'application/json'}),
        )
        rows = db.session.query(UserConsent).filter_by(user_id=self.user_id).all()
        self.assertEqual(len(rows), 2)

    def test_get_consent_returns_latest_state(self):
        self.seed_static_data()
        header = self.get_auth_header_for('user@test.com')
        for granted in [True, False]:
            payload = {'event_id': self.event_id, 'consent_type': 'longitudinal_use', 'granted': granted}
            self.app.post(
                '/api/v1/consent',
                data=json.dumps(payload),
                headers=dict(header, **{'Content-Type': 'application/json'}),
            )
        response = self.app.get('/api/v1/consent?event_id={}'.format(self.event_id), headers=header)
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertEqual(len(data), 1)
        self.assertFalse(data[0]['granted'])
