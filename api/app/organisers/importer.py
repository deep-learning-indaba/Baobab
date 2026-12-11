"""`flask import-organisers`: load committees and their members from a JSON file.

Create-only: missing committees, roles, organisers and memberships are added and existing rows
are never changed, so re-running after more people sign up keeps edits made in the editor.
Names are compared in Python because Postgres `json` columns have no equality operator.
"""
import json

import click

from app import app, db
from app.events.models import Event
from app.forms.user_lookup import resolve_lookup_user
from app.organisers.models import (Organiser, OrganiserCommittee, OrganiserGender,
                                   OrganiserMembership, OrganiserRole)


def _clean_texts(texts):
    if not isinstance(texts, dict):
        return {}
    return {code: value.strip() for code, value in texts.items()
            if isinstance(value, str) and value.strip()}


def _norm(text):
    return (text or '').strip().lower()


class _Import:
    def __init__(self, event):
        self.event = event
        self.primary = event.primary_language
        self.created = {'committees': 0, 'roles': 0, 'organisers': 0, 'memberships': 0}
        self.errors = []
        self.notes = []
        self.unmatched = []

        self.committees = OrganiserCommittee.query.filter_by(event_id=event.id).all()
        self.roles = OrganiserRole.query.filter_by(event_id=event.id).all()
        self.organisers = {o.user_id: o for o in Organiser.query.filter_by(event_id=event.id).all()}
        committee_ids = [c.id for c in self.committees]
        self.memberships = OrganiserMembership.query.filter(
            OrganiserMembership.committee_id.in_(committee_ids)).all() if committee_ids else []
        self.membership_keys = {(m.organiser_id, m.committee_id) for m in self.memberships}

    def _name(self, texts):
        return _norm((texts or {}).get(self.primary))

    def _find_committee(self, name, parent_id):
        for committee in self.committees:
            if committee.parent_id == parent_id and self._name(committee.name) == name:
                return committee
        return None

    def _next_committee_order(self, parent_id):
        orders = [c.sort_order for c in self.committees if c.parent_id == parent_id]
        return max(orders) + 1 if orders else 0

    def _next_membership_order(self, committee_id):
        orders = [m.sort_order for m in self.memberships if m.committee_id == committee_id]
        return max(orders) + 1 if orders else 0

    def committee_for(self, entry):
        """Return the committee for an input entry, creating it if missing; None on error."""
        name = _clean_texts(entry.get('name'))
        label = name.get(self.primary)
        if not label:
            self.errors.append('Committee without a "{}" name skipped'.format(self.primary))
            return None

        parent_id = None
        parent_name = entry.get('parent')
        if parent_name is not None:
            parent = self._find_committee(_norm(parent_name), None)
            if parent is None:
                self.errors.append('Committee "{}": parent "{}" is not a top-level committee; skipped'
                                   .format(label, parent_name))
                return None
            parent_id = parent.id

        committee = self._find_committee(_norm(label), parent_id)
        if committee is not None:
            return committee

        email = (entry.get('email') or '').strip() or None
        committee = OrganiserCommittee(
            event_id=self.event.id, name=name, heading=_clean_texts(entry.get('heading')) or None,
            parent_id=parent_id, email=email, show_email=bool(entry.get('show_email', True)),
            sort_order=self._next_committee_order(parent_id))
        db.session.add(committee)
        db.session.flush()
        self.committees.append(committee)
        self.created['committees'] += 1
        return committee

    def role_for(self, text):
        key = _norm(text)
        for role in self.roles:
            if self._name(role.name) == key:
                return role
        role = OrganiserRole(event_id=self.event.id, name={self.primary: text.strip()})
        db.session.add(role)
        db.session.flush()
        self.roles.append(role)
        self.created['roles'] += 1
        return role

    def organiser_for(self, user, member):
        organiser = self.organisers.get(user.id)
        if organiser is not None:
            return organiser
        gender = member.get('gender')
        if gender is not None and gender not in OrganiserGender.ALL:
            self.notes.append('{}: unknown gender "{}" stored as empty'.format(member.get('name'), gender))
            gender = None
        organiser = Organiser(event_id=self.event.id, user_id=user.id, name=user.full_name,
                              email=(member.get('indaba_email') or '').strip() or None,
                              gender=gender)
        db.session.add(organiser)
        db.session.flush()
        self.organisers[user.id] = organiser
        self.created['organisers'] += 1
        return organiser

    def add_member(self, committee, member):
        name = member.get('name') or '(no name)'
        role_text = (member.get('role') or '').strip()
        if not role_text:
            self.errors.append('{} ({}): no role; skipped'.format(name, committee.name.get(self.primary)))
            return
        user = None
        for email in member.get('emails') or []:
            user = resolve_lookup_user(email, self.event.organisation_id)
            if user is not None:
                break
        if user is None:
            self.unmatched.append((name, committee.name.get(self.primary)))
            return

        organiser = self.organiser_for(user, member)
        if (organiser.id, committee.id) in self.membership_keys:
            return
        membership = OrganiserMembership(
            organiser_id=organiser.id, committee_id=committee.id, role_id=self.role_for(role_text).id,
            sort_order=self._next_membership_order(committee.id))
        db.session.add(membership)
        db.session.flush()
        self.memberships.append(membership)
        self.membership_keys.add((organiser.id, committee.id))
        self.created['memberships'] += 1

    def run(self, data):
        entries = [e for e in data.get('committees') or [] if isinstance(e, dict)]
        top_level = [e for e in entries if e.get('parent') is None]
        children = [e for e in entries if e.get('parent') is not None]
        for entry in top_level + children:
            committee = self.committee_for(entry)
            if committee is None:
                continue
            for member in entry.get('members') or []:
                self.add_member(committee, member)


@app.cli.command('import-organisers')
@click.option('--event-key', required=True, help='Key of the event to import into.')
@click.option('--file', 'path', required=True, type=click.Path(exists=True, dir_okay=False),
              help='JSON file with the committees and their members.')
@click.option('--dry-run', is_flag=True, help='Report what would be created without writing anything.')
def import_organisers(event_key, path, dry_run):
    event = Event.query.filter_by(key=event_key).first()
    if event is None:
        raise click.ClickException('No event with key "{}"'.format(event_key))
    try:
        with open(path, encoding='utf-8') as handle:
            data = json.load(handle)
    except ValueError as error:
        raise click.ClickException('Invalid JSON in {}: {}'.format(path, error))
    if not isinstance(data, dict):
        raise click.ClickException('Expected a JSON object with a "committees" list')

    importer = _Import(event)
    try:
        importer.run(data)
        if dry_run:
            db.session.rollback()
        else:
            db.session.commit()
    except Exception:
        db.session.rollback()
        raise

    click.echo('Dry run, nothing written. Would have created:' if dry_run else 'Created:')
    for kind, count in importer.created.items():
        click.echo('  {}: {}'.format(kind, count))
    if importer.errors:
        click.echo('Errors:')
        for line in importer.errors:
            click.echo('  ' + line)
    if importer.notes:
        click.echo('Notes:')
        for line in importer.notes:
            click.echo('  ' + line)
    click.echo('Unmatched members ({}):'.format(len(importer.unmatched)))
    for name, committee in importer.unmatched:
        click.echo('  {} - {}'.format(name, committee))
