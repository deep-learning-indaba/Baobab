import json
import os
import tempfile

from app import app, db
from app.organisers.models import (Organiser, OrganiserCommittee, OrganiserMembership,
                                   OrganiserRole)
from app.profiles.models import MemberProfile
from app.utils.testing import ApiTestCase

FIXTURE = os.path.join(os.path.dirname(__file__), 'fixtures', 'committees.json')


class ImportOrganisersTest(ApiTestCase):

    def setUp(self):
        super().setUp()
        self.org_id = self.add_organisation('Org', 'org').id
        self.event_id = self.add_event(key='ev', organisation_id=self.org_id).id
        self.ada_id = self.add_user('ada@example.org', organisation_id=self.org_id).id
        self.bola_id = self.add_user('bola@example.org', organisation_id=self.org_id).id
        self.dayo_id = self.add_user('dayo@example.org', organisation_id=self.org_id).id
        self.runner = app.test_cli_runner()

    def run_import(self, *extra, key='ev', path=FIXTURE):
        return self.runner.invoke(args=['import-organisers', '--event-key', key, '--file', path, *extra])

    def run_json(self, data, *extra):
        handle = tempfile.NamedTemporaryFile('w', suffix='.json', delete=False)
        try:
            json.dump(data, handle)
            handle.close()
            return self.run_import(*extra, path=handle.name)
        finally:
            os.remove(handle.name)

    def counts(self):
        return (OrganiserCommittee.query.count(), OrganiserRole.query.count(),
                Organiser.query.count(), OrganiserMembership.query.count())

    def test_creates_committees_roles_organisers_memberships(self):
        result = self.run_import()
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertEqual(self.counts(), (3, 3, 4, 7))

        applications = OrganiserCommittee.query.filter(OrganiserCommittee.parent_id.is_(None)).all()
        by_name = {c.name['en']: c for c in applications}
        self.assertEqual(set(by_name), {'Applications', 'Sponsorship'})
        self.assertEqual(by_name['Applications'].heading, {'en': 'Committees', 'fr': 'Comités'})
        self.assertEqual(by_name['Applications'].email, 'applications@example.org')
        self.assertIsNone(by_name['Sponsorship'].heading)
        self.assertEqual([by_name['Applications'].sort_order, by_name['Sponsorship'].sort_order], [0, 1])

        sub = OrganiserCommittee.query.filter_by(parent_id=by_name['Applications'].id).one()
        self.assertEqual(sub.name['en'], 'Scholarships')

        # Roles repeat with different capitalisation and are stored once, first spelling wins.
        self.assertEqual(sorted(r.name['en'] for r in OrganiserRole.query.all()),
                         ['Chair', 'Co-chair', 'member'])

        ada = Organiser.query.filter_by(user_id=self.ada_id).one()
        self.assertEqual(ada.email, 'ada@indaba.example.org')
        self.assertEqual(ada.gender, 'female')
        self.assertEqual(len(ada.memberships), 2)
        self.assertIsNone(Organiser.query.filter_by(user_id=self.dayo_id).one().gender)
        self.assertIn('unknown-value', result.output)

        members = OrganiserMembership.query.filter_by(committee_id=by_name['Applications'].id)\
            .order_by(OrganiserMembership.sort_order).all()
        self.assertEqual([m.organiser_id for m in members],
                         [ada.id, Organiser.query.filter_by(user_id=self.bola_id).one().id,
                          Organiser.query.filter_by(user_id=None).one().id])
        self.assertEqual([m.sort_order for m in members], [0, 1, 2])

    def test_second_member_email_matches(self):
        self.run_import()
        self.assertEqual(Organiser.query.filter_by(user_id=self.dayo_id).one().name, 'Dayo Second')

    def test_refuses_on_non_empty_event(self):
        self.add_organiser(self.event_id, name='Existing Person')
        for extra in ((), ('--dry-run',)):
            result = self.run_import(*extra)
            self.assertNotEqual(result.exit_code, 0)
            self.assertIn('already has organisers', result.output)
        self.assertEqual(self.counts(), (0, 0, 1, 0))

    def test_unmatched_person_created_unlinked_and_listed(self):
        result = self.run_import()
        self.assertIn('Added without an account (link them in the editor) (2):', result.output)
        self.assertIn('Cy Nomatch - Applications', result.output)
        self.assertIn('Cy Nomatch - Scholarships', result.output)
        cy = Organiser.query.filter_by(user_id=None).one()
        self.assertEqual(cy.name, 'Cy Nomatch')
        self.assertEqual(len(cy.memberships), 2)

    def test_name_match_is_printed(self):
        result = self.run_import()
        self.assertIn('Matched by name (1):', result.output)
        self.assertIn('Cy nomatch - Scholarships', result.output)

    def test_linked_and_unlinked_counts(self):
        result = self.run_import()
        self.assertIn('linked_organisers: 3', result.output)
        self.assertIn('unlinked_organisers: 1', result.output)
        self.assertEqual(Organiser.query.filter(Organiser.user_id.isnot(None)).count(), 3)

    def test_member_without_name_or_account_is_an_error(self):
        result = self.run_json({'committees': [{'name': {'en': 'C'}, 'members': [
            {'name': ' ', 'emails': ['x@example.org'], 'role': 'Chair'}]}]})
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertIn('without a name', result.output)
        self.assertEqual(Organiser.query.count(), 0)

    def test_name_match_takes_the_account_found_later(self):
        result = self.run_json({'committees': [
            {'name': {'en': 'C1'}, 'members': [
                {'name': 'Ada Example', 'emails': ['ada-other@example.org'], 'role': 'Chair'}]},
            {'name': {'en': 'C2'}, 'members': [
                {'name': 'Ada Example', 'emails': ['ada@example.org'], 'role': 'Chair'}]}]})
        self.assertEqual(result.exit_code, 0, result.output)
        organisers = Organiser.query.all()
        self.assertEqual([o.user_id for o in organisers], [self.ada_id])
        self.assertEqual(OrganiserMembership.query.count(), 2)
        self.assertIn('linked_organisers: 1', result.output)
        self.assertIn('unlinked_organisers: 0', result.output)
        self.assertIn('Added without an account (link them in the editor) (0):', result.output)

    def test_same_name_with_different_accounts_is_two_people(self):
        result = self.run_json({'committees': [
            {'name': {'en': 'C1'}, 'members': [
                {'name': 'Sam Same', 'emails': ['bola@example.org'], 'role': 'Chair'}]},
            {'name': {'en': 'C2'}, 'members': [
                {'name': 'Sam Same', 'emails': ['dayo@example.org'], 'role': 'Chair'}]}]})
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertEqual(sorted(o.user_id for o in Organiser.query.all()), sorted([self.bola_id, self.dayo_id]))
        self.assertIn('Matched by name (0):', result.output)

    def test_committees_and_roles_made_in_the_editor_are_reused(self):
        committee_id = self.add_organiser_committee(self.event_id, {'en': 'Applications'}).id
        role_id = self.add_organiser_role(self.event_id, {'en': 'chair', 'fr': 'Président'}).id
        result = self.run_import()
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertEqual(self.counts(), (3, 3, 4, 7))
        self.assertIn('committees: 2', result.output)
        self.assertIn('roles: 2', result.output)
        chair_seats = OrganiserMembership.query.filter_by(role_id=role_id).all()
        self.assertIn(committee_id, {m.committee_id for m in chair_seats})
        self.assertEqual(OrganiserRole.query.get(role_id).name, {'en': 'chair', 'fr': 'Président'})

    def test_bad_names_and_emails_are_reported_not_fatal(self):
        result = self.run_json({'committees': [{'name': {'en': 'C'}, 'members': [
            {'name': 'x' * 201, 'role': 'Chair'},
            {'name': 42, 'emails': [7], 'role': 'Chair'},
            {'name': 'Long Email', 'indaba_email': 'a' * 250 + '@example.org', 'role': 'Chair'},
            {'name': 'No At', 'indaba_email': 'not-an-email', 'role': 'Chair'},
            {'name': 'Fine', 'indaba_email': ' fine@example.org ', 'role': 'Chair'}]}]})
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertIn('name longer than 200 characters; skipped', result.output)
        self.assertIn('Member without a name or a matching account', result.output)
        self.assertIn('Long Email: invalid email', result.output)
        self.assertIn('No At: invalid email', result.output)
        emails = {o.name: o.email for o in Organiser.query.all()}
        self.assertEqual(emails, {'Long Email': None, 'No At': None, 'Fine': 'fine@example.org'})

    def test_dry_run_writes_nothing(self):
        result = self.run_import('--dry-run')
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertEqual(self.counts(), (0, 0, 0, 0))
        self.assertIn('committees: 3', result.output)
        self.assertIn('Cy Nomatch - Applications', result.output)

    def test_unknown_event_key(self):
        result = self.run_import(key='nope')
        self.assertNotEqual(result.exit_code, 0)
        self.assertIn('No event with key "nope"', result.output)
        self.assertEqual(self.counts(), (0, 0, 0, 0))

    def test_unknown_parent_reported_and_skipped(self):
        path = os.path.join(os.path.dirname(FIXTURE), 'unknown_parent.json')
        with open(path, 'w') as handle:
            handle.write('{"committees": [{"name": {"en": "Orphan"}, "parent": "Missing", "members": []}]}')
        try:
            result = self.run_import(path=path)
        finally:
            os.remove(path)
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertIn('parent "Missing"', result.output)
        self.assertEqual(OrganiserCommittee.query.count(), 0)

    def test_no_member_profile_written(self):
        profile = MemberProfile(user_id=self.ada_id, country='Ghana')
        db.session.add(profile)
        db.session.commit()
        profile_id = profile.id
        self.run_import()
        self.assertEqual(MemberProfile.query.count(), 1)
        self.assertEqual(MemberProfile.query.one().id, profile_id)
        self.assertEqual(MemberProfile.query.one().country, 'Ghana')
