import itertools

from app.forms.user_lookup import is_linkable_user, linkable_users_query, resolve_lookup_user
from app.users.models import AppUser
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

    def test_query_and_check_agree(self):
        flags = itertools.product((True, False), (True, False), (True, False), (self.org_id, self.other_org_id))
        for index, (active, deleted, verified, org_id) in enumerate(flags):
            def set_flags(user, active=active, deleted=deleted, verified=verified):
                user.active, user.is_deleted, user.verified_email = active, deleted, verified
            self.add_user('p{}@example.com'.format(index), organisation_id=org_id, post_create_fn=set_flags)
        from_query = {u.id for u in linkable_users_query(self.org_id)}
        from_check = {u.id for u in AppUser.query.all() if is_linkable_user(u, self.org_id)}
        self.assertEqual(from_query, from_check)
        self.assertEqual(len(from_query), 1)
