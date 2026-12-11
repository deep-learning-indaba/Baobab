from app.forms.user_lookup import resolve_lookup_user
from app.utils.testing import ApiTestCase


class ResolveLookupUserTest(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.org_id = self.add_organisation('Org', 'org').id
        self.other_org_id = self.add_organisation('Other', 'other').id

    def test_matching_user(self):
        user_id = self.add_user('person@example.com', organisation_id=self.org_id).id
        self.assertEqual(resolve_lookup_user('person@example.com', self.org_id).id, user_id)

    def test_case_and_whitespace_ignored(self):
        user_id = self.add_user('person@example.com', organisation_id=self.org_id).id
        self.assertEqual(resolve_lookup_user('  Person@Example.COM ', self.org_id).id, user_id)

    def test_no_match(self):
        self.add_user('person@example.com', organisation_id=self.org_id)
        self.assertIsNone(resolve_lookup_user('someone@example.com', self.org_id))

    def test_blank_email(self):
        self.assertIsNone(resolve_lookup_user('  ', self.org_id))
        self.assertIsNone(resolve_lookup_user(None, self.org_id))

    def test_other_organisation(self):
        self.add_user('person@example.com', organisation_id=self.other_org_id)
        self.assertIsNone(resolve_lookup_user('person@example.com', self.org_id))

    def test_inactive(self):
        self.add_user('person@example.com', organisation_id=self.org_id,
                      post_create_fn=lambda u: setattr(u, 'active', False))
        self.assertIsNone(resolve_lookup_user('person@example.com', self.org_id))

    def test_deleted(self):
        self.add_user('person@example.com', organisation_id=self.org_id,
                      post_create_fn=lambda u: setattr(u, 'is_deleted', True))
        self.assertIsNone(resolve_lookup_user('person@example.com', self.org_id))

    def test_unverified(self):
        self.add_user('person@example.com', organisation_id=self.org_id,
                      post_create_fn=lambda u: setattr(u, 'verified_email', False))
        self.assertIsNone(resolve_lookup_user('person@example.com', self.org_id))
