from datetime import datetime, timedelta

from app import db, LOGGER
from app.announcements.repository import PushSubscriptionRepository
from app.events.models import Event
from app.outbox.models import OutboxChannel, OutboxStatus
from app.outbox.repository import OutboxRepository
from app.programme.models import (Session, SessionFavourite, ProgrammeReminderPreference,
                                  REMINDER_MINUTES, DEFAULT_REMINDER_MINUTES)
from app.users.models import AppUser
from app.utils.datetime_utils import event_local_datetime
from app.utils.language import user_language_for_event

#: Identifies session reminders in the outbox.
OUTBOX_SOURCE_TYPE = 'session_reminder'

#: A reminder whose due time is older than this is dropped rather than sent late.
LOOKBACK = timedelta(minutes=5)

#: Cron fires roughly once a minute, so reminders due within the next tick go out now.
LOOKAHEAD = timedelta(seconds=30)

_STRINGS = {
    'en': {
        'minutes': 'Starting in {n} min: {title}',
        'hour': 'Starting in 1 hour: {title}',
    },
    'fr': {
        'minutes': 'Commence dans {n} min : {title}',
        'hour': 'Commence dans 1 heure : {title}',
    },
}


def _session_title(session, language):
    """The title in `language`, falling back to the first translation."""
    translation = next((t for t in session.translations if t.language == language), None)
    if translation is None and session.translations:
        translation = session.translations[0]
    return translation.title if translation else ''


def _reminder_title(minutes_left, session_title, language):
    strings = _STRINGS.get(language, _STRINGS['en'])
    if minutes_left >= 60:
        return strings['hour'].format(title=session_title)
    return strings['minutes'].format(n=minutes_left, title=session_title)


def _due_pairs(now):
    """(session, user_id, lead_minutes) for every favourite whose reminder is due."""
    pairs = []
    for lead in REMINDER_MINUTES:
        lead_delta = timedelta(minutes=lead)
        rows = (db.session.query(Session, SessionFavourite.user_id)
                .join(SessionFavourite, SessionFavourite.session_id == Session.id)
                .filter(Session.start_time > now - LOOKBACK + lead_delta,
                        Session.start_time <= now + LOOKAHEAD + lead_delta,
                        Session.start_time > now)
                .all())
        pairs.extend((session, user_id, lead) for session, user_id in rows)
    return pairs


def enqueue_due_session_reminders(now=None):
    """Queue push reminders for starred sessions whose reminder is due.

    `now` is naive UTC. Returns the number of outbox rows queued; a repeat run in
    the same window queues nothing because the idempotency key is stable.
    """
    now = now or datetime.utcnow()

    pairs = _due_pairs(now)
    if not pairs:
        return 0

    user_ids = {user_id for _, user_id, _ in pairs}
    subscribed = PushSubscriptionRepository.subscribed_user_ids(user_ids)
    pairs = [p for p in pairs if p[1] in subscribed]
    if not pairs:
        return 0

    event_ids = {session.event_id for session, _, _ in pairs}
    preferences = {
        (pref.event_id, pref.user_id): pref.reminder_minutes
        for pref in (db.session.query(ProgrammeReminderPreference)
                     .filter(ProgrammeReminderPreference.event_id.in_(event_ids),
                             ProgrammeReminderPreference.user_id.in_(subscribed))
                     .all())
    }
    users = {u.id: u for u in db.session.query(AppUser).filter(AppUser.id.in_(subscribed)).all()}
    events = {e.id: e for e in db.session.query(Event).filter(Event.id.in_(event_ids)).all()}

    messages = []
    for session, user_id, lead in pairs:
        wanted = preferences.get((session.event_id, user_id), DEFAULT_REMINDER_MINUTES)
        if lead not in wanted:
            continue

        event = events[session.event_id]
        language = user_language_for_event(users[user_id], event)
        minutes_left = max(1, int((session.start_time - now).total_seconds() / 60 + 0.5))
        title = _reminder_title(minutes_left, _session_title(session, language), language)

        body = event_local_datetime(session.start_time, event.timezone).strftime('%H:%M')
        if session.venue:
            body = '{} · {}'.format(body, session.venue)

        messages.append({
            'organisation_id': event.organisation_id,
            'event_id': event.id,
            'user_id': user_id,
            'channel': OutboxChannel.PUSH,
            'source_type': OUTBOX_SOURCE_TYPE,
            'source_id': session.id,
            'status': OutboxStatus.PENDING,
            'attempts': 0,
            'created_at': now,
            'scheduled_at': session.start_time - timedelta(minutes=lead),
            'subject': title,
            'body_text': body,
            'idempotency_key': 'session-reminder:{}:{}:{}:{}'.format(
                session.id, user_id, lead, session.start_time.strftime('%Y%m%dT%H%M')),
            'payload': {
                'title': title,
                'body': body,
                'url': '/{}/event-app/programme?session={}'.format(event.key, session.id),
                'tag': 'session-{}'.format(session.id),
            },
        })

    queued = OutboxRepository.enqueue_many(messages)
    db.session.commit()
    if queued:
        LOGGER.info('Queued %s session reminders', queued)
    return queued
