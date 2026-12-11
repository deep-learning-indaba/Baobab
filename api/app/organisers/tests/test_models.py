from sqlalchemy.exc import IntegrityError

from app import db
from app.organisers.models import (Organiser, OrganiserCommittee, OrganiserGender, OrganiserMembership,
                                   OrganiserRole, localised)
from app.utils.testing import ApiTestCase


class LocalisedTest(ApiTestCase):
    def test_requested_language(self):
        self.assertEqual(localised({'en': 'Chair', 'fr': 'Président'}, 'fr', 'en'), 'Président')

    def test_primary_fallback(self):
        self.assertEqual(localised({'en': 'Chair', 'fr': ''}, 'fr', 'en'), 'Chair')
        self.assertEqual(localised({'en': 'Chair'}, 'fr', 'en'), 'Chair')

    def test_any_language_fallback(self):
        self.assertEqual(localised({'en': '', 'sw': 'Mwenyekiti'}, 'fr', 'en'), 'Mwenyekiti')

    def test_empty_dict(self):
        self.assertEqual(localised({}, 'fr', 'en'), '')
        self.assertEqual(localised({'en': ''}, 'fr', 'en'), '')

    def test_none(self):
        self.assertEqual(localised(None, 'fr', 'en'), '')


class OrganiserModelsTest(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.user_id = self.add_user('organiser@user.com').id
        self.event_id = self.add_event().id
        self.committee_id = self.add_organiser_committee(self.event_id, {'en': 'Program'}).id
        self.other_committee_id = self.add_organiser_committee(self.event_id, {'en': 'Local'}, sort_order=1).id
        self.role_id = self.add_organiser_role(self.event_id, {'en': 'Chair'}).id
        self.organiser_id = self.add_organiser(self.event_id, self.user_id, gender=OrganiserGender.FEMALE).id

    def test_organiser_unique_per_event_and_user(self):
        db.session.add(Organiser(event_id=self.event_id, user_id=self.user_id, name='Duplicate'))
        with self.assertRaises(IntegrityError):
            db.session.commit()
        db.session.rollback()

    def test_unlinked_people_on_one_event_are_allowed(self):
        self.add_organiser(self.event_id, name='First')
        self.add_organiser(self.event_id, name='Second')
        self.assertEqual(Organiser.query.filter_by(event_id=self.event_id, user_id=None).count(), 2)

    def test_membership_unique_per_organiser_and_committee(self):
        self.add_organiser_membership(self.organiser_id, self.committee_id, self.role_id)
        db.session.add(OrganiserMembership(organiser_id=self.organiser_id, committee_id=self.committee_id,
                                           role_id=self.role_id))
        with self.assertRaises(IntegrityError):
            db.session.commit()
        db.session.rollback()

    def test_same_organiser_in_two_committees(self):
        self.add_organiser_membership(self.organiser_id, self.committee_id, self.role_id)
        self.add_organiser_membership(self.organiser_id, self.other_committee_id, self.role_id)
        self.assertEqual(OrganiserMembership.query.count(), 2)

    def test_deleting_committee_deletes_memberships(self):
        self.add_organiser_membership(self.organiser_id, self.committee_id, self.role_id)
        other_id = self.add_organiser_membership(self.organiser_id, self.other_committee_id, self.role_id).id

        db.session.delete(OrganiserCommittee.query.get(self.committee_id))
        db.session.commit()

        remaining = OrganiserMembership.query.all()
        self.assertEqual([m.id for m in remaining], [other_id])
        self.assertIsNotNone(Organiser.query.get(self.organiser_id))

    def test_deleting_organiser_deletes_memberships(self):
        self.add_organiser_membership(self.organiser_id, self.committee_id, self.role_id)
        self.add_organiser_membership(self.organiser_id, self.other_committee_id, self.role_id)

        db.session.delete(Organiser.query.get(self.organiser_id))
        db.session.commit()

        self.assertEqual(OrganiserMembership.query.count(), 0)
        self.assertIsNotNone(OrganiserCommittee.query.get(self.committee_id))
        self.assertIsNotNone(OrganiserRole.query.get(self.role_id))
