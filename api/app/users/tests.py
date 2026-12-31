import json
from datetime import datetime, timedelta
import copy

from app import app, db
from app.applicationModel.models import ApplicationForm
from app.events.models import Event, EventRole
from app.invitedGuest.models import InvitedGuest
from app.organisation.models import Organisation
from app.responses.models import Response
from app.users.models import (AppUser, Country, PasswordReset, UserCategory,
                              UserComment)
from app.utils.errors import POLICY_ALREADY_AGREED, POLICY_NOT_AGREED
from app.utils.testing import ApiTestCase
from app.outbox.models import OutboxMessage
from mock import patch
from sqlalchemy import func

USER_DATA = {
        'email': 'something@email.com',
        'firstname': 'Some',
        'lastname': 'Thing',
        'user_title': 'Mr',
        'password': '123456',
        'language': 'en',
        'policy_agreed': True
    }

AUTH_DATA = {
        'email': 'something@email.com',
        'password': '123456'
    }

class UserApiTest(ApiTestCase):

    def seed_static_data(self):
        self.add_organisation('Deep Learning Indaba')
        self.add_organisation('Deep Learning IndabaX')
        db.session.add(UserCategory('Postdoc'))
        db.session.add(Country('South Africa'))
        self.event1 = self.add_event({'en': 'Indaba'}, {'en': 'Indaba Event'},
                            datetime.now(), datetime.now(),
                            'SOUTHAFRI2019')
        self.event2 = self.add_event({'en': 'IndabaX'}, {'en': 'IndabaX Sudan'},
                            datetime.now(), datetime.now(),
                            'SUDANMO', 2)
        db.session.commit()

        self.event1_id = self.event1.id
        self.event2_id = self.event2.id

        self.add_email_template('verify-email')
        self.add_email_template('password-reset')

        db.session.flush()

    def get_auth_header_for(self, email):
        body = {
            'email': email,
            'password': 'abc'
        }
        response = self.app.post('api/v1/authenticate', data=body)
        data = json.loads(response.data)
        header = {'Authorization': data['token']}
        return header

    def test_registration(self):
        self.seed_static_data()
        response = self.app.post('/api/v1/user', data=USER_DATA)
        data = json.loads(response.data)

        assert data['id'] == 1
        assert len(data['token']) > 10

    def test_duplicate_registration(self):
        self.seed_static_data()
        response = self.app.post('/api/v1/user', data=USER_DATA)
        assert response.status_code == 201

        response = self.app.post('/api/v1/user', data=USER_DATA)
        assert response.status_code == 409

    def test_duplicate_registration_different_case(self):
        self.seed_static_data()
        response = self.app.post('/api/v1/user', data=USER_DATA)
        assert response.status_code == 201

        user_data = copy.deepcopy(USER_DATA)
        user_data['email'] = USER_DATA['email'].upper()
        response = self.app.post('/api/v1/user', data=user_data)
        assert response.status_code == 409

        data = json.loads(response.data)
        assert 'already exists' in data['message']
        assert AppUser.query.filter(
            func.lower(AppUser.email) == USER_DATA['email']).count() == 1

    def test_policy_not_agreed(self):
        self.seed_static_data()
        user_data = copy.deepcopy(USER_DATA)
        user_data['policy_agreed'] = False
        
        response = self.app.post('/api/v1/user', data=user_data)
        self.assertEqual(response.status_code, 400)

    def test_get_user(self):
        self.seed_static_data()
        response = self.app.post('/api/v1/user', data=USER_DATA)
        data = json.loads(response.data)

        headers = {'Authorization': data['token']}

        response = self.app.get('/api/v1/user', headers=headers)
        data = json.loads(response.data)
        assert data['email'] == 'something@email.com'
        assert data['firstname'] == 'Some'
        assert data['lastname'] == 'Thing'
        assert data['user_title'] == 'Mr'

    def test_update_user(self):
        self.seed_static_data()
        response = self.app.post('/api/v1/user', data=USER_DATA)
        data = json.loads(response.data)
        self.assertEqual(response.status_code, 201)

        headers = {'Authorization': data['token']}

        response = self.app.put('/api/v1/user', headers=headers, data={
            'email': 'something@email.com',
            'firstname': 'Updated',
            'lastname': 'Updated',
            'user_title': 'Mrs',
            'language': 'zu',
            'password': ''
        })

        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertEqual(data['primary_language'], 'zu')

        response = self.app.get('/api/v1/user', headers=headers)
        data = json.loads(response.data)
        self.assertEqual(data['email'], 'something@email.com')
        self.assertEqual(data['firstname'], 'Updated')
        self.assertEqual(data['lastname'], 'Updated')
        self.assertEqual(data['user_title'], 'Mrs')

    def test_registration_without_title(self):
        self.seed_static_data()
        user_data = copy.deepcopy(USER_DATA)
        del user_data['user_title']

        response = self.app.post('/api/v1/user', data=user_data)
        self.assertEqual(response.status_code, 201)
        headers = {'Authorization': json.loads(response.data)['token']}

        response = self.app.get('/api/v1/user', headers=headers)
        self.assertIsNone(json.loads(response.data)['user_title'])

    def test_registration_empty_title_stored_as_null(self):
        self.seed_static_data()
        user_data = copy.deepcopy(USER_DATA)
        user_data['user_title'] = ''

        response = self.app.post('/api/v1/user', data=user_data)
        self.assertEqual(response.status_code, 201)

        user = AppUser.query.filter_by(email=USER_DATA['email']).one()
        self.assertIsNone(user.user_title)

    def test_update_user_clears_title(self):
        self.seed_static_data()
        response = self.app.post('/api/v1/user', data=USER_DATA)
        headers = {'Authorization': json.loads(response.data)['token']}

        response = self.app.put('/api/v1/user', headers=headers, data={
            'email': 'something@email.com',
            'firstname': 'Some',
            'lastname': 'Thing',
            'user_title': '',
            'language': 'en',
            'password': ''
        })
        self.assertEqual(response.status_code, 200)

        response = self.app.get('/api/v1/user', headers=headers)
        self.assertIsNone(json.loads(response.data)['user_title'])

    def test_formal_name(self):
        titled = AppUser('a@a.com', 'Some', 'Thing', 'Dr', 'abc', 1)
        untitled = AppUser('b@b.com', 'Some', 'Thing', None, 'abc', 1)
        self.assertEqual(titled.formal_name, 'Dr Some Thing')
        self.assertEqual(untitled.formal_name, 'Some Thing')

    def test_authentication_deleted(self):
        self.seed_static_data()
        response = self.app.post('/api/v1/user', data=USER_DATA)
        data = json.loads(response.data)
        assert response.status_code == 201

        headers = {'Authorization': data['token']}

        response = self.app.delete('api/v1/user', headers=headers)
        assert response.status_code == 200

        response = self.app.post('/api/v1/authenticate', data=AUTH_DATA)
        assert response.status_code == 404

    def test_authentication_unverified_email(self):
        self.seed_static_data()
        response = self.app.post('/api/v1/user', data=USER_DATA)
        assert response.status_code == 201

        response = self.app.post('/api/v1/authenticate', data=AUTH_DATA)
        assert response.status_code == 422

    def test_authentication_wrong_password(self):
        self.seed_static_data()
        response = self.app.post('/api/v1/user', data=USER_DATA)
        data = json.loads(response.data)
        assert response.status_code == 201

        user = db.session.query(AppUser).filter(
            AppUser.id == data['id']).first()

        response = self.app.get(
            '/api/v1/verify-email?token='+user.verify_token)
        assert response.status_code == 201

        response = self.app.post('/api/v1/authenticate', data={
            'email': 'something@email.com',
            'password': 'wrong'
        })
        assert response.status_code == 401

    def test_authentication(self):
        self.seed_static_data()
        response = self.app.post('/api/v1/user', data=USER_DATA)
        data = json.loads(response.data)
        assert response.status_code == 201

        user = db.session.query(AppUser).filter(
            AppUser.id == data['id']).first()

        response = self.app.get(
            '/api/v1/verify-email?token='+user.verify_token)
        assert response.status_code == 201

        response = self.app.post('/api/v1/authenticate', data=AUTH_DATA)
        assert response.status_code == 200

    def test_authentication_response(self):
        self.seed_static_data()
        response = self.app.post('/api/v1/user', data=USER_DATA)
        data = json.loads(response.data)

        user = db.session.query(AppUser).filter(
            AppUser.id == data['id']).first()

        response = self.app.get(
            '/api/v1/verify-email?token='+user.verify_token)

        role1 = EventRole('admin', data['id'], self.event1_id)
        role2 = EventRole('reviewer', data['id'], self.event2_id)

        db.session.add(role1)
        db.session.add(role2)
        db.session.commit()
        db.session.flush()

        response = self.app.post('/api/v1/authenticate', data=AUTH_DATA)
        data = json.loads(response.data)

        self.assertEqual(data['firstname'], USER_DATA['firstname'])
        self.assertEqual(data['lastname'], USER_DATA['lastname'])
        self.assertEqual(data['title'], USER_DATA['user_title'])
        self.assertEqual(data['roles'], [
            {'event_id': self.event1_id, 'role': 'admin'},
            {'event_id': self.event2_id, 'role': 'reviewer'},
        ])

    def test_authentication_and_refresh_include_event_group_roles(self):
        self.seed_static_data()
        response = self.app.post('/api/v1/user', data=USER_DATA)
        user_id = json.loads(response.data)['id']
        user = db.session.query(AppUser).filter(AppUser.id == user_id).first()
        self.app.get('/api/v1/verify-email?token=' + user.verify_token)

        response = self.app.post('/api/v1/authenticate', data=AUTH_DATA)
        data = json.loads(response.data)
        self.assertEqual(data['event_group_roles'], [])
        headers = {'Authorization': data['token']}
        response = self.app.get('/api/v1/authenticationrefresh', headers=headers)
        self.assertEqual(json.loads(response.data)['event_group_roles'], [])

        group_id = self.add_event_group({'en': 'Group'}).id
        self.add_event_group_role(user_id, group_id)
        expected = [{'event_group_id': group_id, 'role': 'event-creator'}]

        response = self.app.post('/api/v1/authenticate', data=AUTH_DATA)
        self.assertEqual(json.loads(response.data)['event_group_roles'], expected)
        response = self.app.get('/api/v1/authenticationrefresh', headers=headers)
        self.assertEqual(json.loads(response.data)['event_group_roles'], expected)

    def test_password_reset_user_does_not_exist(self):
        response = self.app.post('/api/v1/password-reset/request', data={
            'email': 'something@email.com'
        })
        assert response.status_code == 404

    def test_password_reset_expired(self):
        self.seed_static_data()
        response = self.app.post('/api/v1/user', data=USER_DATA)
        data = json.loads(response.data)
        assert response.status_code == 201

        user = db.session.query(AppUser).filter(
            AppUser.id == data['id']).first()

        response = self.app.get(
            '/api/v1/verify-email?token='+user.verify_token)
        assert response.status_code == 201

        response = self.app.post('/api/v1/password-reset/request', data={
            'email': 'something@email.com'
        })
        assert response.status_code == 201

        pw_reset = db.session.query(PasswordReset).first()
        pw_reset.date = datetime.now() - timedelta(days=2)
        db.session.commit()

        response = self.app.post('/api/v1/password-reset/confirm', data={
            'code': pw_reset.code,
            'password': 'abc123'
        })
        assert response.status_code == 400

    def test_password_reset(self):
        self.seed_static_data()
        response = self.app.post('/api/v1/user', data=USER_DATA)
        data = json.loads(response.data)
        assert response.status_code == 201

        user = db.session.query(AppUser).filter(
            AppUser.id == data['id']).first()

        response = self.app.get(
            '/api/v1/verify-email?token='+user.verify_token)
        assert response.status_code == 201

        response = self.app.post('/api/v1/password-reset/request', data={
            'email': 'something@email.com'
        })
        assert response.status_code == 201

        pw_reset = db.session.query(PasswordReset).first()

        response = self.app.post('/api/v1/password-reset/confirm', data={
            'code': "bad code",
            'password': 'abc123'
        })
        assert response.status_code == 418

        response = self.app.post('/api/v1/password-reset/confirm', data={
            'code': pw_reset.code,
            'password': 'abc123'
        })
        assert response.status_code == 201

        response = self.app.post('/api/v1/authenticate', data={
            'email': 'something@email.com',
            'password': 'abc123'
        })

        assert response.status_code == 200

    def test_deletion(self):
        self.seed_static_data()
        response = self.app.post('/api/v1/user', data=USER_DATA)
        data = json.loads(response.data)

        user_id = data['id']
        headers = {'Authorization': data['token']}
        response = self.app.delete('/api/v1/user', headers=headers)
        assert response.status_code == 200

        user = db.session.query(AppUser).filter(AppUser.id == user_id).first()
        assert user.email == 'something@email.com'
        assert user.is_deleted == True

    def test_resend_verification_email(self):
        self.seed_static_data()
        self.app.post('/api/v1/user', data=USER_DATA)
        response = self.app.get(
            '/api/v1/resend-verification-email?email={}'.format(USER_DATA['email']))
        assert response.status_code == 201

    def test_resend_verification_email_no_user(self):
        self.seed_static_data()

        response = self.app.get(
            '/api/v1/resend-verification-email?email={}'.format('nonexistant@dummy.com'))
        assert response.status_code == 404

    def setup_verified_user(self):
        user = AppUser(email='something@email.com', firstname='Some', lastname='Thing', user_title='Mr',password= '123456', organisation_id=1)
        user.verify_token = 'existing token'
        user.verify()
        db.session.add(user)
        db.session.commit()

    def setup_responses(self):
        application_forms = [
            self.create_application_form(1, True, False),
            self.create_application_form(2, False, False)
        ]
        db.session.add_all(application_forms)

        candidate1 =   AppUser(email='c1@c.com', firstname='candidate',   lastname='1', user_title='Mr', password='abc', organisation_id=1)
        candidate2 =   AppUser(email='c2@c.com', firstname='candidate',   lastname='2', user_title='Ms', password='abc', organisation_id=1)
        candidate3 =   AppUser(email='c3@c.com', firstname='candidate',   lastname='3', user_title='Mr', password='abc', organisation_id=1)
        event_admin =  AppUser(email='ea@ea.com',firstname='event_admin', lastname='1', user_title='Ms', password='abc', organisation_id=1)
        users = [candidate1, candidate2, candidate3, event_admin]
        for user in users:
            user.verify()
        db.session.add_all(users)

        event_role = EventRole('admin', 4, 1)
        db.session.add(event_role)

        self.add_response(1, 1, is_submitted=True)
        self.add_response(1, 2, is_withdrawn=True)
        self.add_response(2, 3, is_submitted=True)

    def test_email_change_gets_new_token_and_is_unverified(self):
        self.seed_static_data()
        self.setup_verified_user()
        response = self.app.post('/api/v1/authenticate', data=AUTH_DATA)
        data = json.loads(response.data)
        headers = {'Authorization': data['token']}

        response = self.app.put('/api/v1/user', headers=headers, data={
            'email': 'somethingnew@email.com',
            'firstname': 'Some',
            'lastname': 'Thing',
            'user_title': 'Mr',
            'language': 'en',
            'password':''
        })

        self.assertEqual(response.status_code,  200)

        user = db.session.query(AppUser).get(1)

        self.assertEqual(user.email, 'somethingnew@email.com')
        self.assertEqual(user.firstname, 'Some')
        self.assertEqual(user.lastname, 'Thing')
        self.assertEqual(user.user_title, 'Mr')
        self.assertEqual(user.verified_email, False)
        self.assertNotEqual(user.verify_token, 'existing token')

    def test_user_profile_list(self):
        self.seed_static_data()
        self.setup_responses()
        header = self.get_auth_header_for('ea@ea.com')
        params = {'event_id': 1}

        response = self.app.get('/api/v1/userprofilelist', headers=header, data=params)

        data = json.loads(response.data)
        print(data)
        data = sorted(data, key=lambda k: k['user_id'])

        self.assertEqual(len(data), 2)
        self.assertEqual(data[0]['user_id'], 1)
        self.assertEqual(data[0]['is_submitted'], True)
        self.assertEqual(data[0]['is_withdrawn'], False)
        self.assertEqual(data[0]['withdrawn_timestamp'], None)

        self.assertEqual(data[1]['user_id'], 2)
        self.assertEqual(data[1]['is_submitted'], False)
        self.assertEqual(data[1]['submitted_timestamp'], None)
        self.assertEqual(data[1]['is_withdrawn'], True)

    def test_user_signup_rolls_back_when_email_queue_fails(self):
        self.seed_static_data()
        with patch('app.users.api.queue_email', side_effect=RuntimeError('mail down')):
            with self.assertRaises(RuntimeError):
                self.app.post(
                    '/api/v1/user',
                    data=json.dumps(USER_DATA),
                    content_type='application/json',
                )
        self.assertIsNone(
            db.session.query(AppUser).filter_by(email=USER_DATA['email']).first()
        )

    def test_password_reset_rolls_back_when_email_queue_fails(self):
        self.seed_static_data()
        user = self.add_user('resetuser@email.com')
        user_id = user.id
        with patch('app.users.api.queue_email', side_effect=RuntimeError('mail down')):
            with self.assertRaises(RuntimeError):
                self.app.post(
                    '/api/v1/password-reset/request',
                    data=json.dumps({'email': 'resetuser@email.com'}),
                    content_type='application/json',
                )
        self.assertEqual(
            db.session.query(PasswordReset).filter_by(user_id=user_id).count(),
            0,
        )


class UserCommentAPITest(ApiTestCase):

    def seed_static_data(self):
        self.add_organisation('Deep Learning Indaba', 'blah.png', 'blah_big.png')
        db.session.add(UserCategory('Postdoc'))
        db.session.add(Country('South Africa'))
        self.event1 = self.add_event({'en': 'Indaba'}, {'en': 'Indaba Event'},
                            datetime.now(), datetime.now(),
                            'NAGSOLVER')
        db.session.add(self.event1)
        db.session.commit()

        self.event1_id = self.event1.id
        
        self.add_email_template('verify-email')
        self.add_email_template('password-reset')

        user_data1 = USER_DATA.copy()
        response = self.app.post('/api/v1/user', data=user_data1)
        self.user1 = json.loads(response.data)

        user_data2 = USER_DATA.copy()
        user_data2['email'] = 'person2@person.com'
        user_data2['firstname'] = 'Person'
        user_data2['lastname'] = 'Two'
        response = self.app.post('/api/v1/user', data=user_data2)
        self.user2 = json.loads(response.data)

        user2 = db.session.query(AppUser).filter(AppUser.email == 'person2@person.com').first()
        user2.is_admin = True

        db.session.flush()

    def seed_comments(self):
        self.comment1 = UserComment(self.event1_id, self.user1['id'], self.user2['id'], datetime.now(), 'Comment 1')
        self.comment2 = UserComment(self.event1_id, self.user1['id'], self.user2['id'], datetime.now(), 'Comment 2')
        self.comment3 = UserComment(self.event1_id, self.user2['id'], self.user1['id'], datetime.now(), 'Comment 3')

        db.session.add_all([self.comment1, self.comment2, self.comment3])
        db.session.flush()

    def test_post_comment(self):
        with app.app_context():
            self.seed_static_data()

            params = {'event_id': self.event1_id, 'user_id': self.user2['id'], 'comment': 'Comment1'}
            print(('Sending params: ', params))
            response = self.app.post('/api/v1/user-comment', headers={'Authorization': self.user1['token']}, data=json.dumps(params), content_type='application/json')
            data = json.loads(response.data)

            self.assertEqual(response.status_code, 201)

    def test_get_forbidden(self):
        with app.app_context():
            self.seed_static_data()
            self.seed_comments()

            params = {'event_id': self.event1_id, 'user_id': self.user2['id']}
            response = self.app.get('/api/v1/user-comment', headers={'Authorization': self.user1['token']}, query_string=params)

            self.assertEqual(response.status_code, 403)

    def test_get_comments(self):
        with app.app_context():
            self.seed_static_data()
            self.seed_comments()

            params = {'event_id': self.event1_id, 'user_id': self.user1['id']}
            response = self.app.get('/api/v1/user-comment', headers={'Authorization': self.user2['token']}, query_string=params)
            comment_list = json.loads(response.data)

            self.assertEqual(len(comment_list), 2)
            self.assertEqual(comment_list[0]['event_id'], self.comment1.event_id)
            self.assertEqual(comment_list[0]['user_id'], self.comment1.user_id)
            self.assertEqual(comment_list[0]['comment_by_user_firstname'], self.user2['firstname'])
            self.assertEqual(comment_list[0]['comment_by_user_lastname'], self.user2['lastname'])
            self.assertEqual(comment_list[0]['comment'], self.comment1.comment)

            self.assertEqual(comment_list[1]['event_id'], self.comment2.event_id)
            self.assertEqual(comment_list[1]['user_id'], self.comment2.user_id)
            self.assertEqual(comment_list[1]['comment_by_user_firstname'], self.user2['firstname'])
            self.assertEqual(comment_list[1]['comment_by_user_lastname'], self.user2['lastname'])
            self.assertEqual(comment_list[1]['comment'], self.comment2.comment)


class UserProfileListApiTest(ApiTestCase):
    def seed_static_data(self):
        self.event1 = self.add_event(
            {'en': 'Indaba'},
            {'en': 'Indaba Event'},
            datetime.now(),
            datetime.now(),
            'SOUTHAFRI2019',
            self.dummy_org_id
        )
        self.event2 = self.add_event(
            {'en': 'IndabaX'},
            {'en': 'IndabaX Sudan'},
            datetime.now(),
            datetime.now(),
            'SUDANMO',
            self.dummy_org_id
        )
        db.session.flush()

        # Setup the event admins
        self.event1_admin = self.add_user('ea1@ea.com')
        self.event2_admin = self.add_user('ea2@ea.com')

        event1_role = self.event1.add_event_role('admin', self.event1_admin.id)
        event2_role = self.event2.add_event_role('admin', self.event2_admin.id)
        db.session.commit()

        # Set up the application forms
        self.event1_application_form = self.create_application_form(self.event1.id, True, False)
        self.event2_application_form = self.create_application_form(self.event2.id, True, False)
        db.session.add_all([self.event1_application_form, self.event2_application_form])

        db.session.flush()

        self.event1_id = self.event1.id
        self.event2_id = self.event2.id #TODO: add comment about why we do this

    def test_event_does_not_exist(self):
        """
        Test that filtering on a nonexistent event 403s. It 403s because the user does
        not have the required auth which is checked before the event is searched for.
        """
        self.seed_static_data()

        # Make the request
        header = self.get_auth_header_for(self.event1_admin.email)
        params = {'event_id': 1337}

        response = self.app.get('/api/v1/userprofilelist', headers=header, data=params)

        self.assertEqual(response.status_code, 403)

    def test_is_not_active_or_deleted(self):
        """
        Test that inactive or deleted users are not returned.
        """
        self.seed_static_data()

        # Setup the candidates
        candidates = self.add_n_users(3, organisation_id=self.dummy_org_id)
        candidates[0].active = False
        candidates[1].is_deleted = True
        candidates[2].active = False
        candidates[2].is_deleted = True

        db.session.add_all(candidates)
        db.session.flush()

        self.add_response(self.event1_application_form.id, candidates[0].id),
        self.add_response(self.event1_application_form.id, candidates[1].id),
        self.add_response(self.event1_application_form.id, candidates[2].id)    

        # Make the request
        header = self.get_auth_header_for(self.event1_admin.email)
        params = {'event_id': self.event1_id}

        response = self.app.get('/api/v1/userprofilelist', headers=header, data=params)

        # Assert stuff
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json, [])

    def test_no_response_and_not_invited(self):
        """
        Users that are not invited and have not responded should not be returned.
        """
        self.seed_static_data()

        candidates = self.add_n_users(3, organisation_id=self.dummy_org_id)
        db.session.add_all(candidates)
        db.session.commit()

        # Make the request
        header = self.get_auth_header_for(self.event1_admin.email)
        params = {'event_id': self.event1_id}

        response = self.app.get('/api/v1/userprofilelist', headers=header, data=params)

        # Assert that request succeeds and no users are returned.
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json, [])

    def test_no_response_and_invited(self):
        """
        Users that are Invited Guests that have not responded should be returned.
        """
        self.seed_static_data()

        candidates = self.add_n_users(3, organisation_id=self.dummy_org_id)
        db.session.add_all(candidates)

        user_id = candidates[0].id
        invitation = InvitedGuest(
            event_id=self.event1_id,
            user_id=user_id,
            role='EveryRole'
        )

        db.session.add(invitation)
        db.session.commit()

        # Make the request
        header = self.get_auth_header_for(self.event1_admin.email)
        params = {'event_id': self.event1_id}

        response = self.app.get('/api/v1/userprofilelist', headers=header, data=params)

        # Assert that request succeeds and no users of the correct type are returned.
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json), 1)
        self.assertEqual(response.json[0]['user_id'], user_id)
        self.assertEqual(response.json[0]['type'], 'Invited Guest')

    def test_response_and_invited(self):
        """
        Users that are Invited Guests and that have responded should be returned.
        (In the event they initially applied (response) and then became an invited guest)
        """
        self.seed_static_data()

        candidates = self.add_n_users(3, organisation_id=self.dummy_org_id)
        db.session.add_all(candidates)

        invitation = InvitedGuest(
            event_id=self.event1_id,
            user_id=candidates[0].id,
            role='EveryRole'
        )

        db.session.add(invitation)
        db.session.commit()

        application = self.add_response(self.event1_application_form.id, candidates[0].id)

        # Make the request
        header = self.get_auth_header_for(self.event1_admin.email)
        params = {'event_id': self.event1_id}

        response = self.app.get('/api/v1/userprofilelist', headers=header, data=params)
        
        # Assert that request succeeds and Invited Guests are returned.
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json), 1)
        self.assertEqual(response.json[0]['type'], 'Invited Guest')

    def test_response_and_candidate(self):
        """
        Users that have applied (there is a response) and are of type 'candidate'
        """
        self.seed_static_data()

        candidates = self.add_n_users(3, organisation_id=self.dummy_org_id)
        db.session.add_all(candidates)

        application = self.add_response(self.event1_application_form.id, candidates[0].id)

        # Make the request
        header = self.get_auth_header_for(self.event1_admin.email)
        params = {'event_id': self.event1_id}

        response = self.app.get('/api/v1/userprofilelist', headers=header, data=params)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json), 1)
        self.assertEqual(response.json[0]['type'], 'Candidate')

    def test_response_relevant_event(self):
        """
        Users that have applied to a specific event, should not be returned from another event
        """
        self.seed_static_data()

        candidates = self.add_n_users(3, organisation_id=self.dummy_org_id)
        db.session.add_all(candidates)

        application = self.add_response(self.event2_application_form.id, candidates[0].id)

        # Make the request
        header = self.get_auth_header_for(self.event1_admin.email)
        params = {'event_id': self.event1_id} # Not event2 as with the application

        response = self.app.get('/api/v1/userprofilelist', headers=header, data=params)
        print(response.json)
        # Assert that request succeeds as they applied to the same event.
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json), 0)

    def test_invited_different_event(self):
        """
        Invited guests for one event, should not be returned from another event
        """
        self.seed_static_data()

        candidates = self.add_n_users(3, organisation_id=self.dummy_org_id)
        db.session.add_all(candidates)

        invitation = InvitedGuest(
            event_id=self.event2_id,
            user_id=candidates[0].id,
            role='EveryRole'
        )

        db.session.add(invitation)
        db.session.commit()

        # Make the request
        header = self.get_auth_header_for(self.event1_admin.email)
        params = {'event_id': self.event1_id}  # Not event2 as with the application

        response = self.app.get('/api/v1/userprofilelist', headers=header, data=params)
        print(response.json)
        # Assert that request succeeds as they applied to the same event.
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json), 0)


class UserProfileApiTest(ApiTestCase):
    def setup_static_data(self):
        self.add_organisation('Deep Learning Indaba', 'blah.png', 'blah_big.png')
        self.add_organisation('Deep Learning IndabaX', 'blah.png', 'blah_big.png')
        db.session.add(UserCategory('Postdoc'))
        db.session.add(Country('South Africa'))
        db.session.commit()

        events = [
            self.add_event({'en': 'Indaba'}, {'en': 'Indaba Event'}, datetime.now(), datetime.now(), 'ADAMOPTIM'),
            self.add_event({'en': 'Indaba2'}, {'en': 'Indaba Event 2'}, datetime.now(), datetime.now(), 'HACFTET', 2)
        ]

        application_forms = [
            self.create_application_form(1, True, False),
            self.create_application_form(2, False, False)
        ]
        db.session.add_all(application_forms)

        candidate1 = AppUser(email='c1@c.com', firstname='candidate', lastname='1', user_title='Mr',password= 'abc', organisation_id=1)
        candidate2 = AppUser(email='c2@c.com', firstname='candidate', lastname='2', user_title='Ms', password='abc', organisation_id=1)
        system_admin = AppUser(email='system_admin@sa.com', firstname='system_admin', lastname='1', user_title='Mr',password='abc', organisation_id=1, is_admin=True)
        event_admin = AppUser(email='event_admin@ea.com', firstname='event_admin', lastname='1', user_title='Ms', password='abc',organisation_id=1)
        reviewer = AppUser(email='reviewer@r.com', firstname='reviewer', lastname='1', user_title='Ms', password='abc', organisation_id=1)
        users = [candidate1, candidate2, system_admin, event_admin, reviewer]
        for user in users:
            user.verify()
        db.session.add_all(users)

        event_roles = [
            EventRole('admin', 4, 1),
            EventRole('reviwer', 5, 1)
        ]
        db.session.add_all(event_roles)
        db.session.commit()
        self.add_response(1, 1, is_submitted=True)
        self.add_response(2, 2, is_submitted=True)
    
    def get_auth_header_for(self, email):
        body = {
            'email': email,
            'password': 'abc'
        }
        response = self.app.post('api/v1/authenticate', data=body)
        data = json.loads(response.data)
        header = {'Authorization': data['token']}
        return header

    def test_user_not_found_when_not_event_admin(self):
        self.setup_static_data()
        header = self.get_auth_header_for('reviewer@r.com')
        params = {'user_id': 1}

        response = self.app.get('/api/v1/userprofile', headers=header, data=params)

        self.assertEqual(response.status_code, 404)
    
    def test_user_not_found_when_does_not_exist(self):
        self.setup_static_data()
        header = self.get_auth_header_for('system_admin@sa.com')
        params = {'user_id': 99}

        response = self.app.get('/api/v1/userprofile', headers=header, data=params)

        self.assertEqual(response.status_code, 404)

    def test_get_user_when_system_admin(self):
        self.setup_static_data()
        header = self.get_auth_header_for('system_admin@sa.com')
        params = {'user_id': 2}

        response = self.app.get('/api/v1/userprofile', headers=header, data=params)

        data = json.loads(response.data)
        self.assertEqual(data['email'], 'c2@c.com')

    def test_get_user_when_event_admin(self):
        self.setup_static_data()
        header = self.get_auth_header_for('event_admin@ea.com')
        params = {'user_id': 1}

        response = self.app.get('/api/v1/userprofile', headers=header, data=params)

        data = json.loads(response.data)
        self.assertEqual(data['email'], 'c1@c.com')

class EmailerAPITest(ApiTestCase):
    def setup_static_data(self):
        db.session.add(UserCategory('Postdoc'))
        db.session.add(Country('South Africa'))

        self.candidate1 =   AppUser(email='c1@c.com', firstname='candidate',   lastname='1', user_title='Mr', password='abc', organisation_id=1)
        self.candidate2 =   AppUser(email='c2@c.com', firstname='candidate',   lastname='2', user_title='Ms', password='abc', organisation_id=1)
        self.system_admin = AppUser(email='system_admin@sa.com', firstname='system_admin', lastname='1', user_title='Mr', password='abc', organisation_id=1,is_admin=True)

        users = [self.candidate1, self.candidate2, self.system_admin]
        for user in users:
            user.verify()
        db.session.add_all(users)

        db.session.commit()
        self.event_id = self.add_event().id
    
    def get_auth_header_for(self, email):
        body = {
            'email': email,
            'password': 'abc'
        }
        response = self.app.post('api/v1/authenticate', data=body)
        data = json.loads(response.data)
        header = {'Authorization': data['token']}
        return header

    def test_forbidden_when_not_admin(self):
        with app.app_context():
            self.setup_static_data()
            header = self.get_auth_header_for('c1@c.com')
            params = {
                'user_id': self.candidate2.id,
                'email_subject': 'This is a test email',
                'email_body': 'Hello world, this is a test email.'
            }

            response = self.app.post('/api/v1/admin/emailer', headers=header, data=params)

            self.assertEqual(response.status_code, 403)
    
    def test_email(self):
        with app.app_context():
            self.setup_static_data()
            header = self.get_auth_header_for('system_admin@sa.com')
            params = {
                'user_id': self.candidate2.id,
                'event_id': self.event_id,
                'email_subject': 'This is a test email',
                'email_body': 'Hello **world**, this is a test email.'
            }

            response = self.app.post('/api/v1/admin/emailer', headers=header, data=params)
            self.assertEqual(response.status_code, 200)
            email = db.session.query(OutboxMessage).filter_by(template_key='admin-message').one()
            self.assertEqual(email.subject, 'This is a test email')
            self.assertEqual(email.event_id, self.event_id)
            self.assertIn('<strong>world</strong>', email.body_html)

    def test_email_requires_event(self):
        with app.app_context():
            self.setup_static_data()
            header = self.get_auth_header_for('system_admin@sa.com')
            params = {'user_id': self.candidate2.id, 'email_subject': 'S', 'email_body': 'B'}
            response = self.app.post('/api/v1/admin/emailer', headers=header, data=params)
            self.assertEqual(response.status_code, 400)

    def test_email_user_without_title(self):
        with app.app_context():
            self.setup_static_data()
            self.candidate2.user_title = None
            db.session.commit()
            candidate2_id = self.candidate2.id
            header = self.get_auth_header_for('system_admin@sa.com')
            params = {
                'user_id': candidate2_id,
                'event_id': self.event_id,
                'email_subject': 'This is a test email',
                'email_body': 'Hello world, this is a test email.'
            }

            response = self.app.post('/api/v1/admin/emailer', headers=header, data=params)
            self.assertEqual(response.status_code, 200)
            body = db.session.query(OutboxMessage).filter_by(template_key='admin-message').one().body_text
            self.assertTrue(body.startswith('Dear candidate 2,'))

class OrganisationUserTest(ApiTestCase):
    """Test that users are correctly linked to organisations"""
    def seed_static_data(self):
        db.session.add(UserCategory('Postdoc'))
        db.session.add(Country('South Africa'))
        self.add_organisation('Deep Learning Indaba', 'blah.png', 'blah_big.png', domain='indaba')

        self.user1_org1 = AppUser('first_user@c.com', 'candidate', '1', 'Mr',  password="abc",organisation_id=1)
        self.user1_org2 = AppUser('first_user@c.com', 'candidate', '2', 'Ms',  password="abc",organisation_id=2)
        self.user2_org1 = AppUser('second_user@c.com', 'system_admin', '1', 'Mr', password="abc",organisation_id=1, is_admin=True)

        users = [self.user1_org1, self.user1_org2, self.user2_org1]
        for user in users:
            user.verify()
        db.session.add_all(users)

        self.add_email_template('verify-email')
        self.add_email_template('password-reset')

        db.session.commit()

    def get_auth_header_for(self, email, domain):
        body = {
            'email': email,
            'password': 'abc'
        }

        response = self.app.post('api/v1/authenticate', data=body, headers={'Origin': domain})
        data = json.loads(response.data)

        header = {
            'Authorization': data['token'],
            'Origin': domain
        }
        return header

    def test_auth_org(self):
        """Test that authentication is linked to organisation."""
        with app.app_context():
            self.seed_static_data()
            headers = self.get_auth_header_for('first_user@c.com', 'www.indaba.net/blah')
            response = self.app.get('/api/v1/user', headers=headers)
            data = json.loads(response.data)
            self.assertEqual(data['firstname'], 'candidate')
            self.assertEqual(data['lastname'], '2')

            headers = self.get_auth_header_for('first_user@c.com', 'www.org.net/blah')
            response = self.app.get('/api/v1/user', headers=headers)
            data = json.loads(response.data)
            self.assertEqual(data['firstname'], 'candidate')
            self.assertEqual(data['lastname'], '1')

    def test_cant_auth_outside_org(self):
        with app.app_context():
            self.seed_static_data()
            body = {
                'email': 'second_user@c.com',
                'password': 'abc'
            }

            response = self.app.post('api/v1/authenticate', data=body, headers={'Origin': 'www.indaba.net/blah'})
            self.assertEqual(response.status_code, 401)

    def allow_same_email_different_org(self):
        db.session.add(UserCategory('Postdoc'))
        db.session.add(Country('South Africa'))
        self.add_organisation('Deep Learning Indaba', 'blah.png', 'blah_big.png')

        response = self.app.post('/api/v1/user', data=USER_DATA, headers={'Origin': 'www.myorg.net'})
        self.assertEqual(response.status_code, 201)

        response = self.app.post('/api/v1/user', data=USER_DATA, headers={'Origin': 'www.indaba.net'})
        self.assertEqual(response.status_code, 201)

        response = self.app.post('/api/v1/user', data=USER_DATA, headers={'Origin': 'www.indaba.net'})
        self.assertEqual(response.status_code, 409)


class PrivacyPolicyApiTest(ApiTestCase):

    def test_policy_agreed(self):
        user = self.add_user()
        user.policy_agreed_datetime = None
        db.session.commit()

        headers = self.get_auth_header_for('user@user.com')
        response = self.app.put('/api/v1/privacypolicy', headers=headers, data={'policy_agreed': True})

        self.assertEqual(response.status_code, 200)

    def test_policy_already_agreed(self):
        user = self.add_user()

        headers = self.get_auth_header_for('user@user.com')
        response = self.app.put('/api/v1/privacypolicy', headers=headers, data={'policy_agreed': True})

        data = json.loads(response.data)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(data['message'], POLICY_ALREADY_AGREED[0]['message'])
    
    def test_policy_not_agreed(self):
        user = self.add_user()

        headers = self.get_auth_header_for('user@user.com')
        response = self.app.put('/api/v1/privacypolicy', headers=headers, data={'policy_agreed': False})

        data = json.loads(response.data)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(data['message'], POLICY_NOT_AGREED[0]['message'])


class EventAttendeeAPITest(ApiTestCase):
    def seed_static_data(self):
        self.event = self.add_event()
        self.user1 = self.add_user()
        self.app_form = self.create_application_form()
        self.response = self.add_response(self.app_form.id, self.user1.id, True, False)

        self.add_email_template('verify-email')
        self.add_email_template('password-reset')
    
    def test_auth_required(self):
        """Check that response is 401 when no auth token provided."""
        self.seed_static_data()
        response = self.app.post('/api/v1/validate-user-event-attendee', data={'event_id': 1})
        self.assertEqual(response.status_code, 401)

    def test_non_attendee(self):
        """Check that response is 401 when user is not an attendee."""
        self.seed_static_data()
        response = self.app.post(
            '/api/v1/validate-user-event-attendee',
            headers=self.get_auth_header_for(self.user1.email),
            data={'event_id': 1}
        )
        self.assertEqual(response.status_code, 401)

    def test_non_attendee_with_offer(self):
        """Check that response is 401 when user hasn't responded or rejected their offer."""
        self.seed_static_data()
        offer = self.add_offer(self.user1.id)
        response = self.app.post(
            '/api/v1/validate-user-event-attendee',
            headers=self.get_auth_header_for(self.user1.email), 
            data={'event_id': 1}
        )
        self.assertEqual(response.status_code, 401)

        offer.candidate_response = False
        db.session.commit()
        response = self.app.post(
            '/api/v1/validate-user-event-attendee',
            headers=self.get_auth_header_for(self.user1.email),
            data={'event_id': 1}
        )
        self.assertEqual(response.status_code, 401)

    def test_attendee_offer(self):
        """Check that response is 200 when user has accepted an offer."""
        self.seed_static_data()
        offer = self.add_offer(self.user1.id)
        offer.candidate_response = True
        db.session.commit()

        response = self.app.post(
            '/api/v1/validate-user-event-attendee',
            headers=self.get_auth_header_for(self.user1.email), 
            data={'event_id': 1}
        )
        self.assertEqual(response.status_code, 200)

    def test_invited_guest(self):
        """Check that response is 200 when user is an invited guest."""
        self.seed_static_data()
        self.add_invited_guest(self.user1.id)
        response = self.app.post(
            '/api/v1/validate-user-event-attendee',
            headers=self.get_auth_header_for(self.user1.email), 
            data={'event_id': 1}
        )
        self.assertEqual(response.status_code, 200)


class FormTesterRoleTest(ApiTestCase):

    def setUp(self):
        super().setUp()
        self.event_id = self.add_event(key='TESTERS').id
        self.other_event_id = self.add_event(key='OTHERTESTERS').id
        self.user_ids = {}
        for role in ('form-tester', 'admin', 'reviewer', 'form-viewer', None):
            email = '{}@test.com'.format(role or 'norole')
            user = self.add_user(email)
            if role:
                self.add_event_role(role, user.id, self.event_id)
            self.user_ids[role] = user.id
        self.user_ids['site'] = self.add_user('site@test.com', is_admin=True).id

    def is_tester(self, key, event_id=None):
        user = db.session.query(AppUser).get(self.user_ids[key])
        return user.is_form_tester(event_id or self.event_id)

    def test_form_tester_role_admin_and_site_admin_are_testers(self):
        for key in ('form-tester', 'admin', 'site'):
            self.assertTrue(self.is_tester(key), key)

    def test_other_roles_and_no_role_are_not_testers(self):
        for key in ('reviewer', 'form-viewer', None):
            self.assertFalse(self.is_tester(key), key)

    def test_role_is_scoped_to_its_event(self):
        self.assertFalse(self.is_tester('form-tester', self.other_event_id))
        self.assertFalse(self.is_tester('admin', self.other_event_id))
        self.assertTrue(self.is_tester('site', self.other_event_id))
