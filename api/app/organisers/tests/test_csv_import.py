import mock

from app import db
from app.organisers import csv_import
from app.organisers.models import Organiser, OrganiserMembership, OrganiserRole
from app.organisers.tests.test_admin_api import OrganiserApiTestBase

HEADER = 'name,role,email,show_email,account_email,gender\n'


class OrganiserCsvImportTest(OrganiserApiTestBase):
    def setUp(self):
        super().setUp()
        self.committee_id = self.committee('Programme')
        self.chair_id = self.role('Chair')

    def send(self, text, dry_run=False, committee_id=None, header=None):
        path = '/organiser-committees/{}/members/import'.format(committee_id or self.committee_id)
        return self.call('post', path, {'csv': text, 'dry_run': dry_run}, header=header)

    def members(self, committee_id=None):
        db.session.expire_all()
        rows = (OrganiserMembership.query.filter_by(committee_id=committee_id or self.committee_id)
                .order_by(OrganiserMembership.sort_order).all())
        return [(m.organiser.name, m.role.name['en'], m.sort_order) for m in rows]

    def statuses(self, response):
        return [(r['row_number'], r['status']) for r in self.data(response)['rows']]

    def test_preview_reports_each_row_and_writes_nothing(self):
        self.add_user(email='ada@x.com', firstname='Ada', lastname='Lovelace')
        response = self.send(HEADER + 'Kofi Mensah,Chair,kofi@x.org,yes,,male\n'
                             'Ada typed,Member,,,ada@x.com,\n'
                             'Bad Email,Member,not an email,,,\n', dry_run=True)
        self.assertEqual(response.status_code, 200)
        data = self.data(response)
        self.assertEqual(self.statuses(response), [(2, 'new'), (3, 'new'), (4, 'error')])
        self.assertEqual((data['to_add'], data['skipped'], data['errors']), (2, 0, 1))
        kofi, ada, bad = data['rows']
        self.assertEqual((kofi['name'], kofi['role'], kofi['email'], kofi['show_email'], kofi['gender'],
                          kofi['new_role'], kofi['account']), ('Kofi Mensah', 'Chair', 'kofi@x.org', True, 'male',
                                                               False, None))
        self.assertEqual((ada['account']['name'], ada['account']['email'], ada['new_role']),
                         ('Ada Lovelace', 'ada@x.com', True))
        self.assertEqual(bad['errors'], [{'code': 'invalid_email', 'field': 'email'}])
        self.assertEqual(Organiser.query.count(), 0)
        self.assertEqual(OrganiserRole.query.count(), 1)

    def test_import_adds_people_after_existing_members_in_file_order(self):
        user_id = self.add_user(email='ada@x.com', firstname='Ada', lastname='Lovelace').id
        existing = self.add_organiser(self.event_id, name='First')
        self.add_organiser_membership(existing.id, self.committee_id, self.chair_id, 0)
        response = self.send(HEADER + 'Kofi Mensah,chair,kofi@x.org,yes,,male\n'
                             'Ada typed,Member,,no,ada@x.com,Prefer not to say\n'
                             'Ama Owusu,member,,,,\n')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(self.members(), [('First', 'Chair', 0), ('Kofi Mensah', 'Chair', 1),
                                          ('Ada typed', 'Member', 2), ('Ama Owusu', 'Member', 3)])
        self.assertEqual(OrganiserRole.query.count(), 2)
        kofi = Organiser.query.filter_by(name='Kofi Mensah').one()
        self.assertEqual((kofi.email, kofi.show_email, kofi.gender, kofi.user_id),
                         ('kofi@x.org', True, 'male', None))
        ada = Organiser.query.filter_by(name='Ada typed').one()
        self.assertEqual((ada.user_id, ada.gender, ada.show_email), (user_id, 'prefer_not_to_say', False))

    def test_contact_email_that_matches_an_account_links_it(self):
        user_id = self.add_user(email='kofi@x.org').id
        self.assertEqual(self.send(HEADER + 'Kofi,Chair,KOFI@x.org,,,\n').status_code, 201)
        self.assertEqual(Organiser.query.one().user_id, user_id)

    def test_unknown_or_unusable_account_email_adds_the_person_unlinked(self):
        self.add_user(email='unverified@x.com', post_create_fn=lambda u: setattr(u, 'verified_email', False))
        self.add_user(email='foreign@x.com', organisation_id=self.other_org_id)
        response = self.send(HEADER + 'A,Chair,,,nobody@x.com,\nB,Chair,,,unverified@x.com,\n'
                             'C,Chair,,,foreign@x.com,\n', dry_run=True)
        for row in self.data(response)['rows']:
            self.assertEqual((row['status'], row['account'], row['notes']), ('new', None, ['account_not_found']))
        self.assertEqual(self.send(HEADER + 'A,Chair,,,nobody@x.com,\n').status_code, 201)
        self.assertIsNone(Organiser.query.one().user_id)

    def test_account_email_that_matches_nobody_does_not_fall_back_to_the_contact_email(self):
        self.add_user(email='shared@x.org')
        rows = HEADER + 'Kofi,Chair,shared@x.org,,typo@x.org,\n'
        row = self.data(self.send(rows, dry_run=True))['rows'][0]
        self.assertEqual((row['status'], row['account'], row['notes']), ('new', None, ['account_not_found']))
        self.assertEqual(self.send(rows).status_code, 201)
        kofi = Organiser.query.one()
        self.assertEqual((kofi.email, kofi.user_id), ('shared@x.org', None))

    def test_a_name_shared_by_several_organisers_is_an_error(self):
        ama1 = self.add_user(email='ama1@x.com').id
        first = self.add_organiser(self.event_id, user_id=ama1, name='Ama').id
        self.add_organiser(self.event_id, name='Ama')
        rows = HEADER + 'Ama,Chair,,,,\nAma,Chair,,,ama1@x.com,\n'
        data = self.data(self.send(rows, dry_run=True))
        self.assertEqual(data['rows'][0]['errors'], [{'code': 'ambiguous_name', 'field': 'name'}])
        self.assertEqual((data['rows'][1]['status'], data['rows'][1]['organiser_id']), ('existing', first))
        self.assert_error(self.send(rows), 400, 'csv_has_errors')
        self.assertEqual(self.members(), [])

    def test_people_already_on_the_event_are_matched_by_account_then_name(self):
        other_committee = self.committee('Finance')
        ada_user = self.add_user(email='ada@x.com', firstname='Ada', lastname='Lovelace').id
        ada = self.add_organiser(self.event_id, user_id=ada_user, name='Ada typed', email='ada@org.org')
        kofi = self.add_organiser(self.event_id, name='Kofi Mensah')
        namesake = self.add_organiser(self.event_id, user_id=self.add_user(email='ama1@x.com').id, name='Ama')
        ids = (ada.id, kofi.id, namesake.id)
        for organiser_id in ids:
            self.add_organiser_membership(organiser_id, other_committee, self.chair_id)
        self.add_user(email='ama2@x.com')
        kofi_user = self.add_user(email='kofi@x.com').id

        rows = HEADER + ('Someone else,Chair,new@x.org,yes,ada@x.com,female\n'
                         'kofi  MENSAH,Chair,,,kofi@x.com,\n'
                         'Ama,Chair,,,ama2@x.com,\n')
        preview = self.data(self.send(rows, dry_run=True))['rows']
        self.assertEqual([(r['status'], r['organiser_id'], r['organiser_name'], r['links_account'])
                          for r in preview],
                         [('existing', ids[0], 'Ada Lovelace', False), ('existing', ids[1], 'Kofi Mensah', True),
                          ('new', None, None, False)])

        self.assertEqual(self.send(rows).status_code, 201)
        db.session.expire_all()
        ada = Organiser.query.get(ids[0])
        self.assertEqual((ada.name, ada.email, ada.show_email, ada.gender), ('Ada typed', 'ada@org.org', False, None))
        self.assertEqual(Organiser.query.get(ids[1]).user_id, kofi_user)
        self.assertEqual(Organiser.query.filter_by(name='Ama').count(), 2)
        self.assertEqual(len(self.members()), 3)

    def test_people_already_on_the_committee_or_listed_twice_are_skipped(self):
        on_committee = self.add_organiser(self.event_id, name='Kofi Mensah')
        self.add_organiser_membership(on_committee.id, self.committee_id, self.chair_id)
        self.add_user(email='ada@x.com', firstname='Ada', lastname='Lovelace')
        rows = HEADER + ('Kofi Mensah,Chair,,,,\n'
                         'Ama,Chair,,,,\n'
                         'ama,Member,,,,\n'
                         'Ada,Chair,,,ada@x.com,\n'
                         'Ada again,Chair,ada@x.com,,,\n')
        response = self.send(rows, dry_run=True)
        self.assertEqual(self.statuses(response), [(2, 'already_member'), (3, 'new'), (4, 'duplicate'),
                                                   (5, 'new'), (6, 'duplicate')])
        self.assertEqual((self.data(response)['to_add'], self.data(response)['skipped']), (2, 3))
        self.assertEqual(self.send(rows).status_code, 201)
        self.assertEqual([m[0] for m in self.members()], ['Kofi Mensah', 'Ama', 'Ada'])

    def test_namesakes_with_different_accounts_are_different_people(self):
        self.add_user(email='ama1@x.com')
        self.add_user(email='ama2@x.com')
        rows = HEADER + ('Ama,Chair,,,ama1@x.com,\n'
                         'Ama,Chair,,,ama2@x.com,\n'
                         'Ama,Chair,,,,\n'
                         'Kofi,Chair,,,,\n'
                         'Kofi,Chair,,,ama1@x.com,\n')
        self.assertEqual(self.statuses(self.send(rows, dry_run=True)),
                         [(2, 'new'), (3, 'new'), (4, 'duplicate'), (5, 'new'), (6, 'duplicate')])

    def test_a_conflicting_change_while_importing_is_409_and_adds_nobody(self):
        kofi_user = self.add_user(email='kofi@x.com').id
        event_id = self.event_id
        plan_import = csv_import.plan_import

        def plan_then_link(event, committee, text):
            plan = plan_import(event, committee, text)
            db.session.add(Organiser(event_id=event_id, name='Linked meanwhile', user_id=kofi_user))
            db.session.commit()
            return plan

        with mock.patch('app.organisers.api.plan_import', side_effect=plan_then_link):
            response = self.send(HEADER + 'Ama,Member,,,,\nKofi,Chair,kofi@x.com,,,\n')
        self.assert_error(response, 409, 'list_changed')
        self.assertEqual([o.name for o in Organiser.query.all()], ['Linked meanwhile'])
        self.assertEqual(OrganiserRole.query.filter_by(event_id=event_id).count(), 1)
        self.assertEqual(self.members(), [])

    def test_rows_with_errors_stop_the_whole_import(self):
        response = self.send(HEADER + 'Kofi,Chair,,,,\n,Chair,,,,\nAma,,,maybe,,unknown\n')
        self.assertEqual(response.status_code, 400)
        data = self.data(response)
        self.assertEqual(data['code'], 'csv_has_errors')
        self.assertEqual(data['rows'][1]['errors'], [{'code': 'required', 'field': 'name'}])
        self.assertEqual(data['rows'][2]['errors'], [{'code': 'required', 'field': 'role'},
                                                     {'code': 'invalid_yes_no', 'field': 'show_email'},
                                                     {'code': 'invalid_gender', 'field': 'gender'}])
        self.assertEqual(Organiser.query.count(), 0)

    def test_long_values_are_errors(self):
        rows = HEADER + '{},Chair,,,,\nKofi,{},,,,\nAma,Chair,{}@x.org,,,\n'.format('n' * 201, 'r' * 61, 'e' * 250)
        data = self.data(self.send(rows, dry_run=True))
        self.assertEqual([r['errors'] for r in data['rows']], [
            [{'code': 'too_long', 'field': 'name', 'max': 200}],
            [{'code': 'too_long', 'field': 'role', 'max': 60}],
            [{'code': 'invalid_email', 'field': 'email'}]])

    def test_header_names_are_flexible_and_other_columns_are_ignored(self):
        text = '﻿Name ; ROLE;Show-Email;Account Email;Country\r\nKofi;Chair;Oui;;Ghana\r\n'
        response = self.send(text)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(self.data(response)['ignored_columns'], ['Country'])
        self.assertTrue(Organiser.query.one().show_email)

    def test_quoted_values_and_blank_lines(self):
        text = HEADER + '"Mensah, Kofi",Chair,,,,\n\n , , , , ,\n"Ama ""Ama"" Owusu",Chair,,,,\n'
        self.assertEqual(self.send(text).status_code, 201)
        self.assertEqual([m[0] for m in self.members()], ['Mensah, Kofi', 'Ama "Ama" Owusu'])

    def test_tabs_leading_blank_lines_and_rows_numbered_as_in_a_spreadsheet(self):
        text = '\n\nname\trole\n"Kofi\nMensah"\tChair\n\nAma\tChair\n'
        response = self.send(text, dry_run=True)
        self.assertEqual(self.statuses(response), [(4, 'new'), (6, 'new')])
        self.assertEqual(self.data(response)['rows'][0]['name'], 'Kofi Mensah')
        self.assert_error(self.send(',,\n , \n', dry_run=True), 400, 'csv_empty', field='csv')

    def test_problems_with_the_whole_file(self):
        cases = [
            ('', 'csv_empty', {}),
            ('name,role\n', 'csv_empty', {}),
            ('name,email\nKofi,k@x.org\n', 'csv_missing_columns', {'columns': 'role'}),
            ('name,role,Name\nKofi,Chair,K\n', 'csv_duplicate_columns', {'columns': 'name'}),
            (None, 'invalid_request', {}),
        ]
        for text, code, params in cases:
            response = self.send(text)
            self.assertEqual(response.status_code, 400, text)
            data = self.data(response)
            self.assertEqual(data['code'], code, text)
            self.assertEqual(data['field'], 'csv')
            for key, value in params.items():
                self.assertEqual(data[key], value)
        self.assertEqual(Organiser.query.count(), 0)

    def test_size_limits(self):
        with mock.patch.object(csv_import, 'MAX_ROWS', 2):
            response = self.send(HEADER + 'A,Chair,,,,\nB,Chair,,,,\nC,Chair,,,,\n')
        self.assertEqual((self.data(response)['code'], self.data(response)['max']), ('csv_too_many_rows', 2))
        with mock.patch.object(csv_import, 'MAX_CHARACTERS', 20):
            response = self.send(HEADER + 'A,Chair,,,,\n')
        self.assertEqual(self.data(response)['code'], 'csv_too_large')

    def test_dry_run_must_be_a_boolean(self):
        response = self.call('post', '/organiser-committees/{}/members/import'.format(self.committee_id),
                             {'csv': HEADER, 'dry_run': 'yes'})
        self.assertEqual((response.status_code, self.data(response)['code']), (400, 'invalid_request'))

    def test_unknown_committee_is_404(self):
        other_event_committee = self.committee('Elsewhere', event_id=self.other_event_id)
        for committee_id in (other_event_committee, 99999):
            response = self.send(HEADER + 'A,Chair,,,,\n', committee_id=committee_id)
            self.assertEqual((response.status_code, self.data(response)['code']), (404, 'committee_not_found'))

    def test_only_event_admins_can_import(self):
        for header, status in ((self.user, 403), (self.other_admin, 403), ({}, 401)):
            self.assertEqual(self.send(HEADER + 'A,Chair,,,,\n', header=header).status_code, status)
        self.assertEqual(Organiser.query.count(), 0)
