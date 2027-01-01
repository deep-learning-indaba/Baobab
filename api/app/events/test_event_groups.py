import json
from datetime import datetime, timedelta

from app import db
from app.events.models import Event, EventGroup, EventGroupRole
from app.users.models import AppUser
from app.organisation.resolver import OrganisationResolver
from app.utils.testing import ApiTestCase

URL = '/api/v1/event-groups'


class EventGroupsApiTest(ApiTestCase):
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

    def tearDown(self):
        OrganisationResolver.reset_cache()
        super().tearDown()

    def call(self, method, path, body=None, header=None):
        kwargs = {'headers': header if header is not None else self.admin}
        if body is not None:
            kwargs.update(data=json.dumps(body), content_type='application/json')
        return getattr(self.app, method)(path, **kwargs)

    def data(self, response):
        return json.loads(response.data)

    def make_group(self, name='G', sort_order=0, organisation_id=1):
        return self.add_event_group({'en': name}, organisation_id, sort_order).id

    def stored_orders(self):
        db.session.expire_all()
        return {g.id: g.sort_order for g in EventGroup.query.filter_by(organisation_id=1).all()}

    # Create / rename / delete

    def test_admin_creates_group(self):
        response = self.call('post', URL, {'name': {'en': ' Indaba 2027 '}})
        self.assertEqual(response.status_code, 201)
        data = self.data(response)
        self.assertEqual(set(data), {'id', 'name', 'sort_order'})
        self.assertEqual(data['name'], {'en': 'Indaba 2027'})
        self.assertEqual(data['sort_order'], 0)

    def test_new_group_gets_max_plus_one(self):
        self.make_group('A', 0)
        self.make_group('B', 4)
        self.make_group('Other org', 9, organisation_id=self.other_org_id)
        response = self.call('post', URL, {'name': {'en': 'C'}})
        self.assertEqual(self.data(response)['sort_order'], 5)

    def test_admin_renames_group(self):
        group_id = self.make_group('Old', 2)
        response = self.call('put', '{}/{}'.format(URL, group_id), {'name': {'en': 'New'}})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.data(response), {'id': group_id, 'name': {'en': 'New'}, 'sort_order': 2})

    def test_admin_deletes_group_and_renumbers(self):
        a = self.make_group('A', 0)
        b = self.make_group('B', 1)
        c = self.make_group('C', 2)
        event_id = self.add_event(key='E1').id
        Event.query.get(event_id).event_group_id = b
        db.session.commit()

        response = self.call('delete', '{}/{}'.format(URL, b))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.data(response), {})

        db.session.expire_all()
        self.assertIsNone(Event.query.get(event_id).event_group_id)
        self.assertIsNone(EventGroup.query.get(b))
        self.assertEqual(self.stored_orders(), {a: 0, c: 1})

    # Reading

    def test_non_admin_can_list_own_org_groups_in_order(self):
        second = self.make_group('Second', 1)
        first = self.make_group('First', 0)
        self.make_group('Other', 0, organisation_id=self.other_org_id)
        response = self.call('get', URL, header=self.user)
        self.assertEqual(response.status_code, 200)
        self.assertEqual([g['id'] for g in self.data(response)], [first, second])

    def test_list_without_token_is_401(self):
        self.assertEqual(self.app.get(URL).status_code, 401)

    # Permissions

    def test_non_admin_gets_403_on_writes_and_event_list(self):
        group_id = self.make_group()
        event_id = self.add_event().id
        calls = [
            ('post', URL, {'name': {'en': 'X'}}),
            ('put', '{}/{}'.format(URL, group_id), {'name': {'en': 'X'}}),
            ('delete', '{}/{}'.format(URL, group_id), None),
            ('put', URL + '/order', {'ordered_ids': [group_id]}),
            ('get', URL + '/events', None),
            ('put', '{}/events/{}'.format(URL, event_id), {'event_group_id': group_id}),
        ]
        for method, path, body in calls:
            response = self.call(method, path, body, header=self.user)
            self.assertEqual(response.status_code, 403, (method, path))
        self.assertEqual(self.stored_orders(), {group_id: 0})

    def test_no_token_gets_401_on_writes(self):
        group_id = self.make_group()
        event_id = self.add_event().id
        calls = [
            ('post', URL, {'name': {'en': 'X'}}),
            ('put', '{}/{}'.format(URL, group_id), {'name': {'en': 'X'}}),
            ('delete', '{}/{}'.format(URL, group_id), None),
            ('put', URL + '/order', {'ordered_ids': [group_id]}),
            ('get', URL + '/events', None),
            ('put', '{}/events/{}'.format(URL, event_id), {'event_group_id': None}),
        ]
        for method, path, body in calls:
            response = self.call(method, path, body, header={})
            self.assertEqual(response.status_code, 401, (method, path))

    def test_admin_of_other_organisation_gets_403(self):
        group_id = self.make_group()
        event_id = self.add_event().id
        calls = [
            ('post', URL, {'name': {'en': 'X'}}),
            ('put', '{}/{}'.format(URL, group_id), {'name': {'en': 'X'}}),
            ('delete', '{}/{}'.format(URL, group_id), None),
            ('put', URL + '/order', {'ordered_ids': [group_id]}),
            ('get', URL + '/events', None),
            ('put', '{}/events/{}'.format(URL, event_id), {'event_group_id': None}),
        ]
        for method, path, body in calls:
            kwargs = {'headers': self.other_admin}
            if body is not None:
                kwargs.update(data=json.dumps(body), content_type='application/json')
            response = getattr(self.app, method)(path, **kwargs)
            self.assertEqual(response.status_code, 403, (method, path))
        self.assertEqual(self.stored_orders(), {group_id: 0})

    def test_group_from_other_organisation_is_404(self):
        other_group = self.make_group('Other', 0, organisation_id=self.other_org_id)
        event_id = self.add_event().id
        self.assertEqual(
            self.call('put', '{}/{}'.format(URL, other_group), {'name': {'en': 'X'}}).status_code, 404)
        self.assertEqual(self.call('delete', '{}/{}'.format(URL, other_group)).status_code, 404)
        response = self.call('put', '{}/events/{}'.format(URL, event_id), {'event_group_id': other_group})
        self.assertEqual(response.status_code, 404)
        db.session.expire_all()
        self.assertIsNotNone(EventGroup.query.get(other_group))
        self.assertIsNone(Event.query.get(event_id).event_group_id)

    def test_event_from_other_organisation_is_404(self):
        group_id = self.make_group()
        event_id = self.add_event(key='OTHER', organisation_id=self.other_org_id).id
        response = self.call('put', '{}/events/{}'.format(URL, event_id), {'event_group_id': group_id})
        self.assertEqual(response.status_code, 404)

    # Name validation

    def test_name_requires_primary_language(self):
        for name in ({}, {'en': '  '}, {'en': None}, None, 'text'):
            response = self.call('post', URL, {'name': name})
            self.assertEqual(response.status_code, 400, name)
        self.assertEqual(self.call('post', URL).status_code, 400)
        self.assertEqual(self.stored_orders(), {})

    def test_name_rejects_unknown_language(self):
        response = self.call('post', URL, {'name': {'en': 'A', 'de': 'B'}})
        self.assertEqual(response.status_code, 400)
        self.assertIn('message', self.data(response))

    def test_name_rejects_over_100_characters(self):
        self.assertEqual(self.call('post', URL, {'name': {'en': 'x' * 101}}).status_code, 400)
        self.assertEqual(self.call('post', URL, {'name': {'en': 'x' * 100}}).status_code, 201)

    def test_empty_secondary_language_is_dropped(self):
        org = self.add_organisation(domain='fr-org2', name='Fr Org 2')
        org.languages = [{'code': 'en', 'description': 'English'}, {'code': 'fr', 'description': 'French'}]
        db.session.commit()
        self.add_user(email='fr-admin@user.com', is_admin=True, organisation_id=org.id)
        response = self.app.post('api/v1/authenticate', data={'email': 'fr-admin@user.com', 'password': 'abc'},
                                 headers={'Origin': 'https://baobab.fr-org2.com'})
        header = {'Authorization': json.loads(response.data)['token'], 'Origin': 'https://baobab.fr-org2.com'}
        response = self.app.post(URL, headers=header, content_type='application/json',
                                 data=json.dumps({'name': {'en': 'A', 'fr': '  '}}))
        self.assertEqual(response.status_code, 201)
        self.assertEqual(self.data(response)['name'], {'en': 'A'})

    # Reorder

    def test_reorder_sets_sort_order(self):
        a = self.make_group('A', 0)
        b = self.make_group('B', 1)
        c = self.make_group('C', 2)
        response = self.call('put', URL + '/order', {'ordered_ids': [c, a, b]})
        self.assertEqual(response.status_code, 200)
        self.assertEqual([(g['id'], g['sort_order']) for g in self.data(response)], [(c, 0), (a, 1), (b, 2)])
        self.assertEqual(self.stored_orders(), {c: 0, a: 1, b: 2})

    def test_reorder_with_bad_ids_is_400_and_changes_nothing(self):
        a = self.make_group('A', 0)
        b = self.make_group('B', 1)
        other = self.make_group('Other', 0, organisation_id=self.other_org_id)
        bad = [[a], [a, b, b], [a, b, 9999], [a, b, other], [b, a, a], [], None, 'x', [a, 'b']]
        for ids in bad:
            response = self.call('put', URL + '/order', {'ordered_ids': ids})
            self.assertEqual(response.status_code, 400, ids)
        self.assertEqual(self.call('put', URL + '/order', {}).status_code, 400)
        self.assertEqual(self.stored_orders(), {a: 0, b: 1})

    # Events

    def test_event_list_shape_scope_and_order(self):
        now = datetime.now()
        group_id = self.make_group()
        old = self.add_event(key='OLD', name={'en': 'Old'}, start_date=now - timedelta(days=400),
                             end_date=now - timedelta(days=390)).id
        new = self.add_event(key='NEW', name={'en': 'New'}, start_date=now + timedelta(days=100),
                             end_date=now + timedelta(days=110)).id
        self.add_event(key='OTHER', organisation_id=self.other_org_id)
        Event.query.get(new).event_group_id = group_id
        db.session.commit()

        response = self.call('get', URL + '/events?language=en')
        self.assertEqual(response.status_code, 200)
        rows = self.data(response)
        self.assertEqual([r['id'] for r in rows], [new, old])
        self.assertEqual(set(rows[0]),
                         {'id', 'key', 'name', 'event_type', 'start_date', 'end_date', 'event_group_id'})
        self.assertEqual(rows[0]['key'], 'NEW')
        self.assertEqual(rows[0]['name'], 'New')
        self.assertEqual(rows[0]['event_type'], 'EVENT')
        self.assertEqual(rows[0]['event_group_id'], group_id)
        self.assertIsNone(rows[1]['event_group_id'])

    def test_assign_and_clear_event_group(self):
        group_id = self.make_group()
        event_id = self.add_event().id
        path = '{}/events/{}'.format(URL, event_id)

        response = self.call('put', path, {'event_group_id': group_id})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.data(response)['event_group_id'], group_id)
        db.session.expire_all()
        self.assertEqual(Event.query.get(event_id).event_group_id, group_id)

        response = self.call('put', path, {'event_group_id': None})
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(self.data(response)['event_group_id'])
        db.session.expire_all()
        self.assertIsNone(Event.query.get(event_id).event_group_id)


class IsEventCreatorTest(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.admin_id = self.add_user(email='admin@user.com', is_admin=True).id
        self.creator_id = self.add_user(email='creator@user.com').id
        self.other_group_creator_id = self.add_user(email='othergroup@user.com').id
        self.plain_id = self.add_user(email='plain@user.com').id
        self.group_id = self.add_event_group({'en': 'Group A'}).id
        self.other_group_id = self.add_event_group({'en': 'Group B'}).id
        self.add_event_group_role(self.creator_id, self.group_id)
        self.add_event_group_role(self.other_group_creator_id, self.other_group_id)

    def test_org_admin_without_role(self):
        self.assertTrue(AppUser.query.get(self.admin_id).is_event_creator(self.group_id))

    def test_user_with_role_on_group(self):
        self.assertTrue(AppUser.query.get(self.creator_id).is_event_creator(self.group_id))

    def test_user_with_role_on_other_group(self):
        self.assertFalse(AppUser.query.get(self.other_group_creator_id).is_event_creator(self.group_id))

    def test_user_without_role(self):
        self.assertFalse(AppUser.query.get(self.plain_id).is_event_creator(self.group_id))


class EventGroupEventListForCreatorsTest(ApiTestCase):
    def setUp(self):
        super().setUp()
        creator_id = self.add_user(email='creator@user.com').id
        self.add_user(email='plain@user.com')
        group_id = self.add_event_group({'en': 'Group A'}).id
        other_group_id = self.add_event_group({'en': 'Group B'}).id
        self.add_event_group_role(creator_id, group_id)
        self.event_ids = {}
        for key, event_group_id in (('MINE', group_id), ('OTHER', other_group_id), ('NOGROUP', None)):
            event = self.add_event(key=key)
            event.event_group_id = event_group_id
            db.session.commit()
            self.event_ids[key] = event.id

    def get_events(self, email):
        return self.app.get(URL + '/events', headers=self.get_auth_header_for(email))

    def test_creator_sees_only_events_in_their_groups(self):
        response = self.get_events('creator@user.com')
        self.assertEqual(response.status_code, 200)
        self.assertEqual([e['id'] for e in json.loads(response.data)], [self.event_ids['MINE']])

    def test_user_without_group_role_is_refused(self):
        self.assertEqual(self.get_events('plain@user.com').status_code, 403)


class EventGroupCreatorsApiTest(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.other_org_id = self.add_organisation(domain='otherorg', name='Other Org').id
        self.add_user(email='admin@user.com', is_admin=True)
        self.add_user(email='user@user.com')
        self.ann_id = self.add_user(email='Ann@user.com', firstname='Ann', lastname='Zulu').id
        self.bob_id = self.add_user(email='bob@user.com', firstname='Bob', lastname='Adams').id
        self.add_user(email='deleted@user.com').delete()
        db.session.commit()
        self.outsider_id = self.add_user(email='out@other.com', organisation_id=self.other_org_id).id
        self.admin = self.get_auth_header_for('admin@user.com')
        self.user = self.get_auth_header_for('user@user.com')
        self.group_id = self.add_event_group({'en': 'Group A'}).id
        self.other_org_group_id = self.add_event_group(
            {'en': 'Other'}, self.other_org_id).id

    def tearDown(self):
        OrganisationResolver.reset_cache()
        super().tearDown()

    def url(self, group_id=None, user_id=None):
        url = '{}/{}/creators'.format(URL, group_id or self.group_id)
        return url if user_id is None else '{}/{}'.format(url, user_id)

    def call(self, method, path, body=None, header=None):
        kwargs = {'headers': header if header is not None else self.admin}
        if body is not None:
            kwargs.update(data=json.dumps(body), content_type='application/json')
        return getattr(self.app, method)(path, **kwargs)

    def data(self, response):
        return json.loads(response.data)

    def role_count(self):
        db.session.expire_all()
        return EventGroupRole.query.filter_by(event_group_id=self.group_id).count()

    def test_add_list_and_remove_creator(self):
        response = self.call('post', self.url(), {'email': 'ANN@user.com'})
        self.assertEqual(response.status_code, 201)
        self.assertEqual(self.data(response), [
            {'user_id': self.ann_id, 'firstname': 'Ann', 'lastname': 'Zulu', 'email': 'Ann@user.com'}])

        response = self.call('post', self.url(), {'email': 'bob@user.com'})
        self.assertEqual(response.status_code, 201)

        response = self.call('get', self.url())
        self.assertEqual(response.status_code, 200)
        self.assertEqual([c['user_id'] for c in self.data(response)], [self.bob_id, self.ann_id])

        response = self.call('delete', self.url(user_id=self.bob_id))
        self.assertEqual(response.status_code, 200)
        self.assertEqual([c['user_id'] for c in self.data(response)], [self.ann_id])
        self.assertEqual(self.role_count(), 1)

    def test_add_unknown_email(self):
        response = self.call('post', self.url(), {'email': 'nobody@user.com'})
        self.assertEqual(response.status_code, 404)
        self.assertEqual(self.data(response), {'message': 'No user exists with that email'})

    def test_add_user_of_other_organisation(self):
        response = self.call('post', self.url(), {'email': 'out@other.com'})
        self.assertEqual(response.status_code, 404)
        self.assertEqual(self.role_count(), 0)

    def test_add_deleted_user(self):
        response = self.call('post', self.url(), {'email': 'deleted@user.com'})
        self.assertEqual(response.status_code, 404)
        self.assertEqual(self.role_count(), 0)

    def test_add_without_email(self):
        response = self.call('post', self.url(), {})
        self.assertEqual(response.status_code, 400)

    def test_add_same_user_twice(self):
        self.assertEqual(self.call('post', self.url(), {'email': 'bob@user.com'}).status_code, 201)
        response = self.call('post', self.url(), {'email': 'bob@user.com'})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.role_count(), 1)

    def test_remove_user_who_is_not_creator(self):
        response = self.call('delete', self.url(user_id=self.bob_id))
        self.assertEqual(response.status_code, 404)

    def test_group_of_other_organisation_is_not_found(self):
        url = self.url(self.other_org_group_id)
        self.assertEqual(self.call('get', url).status_code, 404)
        self.assertEqual(self.call('post', url, {'email': 'bob@user.com'}).status_code, 404)
        self.assertEqual(self.call('delete', self.url(self.other_org_group_id, self.bob_id)).status_code, 404)

    def test_non_admin_forbidden(self):
        self.assertEqual(self.call('get', self.url(), header=self.user).status_code, 403)
        self.assertEqual(
            self.call('post', self.url(), {'email': 'bob@user.com'}, header=self.user).status_code, 403)
        self.assertEqual(self.call('delete', self.url(user_id=self.bob_id), header=self.user).status_code, 403)

    def test_no_token_unauthorized(self):
        self.assertEqual(self.app.get(self.url()).status_code, 401)
        self.assertEqual(self.app.post(self.url(), data=json.dumps({'email': 'bob@user.com'}),
                                       content_type='application/json').status_code, 401)
        self.assertEqual(self.app.delete(self.url(user_id=self.bob_id)).status_code, 401)

    def test_deleting_group_removes_creator_rows(self):
        self.add_event_group_role(self.bob_id, self.group_id)
        self.add_event_group_role(self.ann_id, self.other_org_group_id)
        response = self.call('delete', '{}/{}'.format(URL, self.group_id))
        self.assertEqual(response.status_code, 200)
        db.session.expire_all()
        self.assertEqual(EventGroupRole.query.filter_by(user_id=self.bob_id).count(), 0)
        self.assertEqual(EventGroupRole.query.filter_by(user_id=self.ann_id).count(), 1)
