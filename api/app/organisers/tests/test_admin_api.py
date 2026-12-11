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
            {'parent_id': None, 'ordered_ids': [b]},
            {'parent_id': None, 'ordered_ids': [b, a, other]},
            {'parent_id': None, 'ordered_ids': [b, a, a]},
            {'parent_id': None, 'ordered_ids': [b, a, child]},
            {'parent_id': a, 'ordered_ids': [b]},
            {'parent_id': None},
            {'ordered_ids': [b, a]},
        ]
        for body in bodies:
            response = self.call('put', '/organiser-committees/order', body)
            self.assertEqual(response.status_code, 400, body)
        self.assertEqual(self.orders(), [(a, 0), (b, 1)])

    def test_nesting_rules_return_400(self):
        a = self.committee('A')
        child = self.committee('Child', parent_id=a)
        b = self.committee('B')
        other = self.committee('Other', event_id=self.other_event_id)
        cases = [
            (child, {'parent_id': child}),
            (b, {'parent_id': child}),
            (b, {'parent_id': other}),
            (a, {'parent_id': b}),
            (b, {'parent_id': 'x'}),
        ]
        for committee_id, body in cases:
            response = self.call('put', '/organiser-committees/{}'.format(committee_id), body)
            self.assertEqual(response.status_code, 400, body)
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
            'id': organiser_id, 'user_id': data['organisers'][0]['user_id'], 'name': 'User Lastname',
            'account_email': 'm@x.com', 'indaba_email': None, 'show_email': False, 'gender': None,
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
                self.assertEqual(response.status_code, 400, (path, name))
        self.assertEqual(self.call('post', '/organiser-committees').status_code, 400)
        self.assertEqual(OrganiserCommittee.query.count(), 0)
        self.assertEqual(OrganiserRole.query.count(), 0)

    def test_name_rejects_unknown_language(self):
        response = self.call('post', '/organiser-committees', {'name': {'en': 'A', 'de': 'B'}})
        self.assertEqual(response.status_code, 400)
        self.assertIn('message', self.data(response))
        response = self.call('post', '/organiser-committees', {'name': {'en': 'A'}, 'heading': {'de': 'B'}})
        self.assertEqual(response.status_code, 400)

    def test_name_length_limits(self):
        self.assertEqual(self.call('post', '/organiser-committees',
                                   {'name': {'en': 'x' * 101}}).status_code, 400)
        self.assertEqual(self.call('post', '/organiser-committees',
                                   {'name': {'en': 'x' * 100}}).status_code, 201)
        self.assertEqual(self.call('post', '/organiser-roles', {'name': {'en': 'x' * 61}}).status_code, 400)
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
        for email in ('nope', 'a@@b', '@b.org', 'a@', 'a' * 250 + '@b.org'):
            response = self.call('post', '/organiser-committees', {'name': {'en': 'A'}, 'email': email})
            self.assertEqual(response.status_code, 400, email)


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

    def add_member(self, committee_id, email, role_id):
        return self.call('post', '/organiser-committees/{}/members'.format(committee_id),
                         {'email': email, 'role_id': role_id})

    # Adding people

    def test_add_member_by_email(self):
        committee_id = self.committee()
        role_id = self.role()
        user_id = self.person('ada@x.com')
        response = self.add_member(committee_id, ' ADA@x.com ', role_id)
        self.assertEqual(response.status_code, 201)
        data = self.data(response)
        self.assertEqual((data['committee_id'], data['role_id'], data['sort_order']),
                         (committee_id, role_id, 0))
        organisers = self.data(self.call('get', '/organisers'))['organisers']
        self.assertEqual(len(organisers), 1)
        self.assertEqual(organisers[0]['user_id'], user_id)
        self.assertEqual(organisers[0]['account_email'], 'ada@x.com')
        self.assertEqual(organisers[0]['committee_ids'], [committee_id])
        self.assertFalse(organisers[0]['profile_public'])
        self.assertEqual(organisers[0]['name'], 'User Lastname')

    def test_one_organiser_across_committees_and_members_go_last(self):
        first = self.committee('A')
        second = self.committee('B')
        role_id = self.role()
        self.person('a@x.com')
        self.person('b@x.com')
        self.assertEqual(self.add_member(first, 'a@x.com', role_id).status_code, 201)
        self.assertEqual(self.add_member(second, 'a@x.com', role_id).status_code, 201)
        response = self.add_member(first, 'b@x.com', role_id)
        self.assertEqual(self.data(response)['sort_order'], 1)
        organisers = self.data(self.call('get', '/organisers'))['organisers']
        self.assertEqual(len(organisers), 2)
        by_email = {o['account_email']: o for o in organisers}
        self.assertEqual(by_email['a@x.com']['committee_ids'], sorted([first, second]))

    def test_unusable_accounts_are_404(self):
        committee_id = self.committee()
        role_id = self.role()
        self.add_user(email='unverified@x.com', post_create_fn=lambda u: setattr(u, 'verified_email', False))
        self.add_user(email='inactive@x.com', post_create_fn=lambda u: setattr(u, 'active', False))
        self.add_user(email='deleted@x.com', post_create_fn=lambda u: setattr(u, 'is_deleted', True))
        self.add_user(email='foreign@x.com', organisation_id=self.other_org_id)
        for email in ('unverified@x.com', 'inactive@x.com', 'deleted@x.com', 'foreign@x.com', 'none@x.com'):
            self.assertEqual(self.add_member(committee_id, email, role_id).status_code, 404, email)
        self.assertEqual(self.data(self.call('get', '/organisers'))['organisers'], [])

    def test_duplicate_member_is_409(self):
        committee_id = self.committee()
        role_id = self.role()
        self.person('a@x.com')
        self.add_member(committee_id, 'a@x.com', role_id)
        self.assertEqual(self.add_member(committee_id, 'a@x.com', role_id).status_code, 409)
        committees = self.data(self.call('get', '/organisers'))['committees']
        self.assertEqual(len(committees[0]['members']), 1)

    def test_add_member_rejects_bad_role_and_unknown_committee(self):
        committee_id = self.committee()
        other_role = self.role(event_id=self.other_event_id)
        self.person('a@x.com')
        for role_id in (other_role, 99999, None, 'x'):
            self.assertEqual(self.add_member(committee_id, 'a@x.com', role_id).status_code, 400, role_id)
        role_id = self.role()
        self.assertEqual(self.add_member(99999, 'a@x.com', role_id).status_code, 404)
        other_committee = self.committee(event_id=self.other_event_id)
        self.assertEqual(self.add_member(other_committee, 'a@x.com', role_id).status_code, 404)
        self.assertEqual(self.data(self.call('get', '/organisers'))['organisers'], [])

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
        response = self.call('put', path, {'indaba_email': 'a@indaba.com', 'show_email': True, 'gender': 'female'})
        self.assertEqual(response.status_code, 200)
        data = self.data(response)
        self.assertEqual((data['indaba_email'], data['show_email'], data['gender']),
                         ('a@indaba.com', True, 'female'))
        data = self.data(self.call('put', path, {'show_email': False}))
        self.assertEqual((data['indaba_email'], data['show_email'], data['gender']),
                         ('a@indaba.com', False, 'female'))
        data = self.data(self.call('put', path, {'indaba_email': None, 'gender': None}))
        self.assertEqual((data['indaba_email'], data['gender']), (None, None))

    def test_update_organiser_rejects_invalid_values(self):
        committee_id = self.committee()
        organiser_id, _ = self.seat(self.person(), committee_id, self.role())
        path = '/organisers/{}'.format(organiser_id)
        for body in ({'gender': 'robot'}, {'gender': 3}, {'indaba_email': 'nope'}, {'show_email': 'yes'}):
            self.assertEqual(self.call('put', path, body).status_code, 400, body)
        organisers = self.data(self.call('get', '/organisers'))['organisers']
        self.assertEqual((organisers[0]['gender'], organisers[0]['indaba_email']), (None, None))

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
        self.person('new@x.com')
        return [
            ('post', '/organiser-committees/{}/members'.format(committee_id),
             {'email': 'new@x.com', 'role_id': role_id}),
            ('put', '/organiser-committees/{}/members/order'.format(committee_id), {'ordered_ids': [membership_id]}),
            ('put', '/organiser-memberships/{}'.format(membership_id), {'role_id': role_id}),
            ('delete', '/organiser-memberships/{}'.format(membership_id), None),
            ('put', '/organisers/{}'.format(organiser_id), {'show_email': True}),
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
