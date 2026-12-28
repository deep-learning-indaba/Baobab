import json

from app import db
from app.events.models import EventRole
from app.sponsors.models import Sponsor
from app.utils.testing import ApiTestCase


class SponsorRepRoleTest(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.add_user('admin@user.com', is_admin=True)
        self.rep_id = self.add_user('rep@user.com').id
        self.event_id = self.add_event(key='E1').id
        self.other_event_id = self.add_event(key='E2').id
        self.published = self.make_sponsor('Pub Co', 'published', self.event_id)
        self.draft = self.make_sponsor('Draft Co', 'draft', self.event_id)
        self.foreign = self.make_sponsor('Foreign Co', 'published', self.other_event_id)
        self.admin = self.get_auth_header_for('admin@user.com')
        self.rep = self.get_auth_header_for('rep@user.com')

    def make_sponsor(self, name, status, event_id):
        sponsor = Sponsor(event_id=event_id, name=name, tier='gold', status=status)
        db.session.add(sponsor)
        db.session.commit()
        return sponsor.id

    def post_role(self, role, sponsor_id=None, as_form=False):
        body = {'event_id': self.event_id, 'email': 'rep@user.com', 'role': role}
        if sponsor_id is not None:
            body['sponsor_id'] = sponsor_id
        if as_form:
            return self.app.post('/api/v1/event-roles', data=body, headers=self.admin)
        return self.app.post('/api/v1/event-roles', data=json.dumps(body), content_type='application/json',
                             headers=self.admin)

    def test_create_rep_role_and_list_with_sponsor_name(self):
        response = self.post_role('sponsor-rep', self.published)
        self.assertEqual(response.status_code, 200)
        response = self.app.get('/api/v1/event-roles?event_id={}'.format(self.event_id), headers=self.admin)
        roles = json.loads(response.data)
        self.assertEqual(len(roles), 1)
        self.assertEqual(roles[0]['sponsor_id'], self.published)
        self.assertEqual(roles[0]['sponsor'], 'Pub Co')

    def test_create_rep_role_with_form_data(self):
        response = self.post_role('sponsor-rep', self.published, as_form=True)
        self.assertEqual(response.status_code, 200)

    def test_rep_role_requires_sponsor(self):
        response = self.post_role('sponsor-rep')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(json.loads(response.data)['reason'], 'required')

    def test_rep_role_sponsor_from_other_event(self):
        response = self.post_role('sponsor-rep', self.foreign)
        self.assertEqual(response.status_code, 404)
        self.assertEqual(json.loads(response.data)['code'], 'sponsor_not_found')

    def test_other_role_with_sponsor_rejected(self):
        response = self.post_role('reviewer', self.published)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(json.loads(response.data)['reason'], 'not_allowed')

    def test_other_role_has_null_sponsor(self):
        self.assertEqual(self.post_role('reviewer').status_code, 200)
        roles = json.loads(self.app.get('/api/v1/event-roles?event_id={}'.format(self.event_id),
                                        headers=self.admin).data)
        self.assertIsNone(roles[0]['sponsor_id'])
        self.assertIsNone(roles[0]['sponsor'])

    def test_rep_for_two_sponsors_but_no_duplicates(self):
        self.assertEqual(self.post_role('sponsor-rep', self.published).status_code, 200)
        self.assertEqual(self.post_role('sponsor-rep', self.draft).status_code, 200)
        response = self.post_role('sponsor-rep', self.published)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(EventRole.query.filter_by(user_id=self.rep_id).count(), 2)

    def test_authenticate_returns_sponsor_id_on_roles(self):
        self.post_role('sponsor-rep', self.published)
        self.post_role('reviewer')
        response = self.app.post('/api/v1/authenticate', data={'email': 'rep@user.com', 'password': 'abc'})
        roles = {r['role']: r['sponsor_id'] for r in json.loads(response.data)['roles']}
        self.assertEqual(roles, {'sponsor-rep': self.published, 'reviewer': None})

    def test_event_by_key_has_published_sponsors(self):
        def flag(key):
            response = self.app.get('/api/v1/event-by-key?event_key={}&language=en'.format(key), headers=self.rep)
            return json.loads(response.data)['has_published_sponsors']

        self.assertTrue(flag('E1'))
        Sponsor.query.filter_by(id=self.published).update({'status': 'draft'})
        db.session.commit()
        self.assertFalse(flag('E1'))
