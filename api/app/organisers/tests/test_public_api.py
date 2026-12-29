import json

from sqlalchemy import event as sa_event

from app import db
from app.organisers.tests.test_admin_api import OrganiserApiTestBase
from app.profiles.models import MemberProfile, MemberProfileLink

URL = '/api/v1/public/organisers/E1'
FILE_ID = 'a' * 32
OTHER_ORIGIN = {'Origin': 'https://baobab.otherorg.com'}


class PublicOrganisersApiTest(OrganiserApiTestBase):
    def get(self, url=URL, headers=None):
        return self.app.get(url, headers=headers or {})

    def person(self, account_email, committee_id=None, role_id=None, sort_order=0, user_kwargs=None, **organiser):
        """Creates an account and, with a committee, a seat for it. Returns the organiser id."""
        user_id = self.add_user(email=account_email, **(user_kwargs or {})).id
        organiser_id = self.add_organiser(self.event_id, user_id, **organiser).id
        if committee_id:
            self.add_organiser_membership(organiser_id, committee_id, role_id or self.role(), sort_order)
        return user_id, organiser_id

    def profile(self, user_id, visibility='public', photo_url=None, links=None):
        profile = MemberProfile(user_id=user_id, visibility=visibility, photo_url=photo_url,
                                affiliation='Uni', country='Ghana', pronouns='she/her')
        db.session.add(profile)
        db.session.flush()
        for link_type, url in (links or {}).items():
            db.session.add(MemberProfileLink(profile_id=profile.id, link_type=link_type, url=url))
        db.session.commit()

    def members(self, committee_index=0):
        return self.data(self.get())['committees'][committee_index]['members']

    def test_display_order_and_member_order(self):
        b = self.committee('B', sort_order=1)
        a = self.committee('A', sort_order=0)
        child_b = self.committee('B child', parent_id=b)
        child_a = self.committee('A child', parent_id=a)
        role_id = self.role()
        _, second = self.person('s@x.com', a, role_id, sort_order=1)
        _, first = self.person('f@x.com', a, role_id, sort_order=0)
        data = self.data(self.get())
        self.assertEqual(data['event_key'], 'E1')
        self.assertEqual([c['id'] for c in data['committees']], [a, child_a, b, child_b])
        self.assertEqual([m['organiser_id'] for m in data['committees'][0]['members']], [first, second])
        self.assertEqual(data['committees'][1]['parent_id'], a)

    def test_language_and_fallback(self):
        committee = self.add_organiser_committee(self.event_id, {'en': 'Programme', 'fr': 'Programme FR'})
        committee_id = committee.id
        committee.heading = {'en': 'Lead'}
        db.session.commit()
        role_id = self.add_organiser_role(self.event_id, {'en': 'Chair'}).id
        self.person('a@x.com', committee_id, role_id)
        committee = self.data(self.get(URL + '?language=fr'))['committees'][0]
        self.assertEqual(committee['name'], 'Programme FR')
        self.assertEqual(committee['heading'], 'Lead')
        self.assertEqual(committee['members'][0]['role'], 'Chair')
        self.assertEqual(self.data(self.get(URL + '?language=en'))['committees'][0]['name'], 'Programme')
        self.assertEqual(self.data(self.get(URL + '?language=de'))['committees'][0]['name'], 'Programme')
        self.assertIsNone(self.data(self.get())['committees'][0]['members'][0]['profile'])

    def test_heading_is_null_when_absent(self):
        self.committee()
        self.assertIsNone(self.data(self.get())['committees'][0]['heading'])

    def test_emails_only_when_switched_on(self):
        shown = self.add_organiser_committee(self.event_id, {'en': 'A'}, email='a@x.org', show_email=True).id
        hidden = self.add_organiser_committee(self.event_id, {'en': 'B'}, email='b@x.org', show_email=False,
                                              sort_order=1).id
        role_id = self.role()
        self.person('on@x.com', shown, role_id, 0, email='on@example.org', show_email=True)
        self.person('off@x.com', shown, role_id, 1, email='off@example.org', show_email=False)
        self.person('none@x.com', shown, role_id, 2, show_email=True)
        committees = self.data(self.get())['committees']
        self.assertEqual([c['id'] for c in committees], [shown, hidden])
        self.assertEqual(committees[0]['email'], 'a@x.org')
        self.assertIsNone(committees[1]['email'])
        self.assertEqual([m['email'] for m in committees[0]['members']], ['on@example.org', None, None])

    def test_private_fields_never_returned(self):
        committee_id = self.committee()
        user_id, _ = self.person('secret@account.org', committee_id, gender='female',
                                 email='pub@example.org', show_email=False)
        self.profile(user_id)
        text = self.get().get_data(as_text=True)
        for hidden in ('secret@account.org', 'female', 'user_id', 'gender', 'show_email', 'account_email'):
            self.assertNotIn(hidden, text)
        self.assertNotIn('pub@example.org', text)

    def test_profile_null_unless_public(self):
        committee_id = self.committee()
        role_id = self.role()
        public_user, _ = self.person('p@x.com', committee_id, role_id, 0)
        community_user, _ = self.person('c@x.com', committee_id, role_id, 1)
        hidden_user, _ = self.person('h@x.com', committee_id, role_id, 2)
        self.person('n@x.com', committee_id, role_id, 3)
        self.profile(public_user)
        self.profile(community_user, 'community')
        self.profile(hidden_user, 'hidden')
        members = self.members()
        self.assertEqual(members[0]['profile'], {
            'photo_url': None, 'affiliation': 'Uni', 'country': 'Ghana', 'pronouns': 'she/her',
            'linkedin': None})
        self.assertEqual([m['profile'] for m in members[1:]], [None, None, None])

    def test_profile_follows_the_choice_saved_on_my_profile(self):
        self.person('p@x.com', self.committee(), self.role())
        header = dict(self.get_auth_header_for('p@x.com'), **{'Content-Type': 'application/json'})

        def save(visibility):
            body = {'visibility': visibility, 'affiliation': 'Uni', 'country': 'Ghana'}
            response = self.app.put('/api/v1/profile', data=json.dumps(body), headers=header)
            self.assertEqual(response.status_code, 200)

        save('public')
        self.assertEqual(self.members()[0]['profile']['affiliation'], 'Uni')
        save('community')
        self.assertIsNone(self.members()[0]['profile'])

    def test_photo_url_only_for_file_ids(self):
        committee_id = self.committee()
        role_id = self.role()
        values = [FILE_ID, 'https://evil.example/x.png', 'A' * 32, 'a' * 31, 'javascript:alert(1)']
        for index, value in enumerate(values):
            user_id, _ = self.person('u{}@x.com'.format(index), committee_id, role_id, index)
            self.profile(user_id, photo_url=value)
        photos = [m['profile']['photo_url'] for m in self.members()]
        self.assertEqual(photos[0], 'http://localhost/api/v1/file?filename={}&disposition=inline'.format(FILE_ID))
        self.assertEqual(photos[1:], [None] * 4)

    def test_only_linkedin_links_are_returned(self):
        committee_id = self.committee()
        role_id = self.role()
        cases = [
            ('https://www.linkedin.com/in/ada', 'https://www.linkedin.com/in/ada'),
            ('https://linkedin.com/in/ada', 'https://linkedin.com/in/ada'),
            ('javascript:alert(1)', None),
            ('http://www.linkedin.com/in/ada', None),
            ('https://evil.example/linkedin.com/', None),
            ('https://linkedin.com.evil.example/', None),
        ]
        for index, (stored, _) in enumerate(cases):
            user_id, _ = self.person('u{}@x.com'.format(index), committee_id, role_id, index)
            self.profile(user_id, links={'linkedin': stored, 'twitter': 'https://twitter.com/ada'})
        members = self.members()
        self.assertEqual([m['profile']['linkedin'] for m in members], [expected for _, expected in cases])
        self.assertNotIn('twitter', self.get().get_data(as_text=True))

    def test_unlinked_and_inactive_people_are_listed_with_their_typed_name(self):
        committee_id = self.committee()
        role_id = self.role()
        _, linked = self.person('k@x.com', committee_id, role_id, 0, name='Typed linked')
        inactive_user, inactive = self.person(
            'i@x.com', committee_id, role_id, 1, name='Typed inactive',
            user_kwargs={'post_create_fn': lambda u: setattr(u, 'active', False)})
        deleted_user, deleted = self.person(
            'd@x.com', committee_id, role_id, 2, name='Typed deleted',
            user_kwargs={'post_create_fn': lambda u: setattr(u, 'is_deleted', True)})
        unlinked = self.add_organiser(self.event_id, name='Kofi Nolink', email='kofi@example.org',
                                      show_email=True).id
        self.add_organiser_membership(unlinked, committee_id, role_id, 3)
        for user_id in (inactive_user, deleted_user):
            self.profile(user_id)
        members = self.members()
        self.assertEqual([m['organiser_id'] for m in members], [linked, inactive, deleted, unlinked])
        self.assertEqual([m['name'] for m in members],
                         ['User Lastname', 'Typed inactive', 'Typed deleted', 'Kofi Nolink'])
        self.assertEqual([m['profile'] for m in members], [None] * 4)
        self.assertEqual(members[3]['email'], 'kofi@example.org')

    def test_unknown_key_is_404(self):
        self.assertEqual(self.get('/api/v1/public/organisers/NOPE').status_code, 404)

    def test_event_of_other_organisation_is_404(self):
        self.committee()
        self.assertEqual(self.get('/api/v1/public/organisers/E3').status_code, 404)
        self.assertEqual(self.get(URL, OTHER_ORIGIN).status_code, 404)
        self.assertEqual(self.get('/api/v1/public/organisers/E3', OTHER_ORIGIN).status_code, 200)

    def test_query_count_does_not_grow_with_organisers(self):
        committee_id = self.committee()
        other_committee = self.committee('B', sort_order=1)
        role_id = self.role()

        def add_people(start, count):
            for index in range(start, start + count):
                user_id, organiser_id = self.person('u{}@x.com'.format(index), committee_id, role_id, index)
                self.add_organiser_membership(organiser_id, other_committee, role_id, index)
                self.profile(user_id, links={'linkedin': 'https://www.linkedin.com/in/u{}'.format(index)})
                unlinked_id = self.add_organiser(self.event_id, name='Unlinked {}'.format(index)).id
                self.add_organiser_membership(unlinked_id, committee_id, role_id, 100 + index)

        def count_queries():
            statements = []

            def record(conn, cursor, statement, *args):
                statements.append(statement)
            sa_event.listen(db.engine, 'before_cursor_execute', record)
            try:
                self.assertEqual(self.get().status_code, 200)
            finally:
                sa_event.remove(db.engine, 'before_cursor_execute', record)
            return len(statements)

        add_people(0, 2)
        self.get()
        few = count_queries()
        add_people(2, 4)
        many = count_queries()
        self.assertEqual(len(self.members()), 12)
        self.assertEqual(few, many)
