from unittest import mock

from google.cloud.exceptions import NotFound

from app import db
from app.events.models import Event, EventRole
from app.sponsors import repository as sponsor_repository
from app.sponsors.models import Sponsor, SponsorDocument, SponsorSocialLink, SponsorStatus, SponsorTier, \
    sponsor_category
from app.tags.models import Tag, TagType
from app.users.models import AppUser
from app.utils.file_validation import validate_file_id
from app.utils.testing import ApiTestCase


class SponsorModelsTest(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.user_id = self.add_user('rep@user.com').id
        self.admin_id = self.add_user('admin@user.com', is_admin=True).id
        self.event_id = self.add_event().id
        self.sponsor_id = self.make_sponsor('One')
        self.other_sponsor_id = self.make_sponsor('Two')

    def make_sponsor(self, name):
        sponsor = Sponsor(event_id=self.event_id, name=name, tier=SponsorTier.GOLD)
        db.session.add(sponsor)
        db.session.commit()
        return sponsor.id

    def event(self):
        return db.session.query(Event).get(self.event_id)

    def user(self, user_id):
        return db.session.query(AppUser).get(user_id)

    def test_sponsor_defaults_to_draft(self):
        self.assertEqual(db.session.query(Sponsor).get(self.sponsor_id).status, SponsorStatus.DRAFT)

    def test_add_event_role_allows_one_row_per_sponsor(self):
        event = self.event()
        self.assertTrue(event.add_event_role('sponsor-rep', self.user_id, sponsor_id=self.sponsor_id))
        self.assertTrue(event.add_event_role('sponsor-rep', self.user_id, sponsor_id=self.other_sponsor_id))
        db.session.commit()
        self.assertFalse(event.add_event_role('sponsor-rep', self.user_id, sponsor_id=self.sponsor_id))
        self.assertFalse(event.add_event_role('sponsor-rep', self.user_id, sponsor_id=self.other_sponsor_id))
        self.assertEqual(EventRole.query.filter_by(role='sponsor-rep').count(), 2)

    def test_add_event_role_without_sponsor_still_dedupes(self):
        event = self.event()
        self.assertTrue(event.add_event_role('reviewer', self.user_id))
        self.assertFalse(event.add_event_role('reviewer', self.user_id))
        self.assertTrue(event.add_event_role('sponsor-rep', self.user_id, sponsor_id=self.sponsor_id))

    def test_is_sponsor_rep_only_for_linked_sponsor(self):
        self.event().add_event_role('sponsor-rep', self.user_id, sponsor_id=self.sponsor_id)
        db.session.commit()
        user = self.user(self.user_id)
        self.assertTrue(user.is_sponsor_rep(self.event_id, self.sponsor_id))
        self.assertFalse(user.is_sponsor_rep(self.event_id, self.other_sponsor_id))
        self.assertTrue(user.is_sponsor_rep(self.event_id))
        self.assertFalse(user.is_sponsor_rep(self.event_id + 1))
        self.assertEqual(user.sponsor_rep_ids(self.event_id), {self.sponsor_id})

    def test_site_admin_is_not_a_sponsor_rep(self):
        admin = self.user(self.admin_id)
        self.assertFalse(admin.is_sponsor_rep(self.event_id, self.sponsor_id))
        self.assertFalse(admin.is_sponsor_rep(self.event_id))
        self.assertEqual(admin.sponsor_rep_ids(self.event_id), set())

    def test_sponsor_category_tag_type(self):
        tag = self.add_tag(self.event_id, 'SPONSOR_CATEGORY')
        self.assertEqual(db.session.query(Tag).get(tag.id).tag_type, TagType.SPONSOR_CATEGORY)

    def test_delete_removes_dependents(self):
        tag_id = self.add_tag(self.event_id, 'SPONSOR_CATEGORY').id
        sponsor = db.session.query(Sponsor).get(self.sponsor_id)
        sponsor.categories.append(db.session.query(Tag).get(tag_id))
        sponsor.social_links.append(SponsorSocialLink(platform='x', url='https://x.com/a'))
        sponsor.documents.append(SponsorDocument(title={'en': 'Brochure'}, doc_type='brochure',
                                                 url='https://example.com/b.pdf'))
        self.event().add_event_role('sponsor-rep', self.user_id, sponsor_id=self.sponsor_id)
        self.event().add_event_role('sponsor-rep', self.user_id, sponsor_id=self.other_sponsor_id)
        db.session.commit()

        sponsor_repository.delete(db.session.query(Sponsor).get(self.sponsor_id))

        self.assertIsNone(db.session.query(Sponsor).get(self.sponsor_id))
        self.assertEqual(SponsorSocialLink.query.count(), 0)
        self.assertEqual(SponsorDocument.query.count(), 0)
        self.assertEqual(db.session.execute(sponsor_category.select()).fetchall(), [])
        self.assertEqual([r.sponsor_id for r in EventRole.query.filter_by(role='sponsor-rep')],
                         [self.other_sponsor_id])
        self.assertIsNotNone(db.session.query(Tag).get(tag_id))
        self.assertIsNotNone(db.session.query(Sponsor).get(self.other_sponsor_id))


class ValidateFileIdTest(ApiTestCase):
    FILE_ID = 'a' * 32
    TYPES = {'image/png', 'image/jpeg'}

    def setUp(self):
        super().setUp()
        patch = mock.patch('app.utils.file_validation.storage.get_storage_bucket')
        self.bucket = patch.start().return_value
        self.addCleanup(patch.stop)

    def test_bad_ids(self):
        for bad in (None, 5, '', 'short', 'A' * 32, 'g' * 32, 'a' * 33):
            self.assertEqual(validate_file_id(bad, self.TYPES), 'invalid_file_id', bad)
        self.bucket.blob.assert_not_called()

    def test_missing_blob(self):
        self.bucket.blob.return_value.reload.side_effect = NotFound('gone')
        self.assertEqual(validate_file_id(self.FILE_ID, self.TYPES), 'file_not_found')

    def test_wrong_type(self):
        self.bucket.blob.return_value.content_type = 'image/svg+xml'
        self.assertEqual(validate_file_id(self.FILE_ID, self.TYPES), 'invalid_file_type')

    def test_ok(self):
        self.bucket.blob.return_value.content_type = 'image/png'
        self.assertIsNone(validate_file_id(self.FILE_ID, self.TYPES))
        self.bucket.blob.assert_called_once_with(self.FILE_ID)
