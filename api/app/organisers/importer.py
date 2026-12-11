"""`flask import-organisers`: load committees and their members from a JSON file.

Refuses to run when the event already has people. Committees and roles are create-only, so ones
made in the editor first are reused.
Names are compared in Python because Postgres `json` columns have no equality operator.
"""
import json

import click

from app import app, db
from app.events.models import Event
from app.forms.user_lookup import resolve_lookup_user
from app.organisers.api import EMAIL_MAX_LENGTH, PERSON_NAME_MAX_LENGTH
from app.organisers.models import (Organiser, OrganiserCommittee, OrganiserGender,
                                   OrganiserMembership, OrganiserRole)


def _clean_texts(texts):
    if not isinstance(texts, dict):
        return {}
    return {code: value.strip() for code, value in texts.items()
            if isinstance(value, str) and value.strip()}


def _norm(text):
    return (text or '').strip().lower()


def _collapse(text):
    return ' '.join(text.split()) if isinstance(text, str) else ''


class _Import:
    def __init__(self, event):
        self.event = event
        self.primary = event.primary_language
        self.created = {'committees': 0, 'roles': 0, 'linked_organisers': 0, 'unlinked_organisers': 0,
                        'memberships': 0}
        self.errors = []
        self.notes = []
        self.unlinked = []
        self.matched_by_name = []

        self.committees = OrganiserCommittee.query.filter_by(event_id=event.id).all()
        self.roles = OrganiserRole.query.filter_by(event_id=event.id).all()
        # People created in this run; the event has none when the run starts.
        self.by_user = {}
        self.by_name = {}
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

    def organiser_for(self, user, name, member, committee_label):
        """Return the person for a member, creating them if needed. Accounts match first, then names."""
        if user is not None and user.id in self.by_user:
            return self.by_user[user.id]
        organiser = self.by_name.get(name.lower())
        if organiser is not None and user is not None and organiser.user_id is not None:
            # Same name, different account: namesakes, not one person.
            organiser = None
        if organiser is not None:
            if user is not None:
                organiser.user_id = user.id
                self.by_user[user.id] = organiser
                self.created['unlinked_organisers'] -= 1
                self.created['linked_organisers'] += 1
            self.matched_by_name.append((name, committee_label))
            return organiser
        gender = member.get('gender')
        if gender is not None and gender not in OrganiserGender.ALL:
            self.notes.append('{}: unknown gender "{}" stored as empty'.format(name, gender))
            gender = None
        email = member.get('indaba_email')
        email = email.strip() if isinstance(email, str) else None
        if email and (len(email) > EMAIL_MAX_LENGTH or email.count('@') != 1):
            self.notes.append('{}: invalid email "{}" stored as empty'.format(name, email[:60]))
            email = None
        organiser = Organiser(event_id=self.event.id, user_id=user.id if user else None, name=name,
                              email=email or None, gender=gender)
        db.session.add(organiser)
        db.session.flush()
        if user is not None:
            self.by_user[user.id] = organiser
        self.by_name[name.lower()] = organiser
        self.created['linked_organisers' if user else 'unlinked_organisers'] += 1
        return organiser

    def add_member(self, committee, member):
        label = committee.name.get(self.primary)
        name = _collapse(member.get('name'))
        role_text = _collapse(member.get('role'))
        if not role_text:
            self.errors.append('{} ({}): no role; skipped'.format(name or '(no name)', label))
            return
        user = None
        for email in member.get('emails') or []:
            if not isinstance(email, str):
                continue
            user = resolve_lookup_user(email, self.event.organisation_id)
            if user is not None:
                break
        if not name and user is not None:
            name = _collapse(user.full_name)
        if not name:
            self.errors.append('Member without a name or a matching account in "{}"; skipped'.format(label))
            return
        if len(name) > PERSON_NAME_MAX_LENGTH:
            self.errors.append('{}... ({}): name longer than {} characters; skipped'.format(
                name[:40], label, PERSON_NAME_MAX_LENGTH))
            return

        organiser = self.organiser_for(user, name, member, label)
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
        if organiser.user_id is None:
            self.unlinked.append((organiser, label))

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

    if Organiser.query.filter_by(event_id=event.id).first() is not None:
        raise click.ClickException(
            'Event "{}" already has organisers. The import only fills an empty list; '
            'edit existing people in the editor.'.format(event_key))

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
    click.echo('Matched by name ({}):'.format(len(importer.matched_by_name)))
    for name, committee in importer.matched_by_name:
        click.echo('  {} - {}'.format(name, committee))
    # People linked later in the run are left out.
    unlinked = [(o.name, committee) for o, committee in importer.unlinked if o.user_id is None]
    click.echo('Added without an account (link them in the editor) ({}):'.format(len(unlinked)))
    for name, committee in unlinked:
        click.echo('  {} - {}'.format(name, committee))
