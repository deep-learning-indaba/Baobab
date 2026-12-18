import json

from app import db
from app.organisers.models import OrganiserCommittee, OrganiserRole
from app.organisation.resolver import OrganisationResolver
from app.utils.testing import ApiTestCase


class OrganiserApiTestBase(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.other_org_id = self.add_organisation(domain='otherorg', name='Other Org').id
        self.add_user(email='admin@user.com', is_admin=True)
        self.add_user(email='user@user.com')
        self.add_user(email='other@admin.com', is_admin=True, organisation_id=self.other_org_id)
        self.admin = self.get_auth_header_for('admin@user.com')
        self.user = self.get_auth_header_for('user@user.com')
        response = self.app.post('api/v1/authenticate', data={'email': 'other@admin.com', 'password': 'abc'},
                                 headers={'Origin': 'https://baobab.otherorg.com'})
        self.other_admin = {'Authorization': json.loads(response.data)['token']}
        self.event_id = self.add_event(key='E1', languages=['en', 'fr']).id
        self.other_event_id = self.add_event(key='E2').id
        self.other_org_event_id = self.add_event(key='E3', organisation_id=self.other_org_id).id
        self.base = '/api/v1/events/{}'.format(self.event_id)

    def tearDown(self):
        OrganisationResolver.reset_cache()
        super().tearDown()

    def call(self, method, path, body=None, header=None):
        kwargs = {'headers': header if header is not None else self.admin}
        if body is not None:
            kwargs.update(data=json.dumps(body), content_type='application/json')
        return getattr(self.app, method)(self.base + path, **kwargs)

    def data(self, response):
        return json.loads(response.data)

    def assert_error(self, response, status, code, **fields):
        """The response has this status, error code and these extra fields."""
        data = self.data(response)
        self.assertEqual((response.status_code, data.get('code')), (status, code), data)
        self.assertIn('message', data)
        for key, value in fields.items():
            self.assertEqual(data.get(key), value, key)

    def committee(self, name='C', parent_id=None, sort_order=0, event_id=None):
        return self.add_organiser_committee(event_id or self.event_id, {'en': name}, parent_id=parent_id,
                                            sort_order=sort_order).id

    def role(self, name='Chair', event_id=None):
        return self.add_organiser_role(event_id or self.event_id, {'en': name}).id

    def orders(self, parent_id=None):
        db.session.expire_all()
        rows = (OrganiserCommittee.query.filter_by(event_id=self.event_id, parent_id=parent_id)
                .order_by(OrganiserCommittee.sort_order, OrganiserCommittee.id).all())
        return [(c.id, c.sort_order) for c in rows]


class OrganiserAdminApiTest(OrganiserApiTestBase):
    # Committees

    def test_create_committee_last_among_siblings(self):
        first = self.committee('A', sort_order=0)
        response = self.call('post', '/organiser-committees', {
            'name': {'en': ' B ', 'fr': ' '}, 'heading': {'en': 'Lead'}, 'email': 'b@x.org'})
        self.assertEqual(response.status_code, 201)
        data = self.data(response)
        self.assertEqual(data['name'], {'en': 'B'})
        self.assertEqual(data['heading'], {'en': 'Lead'})
        self.assertEqual(data['sort_order'], 1)
        self.assertTrue(data['show_email'])
        self.assertEqual(data['members'], [])
        self.assertEqual([c[0] for c in self.orders()], [first, data['id']])

    def test_rename_committee_and_absent_keys_unchanged(self):
        committee_id = self.add_organiser_committee(
            self.event_id, {'en': 'Old'}, email='a@x.org', show_email=False).id
        response = self.call('put', '/organiser-committees/{}'.format(committee_id),
                             {'name': {'en': 'New', 'fr': 'Nouveau'}})
        self.assertEqual(response.status_code, 200)
        data = self.data(response)
        self.assertEqual(data['name'], {'en': 'New', 'fr': 'Nouveau'})
        self.assertEqual(data['email'], 'a@x.org')
        self.assertFalse(data['show_email'])

    def test_null_clears_optional_keys(self):
        parent_id = self.committee('P')
        committee_id = self.add_organiser_committee(
            self.event_id, {'en': 'C'}, parent_id=parent_id, email='a@x.org').id
        response = self.call('put', '/organiser-committees/{}'.format(committee_id),
                             {'email': None, 'heading': None, 'parent_id': None})
        data = self.data(response)
        self.assertIsNone(data['email'])
        self.assertIsNone(data['heading'])
        self.assertIsNone(data['parent_id'])

    def test_nest_committee_lands_last_and_renumbers_old_siblings(self):
        a = self.committee('A', sort_order=0)
        b = self.committee('B', sort_order=1)
        c = self.committee('C', sort_order=2)
        child = self.committee('Child', parent_id=a, sort_order=0)
        response = self.call('put', '/organiser-committees/{}'.format(b), {'parent_id': a})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.data(response)['sort_order'], 1)
        self.assertEqual(self.orders(a), [(child, 0), (b, 1)])
        self.assertEqual(self.orders(), [(a, 0), (c, 1)])

    def test_reorder_within_parent(self):
        a = self.committee('A', sort_order=0)
        b = self.committee('B', sort_order=1)
        c = self.committee('C', sort_order=2)
        response = self.call('put', '/organiser-committees/order',
                             {'parent_id': None, 'ordered_ids': [c, a, b]})
        self.assertEqual(response.status_code, 200)
        self.assertEqual([x['id'] for x in self.data(response)], [c, a, b])
        self.assertEqual(self.orders(), [(c, 0), (a, 1), (b, 2)])

    def test_reorder_children(self):
        parent = self.committee('P')
        x = self.committee('X', parent_id=parent, sort_order=0)
        y = self.committee('Y', parent_id=parent, sort_order=1)
        response = self.call('put', '/organiser-committees/order', {'parent_id': parent, 'ordered_ids': [y, x]})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.orders(parent), [(y, 0), (x, 1)])

    def test_bad_reorder_returns_400_and_changes_nothing(self):
        a = self.committee('A', sort_order=0)
        b = self.committee('B', sort_order=1)
        child = self.committee('Child', parent_id=a)
        other = self.committee('Other', event_id=self.other_event_id)
        bodies = [
            ({'parent_id': None, 'ordered_ids': [b]}, 'list_changed'),
            ({'parent_id': None, 'ordered_ids': [b, a, other]}, 'list_changed'),
            ({'parent_id': None, 'ordered_ids': [b, a, a]}, 'list_changed'),
            ({'parent_id': None, 'ordered_ids': [b, a, child]}, 'list_changed'),
            ({'parent_id': a, 'ordered_ids': [b]}, 'list_changed'),
            ({'parent_id': other, 'ordered_ids': []}, 'list_changed'),
            ({'parent_id': None}, 'invalid_request'),
            ({'ordered_ids': [b, a]}, 'invalid_request'),
        ]
        for body, code in bodies:
            response = self.call('put', '/organiser-committees/order', body)
            self.assert_error(response, 400, code)
        self.assertEqual(self.orders(), [(a, 0), (b, 1)])

    def test_nesting_rules_return_400(self):
        a = self.committee('A')
        child = self.committee('Child', parent_id=a)
        b = self.committee('B')
        other = self.committee('Other', event_id=self.other_event_id)
        cases = [
            (child, {'parent_id': child}, 'own_parent'),
            (b, {'parent_id': child}, 'nesting_too_deep'),
            (b, {'parent_id': other}, 'parent_not_found'),
            (a, {'parent_id': b}, 'subcommittees_cannot_nest'),
            (b, {'parent_id': 'x'}, 'invalid_request'),
        ]
        for committee_id, body, code in cases:
            response = self.call('put', '/organiser-committees/{}'.format(committee_id), body)
            self.assert_error(response, 400, code, field='parent_id')
        for body in ({'name': {'en': 'X'}, 'parent_id': child}, {'name': {'en': 'X'}, 'parent_id': other}):
            self.assertEqual(self.call('post', '/organiser-committees', body).status_code, 400)
        db.session.expire_all()
        self.assertIsNone(OrganiserCommittee.query.get(a).parent_id)
        self.assertIsNone(OrganiserCommittee.query.get(b).parent_id)
        self.assertEqual(OrganiserCommittee.query.count(), 4)

    def test_delete_committee_renumbers_siblings(self):
        a = self.committee('A', sort_order=0)
        b = self.committee('B', sort_order=1)
        c = self.committee('C', sort_order=2)
        response = self.call('delete', '/organiser-committees/{}'.format(b))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.data(response), {})
        self.assertEqual(self.orders(), [(a, 0), (c, 1)])

    def test_delete_committee_with_subcommittees_is_409(self):
        a = self.committee('A')
        self.committee('Child', parent_id=a)
        response = self.call('delete', '/organiser-committees/{}'.format(a))
        self.assertEqual(response.status_code, 409)
        self.assertEqual(OrganiserCommittee.query.count(), 2)

    def test_delete_committee_removes_memberships_and_orphaned_organisers(self):
        from app.organisers.models import Organiser, OrganiserMembership
        committee_id = self.committee('A')
        kept_committee_id = self.committee('B')
        role_id = self.role()
        gone_id = self.add_organiser(self.event_id, self.add_user(email='gone@x.com').id).id
        kept_id = self.add_organiser(self.event_id, self.add_user(email='kept@x.com').id).id
        self.add_organiser_membership(gone_id, committee_id, role_id)
        self.add_organiser_membership(kept_id, committee_id, role_id)
        self.add_organiser_membership(kept_id, kept_committee_id, role_id)

        self.assertEqual(self.call('delete', '/organiser-committees/{}'.format(committee_id)).status_code, 200)
        db.session.expire_all()
        self.assertIsNone(Organiser.query.get(gone_id))
        self.assertIsNotNone(Organiser.query.get(kept_id))
        self.assertEqual(OrganiserMembership.query.count(), 1)

    def test_editor_payload(self):
        parent_b = self.committee('B', sort_order=1)
        parent_a = self.committee('A', sort_order=0)
        child_b = self.committee('B child', parent_id=parent_b)
        child_a = self.committee('A child', parent_id=parent_a)
        self.committee('Other event', event_id=self.other_event_id)
        used = self.role('Zed')
        unused = self.role('alpha')
        self.role('Not mine', event_id=self.other_event_id)
        organiser_id = self.add_organiser(self.event_id, self.add_user(email='m@x.com').id).id
        membership_id = self.add_organiser_membership(organiser_id, parent_a, used).id

        response = self.call('get', '/organisers')
        self.assertEqual(response.status_code, 200)
        data = self.data(response)
        self.assertEqual([c['id'] for c in data['committees']], [parent_a, child_a, parent_b, child_b])
        self.assertEqual(data['committees'][0]['members'], [
            {'id': membership_id, 'organiser_id': organiser_id, 'role_id': used, 'sort_order': 0}])
        self.assertEqual(data['roles'], [
            {'id': unused, 'name': {'en': 'alpha'}, 'in_use': False},
            {'id': used, 'name': {'en': 'Zed'}, 'in_use': True}])
        self.assertEqual(data['organisers'], [{
            'id': organiser_id, 'name': 'User Lastname', 'entered_name': 'User Lastname',
            'user_id': data['organisers'][0]['user_id'], 'account_email': 'm@x.com',
            'account_status': 'active', 'email': None, 'show_email': False, 'gender': None,
            'profile_public': False, 'committee_ids': [parent_a]}])

    # Roles

    def test_create_rename_delete_role(self):
        response = self.call('post', '/organiser-roles', {'name': {'en': ' Chair '}})
        self.assertEqual(response.status_code, 201)
        role_id = self.data(response)['id']
        self.assertEqual(self.data(response), {'id': role_id, 'name': {'en': 'Chair'}, 'in_use': False})

        response = self.call('put', '/organiser-roles/{}'.format(role_id), {'name': {'en': 'Co-chair'}})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.data(response)['name'], {'en': 'Co-chair'})

        self.assertEqual(self.call('delete', '/organiser-roles/{}'.format(role_id)).status_code, 200)
        self.assertEqual(OrganiserRole.query.count(), 0)

    def test_creating_duplicate_role_returns_existing(self):
        existing = self.role('Chair')
        response = self.call('post', '/organiser-roles', {'name': {'en': 'chair'}})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.data(response)['id'], existing)
        self.assertEqual(OrganiserRole.query.count(), 1)

    def test_same_role_name_in_other_event_is_not_a_duplicate(self):
        self.role('Chair', event_id=self.other_event_id)
        response = self.call('post', '/organiser-roles', {'name': {'en': 'Chair'}})
        self.assertEqual(response.status_code, 201)

    def test_delete_role_in_use_is_409(self):
        committee_id = self.committee()
        role_id = self.role()
        organiser_id = self.add_organiser(self.event_id, self.add_user(email='m@x.com').id).id
        self.add_organiser_membership(organiser_id, committee_id, role_id)
        response = self.call('delete', '/organiser-roles/{}'.format(role_id))
        self.assertEqual(response.status_code, 409)
        self.assertEqual(OrganiserRole.query.count(), 1)

    # Permissions

    def all_calls(self):
        committee_id = self.committee()
        role_id = self.role()
        return [
            ('get', '/organisers', None),
            ('post', '/organiser-committees', {'name': {'en': 'X'}}),
            ('put', '/organiser-committees/{}'.format(committee_id), {'name': {'en': 'X'}}),
            ('delete', '/organiser-committees/{}'.format(committee_id), None),
            ('put', '/organiser-committees/order', {'parent_id': None, 'ordered_ids': [committee_id]}),
            ('post', '/organiser-roles', {'name': {'en': 'X'}}),
            ('put', '/organiser-roles/{}'.format(role_id), {'name': {'en': 'X'}}),
            ('delete', '/organiser-roles/{}'.format(role_id), None),
        ]

    def assert_all_calls(self, status, header):
        for method, path, body in self.all_calls_cached:
            response = self.call(method, path, body, header=header)
            self.assertEqual(response.status_code, status, (method, path))
        db.session.expire_all()
        self.assertEqual(OrganiserCommittee.query.count(), 1)
        self.assertEqual(OrganiserRole.query.count(), 1)

    def test_no_token_is_401(self):
        self.all_calls_cached = self.all_calls()
        self.assert_all_calls(401, {})

    def test_user_without_role_is_403(self):
        self.all_calls_cached = self.all_calls()
        self.assert_all_calls(403, self.user)

    def test_admin_of_other_organisation_is_403(self):
        self.all_calls_cached = self.all_calls()
        self.assert_all_calls(403, self.other_admin)

    def test_event_of_other_organisation_is_404(self):
        self.all_calls_cached = self.all_calls()
        self.base = '/api/v1/events/{}'.format(self.other_org_event_id)
        for method, path, body in self.all_calls_cached:
            response = self.call(method, path, body)
            self.assertEqual(response.status_code, 404, (method, path))
        self.assertEqual(self.call('get', '/organisers').status_code, 404)

    def test_unknown_event_is_404(self):
        self.base = '/api/v1/events/99999'
        self.assertEqual(self.call('get', '/organisers').status_code, 404)

    def test_committee_and_role_from_other_event_are_404(self):
        committee_id = self.committee(event_id=self.other_event_id)
        role_id = self.role(event_id=self.other_event_id)
        calls = [
            ('put', '/organiser-committees/{}'.format(committee_id), {'name': {'en': 'X'}}),
            ('delete', '/organiser-committees/{}'.format(committee_id), None),
            ('put', '/organiser-roles/{}'.format(role_id), {'name': {'en': 'X'}}),
            ('delete', '/organiser-roles/{}'.format(role_id), None),
        ]
        for method, path, body in calls:
            self.assertEqual(self.call(method, path, body).status_code, 404, (method, path))
        self.assertEqual(OrganiserCommittee.query.count(), 1)
        self.assertEqual(OrganiserRole.query.count(), 1)

    # Validation

    def test_name_requires_primary_language(self):
        for name in ({}, {'fr': 'Seulement'}, {'en': '  '}, {'en': None}, None, 'text'):
            for path in ('/organiser-committees', '/organiser-roles'):
                response = self.call('post', path, {'name': name})
                self.assert_error(response, 400, 'required', field='name')
        self.assertEqual(self.call('post', '/organiser-committees').status_code, 400)
        self.assertEqual(OrganiserCommittee.query.count(), 0)
        self.assertEqual(OrganiserRole.query.count(), 0)

    def test_name_rejects_unknown_language(self):
        response = self.call('post', '/organiser-committees', {'name': {'en': 'A', 'de': 'B'}})
        self.assert_error(response, 400, 'unknown_language', field='name', language='de')
        response = self.call('post', '/organiser-committees', {'name': {'en': 'A'}, 'heading': {'de': 'B'}})
        self.assert_error(response, 400, 'unknown_language', field='heading', language='de')

    def test_name_length_limits(self):
        self.assert_error(self.call('post', '/organiser-committees', {'name': {'en': 'x' * 101}}),
                          400, 'too_long', field='name', max=100, language='en')
        self.assert_error(self.call('post', '/organiser-committees', {'name': {'en': 'A', 'fr': 'x' * 101}}),
                          400, 'too_long', field='name', max=100, language='fr')
        response = self.call('post', '/organiser-committees', {'name': {'en': 'A'}, 'heading': {'en': 'x' * 101}})
        self.assert_error(response, 400, 'too_long', field='heading', max=100)
        self.assertEqual(self.call('post', '/organiser-committees',
                                   {'name': {'en': 'x' * 100}}).status_code, 201)
        self.assert_error(self.call('post', '/organiser-roles', {'name': {'en': 'x' * 61}}),
                          400, 'too_long', field='name', max=60)
        self.assertEqual(self.call('post', '/organiser-roles', {'name': {'en': 'x' * 60}}).status_code, 201)

    def test_blank_secondary_language_is_dropped(self):
        response = self.call('post', '/organiser-committees',
                             {'name': {'en': 'A', 'fr': '   '}, 'heading': {'en': ' ', 'fr': ' '}})
        data = self.data(response)
        self.assertEqual(data['name'], {'en': 'A'})
        self.assertIsNone(data['heading'])
        response = self.call('post', '/organiser-roles', {'name': {'en': 'R', 'fr': ''}})
        self.assertEqual(self.data(response)['name'], {'en': 'R'})

    def test_email_validation(self):
        for email in ('nope', 'a@@b', '@b.org', 'a@', 'a' * 250 + '@b.org', 'a b@x.org', 'a@x .org'):
            response = self.call('post', '/organiser-committees', {'name': {'en': 'A'}, 'email': email})
            self.assert_error(response, 400, 'invalid_email', field='email')
        response = self.call('post', '/organiser-committees', {'name': {'en': 'A'}, 'email': 5})
        self.assert_error(response, 400, 'not_text', field='email')


class OrganiserPeopleApiTest(OrganiserApiTestBase):
    """Members, memberships and organisers."""

    def person(self, email='m@x.com', **kwargs):
        return self.add_user(email=email, **kwargs).id

    def seat(self, user_id, committee_id, role_id, sort_order=0, event_id=None):
        """Returns (organiser id, membership id), reusing the user's organiser for the event."""
        from app.organisers.models import Organiser
        event_id = event_id or self.event_id
        organiser = Organiser.query.filter_by(event_id=event_id, user_id=user_id).first()
        organiser_id = organiser.id if organiser else self.add_organiser(event_id, user_id).id
        return organiser_id, self.add_organiser_membership(organiser_id, committee_id, role_id, sort_order).id

    def add_member(self, committee_id, role_id, **body):
        body['role_id'] = role_id
        return self.call('post', '/organiser-committees/{}/members'.format(committee_id), body)

    def organisers(self):
        return self.data(self.call('get', '/organisers'))['organisers']

    # Adding people

    def test_add_new_person_without_account(self):
        committee_id = self.committee()
        role_id = self.role()
        response = self.add_member(committee_id, role_id, name='  Ama   Example ')
        self.assertEqual(response.status_code, 201)
        data = self.data(response)
        self.assertEqual((data['membership']['committee_id'], data['membership']['role_id'],
                          data['membership']['sort_order']), (committee_id, role_id, 0))
        person = data['organiser']
        self.assertEqual((person['name'], person['entered_name'], person['account_status'], person['user_id'],
                          person['account_email'], person['email'], person['show_email']),
                         ('Ama Example', 'Ama Example', 'none', None, None, None, False))
        self.assertEqual(person['committee_ids'], [committee_id])
        self.assertEqual(self.organisers(), [person])

    def test_add_new_person_with_unmatched_email_stays_unlinked(self):
        committee_id = self.committee()
        response = self.add_member(committee_id, self.role(), name='Kofi', email=' kofi@example.org ')
        person = self.data(response)['organiser']
        self.assertEqual((person['email'], person['account_status'], person['show_email']),
                         ('kofi@example.org', 'none', False))

    def test_add_new_person_auto_links_on_exact_email_match(self):
        committee_id = self.committee()
        user_id = self.person('ada@x.com')
        response = self.add_member(committee_id, self.role(), name='Ada typed', email=' ADA@x.com ')
        self.assertEqual(response.status_code, 201)
        person = self.data(response)['organiser']
        self.assertEqual((person['user_id'], person['account_status'], person['account_email']),
                         (user_id, 'active', 'ada@x.com'))
        self.assertEqual((person['name'], person['entered_name'], person['email'], person['show_email']),
                         ('User Lastname', 'Ada typed', 'ADA@x.com', False))

    def test_unusable_email_matches_do_not_link(self):
        committee_id = self.committee()
        role_id = self.role()
        self.add_user(email='unverified@x.com', post_create_fn=lambda u: setattr(u, 'verified_email', False))
        self.add_user(email='inactive@x.com', post_create_fn=lambda u: setattr(u, 'active', False))
        self.add_user(email='deleted@x.com', post_create_fn=lambda u: setattr(u, 'is_deleted', True))
        self.add_user(email='foreign@x.com', organisation_id=self.other_org_id)
        for index, email in enumerate(('unverified@x.com', 'inactive@x.com', 'deleted@x.com', 'foreign@x.com')):
            response = self.add_member(committee_id, role_id, name='P{}'.format(index), email=email)
            self.assertEqual(response.status_code, 201, email)
            self.assertEqual(self.data(response)['organiser']['account_status'], 'none', email)

    def test_add_new_person_whose_account_is_already_linked_is_409(self):
        committee_id = self.committee()
        role_id = self.role()
        self.person('ada@x.com')
        first = self.data(self.add_member(committee_id, role_id, name='Ada', email='ada@x.com'))['organiser']
        other_committee = self.committee('B')
        response = self.add_member(other_committee, role_id, name='Someone', email='ada@x.com')
        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.data(response)['organiser_id'], first['id'])
        self.assertEqual(self.data(response)['name'], 'User Lastname')
        self.assertEqual(len(self.organisers()), 1)

    def test_add_new_person_link_race_is_409(self):
        from unittest import mock
        from app.organisers import api as organisers_api
        committee_id = self.committee()
        role_id = self.role()
        self.person('ada@x.com')
        first = self.data(self.add_member(committee_id, role_id, name='Ada', email='ada@x.com'))['organiser']
        original = organisers_api._already_linked
        calls = []

        def racing(event_id, linked_user_id, exclude_id=None):
            calls.append(1)
            return None if len(calls) == 1 else original(event_id, linked_user_id, exclude_id)

        with mock.patch.object(organisers_api, '_already_linked', racing):
            response = self.add_member(self.committee('B'), role_id, name='Someone', email='ada@x.com')
        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.data(response)['organiser_id'], first['id'])
        self.assertEqual(len(self.organisers()), 1)

    def test_add_existing_person_to_second_committee(self):
        first = self.committee('A')
        second = self.committee('B')
        role_id = self.role()
        person = self.data(self.add_member(first, role_id, name='Ama'))['organiser']
        self.add_member(first, role_id, name='Kofi')
        response = self.add_member(second, role_id, organiser_id=person['id'])
        self.assertEqual(response.status_code, 201)
        data = self.data(response)
        self.assertEqual(data['organiser']['committee_ids'], sorted([first, second]))
        self.assertEqual(data['membership']['organiser_id'], person['id'])
        self.assertEqual(len(self.organisers()), 2)
        self.assertEqual(self.data(self.add_member(first, role_id, name='Last'))['membership']['sort_order'], 2)

    def test_add_existing_person_twice_is_409_without_organiser_id(self):
        committee_id = self.committee()
        role_id = self.role()
        person = self.data(self.add_member(committee_id, role_id, name='Ama'))['organiser']
        response = self.add_member(committee_id, role_id, organiser_id=person['id'])
        self.assertEqual(response.status_code, 409)
        self.assertNotIn('organiser_id', self.data(response))

    def test_add_existing_person_from_other_event_is_404(self):
        committee_id = self.committee()
        other_committee = self.committee(event_id=self.other_event_id)
        other_role = self.role(event_id=self.other_event_id)
        other_person, _ = self.seat(self.person(), other_committee, other_role, event_id=self.other_event_id)
        for organiser_id in (other_person, 99999):
            response = self.add_member(committee_id, self.role(), organiser_id=organiser_id)
            self.assertEqual(response.status_code, 404, organiser_id)
        for organiser_id in ('x', None, True):
            response = self.add_member(committee_id, self.role(), organiser_id=organiser_id)
            self.assertEqual(response.status_code, 400, organiser_id)

    def test_add_member_needs_exactly_one_of_organiser_id_and_name(self):
        committee_id = self.committee()
        role_id = self.role()
        person = self.data(self.add_member(self.committee('B'), role_id, name='Ama'))['organiser']
        for body in ({}, {'organiser_id': person['id'], 'name': 'Ama'}, {'email': 'a@x.org'}):
            self.assertEqual(self.add_member(committee_id, role_id, **body).status_code, 400, body)

    def test_add_member_validates_name_email_and_role(self):
        committee_id = self.committee()
        role_id = self.role()
        other_role = self.role(event_id=self.other_event_id)
        for body in ({'name': '   '}, {'name': None}, {'name': 3}, {'name': 'x' * 201},
                     {'name': 'A', 'email': 'nope'}):
            self.assertEqual(self.add_member(committee_id, role_id, **body).status_code, 400, body)
        for bad_role in (other_role, 99999, None, 'x'):
            self.assertEqual(self.add_member(committee_id, bad_role, name='A').status_code, 400, bad_role)
        self.assertEqual(self.add_member(99999, role_id, name='A').status_code, 404)
        other_committee = self.committee(event_id=self.other_event_id)
        self.assertEqual(self.add_member(other_committee, role_id, name='A').status_code, 404)
        self.assertEqual(self.organisers(), [])

    # Memberships

    def test_change_role(self):
        committee_id = self.committee()
        old_role = self.role('Chair')
        new_role = self.role('Member')
        _, membership_id = self.seat(self.person(), committee_id, old_role)
        response = self.call('put', '/organiser-memberships/{}'.format(membership_id), {'role_id': new_role})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.data(response)['role_id'], new_role)
        other_role = self.role('Other', event_id=self.other_event_id)
        response = self.call('put', '/organiser-memberships/{}'.format(membership_id), {'role_id': other_role})
        self.assertEqual(response.status_code, 400)

    def test_reorder_members(self):
        committee_id = self.committee()
        role_id = self.role()
        _, a = self.seat(self.person('a@x.com'), committee_id, role_id, 0)
        _, b = self.seat(self.person('b@x.com'), committee_id, role_id, 1)
        path = '/organiser-committees/{}/members/order'.format(committee_id)
        response = self.call('put', path, {'ordered_ids': [b, a]})
        self.assertEqual(response.status_code, 200)
        self.assertEqual([m['id'] for m in self.data(response)], [b, a])
        members = self.data(self.call('get', '/organisers'))['committees'][0]['members']
        self.assertEqual([m['id'] for m in members], [b, a])

    def test_bad_member_reorder_is_400_and_changes_nothing(self):
        committee_id = self.committee()
        other_committee = self.committee('B')
        role_id = self.role()
        _, a = self.seat(self.person('a@x.com'), committee_id, role_id, 0)
        _, b = self.seat(self.person('b@x.com'), committee_id, role_id, 1)
        _, elsewhere = self.seat(self.person('c@x.com'), other_committee, role_id, 0)
        path = '/organiser-committees/{}/members/order'.format(committee_id)
        for body in ({'ordered_ids': [a]}, {'ordered_ids': [a, b, b]}, {'ordered_ids': [a, b, elsewhere]},
                     {'ordered_ids': [a, elsewhere]}, {'ordered_ids': 'x'}, {}):
            self.assertEqual(self.call('put', path, body).status_code, 400, body)
        members = self.data(self.call('get', '/organisers'))['committees'][0]['members']
        self.assertEqual([(m['id'], m['sort_order']) for m in members], [(a, 0), (b, 1)])

    def test_remove_seat_renumbers_and_keeps_organiser_with_other_seats(self):
        first = self.committee('A')
        second = self.committee('B')
        role_id = self.role()
        user_id = self.person('a@x.com')
        organiser_id, gone = self.seat(user_id, first, role_id, 0)
        _, kept = self.seat(self.person('b@x.com'), first, role_id, 1)
        self.seat(user_id, second, role_id, 0)
        response = self.call('delete', '/organiser-memberships/{}'.format(gone))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.data(response), {'organiser_removed': False})
        data = self.data(self.call('get', '/organisers'))
        self.assertEqual([(m['id'], m['sort_order']) for m in data['committees'][0]['members']], [(kept, 0)])
        self.assertIn(organiser_id, [o['id'] for o in data['organisers']])

    def test_remove_last_seat_removes_organiser(self):
        from app.organisers.models import Organiser
        committee_id = self.committee()
        organiser_id, membership_id = self.seat(self.person(), committee_id, self.role())
        response = self.call('delete', '/organiser-memberships/{}'.format(membership_id))
        self.assertEqual(self.data(response), {'organiser_removed': True})
        db.session.expire_all()
        self.assertIsNone(Organiser.query.get(organiser_id))

    def test_membership_from_other_event_is_404(self):
        committee_id = self.committee(event_id=self.other_event_id)
        role_id = self.role()
        _, membership_id = self.seat(self.person(), committee_id, role_id, event_id=self.other_event_id)
        path = '/organiser-memberships/{}'.format(membership_id)
        self.assertEqual(self.call('put', path, {'role_id': role_id}).status_code, 404)
        self.assertEqual(self.call('delete', path).status_code, 404)

    # Organisers

    def test_update_organiser(self):
        committee_id = self.committee()
        organiser_id, _ = self.seat(self.person(), committee_id, self.role())
        path = '/organisers/{}'.format(organiser_id)
        response = self.call('put', path, {'email': 'a@example.com', 'show_email': True, 'gender': 'female',
                                           'name': '  Typed   Name '})
        self.assertEqual(response.status_code, 200)
        data = self.data(response)
        self.assertEqual((data['email'], data['show_email'], data['gender'], data['entered_name']),
                         ('a@example.com', True, 'female', 'Typed Name'))
        self.assertEqual(set(data), {'id', 'name', 'entered_name', 'user_id', 'account_email', 'account_status',
                                     'email', 'show_email', 'gender', 'profile_public', 'committee_ids'})
        data = self.data(self.call('put', path, {'show_email': False}))
        self.assertEqual((data['email'], data['show_email'], data['gender']),
                         ('a@example.com', False, 'female'))
        data = self.data(self.call('put', path, {'email': None, 'gender': None}))
        self.assertEqual((data['email'], data['gender']), (None, None))

    def test_update_organiser_rejects_invalid_values(self):
        committee_id = self.committee()
        organiser_id, _ = self.seat(self.person(), committee_id, self.role())
        path = '/organisers/{}'.format(organiser_id)
        for body in ({'gender': 'robot'}, {'gender': 3}, {'email': 'nope'}, {'show_email': 'yes'},
                     {'name': None}, {'name': '  '}, {'user_id': 'x'},
                     {'show_email': True, 'gender': 'robot'}):
            self.assertEqual(self.call('put', path, body).status_code, 400, body)
        organisers = self.data(self.call('get', '/organisers'))['organisers']
        self.assertEqual((organisers[0]['gender'], organisers[0]['email'], organisers[0]['show_email']),
                         (None, None, False))

    def test_organiser_from_other_event_is_404(self):
        committee_id = self.committee(event_id=self.other_event_id)
        organiser_id, _ = self.seat(self.person(), committee_id, self.role(event_id=self.other_event_id),
                                    event_id=self.other_event_id)
        response = self.call('put', '/organisers/{}'.format(organiser_id), {'show_email': True})
        self.assertEqual(response.status_code, 404)

    def test_editor_payload_scopes_in_use_to_event(self):
        role_id = self.role('Chair')
        other_role = self.role('Chair', event_id=self.other_event_id)
        other_committee = self.committee(event_id=self.other_event_id)
        self.seat(self.person(), other_committee, other_role, event_id=self.other_event_id)
        roles = self.data(self.call('get', '/organisers'))['roles']
        self.assertEqual(roles, [{'id': role_id, 'name': {'en': 'Chair'}, 'in_use': False}])

    # Permissions

    def people_calls(self):
        committee_id = self.committee()
        role_id = self.role()
        organiser_id, membership_id = self.seat(self.person(), committee_id, role_id)
        return [
            ('post', '/organiser-committees/{}/members'.format(committee_id),
             {'name': 'New Person', 'role_id': role_id}),
            ('get', '/organiser-account-search?q=new', None),
            ('put', '/organiser-committees/{}/members/order'.format(committee_id), {'ordered_ids': [membership_id]}),
            ('put', '/organiser-memberships/{}'.format(membership_id), {'role_id': role_id}),
            ('delete', '/organiser-memberships/{}'.format(membership_id), None),
            ('put', '/organisers/{}'.format(organiser_id), {'show_email': True}),
            ('post', '/organiser-committees/{}/members/import'.format(committee_id),
             {'csv': 'name,role\nNew Person,Chair\n'}),
        ]

    def check_people_calls(self, status, header):
        from app.organisers.models import OrganiserMembership
        for method, path, body in self.people_calls_cached:
            response = self.call(method, path, body, header=header)
            self.assertEqual(response.status_code, status, (method, path))
        db.session.expire_all()
        self.assertEqual(OrganiserMembership.query.count(), 1)

    def test_people_endpoints_no_token_is_401(self):
        self.people_calls_cached = self.people_calls()
        self.check_people_calls(401, {})

    def test_people_endpoints_user_without_role_is_403(self):
        self.people_calls_cached = self.people_calls()
        self.check_people_calls(403, self.user)

    def test_people_endpoints_admin_of_other_organisation_is_403(self):
        self.people_calls_cached = self.people_calls()
        self.check_people_calls(403, self.other_admin)

    def test_people_endpoints_event_of_other_organisation_is_404(self):
        calls = self.people_calls()
        self.base = '/api/v1/events/{}'.format(self.other_org_event_id)
        for method, path, body in calls:
            self.assertEqual(self.call(method, path, body).status_code, 404, (method, path))


class OrganiserLinkingApiTest(OrganiserApiTestBase):
    """Account status, linking and the account search."""

    def account(self, email, first='Ada', last='Lovelace', **kwargs):
        return self.add_user(email=email, firstname=first, lastname=last, **kwargs).id

    def unlinked(self, name='Typed Name', **kwargs):
        return self.add_organiser(self.event_id, name=name, **kwargs).id

    def put(self, organiser_id, body):
        return self.call('put', '/organisers/{}'.format(organiser_id), body)

    def search(self, q, **kwargs):
        return self.call('get', '/organiser-account-search?q={}'.format(q), **kwargs)

    # Account status and display name

    def test_account_status_and_display_name(self):
        committee_id = self.committee()
        role_id = self.role()
        rows = {}
        rows['none'] = self.add_organiser(self.event_id, name='Typed none')
        rows['active'] = self.add_organiser(
            self.event_id, self.account('a@x.com', 'Act', 'Ive'), name='Typed active')
        rows['inactive'] = self.add_organiser(
            self.event_id, self.add_user(email='i@x.com', post_create_fn=lambda u: setattr(u, 'active', False)).id,
            name='Typed inactive')
        rows['deleted'] = self.add_organiser(
            self.event_id, self.add_user(email='d@x.com', post_create_fn=lambda u: setattr(u, 'is_deleted', True)).id,
            name='Typed deleted')
        ids = {key: row.id for key, row in rows.items()}
        for organiser_id in ids.values():
            self.add_organiser_membership(organiser_id, committee_id, role_id)
        by_id = {o['id']: o for o in self.data(self.call('get', '/organisers'))['organisers']}
        self.assertEqual(
            {k: (by_id[i]['account_status'], by_id[i]['name'], by_id[i]['entered_name'])
             for k, i in ids.items()},
            {'none': ('none', 'Typed none', 'Typed none'),
             'active': ('active', 'Act Ive', 'Typed active'),
             'inactive': ('inactive', 'Typed inactive', 'Typed inactive'),
             'deleted': ('inactive', 'Typed deleted', 'Typed deleted')})

    def test_editor_payload_sorted_by_display_name(self):
        self.add_organiser(self.event_id, name='Zed')
        self.add_organiser(self.event_id, self.account('a@x.com', 'Bea', 'B'), name='Aaron typed')
        self.add_organiser(self.event_id, name='alma')
        names = [o['name'] for o in self.data(self.call('get', '/organisers'))['organisers']]
        self.assertEqual(names, ['alma', 'Bea B', 'Zed'])

    def test_profile_public_only_for_active_accounts(self):
        from app.profiles.models import MemberProfile
        active_user = self.account('a@x.com')
        inactive_user = self.add_user(email='i@x.com', post_create_fn=lambda u: setattr(u, 'active', False)).id
        for user_id in (active_user, inactive_user):
            db.session.add(MemberProfile(user_id=user_id, visibility='public'))
        db.session.commit()
        active = self.add_organiser(self.event_id, active_user).id
        inactive = self.add_organiser(self.event_id, inactive_user).id
        by_id = {o['id']: o for o in self.data(self.call('get', '/organisers'))['organisers']}
        self.assertTrue(by_id[active]['profile_public'])
        self.assertFalse(by_id[inactive]['profile_public'])

    # PUT /organisers: name, link, unlink

    def test_put_name_and_blank_name(self):
        organiser_id = self.unlinked()
        self.assertEqual(self.data(self.put(organiser_id, {'name': 'New  Name'}))['name'], 'New Name')
        self.assertEqual(self.put(organiser_id, {'name': None}).status_code, 400)
        self.assertEqual(self.put(organiser_id, {'name': '  '}).status_code, 400)
        self.assert_error(self.put(organiser_id, {'name': 'x' * 201}), 400, 'too_long', field='name', max=200)

    def test_link_unlink_and_relink(self):
        first = self.account('a@x.com', 'Ada', 'Lovelace')
        second = self.account('b@x.com', 'Bea', 'Byron')
        organiser_id = self.unlinked('Typed')
        data = self.data(self.put(organiser_id, {'user_id': first}))
        self.assertEqual((data['user_id'], data['account_status'], data['name'], data['entered_name'],
                          data['account_email']), (first, 'active', 'Ada Lovelace', 'Typed', 'a@x.com'))
        data = self.data(self.put(organiser_id, {'user_id': second}))
        self.assertEqual((data['user_id'], data['name']), (second, 'Bea Byron'))
        data = self.data(self.put(organiser_id, {'user_id': None}))
        self.assertEqual((data['user_id'], data['account_status'], data['name'], data['account_email']),
                         (None, 'none', 'Typed', None))
        self.assertEqual(self.put(organiser_id, {'user_id': first}).status_code, 200)

    def test_link_requires_eligible_account(self):
        organiser_id = self.unlinked()
        ids = [
            self.add_user(email='u@x.com', post_create_fn=lambda u: setattr(u, 'verified_email', False)).id,
            self.add_user(email='i@x.com', post_create_fn=lambda u: setattr(u, 'active', False)).id,
            self.add_user(email='d@x.com', post_create_fn=lambda u: setattr(u, 'is_deleted', True)).id,
            self.add_user(email='f@x.com', organisation_id=self.other_org_id).id,
            99999,
        ]
        for user_id in ids:
            self.assertEqual(self.put(organiser_id, {'user_id': user_id}).status_code, 400, user_id)
        self.assertEqual(self.organisers_payload()[0]['user_id'], None)

    def organisers_payload(self):
        return self.data(self.call('get', '/organisers'))['organisers']

    def test_eligibility_is_checked_only_when_the_link_changes(self):
        user_id = self.account('a@x.com')
        organiser_id = self.add_organiser(self.event_id, user_id).id
        from app.users.models import AppUser
        AppUser.query.get(user_id).verified_email = False
        db.session.commit()
        data = self.put(organiser_id, {'user_id': user_id, 'name': 'Renamed'})
        self.assertEqual(data.status_code, 200)
        self.assertEqual(self.data(data)['entered_name'], 'Renamed')
        self.assertEqual(self.put(organiser_id, {'show_email': True}).status_code, 200)

    def test_link_to_account_linked_elsewhere_is_409(self):
        user_id = self.account('a@x.com', 'Ada', 'Lovelace')
        holder = self.add_organiser(self.event_id, user_id).id
        organiser_id = self.unlinked()
        response = self.put(organiser_id, {'user_id': user_id, 'name': 'Changed'})
        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.data(response)['organiser_id'], holder)
        self.assertEqual(self.data(response)['name'], 'Ada Lovelace')
        mine = [o for o in self.organisers_payload() if o['id'] == organiser_id][0]
        self.assertEqual((mine['user_id'], mine['entered_name']), (None, 'Typed Name'))

    def test_same_account_may_be_linked_in_another_event(self):
        user_id = self.account('a@x.com')
        self.add_organiser(self.other_event_id, user_id)
        self.assertEqual(self.put(self.unlinked(), {'user_id': user_id}).status_code, 200)

    def test_link_race_is_reported_as_409(self):
        from unittest import mock
        user_id = self.account('a@x.com')
        holder = self.add_organiser(self.event_id, user_id).id
        organiser_id = self.unlinked()
        from app.organisers import api as organisers_api
        original = organisers_api._already_linked
        calls = []

        def racing(event_id, linked_user_id, exclude_id=None):
            calls.append(1)
            return None if len(calls) == 1 else original(event_id, linked_user_id, exclude_id)

        with mock.patch.object(organisers_api, '_already_linked', racing):
            response = self.put(organiser_id, {'user_id': user_id})
        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.data(response)['organiser_id'], holder)

    def test_put_validates_every_key_before_applying(self):
        organiser_id = self.unlinked()
        response = self.put(organiser_id, {'name': 'Changed', 'email': 'a@b.org', 'gender': 'robot'})
        self.assertEqual(response.status_code, 400)
        person = self.organisers_payload()[0]
        self.assertEqual((person['name'], person['email']), ('Typed Name', None))

    # Account search

    def test_search_requires_three_characters(self):
        for q in ('', 'ab', '%20ab%20', 'ab%20%20', 'a%20b', 'z%20%20z'):
            self.assert_error(self.search(q), 400, 'search_too_short', min=3)
        self.assertEqual(self.search('abc').status_code, 200)
        self.assertEqual(self.search('a%20b%20c').status_code, 200)

    def test_search_matches_word_starts_in_first_or_last_name(self):
        ada = self.account('ada@gmail.com', 'Ada', 'Lovelace')
        self.account('bea@gmail.com', 'Bea', 'Adams-Smith')
        self.account('cy@gmail.com', 'Cy', 'Quadrant')
        data = self.data(self.search('ada'))
        self.assertEqual([r['name'] for r in data['results']], ['Bea Adams-Smith', 'Ada Lovelace'])
        self.assertEqual([r['name'] for r in self.data(self.search('smith'))['results']], ['Bea Adams-Smith'])
        self.assertEqual([r['name'] for r in self.data(self.search('love%20ada'))['results']], ['Ada Lovelace'])
        self.assertEqual(self.data(self.search('LOVELACE'))['results'][0]['user_id'], ada)
        self.assertEqual(self.data(self.search('quad'))['results'][0]['name'], 'Cy Quadrant')
        self.assertEqual(self.data(self.search('rant'))['results'], [])

    def test_search_excludes_ineligible_accounts(self):
        self.account('ok@x.com', 'Zed', 'Eligible')
        self.add_user(email='u@x.com', firstname='Zed', lastname='Unverified',
                      post_create_fn=lambda u: setattr(u, 'verified_email', False))
        self.add_user(email='i@x.com', firstname='Zed', lastname='Inactive',
                      post_create_fn=lambda u: setattr(u, 'active', False))
        self.add_user(email='d@x.com', firstname='Zed', lastname='Deleted',
                      post_create_fn=lambda u: setattr(u, 'is_deleted', True))
        self.add_user(email='f@x.com', firstname='Zed', lastname='Foreign', organisation_id=self.other_org_id)
        self.assertEqual([r['name'] for r in self.data(self.search('zed'))['results']], ['Zed Eligible'])

    def test_search_treats_like_wildcards_literally(self):
        self.account('a@x.com', 'Mary_Jane', 'Watson')
        self.account('b@x.com', 'Maryxjane', 'Watson')
        self.account('c@x.com', 'Percent', 'Fifty')
        self.assertEqual([r['name'] for r in self.data(self.search('mary_jane'))['results']],
                         ['Mary_Jane Watson'])
        self.assertEqual(self.data(self.search('%25%25%25'))['results'], [])
        self.assertEqual(self.data(self.search('___'))['results'], [])

    def test_search_ranks_exact_full_name_first(self):
        # Both match "ada zulu" word by word; by last name alone "Zulu Ada" would come first.
        self.account('a@x.com', 'Zulu', 'Ada')
        exact = self.account('b@x.com', 'Ada', 'Zulu')
        results = self.data(self.search('ada%20zulu'))['results']
        self.assertEqual([r['user_id'] for r in results][0], exact)
        self.assertEqual(len(results), 2)
        self.account('c@x.com', 'Ada', 'Alpha')
        results = self.data(self.search('ada'))['results']
        self.assertEqual([r['name'] for r in results], ['Zulu Ada', 'Ada Alpha', 'Ada Zulu'])

    def test_search_caps_results_and_reports_more(self):
        for index in range(9):
            self.account('p{}@x.com'.format(index), 'Pat', 'Person{}'.format(index))
        data = self.data(self.search('pat'))
        self.assertEqual((len(data['results']), data['has_more']), (8, True))
        self.account('q@x.com', 'Quin', 'Only')
        data = self.data(self.search('quin'))
        self.assertEqual((len(data['results']), data['has_more']), (1, False))

    def test_search_by_email_is_exact_case_insensitive_and_unmasked(self):
        user_id = self.account('Ada.Lovelace@gmail.com')
        self.account('ada.lovelace@gmail.com.au', 'Other', 'Person')
        data = self.data(self.search('ADA.lovelace@gmail.com'))
        self.assertEqual([(r['user_id'], r['email']) for r in data['results']],
                         [(user_id, 'Ada.Lovelace@gmail.com')])
        self.assertEqual(self.data(self.search('ada@gmail.com'))['results'], [])

    def test_search_masks_email_unless_query_is_the_email(self):
        self.account('christopher@gmail.com', 'Chris', 'Long')
        self.account('ab@x.org', 'Abe', 'Two')
        self.account('a@y.org', 'Abi', 'One')
        self.assertEqual(self.data(self.search('abe'))['results'][0]['email'], 'a•••@x.org')
        self.assertEqual(self.data(self.search('abi'))['results'][0]['email'], 'a•••@y.org')
        self.assertEqual(self.data(self.search('chris'))['results'][0]['email'], 'ch•••@gmail.com')

    def test_search_result_details_and_linked_organiser(self):
        from app.users.models import AppUser, Country
        country = Country('Ghana')
        db.session.add(country)
        db.session.commit()
        user_id = self.account('a@x.com', 'Ada', 'Lovelace')
        user = AppUser.query.get(user_id)
        user.affiliation = 'Uni'
        user.residence_country_id = country.id
        db.session.commit()
        free_id = self.account('b@x.com', 'Ada', 'Free')
        linked = self.add_organiser(self.event_id, user_id).id
        self.add_organiser(self.other_event_id, free_id)
        results = {r['user_id']: r for r in self.data(self.search('ada'))['results']}
        self.assertEqual(set(results[user_id]), {'user_id', 'name', 'email', 'affiliation', 'country',
                                                 'linked_organiser_id'})
        self.assertEqual((results[user_id]['affiliation'], results[user_id]['country'],
                          results[user_id]['linked_organiser_id']), ('Uni', 'Ghana', linked))
        self.assertEqual((results[free_id]['country'], results[free_id]['linked_organiser_id']), (None, None))

    def test_search_permissions(self):
        self.account('a@x.com', 'Ada', 'Lovelace')
        self.assertEqual(self.search('ada', header={}).status_code, 401)
        self.assertEqual(self.search('ada', header=self.user).status_code, 403)
        self.assertEqual(self.search('ada', header=self.other_admin).status_code, 403)
        self.base = '/api/v1/events/{}'.format(self.other_org_event_id)
        self.assertEqual(self.search('ada').status_code, 404)
