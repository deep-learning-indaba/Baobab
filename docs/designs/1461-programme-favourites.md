# Programme favourites and session reminders — Design Doc

2026-12-01 · Drafted by Claude for #1461

## 1. Summary

Attendees can star sessions in the event-app programme (`/<event>/event-app/programme`), filter the programme down to their starred sessions, and get a Web Push reminder shortly before each starred session starts. The issue asks for reminders 1 hour, 30 minutes, 15 minutes and 1 minute before the start. Reminders reuse the existing push subscription, the outbox and the outbox cron job, so this needs no new infrastructure.

**Goals**

- A confirmed guest can star and unstar any session of the event, from the programme page, and the stars persist across devices and sessions.
- The programme page has a "My favourites" filter.
- An attendee with push enabled gets a reminder for each starred session at the lead times they've chosen, from 60, 30, 15 and 1 minutes (open question 1, resolved: B).
- Reminders follow the programme as it is edited: a session that moves gets reminders at its new time, and a deleted or unstarred session gets none.
- If push isn't enabled on the device, the page says so where the attendee stars a session, and offers to enable it.

**Non-goals**

- **Telling attendees that a starred session was rescheduled or cancelled.** Reminders follow the new time, but there's no separate change notice (open question 4).
- **Email or SMS reminders.** Push only (open question 3).
- **Reminder settings per session.** The lead times are one setting per attendee per event.
- **Calendar export (.ics) of favourites.** It's a natural follow-up, but it isn't in the request.
- **Organiser analytics** (how many people starred a session). The data will exist, but no admin view is built here.
- **Favourites on the public, logged-out programme** (`/api/v1/public/programme/<key>`). There's no user to attach them to.

## 2. Current state

| Layer | Where | Relevant detail |
| --- | --- | --- |
| Session model | `api/app/programme/models.py` | `Session` (`programme_session`): `event_id`, `start_time`/`end_time` as **naive UTC** `DateTime`, `venue`, `sort_order`, translations (`programme_session_translation`, title per language), speakers and track tags as cascade-deleted child tables. |
| Programme API | `api/app/programme/api.py`, routes in `api/app/routes.py` ~L195 | `GET /api/v1/programme/sessions?event_id=&language=` is `@auth_required` with **no further check**: any logged-in user can list any event's sessions. Writes go through `_is_programme_editor` (`programme-editor` role or event admin). `PUT /sessions/<id>` can change `start_time`, and `DELETE` removes the row through `ProgrammeRepository.delete_session`. `_serialize_session` emits times as `isoformat() + 'Z'`. |
| Attendee check | `api/app/attendance/repository.py` `AttendanceRepository.is_confirmed_guest(event_id, user_id)` | Invited guest or accepted offer. This is the gate for the announcements inbox (`AnnouncementListAPI.get`) and for the "Event App" sidebar section. |
| Push subscriptions | `api/app/announcements/models.py` `PushSubscription`, `POST/DELETE /api/v1/push-subscription` | One row per browser endpoint per user. `PushSubscriptionRepository.subscribed_user_ids(user_ids)` returns the users who have at least one. |
| Push sending | `api/app/utils/push.py` `push_to_user` | Sends a JSON payload `{title, body, url, tag}` to all of a user's subscriptions and prunes dead ones (404/410). |
| Outbox | `api/app/outbox/models.py`, `repository.py`, `sender.py` | `OutboxMessage` with `channel='push'`, `payload`, `scheduled_at`, `source_type`/`source_id`, and a unique `idempotency_key`. `OutboxRepository.enqueue_many(dicts)` skips duplicate keys and doesn't commit. `deliver_pending()` claims due rows in `scheduled_at` order (batch 250, 30 s budget). |
| Cron | `api/cron.yaml`, `api/app/outbox/api.py` `OutboxWorkerAPI` | `/api/v1/tasks/outbox` runs **every minute** on prod and staging and requires `X-Appengine-Cron: true`. |
| Announcement producer | `api/app/announcements/api.py` `_enqueue` | The pattern to copy: resolve the language per user with `user_language_for_event`, render once per language, build outbox dicts with `idempotency_key='<source>:<id>:<channel>:<user>'`, `enqueue_many`, commit. |
| Time helpers | `api/app/utils/datetime_utils.py` | `event_local_datetime(utc_dt, tz)` for formatting in the event's timezone (`event.timezone`). |
| Service worker | `webapp/public/sw.js` | The `push` handler shows `data.title`/`data.body`, uses `data.tag` (a later notification with the same tag replaces the earlier one), and `notificationclick` opens `data.url`. |
| Push client | `webapp/src/utils/push.js` | `isPushSupported()`, `getNotificationPermission()`, `registerPushSubscription({requestPermission: true})`, which must be called from a click. |
| Push prompt | `webapp/src/pages/eventHome/EventHome.js` ~L336 `NotificationBanner` | The "Notifications" card on the event home page, mobile only and hidden once permission is granted. Its copy is about announcements. |
| Attendee programme page | `webapp/src/pages/eventApp/EventAppProgramme.js`, route in `EventHome.js` ~L884 | A class component. It loads sessions, types and tracks, then filters client-side by day, type, track and search. It renders `ProgrammeSchedule`. It has a sticky header with `FilterChip`s. The route itself doesn't check guest status, but the links to it (sidebar "Event App" section, home `QuickTile`) only show for confirmed guests. |
| Schedule component | `webapp/src/components/ProgrammeSchedule.js` | `SessionCard` already takes an `actions` node, and `ProgrammeSchedule` takes `renderActions(session, position)`. `ProgrammeEditor.js` ~L1110 uses this for its reorder/edit buttons, so a star button needs no changes to the component. |
| Service | `webapp/src/services/eventApp/programme.service.js` | Axios wrappers returning `{data, error}`. |
| Seed | `api/app/utils/seed_agent.py` | `agent-test` has a confirmed guest (`claude-guest@baobab.test`) and an event admin (who counts as a programme editor), but **no programme sessions**. |

## 3. Design

### How reminders are produced

Reminders are **computed on each cron tick, not queued when the star is added**. At the start of every `/api/v1/tasks/outbox` run, before `deliver_pending()`, a new function `enqueue_due_session_reminders(now)` does this:

1. For each lead time `m` in `{60, 30, 15, 1}`, a reminder is **due** at `session.start_time - m minutes`. Select the (favourite, lead time) pairs whose due time falls in the window `(now - 5 min, now + 30 s]`, where the user's reminder preference includes `m`. Only sessions with `start_time > now` count.
2. Keep only users with at least one `PushSubscription` (`PushSubscriptionRepository.subscribed_user_ids`). Without this, every reminder for someone without push becomes a `skipped` outbox row.
3. Build one push outbox row per pair and call `OutboxRepository.enqueue_many`, then commit. The idempotency key is

   ```
   session-reminder:<session_id>:<user_id>:<lead_minutes>:<start_time as %Y%m%dT%H%M>
   ```

   Because the start time is part of the key, a session moved to a new time gets fresh reminders, and a re-run in the same window can't send a duplicate.

4. `deliver_pending()` then runs as it does today and sends them in the same tick.

This needs no cancellation logic. Unstarring, deleting the session, moving it, or changing the preference all simply change what the next sweep selects. The only gap is a reminder already enqueued for the current tick, which goes out seconds later anyway.

The 5-minute lookback covers a skipped or slow cron tick. Older due times are dropped rather than sent late, so starring a session 20 minutes before it starts doesn't fire the 60- and 30-minute reminders at once. The 30-second lookahead lets the 1-minute reminder go out in the tick before its due time instead of the tick after, since App Engine cron fires roughly once a minute.

The query is a join `programme_session_favourite ⋈ programme_session` filtered on `start_time` in `(now - 5 min + m, now + 30 s + m]`, once per lead time (four small indexed range scans). It is bounded by the number of favourites for sessions starting in the next ~61 minutes, so its cost doesn't grow with the size of the event.

### Data model

New tables in `api/app/programme/models.py`:

```python
class SessionFavourite(db.Model):
    __tablename__ = 'programme_session_favourite'
    id = db.Column(db.Integer(), primary_key=True)
    session_id = db.Column(db.Integer(), db.ForeignKey('programme_session.id', ondelete='CASCADE'), nullable=False)
    user_id = db.Column(db.Integer(), db.ForeignKey('app_user.id'), nullable=False)
    created_at = db.Column(db.DateTime(), nullable=False, default=datetime.utcnow)
    __table_args__ = (
        db.UniqueConstraint('session_id', 'user_id', name='uq_session_favourite'),
        db.Index('ix_session_favourite_user', 'user_id'),
    )


class ProgrammeReminderPreference(db.Model):
    """One row per attendee per event. No row means DEFAULT_REMINDER_MINUTES."""
    __tablename__ = 'programme_reminder_preference'
    id = db.Column(db.Integer(), primary_key=True)
    event_id = db.Column(db.Integer(), db.ForeignKey('event.id'), nullable=False)
    user_id = db.Column(db.Integer(), db.ForeignKey('app_user.id'), nullable=False)
    reminder_minutes = db.Column(db.JSON(), nullable=False)   # subset of REMINDER_MINUTES, e.g. [15, 1]
    updated_at = db.Column(db.DateTime(), nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)
    __table_args__ = (db.UniqueConstraint('event_id', 'user_id', name='uq_reminder_pref_event_user'),)


REMINDER_MINUTES = (60, 30, 15, 1)
DEFAULT_REMINDER_MINUTES = [15]    # see open question 1
```

Add `favourites = db.relationship('SessionFavourite', cascade='all, delete-orphan', passive_deletes=True)` to `Session`. Then `ProgrammeRepository.delete_session` removes favourites both on Postgres (FK `ON DELETE CASCADE`) and in the SQLite tests (ORM cascade).

An empty list in `reminder_minutes` means "keep my stars, but no reminders".

### API

All of these are `@auth_required` and return `errors.FORBIDDEN` unless `AttendanceRepository.is_confirmed_guest(event_id, user_id)`. For the per-session routes, `event_id` comes from the session.

| Method & path | Body / query | Response |
| --- | --- | --- |
| `GET /api/v1/programme/favourites?event_id=` | | `{"session_ids": [12, 40], "reminder_minutes": [15]}` |
| `PUT /api/v1/programme/sessions/<id>/favourite` | none | `200 {"session_id": 12, "favourite": true}`. Idempotent. |
| `DELETE /api/v1/programme/sessions/<id>/favourite` | none | `200 {"session_id": 12, "favourite": false}`. Idempotent, so it's a 200 even if the session wasn't starred. |
| `PUT /api/v1/programme/reminder-preferences` | `{"event_id": 1, "reminder_minutes": [60, 15]}` | `200 {"reminder_minutes": [15, 60]}`. It's an upsert, stored and returned de-duplicated in ascending order. Any value not in `REMINDER_MINUTES` returns `400`. |

The per-session routes return `errors.SESSION_NOT_FOUND` for an unknown id. Favourites are returned separately rather than as an `is_favourite` flag on `GET /programme/sessions`, so that the session serializer (shared with the editor) stays user-independent and the editor's payload is unchanged.

Classes `SessionFavouriteAPI`, `FavouriteListAPI` and `ReminderPreferenceAPI` go in `api/app/programme/api.py`, with repository methods in `ProgrammeRepository`. Register them in `api/app/routes.py` beside the other programme routes.

### Reminder producer

New module `api/app/programme/reminders.py`:

```python
OUTBOX_SOURCE_TYPE = 'session_reminder'
LOOKBACK = timedelta(minutes=5)
LOOKAHEAD = timedelta(seconds=30)

def enqueue_due_session_reminders(now=None):
    """Queue push reminders for starred sessions whose reminder is due. Returns the number queued."""
```

Each outbox row has `channel='push'`, `organisation_id=event.organisation_id`, `event_id`, `user_id`, `source_type='session_reminder'`, `source_id=session.id`, `scheduled_at=due time`, `subject=title`, `body_text=body`, and this payload:

```json
{
  "title": "Starting in 15 min: Keynote — Opening remarks",
  "body": "14:00 · Main Hall",
  "url": "/agent-test/event-app/programme?session=12",
  "tag": "session-12"
}
```

- The "Starting in N min" text uses the minutes actually remaining at enqueue time, rounded to the nearest minute (with a floor of 1). That way a reminder caught by the lookback still tells the truth. For N ≥ 60 it reads "Starting in 1 hour".
- The body is the start time in the event's timezone (`event_local_datetime`, `%H:%M`), followed by `· venue` if there is one.
- The session title is picked in the user's language (`user_language_for_event`), falling back as `_serialize_session` does.
- The fixed strings ("Starting in {n} min: {title}", "Starting in 1 hour: {title}") are a small `{'en': ..., 'fr': ...}` dict in `reminders.py`, following the `if language == 'fr'` convention used elsewhere in the backend. Languages other than `en` and `fr` fall back to English.
- `tag: session-<id>` makes each reminder replace the previous one for the same session on the device, so the notification tray never holds four for one talk.
- `scheduled_at` is the due time. `claim_batch` orders by `scheduled_at`, so reminders get ahead of an announcement backlog queued after their due time.

`OutboxWorkerAPI._run` (`api/app/outbox/api.py`) calls `enqueue_due_session_reminders()` before `deliver_pending()`. It's wrapped in `try/except` with `LOGGER.error`, so a failure in the reminder sweep can't stop email delivery. The count is added to the run summary as `summary['session_reminders_queued']`.

### Permissions

| Action | Who |
| --- | --- |
| Star, unstar, read own stars and reminder settings | Confirmed guests of the event (`is_confirmed_guest`); open question 2, resolved: A |
| Read anyone else's stars | Nobody. Every endpoint works only on `g.current_user`. |
| Trigger the sweep | App Engine cron only (existing `is_scheduler_request` check) |

A user who stops being a confirmed guest (offer withdrawn) keeps their rows, but the API refuses them. The sweep doesn't re-check guest status, because it would cost a query per user per tick for a rare case. Their push subscription keeps working for announcements in the same way.

### Frontend UX

All of this is in `webapp/src/pages/eventApp/EventAppProgramme.js`, plus new functions in `programme.service.js`.

- **Loading.** Add `programmeService.listFavourites(eventId)` to the existing `Promise.all`. Keep `favouriteIds` (an object keyed by id) and `reminderMinutes` in state. If the favourites call fails with 403 (not a guest), the page renders as it does today with no stars or bell, so anyone who reaches the URL directly sees an unchanged programme.
- **Star button.** Pass `renderActions` to `ProgrammeSchedule`, returning a `<button>` with `fas fa-star` (starred, `text-amber-500`) or `far fa-star` (not starred, `text-muted-foreground`). It has `aria-pressed` and an `aria-label` of `t('Add to favourites')` / `t('Remove from favourites')`, and calls `e.stopPropagation()` so it doesn't open the session detail modal. Clicking it updates the state optimistically, then calls `PUT`/`DELETE`. If the call fails, the state is reverted and a short inline error appears under the header.
- **Filter.** Add a `FilterChip` labelled `t('My favourites')` with a star icon, first in the session-type chip row, or in its own row if the event has no session types. It's an AND filter with the day, type, track and search filters. When it's active and nothing matches, show `t('You have not starred any sessions for this day yet.')` instead of "No sessions found."
- **Reminder settings.** Add a bell icon button to the header row beside the "Programme" heading, labelled `t('Reminders')`. It opens a small popover anchored to the button (Escape or a click outside closes it) containing:
  - a short line, `t('Get a notification before your favourite sessions start.')`;
  - four checkboxes: `t('1 hour before')`, `t('30 minutes before')`, `t('15 minutes before')`, `t('1 minute before')`. Each change calls `PUT /reminder-preferences` straight away; there's no separate Save button;
  - the push status: if `!isPushSupported()`, `t('This browser cannot receive notifications. On iPhone, add this site to your home screen first.')`; if permission is `denied`, the existing "Notifications are blocked…" string; if `default`, an `t('Turn on notifications')` button that calls `registerPushSubscription({requestPermission: true})`; if `granted`, nothing.
- **Nudge on first star.** When someone stars a session, has at least one lead time selected, and permission isn't `granted`, show a one-line dismissible notice under the header: `t('Turn on notifications to get reminders for your favourites.')`, with the same `t('Turn on notifications')` button. The dismissal is kept in `localStorage` per event.
- **Deep link.** If the URL has `?session=<id>` (the reminder's link), select that session's day after loading, and scroll the card into view if it's rendered. An unknown id is ignored.

### i18n, accessibility and edge cases

- **New keys** (en and fr) in `webapp/public/locales/{en,fr}/translation.json`: "Add to favourites", "Remove from favourites", "My favourites", "Reminders", "Get a notification before your favourite sessions start.", "1 hour before", "30 minutes before", "15 minutes before", "1 minute before", "Turn on notifications", "Turn on notifications to get reminders for your favourites.", "This browser cannot receive notifications. On iPhone, add this site to your home screen first.", "You have not starred any sessions for this day yet.", "Could not update your favourites. Please try again.". Reuse the existing "Notifications are blocked…" key.
- **Push text** is translated on the server (en/fr dict). The session title comes from the session's own translations.
- **Timing.** A reminder goes out between 30 s before and ~1 min after its due time, depending on the cron tick and backlog. The 1-minute reminder can therefore arrive as the session starts. The doc says so plainly; it isn't treated as a bug.
- **Session moved while reminders are pending.** Reminders for the old time that haven't been enqueued are never enqueued. New ones fire on the new schedule (the key includes the start time). If a session moves *later* after its 60-minute reminder has gone out, the attendee gets another 60-minute reminder for the new time, which is the right outcome.
- **Session moved to an earlier time inside the window.** Lead times whose due time is already more than 5 minutes past are skipped, as with late stars.
- **Sessions already started or past.** They can still be starred (useful as a "liked" list) but never trigger reminders.
- **Multiple devices.** `push_to_user` sends to every subscription, so each device gets the reminder; `tag` de-duplicates per device.
- **Parallel sessions.** Starring two sessions at the same time sends two reminders with different tags. That's fine.

## 4. Decisions

- **Sweep on each cron tick rather than pre-queuing per favourite**: edits, deletes, unstars and preference changes need no cancellation code, and the outbox stays the only delivery path.
- **Run the sweep inside the existing outbox job, not a new cron entry**: reminders are delivered in the same tick they're enqueued, which keeps the 1-minute reminder on time, and `cron.yaml` doesn't change.
- **5-minute lookback, then drop**: it tolerates a missed tick without a burst of stale reminders after a late star.
- **Start time in the idempotency key**: a rescheduled session gets reminders again, and nothing is sent twice for the same time.
- **Enqueue only for users with a push subscription**: it avoids thousands of `skipped` outbox rows during a busy event.
- **Lead times are one per-user, per-event setting, not per session**: one setting is simpler to use and to build.
- **Lead times are a fixed set {60, 30, 15, 1}, validated on the server**: these are what the issue lists. Free-form minutes would need extra input validation for little gain.
- **Favourites served by their own endpoint**: the shared session serializer stays user-independent, and the programme editor is untouched.
- **One `tag` per session**: each reminder replaces the previous one in the notification tray.
- **Star stops click propagation**: tapping the star must not open the detail modal.
- **Optimistic toggling**: stars feel instant on venue Wi-Fi, and a failure is reverted with an inline error.
- **`ON DELETE CASCADE` plus an ORM cascade**: deleting a session in the editor removes its favourites on Postgres and in the SQLite tests alike.

## 5. Open questions

Resolved by the maintainer on 2026-12-07 (issue #1461): **1: B** (attendee picks lead times, default 15 minutes), **2: A** (confirmed guests only), **3: A** (push only), **4: A** (no change or cancel notice). The design below already reflects these answers.

1. **Does every reminder fire, or does the attendee choose?** The issue lists four lead times. It could mean "send all four" or "let me pick from these".
   - A: Send all four for every starred session. This matches the literal request, with no settings UI, but means four notifications per talk. With ten starred sessions a day that's 40 pushes, which attendees are likely to answer by turning notifications off altogether (and that also silences announcements).
   - B: The attendee picks any subset of the four in the bell popover, and the default applies until they change it. This needs the preference table, one endpoint and the popover.
   - Recommendation: **B, with 15 minutes as the default**. If you prefer all four on by default, only `DEFAULT_REMINDER_MINUTES` changes. Choosing A removes the `programme_reminder_preference` table, the preferences endpoint and the popover's checkboxes (the popover would then only show the push status).

2. **Who can star sessions?**
   - A: Confirmed guests only, like the announcements inbox and push prompt. The event-app programme is only linked for them.
   - B: Any logged-in user with a role on the event (event admin, programme editor, volunteers, comms officer) as well as guests, so staff can use it to plan their day.
   - Recommendation: **A**. It matches the existing event-app gate, and B is an easy extension later (widen the check in one helper).

3. **Push only, or an email fallback?**
   - A: Push only. Attendees without push (iPhone users who haven't installed the PWA, people who declined) get no reminders, and the UI tells them so.
   - B: Also send an email reminder to people without a push subscription, at one lead time only (e.g. 15 minutes).
   - Recommendation: **A**. Email arrives too unpredictably for a 1- or 15-minute reminder, and per-session emails during an event would be noisy. Revisit B if push adoption turns out to be low.

4. **Should rescheduling or cancelling a starred session notify the people who starred it?** Today an attendee only learns of a time change through the (correctly timed) reminder, and a deleted session just disappears.
   - A: Out of scope for this design. Organisers can send an announcement for significant changes.
   - B: Include it. When an editor changes `start_time` or deletes a session, queue a push "Time changed: …" or "Cancelled: …" to everyone who starred it. This adds a producer in `SessionAPI.put`/`delete` and needs a decision on debouncing editor tweaks.
   - Recommendation: **A** now, with B as a follow-up issue. Editors often adjust times several times while building the programme, and B needs rules about when a change counts as "announced".

## 6. Implementation plan

### Task 1: Favourite and reminder-preference models, migration, repository

- **Depends on:** none
- **Files:** `api/app/programme/models.py`, `api/app/programme/repository.py`, `api/migrations/versions/<rev>_programme_favourites.py`
- **Change:** Add `SessionFavourite`, `ProgrammeReminderPreference`, `REMINDER_MINUTES` and `DEFAULT_REMINDER_MINUTES` as in §3 "Data model". Add the `favourites` relationship on `Session` (`cascade='all, delete-orphan', passive_deletes=True`). Write a migration creating both tables, with `ON DELETE CASCADE` on `programme_session_favourite.session_id`, `down_revision` = the current `flask db heads`, and copy the revision format from an existing file. Add `ProgrammeRepository` methods: `list_favourite_session_ids(event_id, user_id)`, `add_favourite(session_id, user_id)` (no-op if it exists), `remove_favourite(session_id, user_id)`, `get_reminder_minutes(event_id, user_id)` (returns the default if there's no row), and `set_reminder_minutes(event_id, user_id, minutes)` (upsert).
- **Acceptance criteria:**
  - `flask db upgrade` applies cleanly on the dev DB, and `flask db downgrade` by one revision reverts it.
  - Deleting a session through `ProgrammeRepository.delete_session` removes its favourites.
  - Adding the same favourite twice leaves one row.
- **Tests:** `api/app/programme/tests.py` (or a new `api/app/programme/tests_favourites.py` if `tests.py` is getting long): add/remove idempotency; list scoped to the user and event (another user's and another event's favourites are excluded); session delete cascades; default reminder minutes when there's no row; upsert replaces the list.

### Task 2: Favourites and reminder-preference API

- **Depends on:** Task 1
- **Files:** `api/app/programme/api.py`, `api/app/routes.py`
- **Change:** Add the four endpoints in §3 "API" with the confirmed-guest check (`AttendanceRepository.is_confirmed_guest`). Validate `reminder_minutes` as a list whose elements are all in `REMINDER_MINUTES` (400 `errors.MISSING_FIELDS` or a new specific error otherwise), and store it de-duplicated and sorted.
- **Acceptance criteria:**
  - A guest can `PUT`/`DELETE` a favourite and see the change in `GET /favourites`.
  - A non-guest gets 403 on all four endpoints. An unknown session id gets 404 (`SESSION_NOT_FOUND`).
  - `PUT /reminder-preferences` with `[60, 7]` returns 400. `[15, 60, 15]` is stored and returned as `[15, 60]`, and `[]` is accepted.
  - `GET /api/v1/programme/sessions` output is unchanged.
- **Tests:** permission (guest vs non-guest vs other-event guest), idempotent PUT/DELETE, 404, validation, round trip of the preferences. Remember the `DetachedInstanceError` guidance in `.claude/CLAUDE.md`: capture ids in `setUp`.

### Task 3: Reminder sweep and outbox hook

- **Depends on:** Task 1
- **Files:** `api/app/programme/reminders.py` (new), `api/app/outbox/api.py`
- **Change:** Implement `enqueue_due_session_reminders(now=None)` as in §3 "How reminders are produced" and "Reminder producer": per lead time, a range query on `Session.start_time` joined to `SessionFavourite`, filtered by each user's reminder minutes (default when there's no row) and by `subscribed_user_ids`. Build outbox push dicts with the payload and idempotency key shown, then `enqueue_many` and commit. Call it from `OutboxWorkerAPI._run` before `deliver_pending()`, inside `try/except` with logging, and add `session_reminders_queued` to the summary.
- **Acceptance criteria:**
  - With `now = start - 15 min` and a guest who starred the session, has default preferences and has a push subscription, exactly one outbox row is queued, with `source_type='session_reminder'`, `tag='session-<id>'` and the title "Starting in 15 min: <title>".
  - Running the sweep again at the same `now` queues nothing.
  - Nothing is queued if the user has no push subscription, has unstarred, has `[]` preferences, or the due time is more than 5 min in the past.
  - Moving the session's `start_time` and sweeping at the new due time queues a new row.
  - A French-preferring user (`user_primaryLanguage='fr'`, event supports fr) gets the French string and the French title.
  - An exception inside the sweep doesn't stop `deliver_pending()` from running.
- **Tests:** each criterion above as a pytest case calling `enqueue_due_session_reminders(now=...)` directly with fixed datetimes, plus one test of the worker endpoint with the `X-Appengine-Cron: true` header, asserting the summary key exists.

### Task 4: Star button and "My favourites" filter

- **Depends on:** Task 2
- **Files:** `webapp/src/services/eventApp/programme.service.js`, `webapp/src/pages/eventApp/EventAppProgramme.js`, `webapp/public/locales/{en,fr}/translation.json`
- **Change:** Add `listFavourites(eventId)`, `addFavourite(sessionId)`, `removeFavourite(sessionId)` and `setReminderMinutes(eventId, minutes)` to the service. In the page, load favourites alongside sessions (a 403 means no favourite UI), render the star through `renderActions` with optimistic toggling and revert on error, add the "My favourites" chip and its empty state, and support `?session=<id>` day selection and scroll. Add the i18n keys used.
- **Acceptance criteria:**
  - Stars render on every session card, toggle on click without opening the detail modal, and persist across a reload.
  - "My favourites" shows only starred sessions and combines with the day and track filters.
  - A logged-in non-guest who opens the URL sees the programme with no stars and no errors.
  - `pnpm run build` passes.
- **Verification:** scenarios 1, 2, 5, 6.

### Task 5: Reminder settings popover and push nudge

- **Depends on:** Task 4
- **Files:** `webapp/src/pages/eventApp/EventAppProgramme.js` (a small `ReminderSettings` component can live in the same file or `webapp/src/pages/eventApp/ReminderSettings.js`), `webapp/public/locales/{en,fr}/translation.json`
- **Change:** Add the bell button, the popover with four checkboxes saved on change, the push-status section using `isPushSupported`/`getNotificationPermission`/`registerPushSubscription`, and the dismissible first-star nudge, as in §3 "Frontend UX".
- **Acceptance criteria:**
  - The checkboxes reflect the server preference and persist across a reload.
  - The popover closes on Escape and on a click outside, and is fully visible on a 375 px-wide viewport.
  - In headless Chromium (permission `default`) the "Turn on notifications" button is shown. After starring, the nudge appears, and once dismissed it stays hidden after a reload.
  - `pnpm run build` passes.
- **Verification:** scenarios 3, 4.

## 7. Verification scenarios

**Data needed:** `agent-test` has no programme sessions. Before running, sign in as `event-admin` and create, in `/agent-test/programmeEditor`, (a) a session titled "Agent keynote" starting today about 20 minutes from now, (b) a session "Agent workshop" tomorrow, and (c) a session "Agent panel" on the same day as (a). Alternatively insert them via `psql` into `programme_session` and `programme_session_translation`, and remove them afterwards.

| # | Role | Start at | Steps | Expected |
| --- | --- | --- | --- | --- |
| 1 | `guest` | `/agent-test/event-app/programme` | Click the star on "Agent keynote". Reload. | Star is filled before and after reload; the detail modal did not open. |
| 2 | `guest` | same | With "Agent keynote" starred, click "My favourites"; switch to tomorrow's day chip. | Today shows only "Agent keynote"; tomorrow shows the "You have not starred any sessions for this day yet." message. Unchecking the chip shows all sessions again. |
| 3 | `guest` | same | Open the bell popover; tick "1 hour before" and untick "15 minutes before"; close and reload; reopen. | The checkboxes show 1 hour on and 15 minutes off. A "Turn on notifications" button shows (headless permission is `default`). Screenshot at 375 px and desktop. |
| 4 | `guest` | same | Clear `localStorage`, star "Agent panel". Dismiss the nudge. Reload. | The nudge "Turn on notifications to get reminders…" appears after the star and stays hidden after the reload. |
| 5 | `user` (no roles) | `/agent-test/event-app/programme` | Load the page. | The programme renders with no stars, no bell and no error. `PUT /api/v1/programme/sessions/<id>/favourite` with this user's token returns 403. |
| 6 | `guest` | same, `?session=<id of "Agent workshop">` | Load the URL. | Tomorrow's day is selected and "Agent workshop" is in view. |
| 7 | `guest` + shell | — | **Push delivery can only be partly checked.** Insert a dummy `push_subscription` row for the guest via `psql`. With "Agent keynote" starred and the 15-minute preference on, move its start to ~15 min from now in the editor, then `curl -H 'X-Appengine-Cron: true' http://localhost:5000/api/v1/tasks/outbox`. | The response has `session_reminders_queued: 1`. `outbox_message` has a `session_reminder` row with the expected title, `url` and `tag`. Its status will be `failed`/`skipped` because the endpoint is fake or VAPID isn't configured, which is expected. A second curl queues 0. Delete the dummy subscription and the test sessions afterwards. |

## 8. Migration and rollout

- One migration creating `programme_session_favourite` and `programme_reminder_preference`. Nothing needs backfilling.
- No `cron.yaml` change: the sweep runs inside the existing per-minute outbox job.
- No new configuration. Reminders depend on the existing `VAPID_PRIVATE_KEY` / `REACT_APP_VAPID_PUBLIC_KEY`. Where those aren't set, favourites still work, the sweep queues nothing (no push subscriptions exist), and the popover shows the "cannot receive notifications" message.
- `webapp/public/sw.js` needs no change. Its `push` handler already uses `title`, `body`, `url` and `tag`.
