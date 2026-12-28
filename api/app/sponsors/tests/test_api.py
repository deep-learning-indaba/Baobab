import json
from unittest import mock

from google.cloud.exceptions import NotFound

from app import db
from app.events.models import EventRole
from app.organisation.resolver import OrganisationResolver
from app.sponsors.models import Sponsor, SponsorSocialLink
from app.tags.models import Tag, TagType
from app.utils.testing import ApiTestCase

PDF = 'application/pdf'


class SponsorApiTestBase(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.other_org_id = self.add_organisation(domain='otherorg', name='Other Org').id
        self.add_user('admin@user.com', is_admin=True)
        self.add_user('event-admin@user.com')
        self.rep_id = self.add_user('rep@user.com').id
        self.guest_id = self.add_user('guest@user.com').id
        self.add_user('applicant@user.com')
        self.add_user('other@admin.com', is_admin=True, organisation_id=self.other_org_id)

        self.event_id = self.add_event(key='E1', languages=['en', 'fr']).id
        self.other_event_id = self.add_event(key='E2').id
        self.add_event_role('admin', self.add_user('ea@user.com').id, self.event_id)

        self.add_invited_guest(self.guest_id, self.event_id)

        self.admin = self.get_auth_header_for('admin@user.com')
        self.event_admin = self.get_auth_header_for('ea@user.com')
        self.rep = self.get_auth_header_for('rep@user.com')
        self.guest = self.get_auth_header_for('guest@user.com')
        self.applicant = self.get_auth_header_for('applicant@user.com')
        response = self.app.post('api/v1/authenticate', data={'email': 'other@admin.com', 'password': 'abc'},
                                 headers={'Origin': 'https://baobab.otherorg.com'})
        self.other_admin = {'Authorization': json.loads(response.data)['token']}

        self.cloud = self.make_sponsor('Cloud Co', tier='gold', status='published')
        self.draft = self.make_sponsor('Draft Co', tier='silver', status='draft')
        db.session.add(EventRole('sponsor-rep', self.rep_id, self.event_id, sponsor_id=self.draft))
        db.session.commit()

        self.category = self.add_tag(self.event_id, TagType.SPONSOR_CATEGORY, {'en': 'Cloud', 'fr': 'Nuage'},
                                     {'en': '', 'fr': ''}).id
        self.inactive_category = self.add_tag(self.event_id, TagType.SPONSOR_CATEGORY, {'en': 'Old'},
                                              {'en': ''}, active=False).id
        self.track = self.add_tag(self.event_id, TagType.TRACK, {'en': 'Track'}, {'en': ''}).id
        self.foreign_category = self.add_tag(self.other_event_id, TagType.SPONSOR_CATEGORY, {'en': 'Foreign'},
                                             {'en': ''}).id

        self.bucket_patch = mock.patch('app.utils.file_validation.storage.get_storage_bucket')
        self.bucket = self.bucket_patch.start().return_value
        self.addCleanup(self.bucket_patch.stop)
        self.blobs = {'a' * 32: 'image/png', 'b' * 32: 'image/svg+xml', 'c' * 32: PDF}
        self.bucket.blob.side_effect = self._blob

        self.list_url = '/api/v1/events/{}/sponsors'.format(self.event_id)

    def tearDown(self):
        OrganisationResolver.reset_cache()
        super().tearDown()

    def _blob(self, file_id):
        blob = mock.Mock()
        if file_id in self.blobs:
            blob.content_type = self.blobs[file_id]
        else:
            blob.reload.side_effect = NotFound('missing')
        return blob

    def make_sponsor(self, name, tier='gold', status='published', event_id=None, **extra):
        sponsor = Sponsor(event_id=event_id or self.event_id, name=name, tier=tier, status=status, **extra)
        db.session.add(sponsor)
        db.session.commit()
        return sponsor.id

    def url(self, sponsor_id):
        return '/api/v1/sponsors/{}'.format(sponsor_id)

    def call(self, method, path, header, body=None, **query):
        kwargs = {'headers': header, 'query_string': query}
        if body is not None:
            kwargs.update(data=json.dumps(body), content_type='application/json')
        return getattr(self.app, method)(path, **kwargs)

    def data(self, response):
        return json.loads(response.data)

    def assert_error(self, response, status, code, **fields):
        data = self.data(response)
        self.assertEqual((response.status_code, data.get('code')), (status, code), data)
        for key, value in fields.items():
            self.assertEqual(data.get(key), value, key)

    def full_body(self, **extra):
        body = {
            'name': 'Acme AI', 'tier': 'platinum', 'status': 'published', 'booth_number': 'B12',
            'tagline': {'en': 'ML', 'fr': 'AA', 'de': 'ignored'},
            'description': {'en': '## About'},
            'website': 'https://acme.example',
            'logo_file_id': 'a' * 32, 'banner_file_id': 'a' * 32,
            'category_ids': [self.category],
            'social_links': [{'platform': 'github', 'url': 'https://github.com/acme'},
                             {'platform': 'linkedin', 'url': 'https://linkedin.com/company/acme'}],
            'documents': [
                {'title': {'en': 'Brochure', 'fr': 'Brochure fr'}, 'description': {'en': 'Desc'},
                 'doc_type': 'brochure', 'file_id': 'c' * 32, 'filename': 'acme.pdf', 'url': None},
                {'title': {'en': 'Video'}, 'doc_type': 'video', 'url': 'https://youtu.be/x'},
            ],
        }
        body.update(extra)
        return body


class SponsorAdminApiTest(SponsorApiTestBase):
    def test_admin_creates_reads_updates_and_deletes_with_every_field(self):
        response = self.call('post', self.list_url, self.admin, self.full_body())
        self.assertEqual(response.status_code, 201, response.data)
        created = self.data(response)
        sponsor_id = created['id']
        self.assertEqual([l['platform'] for l in created['social_links']], ['github', 'linkedin'])
        self.assertEqual([d['title'] for d in created['documents']], ['Brochure', 'Video'])
        self.assertEqual(created['tagline'], 'ML')
        self.assertEqual(created['categories'], [{'id': self.category, 'name': 'Cloud'}])
        self.assertTrue(created['can_edit'])
        self.assertIn('tier', created['editable_fields'])

        edit = self.data(self.call('get', self.url(sponsor_id), self.admin, edit='true'))
        self.assertEqual(edit['tagline'], {'en': 'ML', 'fr': 'AA'})
        self.assertEqual(edit['description'], {'en': '## About'})
        self.assertEqual(edit['category_ids'], [self.category])
        self.assertNotIn('categories', edit)
        self.assertEqual(edit['documents'][0]['title'], {'en': 'Brochure', 'fr': 'Brochure fr'})
        self.assertEqual(edit['documents'][0]['filename'], 'acme.pdf')
        self.assertEqual(edit['documents'][1]['url'], 'https://youtu.be/x')
        self.assertEqual(edit['representatives'], [])

        reversed_links = list(reversed(self.full_body()['social_links']))
        response = self.call('put', self.url(sponsor_id), self.admin, {
            'name': 'Acme 2', 'status': 'draft', 'social_links': reversed_links,
            'documents': list(reversed(self.full_body()['documents'])), 'logo_file_id': None})
        self.assertEqual(response.status_code, 200, response.data)
        updated = self.data(response)
        self.assertEqual(updated['name'], 'Acme 2')
        self.assertEqual(updated['status'], 'draft')
        self.assertEqual(updated['tier'], 'platinum')
        self.assertIsNone(updated['logo_file_id'])
        self.assertEqual(updated['banner_file_id'], 'a' * 32)
        self.assertEqual([l['platform'] for l in updated['social_links']], ['linkedin', 'github'])
        self.assertEqual([d['doc_type'] for d in updated['documents']], ['video', 'brochure'])

        response = self.call('delete', self.url(sponsor_id), self.admin)
        self.assertEqual(response.status_code, 204)
        self.assert_error(self.call('get', self.url(sponsor_id), self.admin), 404, 'sponsor_not_found')
        self.assertEqual(SponsorSocialLink.query.count(), 0)

    def test_event_admin_role_works_like_site_admin(self):
        response = self.call('post', self.list_url, self.event_admin, {'name': 'X', 'tier': 'gold'})
        self.assertEqual(response.status_code, 201)
        self.assertEqual(self.data(response)['status'], 'draft')

    def test_post_requires_name_and_tier(self):
        self.assert_error(self.call('post', self.list_url, self.admin, {'tier': 'gold'}), 400, 'sponsor_invalid',
                          field='name')
        self.assert_error(self.call('post', self.list_url, self.admin, {'name': 'X'}), 400, 'sponsor_invalid',
                          field='tier')

    def test_admin_edit_view_lists_representatives(self):
        data = self.data(self.call('get', self.url(self.draft), self.admin, edit='true'))
        self.assertEqual(len(data['representatives']), 1)
        rep = data['representatives'][0]
        self.assertEqual((rep['user_id'], rep['email']), (self.rep_id, 'rep@user.com'))
        self.assertIn('event_role_id', rep)

    def test_delete_removes_rep_roles(self):
        draft_id = self.draft
        self.assertEqual(self.call('delete', self.url(draft_id), self.admin).status_code, 204)
        self.assertEqual(EventRole.query.filter_by(sponsor_id=draft_id).count(), 0)

    def test_partial_put_keeps_absent_keys_and_clears_lists(self):
        sponsor_id = self.data(self.call('post', self.list_url, self.admin, self.full_body()))['id']
        data = self.data(self.call('put', self.url(sponsor_id), self.admin,
                                   {'social_links': [], 'documents': [], 'category_ids': []}))
        self.assertEqual((data['social_links'], data['documents'], data['categories']), ([], [], []))
        self.assertEqual(data['website'], 'https://acme.example')
        self.assertEqual(data['booth_number'], 'B12')


class SponsorViewerApiTest(SponsorApiTestBase):
    def test_guest_list_has_only_published(self):
        response = self.call('get', self.list_url, self.guest)
        self.assertEqual([s['name'] for s in self.data(response)], ['Cloud Co'])

    def test_guest_cannot_see_draft_detail(self):
        self.assert_error(self.call('get', self.url(self.draft), self.guest), 404, 'sponsor_not_found')
        self.assert_error(self.call('put', self.url(self.draft), self.guest, {'website': None}), 404,
                          'sponsor_not_found')

    def test_guest_reads_published_but_cannot_edit(self):
        data = self.data(self.call('get', self.url(self.cloud), self.guest))
        self.assertFalse(data['can_edit'])
        self.assertEqual(self.call('get', self.url(self.cloud), self.guest, edit='true').status_code, 403)
        self.assertEqual(self.call('put', self.url(self.cloud), self.guest, {'website': None}).status_code, 403)
        self.assertEqual(self.call('delete', self.url(self.cloud), self.guest).status_code, 403)
        self.assertEqual(self.call('post', self.list_url, self.guest, {'name': 'X', 'tier': 'gold'}).status_code,
                         403)

    def test_include_drafts_is_admin_only(self):
        self.assertEqual(self.call('get', self.list_url, self.guest, include_drafts='true').status_code, 403)
        self.assertEqual(self.call('get', self.list_url, self.rep, include_drafts='true').status_code, 403)
        cards = self.data(self.call('get', self.list_url, self.admin, include_drafts='true'))
        self.assertEqual([s['name'] for s in cards], ['Cloud Co', 'Draft Co'])
        self.assertEqual([s['representative_count'] for s in cards], [0, 1])
        self.assertNotIn('representative_count', self.data(self.call('get', self.list_url, self.guest))[0])

    def test_applicant_forbidden_and_anonymous_unauthorised(self):
        for method, path in (('get', self.list_url), ('get', self.url(self.cloud)),
                             ('get', '/api/v1/events/{}/sponsor-categories'.format(self.event_id))):
            self.assertEqual(self.call(method, path, self.applicant).status_code, 403, path)
            self.assertEqual(self.call(method, path, {}).status_code, 401, path)

    def test_other_organisation_admin_gets_event_not_found(self):
        headers = {'Authorization': self.other_admin['Authorization'], 'Origin': 'https://baobab.otherorg.com'}
        response = self.call('get', self.list_url, headers)
        self.assertEqual(response.status_code, 404)
        self.assertEqual(self.data(response)['message'], 'No event exists with that ID')
        self.assertEqual(self.call('post', self.list_url, headers, {'name': 'X', 'tier': 'gold'}).status_code, 404)
        self.assertEqual(self.call('get', self.url(self.cloud), headers).status_code, 404)

    def test_unknown_event_and_sponsor(self):
        self.assertEqual(self.call('get', '/api/v1/events/9999/sponsors', self.admin).status_code, 404)
        self.assert_error(self.call('get', self.url(9999), self.admin), 404, 'sponsor_not_found')

    def test_list_order_and_localisation(self):
        self.make_sponsor('beta', tier='community')
        self.make_sponsor('Zed', tier='platinum')
        self.make_sponsor('alpha', tier='gold')
        self.make_sponsor('Silver S', tier='silver', tagline={'en': 'English only'})
        self.make_sponsor('Fr', tier='silver', tagline={'en': 'Hello', 'fr': 'Bonjour'})
        names = [s['name'] for s in self.data(self.call('get', self.list_url, self.guest))]
        self.assertEqual(names, ['Zed', 'alpha', 'Cloud Co', 'Fr', 'Silver S', 'beta'])
        by_name = {s['name']: s for s in self.data(self.call('get', self.list_url, self.guest, language='fr'))}
        self.assertEqual(by_name['Fr']['tagline'], 'Bonjour')
        self.assertEqual(by_name['Silver S']['tagline'], 'English only')

    def test_card_shows_only_active_categories(self):
        self.call('put', self.url(self.cloud), self.admin, {'category_ids': [self.category]})
        sponsor = db.session.query(Sponsor).get(self.cloud)
        sponsor.categories.append(db.session.query(Tag).get(self.inactive_category))
        db.session.commit()
        card = self.data(self.call('get', self.list_url, self.guest, language='fr'))[0]
        self.assertEqual(card['categories'], [{'id': self.category, 'name': 'Nuage'}])


class SponsorRepApiTest(SponsorApiTestBase):
    def test_rep_reads_own_draft_and_edit_view(self):
        data = self.data(self.call('get', self.url(self.draft), self.rep))
        self.assertTrue(data['can_edit'])
        self.assertEqual(data['editable_fields'],
                         ['tagline', 'description', 'website', 'logo_file_id', 'banner_file_id', 'category_ids',
                          'social_links', 'documents'])
        edit = self.data(self.call('get', self.url(self.draft), self.rep, edit='true'))
        self.assertNotIn('representatives', edit)

    def test_rep_edits_content_of_own_sponsor(self):
        response = self.call('put', self.url(self.draft), self.rep, {
            'tagline': {'en': 'New'}, 'website': 'https://x.example', 'category_ids': [self.category]})
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(self.data(response)['tagline'], 'New')

    def test_rep_cannot_touch_another_sponsor(self):
        self.assertEqual(self.call('put', self.url(self.cloud), self.rep, {'tagline': {'en': 'x'}}).status_code,
                         403)
        self.assertEqual(self.call('get', self.url(self.cloud), self.rep, edit='true').status_code, 403)

    def test_rep_sees_other_drafts_as_missing(self):
        other_draft = self.make_sponsor('Other draft', status='draft')
        self.assert_error(self.call('get', self.url(other_draft), self.rep), 404, 'sponsor_not_found')

    def test_rep_sending_admin_field_is_forbidden_and_nothing_saved(self):
        for key, value in (('tier', 'gold'), ('name', 'Draft Co'), ('status', 'published'), ('booth_number', None)):
            response = self.call('put', self.url(self.draft), self.rep, {'tagline': {'en': 'Changed'}, key: value})
            self.assert_error(response, 403, 'sponsor_field_forbidden')
        self.assertIsNone(db.session.query(Sponsor).get(self.draft).tagline)

    def test_rep_cannot_create_or_delete(self):
        self.assertEqual(self.call('post', self.list_url, self.rep, {'name': 'X', 'tier': 'gold'}).status_code, 403)
        self.assertEqual(self.call('delete', self.url(self.draft), self.rep).status_code, 403)
        self.assertEqual(db.session.query(Sponsor).count(), 2)

    def test_rep_is_a_viewer_without_guest_status(self):
        self.assertEqual([s['name'] for s in self.data(self.call('get', self.list_url, self.rep))], ['Cloud Co'])


class SponsorValidationApiTest(SponsorApiTestBase):
    def put(self, body):
        return self.call('put', self.url(self.cloud), self.admin, body)

    def assert_invalid(self, body, field, **extra):
        response = self.put(body)
        self.assert_error(response, 400, 'sponsor_invalid', field=field, **extra)
        self.assertEqual(db.session.query(Sponsor).get(self.cloud).name, 'Cloud Co')

    def test_javascript_urls_rejected(self):
        bad = 'javascript:alert(1)'
        self.assert_invalid({'name': 'Changed', 'website': bad}, 'website')
        self.assert_invalid({'name': 'Changed', 'social_links': [{'platform': 'x', 'url': bad}]}, 'social_links',
                            index=0)
        self.assert_invalid({'name': 'Changed', 'documents': [
            {'title': {'en': 'T'}, 'doc_type': 'other', 'url': bad}]}, 'documents', index=0)
        self.assert_invalid({'name': 'Changed', 'website': 'https://'}, 'website')
        self.assert_invalid({'name': 'Changed', 'website': 'ftp://x.example'}, 'website')

    def test_svg_logo_and_banner_rejected(self):
        for key in ('logo_file_id', 'banner_file_id'):
            response = self.put({'name': 'Changed', key: 'b' * 32})
            self.assert_error(response, 400, 'sponsor_invalid_file', field=key, reason='invalid_file_type')
        self.assert_error(self.put({'logo_file_id': 'd' * 32}), 400, 'sponsor_invalid_file',
                          reason='file_not_found')
        self.assert_error(self.put({'logo_file_id': 'nope'}), 400, 'sponsor_invalid_file',
                          reason='invalid_file_id')
        self.assertEqual(db.session.query(Sponsor).get(self.cloud).name, 'Cloud Co')

    def test_pdf_not_allowed_as_logo_but_allowed_as_document(self):
        self.assert_error(self.put({'logo_file_id': 'c' * 32}), 400, 'sponsor_invalid_file')
        response = self.put({'documents': [{'title': {'en': 'T'}, 'doc_type': 'other', 'file_id': 'c' * 32}]})
        self.assertEqual(response.status_code, 200)
        self.assert_error(self.put({'documents': [{'title': {'en': 'T'}, 'doc_type': 'other',
                                                   'file_id': 'b' * 32}]}), 400, 'sponsor_invalid_file',
                          field='documents', index=0)

    def test_document_needs_exactly_one_of_file_and_url(self):
        title = {'en': 'T'}
        both = {'title': title, 'doc_type': 'other', 'file_id': 'c' * 32, 'url': 'https://x.example'}
        neither = {'title': title, 'doc_type': 'other'}
        self.assert_invalid({'documents': [both]}, 'documents', index=0, reason='file_or_url')
        self.assert_invalid({'documents': [neither]}, 'documents', index=0, reason='file_or_url')

    def test_document_title_primary_language_required(self):
        self.assert_invalid({'documents': [{'title': {'fr': 'T'}, 'doc_type': 'other', 'url': 'https://x.example'}]},
                            'documents', reason='required')

    def test_category_rules(self):
        for ids in ([self.foreign_category], [self.track], [self.inactive_category], [99999], ['x']):
            response = self.put({'name': 'Changed', 'category_ids': ids})
            self.assertEqual(response.status_code, 400, ids)
            self.assertEqual(self.data(response).get('field'), 'category_ids')
        self.assert_error(self.put({'category_ids': [self.foreign_category]}), 400, 'sponsor_category_invalid')
        self.assert_error(self.put({'category_ids': [self.track]}), 400, 'sponsor_category_invalid')
        self.assertEqual(db.session.query(Sponsor).get(self.cloud).name, 'Cloud Co')

    def test_field_rules(self):
        self.assert_invalid({'name': ''}, 'name')
        self.assert_invalid({'name': 'x' * 201}, 'name')
        self.assert_invalid({'tier': 'diamond'}, 'tier')
        self.assert_invalid({'status': 'archived'}, 'status')
        self.assert_invalid({'booth_number': 'x' * 21}, 'booth_number')
        self.assert_invalid({'tagline': {'en': 'x' * 201}}, 'tagline')
        self.assert_invalid({'description': {'en': 'x' * 10001}}, 'description')
        self.assert_invalid({'social_links': [{'platform': 'myspace', 'url': 'https://x.example'}]},
                            'social_links', index=0)
        self.assert_invalid({'social_links': [{'platform': 'x', 'url': 'https://x.example'}] * 11}, 'social_links')
        doc = {'title': {'en': 'T'}, 'doc_type': 'other', 'url': 'https://x.example'}
        self.assert_invalid({'documents': [doc] * 21}, 'documents')
        self.assert_invalid({'documents': [dict(doc, doc_type='movie')]}, 'documents', index=0)

    def test_nothing_saved_when_one_field_is_invalid(self):
        response = self.put({'name': 'Changed', 'tier': 'silver', 'website': 'javascript:alert(1)'})
        self.assertEqual(response.status_code, 400)
        sponsor = db.session.query(Sponsor).get(self.cloud)
        self.assertEqual((sponsor.name, sponsor.tier), ('Cloud Co', 'gold'))

    def test_invalid_create_saves_nothing(self):
        response = self.call('post', self.list_url, self.admin, self.full_body(website='javascript:alert(1)'))
        self.assertEqual(response.status_code, 400)
        self.assertEqual(db.session.query(Sponsor).count(), 2)

    def test_non_object_body(self):
        response = self.call('put', self.url(self.cloud), self.admin)
        self.assertEqual(response.status_code, 400)

    def test_text_whitespace_and_blank_values_cleaned(self):
        data = self.data(self.put({'tagline': {'en': '  Hi  ', 'fr': '  '}, 'booth_number': ' ', 'website': ''}))
        self.assertEqual(data['tagline'], 'Hi')
        self.assertIsNone(data['booth_number'])
        self.assertIsNone(data['website'])


class SponsorCategoryApiTest(SponsorApiTestBase):
    def setUp(self):
        super().setUp()
        self.categories_url = '/api/v1/events/{}/sponsor-categories'.format(self.event_id)

    def test_list_returns_only_active_sponsor_categories_of_event(self):
        response = self.call('get', self.categories_url, self.guest, language='fr')
        self.assertEqual(self.data(response), [{'id': self.category, 'name': 'Nuage'}])

    def test_admin_creates_category(self):
        response = self.call('post', self.categories_url, self.admin, {'name': {'en': ' Data ', 'fr': 'Donnees'}})
        self.assertEqual(response.status_code, 201, response.data)
        created = self.data(response)
        self.assertEqual(created['name'], 'Data')
        names = [c['name'] for c in self.data(self.call('get', self.categories_url, self.guest))]
        self.assertEqual(names, ['Cloud', 'Data'])
        self.assertEqual(self.call('post', self.list_url, self.admin, self.full_body(
            category_ids=[created['id']])).status_code, 201)

    def test_create_needs_primary_language_and_admin(self):
        self.assert_error(self.call('post', self.categories_url, self.admin, {'name': {'fr': 'Seulement'}}), 400,
                          'sponsor_invalid', field='name')
        self.assert_error(self.call('post', self.categories_url, self.admin, {}), 400, 'sponsor_invalid',
                          field='name')
        for header in (self.guest, self.rep, self.applicant):
            self.assertEqual(self.call('post', self.categories_url, header, {'name': {'en': 'X'}}).status_code, 403)
        self.assertEqual(self.call('post', self.categories_url, {}, {'name': {'en': 'X'}}).status_code, 401)
