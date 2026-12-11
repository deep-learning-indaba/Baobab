import os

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

    def counts(self):
        return (OrganiserCommittee.query.count(), OrganiserRole.query.count(),
                Organiser.query.count(), OrganiserMembership.query.count())

    def test_creates_committees_roles_organisers_memberships(self):
        result = self.run_import()
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertEqual(self.counts(), (3, 3, 3, 5))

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
        self.assertEqual(ada.indaba_email, 'ada@indaba.example.org')
        self.assertEqual(ada.gender, 'female')
        self.assertEqual(len(ada.memberships), 2)
        self.assertIsNone(Organiser.query.filter_by(user_id=self.dayo_id).one().gender)
        self.assertIn('unknown-value', result.output)

        members = OrganiserMembership.query.filter_by(committee_id=by_name['Applications'].id)\
            .order_by(OrganiserMembership.sort_order).all()
        self.assertEqual([m.organiser_id for m in members],
                         [ada.id, Organiser.query.filter_by(user_id=self.bola_id).one().id])
        self.assertEqual([m.sort_order for m in members], [0, 1])

    def test_second_member_email_matches(self):
        self.run_import()
        self.assertEqual(Organiser.query.filter_by(user_id=self.dayo_id).count(), 1)

    def test_rerun_creates_nothing(self):
        self.run_import()
        before = self.counts()
        result = self.run_import()
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertEqual(self.counts(), before)

    def test_rerun_keeps_edits(self):
        self.run_import()
        role = [r for r in OrganiserRole.query.all() if r.name['en'] == 'Chair'][0]
        role_id = role.id
        role.name = {'en': 'President'}
        ada = Organiser.query.filter_by(user_id=self.ada_id).one()
        ada_id = ada.id
        ada.indaba_email = 'edited@example.org'
        db.session.commit()

        self.run_import()
        self.assertEqual(OrganiserRole.query.get(role_id).name, {'en': 'President'})
        self.assertEqual(Organiser.query.get(ada_id).indaba_email, 'edited@example.org')
        self.assertEqual(OrganiserRole.query.count(), 3)
        self.assertEqual(Organiser.query.count(), 3)
        self.assertEqual(OrganiserMembership.query.count(), 5)

    def test_unmatched_listed_and_not_created(self):
        result = self.run_import()
        self.assertIn('Unmatched members (1)', result.output)
        self.assertIn('Cy Nomatch - Applications', result.output)
        self.assertEqual(Organiser.query.count(), 3)

    def test_dry_run_writes_nothing(self):
        result = self.run_import('--dry-run')
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertEqual(self.counts(), (0, 0, 0, 0))
        self.assertIn('committees: 3', result.output)
        self.assertIn('Cy Nomatch', result.output)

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
