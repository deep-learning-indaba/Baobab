# Mentorship sessions — Design Doc

2026-12-23 · Drafted by Claude for #1465 · Revised 2026-12-28 after review

## 1. Summary

A new **Mentorship Admin** role can create mentorship sessions for an event, each with a date and time, location, mentor details, a maximum number of attendees and a waitlist size. Confirmed attendees see the sessions still open in the event app, register for as many as they like as long as the times don't clash, join the waitlist when a session is full, see their sessions, and cancel. When a seat frees up, the first person on the waitlist gets it automatically and is emailed. Mentorship admins see who is registered and waitlisted, sign people in at the session, export registrants as CSV, email registrants through the platform with a template that fills in the session details, and write the automatic emails attendees receive.

**Goals**

- An event admin can give someone the `mentorship-admin` role ("Mentorship Admin") in Event Roles. That person, and every event admin, can manage mentorship sessions.
- Mentorship admins can create, edit, publish and delete sessions. Each session has translated title, description and mentor information, plus start and end time, location, capacity and waitlist size.
- Mentorship admins write the automatic emails (registration confirmed, joined the waitlist, moved off the waitlist, session cancelled), on the existing Email Templates editor.
- A confirmed guest (`is_confirmed_guest`) sees the published sessions, with seats and waitlist places left and whether registration is still open, registers or joins the waitlist, sees their sessions, and cancels.
- There is no limit on how many sessions an attendee registers for. Registration rejects a session that overlaps one the attendee is already registered or waitlisted for.
- Registration enforces capacity, waitlist size, the registration deadline and time clashes, and holds up when two people take the last seat at the same moment.
- A freed seat goes to the first person on the waitlist, who is emailed.
- For each session mentorship admins can list registrants and the waitlist, sign people in (and undo), remove a registration, add a confirmed guest directly (a walk-in), and download the list as CSV.
- Mentorship admins can email the registrants of one or more sessions. Each recipient's email includes the details of their own session.

**Non-goals**

- **Mentor accounts.** Mentors are described in text on the session. They don't log in to see their registrants.
- **Showing mentorship sessions in the programme**, the public programme or the programme favourites and push reminders. They have their own page.
- **Automatic scheduled reminder emails.** Mentorship admins send reminders when they want to, with the message feature. The outbox supports `scheduled_at`, so scheduling can come later.
- **Feedback forms.** Mentorship admins link to an existing form or an external survey in a message.
- **Per-session email wording.** The automatic emails are written once per event and fill in each session's details; a session doesn't get its own version.
- **Public access.** Everything is for logged-in confirmed guests and mentorship admins only.

## 2. Current state

Nothing in Baobab models capacity, seat limits, waitlists or per-session registration today. The pieces this builds on:

| Layer | Where | Relevant detail |
| --- | --- | --- |
| Programme sessions | `api/app/programme/models.py` `Session` (`programme_session`) | Times are **naive UTC** `DateTime`; translations in `programme_session_translation`; speakers and track tags as child tables. No capacity or registration. Session `GET`s are `@auth_required` with no event check, and the programme is public through `PublicProgrammeAPI`. |
| Favourites | `api/app/programme/api.py` `SessionFavouriteAPI`, `models.py` `SessionFavourite` | The closest pattern to a registration: a unique `(session_id, user_id)` row, `ON DELETE CASCADE`, `IntegrityError` treated as idempotent, gated by `is_confirmed_guest`. |
| Roles | `api/app/events/models.py` `EventRole` (free-form `role` string), `api/app/users/models.py` `AppUser._has_admin_role` | Role names aren't validated anywhere on the server. Each role has a predicate such as `is_programme_editor(event_id)` = `'programme-editor'` role or event admin; site admins pass every `_has_admin_role` check. Modules check roles inline with an `@auth_required` + helper pattern (`_is_programme_editor` in `programme/api.py`). |
| Role admin UI | `webapp/src/pages/eventRoleAdmin/components/EventRoleAdminComponent.js` ~L134 | Role options are a hard-coded `<select>`, labels translated. The roles table shows the raw role string except for `form-tester`. |
| Frontend role helpers | `webapp/src/utils/user.js` | `isProgrammeEditor(user, event)` etc., from `user.roles`. |
| Confirmed attendee | `api/app/attendance/repository.py` `AttendanceRepository.is_confirmed_guest(event_id, user_id)` ~L260 | Invited guest not rejected, or accepted offer that is paid or doesn't need payment. Used by programme favourites, discussion, connections, announcements and profiles. Frontend gets it from `GET /api/v1/confirmed-guest`, held in `EventHome` state as `isConfirmedGuest`. |
| Event-day sign-in | `api/app/attendance` (`Attendance`, `Checkin`) | Event-level check-in by registration volunteers. Not per session; this feature doesn't touch it. |
| Sidebar | `webapp/src/components/EventNav.js` | "Event App" section (~L137) shown when `isConfirmedGuest`; role sections like "Programme" (~L116) gated by `isProgrammeEditor`. |
| Event-app routes | `webapp/src/pages/eventHome/EventHome.js` ~L922 onwards | `/<event>/event-app/programme`, `/event-app/announcements`, ... Routes aren't role-guarded; the API enforces access. Home `QuickTile`s at ~L299. |
| Event payload | `api/app/events/api.py` `event_info()` ~L149 | Flags like `is_registration_open`, `timezone`, `languages` that the frontend reads from `GET /api/v1/event-by-key`. |
| Email types | `api/app/email_template/registry.py` (`Group`, `EmailType`), `views.py`, `defaults/<key>.<lang>.md` | A new email kind is a registry entry + a context `View` + en/fr default files; no migration. `views.py` field types: STRING, NUMBER, BOOLEAN, DATE, URL, MARKDOWN (no time type). |
| Email template editing | `api/app/email_template/api.py` `_with_event_scope` (~L483) wraps every event-level endpoint (types, template, revisions, preview, test send, translate, layout) in `event_admin_required_from_path`. Frontend `webapp/src/pages/emailTemplates/` (`EmailTemplatesAdmin.js` with hard-coded `GROUP_ORDER`/`GROUP_LABELS`, `EmailTemplateEditor`), routes `/<event>/emailTemplates` and `/<event>/emailTemplates/edit/:key` in `EventHome.js` ~L650. | Only event admins can edit event templates today. |
| Sending | `api/app/email_template/service.py` `queue_email`, `queue_emails` | `queue_emails(key, [(user, context, idempotency_key)], event=, source=)` renders per recipient in their language and bulk-inserts outbox rows. The outbox cron delivers them. |
| Bulk custom message | `api/app/announcements/api.py` `_enqueue` | Announcements reach checked-in or guest-list audiences, not arbitrary lists. `admin-message` (`MessageView`: `subject`, `body`) wraps one organiser-written message. |
| CSV export | `api/app/documents/api.py` `UserEventDataExportAPI` ~L1116 (`send_file` of a `BytesIO`); frontend `documents.service.js` ~L160 (`responseType: 'blob'`, filename from `Content-Disposition`) | The pattern to copy. |
| Time helpers | `api/app/utils/datetime_utils.py` `event_local_datetime`; frontend `eventLocalToUtcIso` used in `ProgrammeEditor.js` ~L539 | Convert between event-local input and stored UTC. |
| Seed | `api/app/utils/seed_agent.py` | `agent-test` has a confirmed guest, an event admin and a no-role user, but no mentorship data and no mentorship-admin account. |

## 3. Design

A new backend module `api/app/mentorship/` (`models.py`, `repository.py`, `api.py`, `emails.py`, `tests/`) and two new frontend pages. It reuses the role system, `is_confirmed_guest`, the email template registry and editor, `queue_emails` and the outbox; it doesn't reuse programme tables.

### Data model

```python
class MentorshipSession(db.Model):
    __tablename__ = 'mentorship_session'
    id = db.Column(db.Integer(), primary_key=True)
    event_id = db.Column(db.Integer(), db.ForeignKey('event.id'), nullable=False, index=True)
    start_time = db.Column(db.DateTime(), nullable=False)               # naive UTC, like programme_session
    end_time = db.Column(db.DateTime(), nullable=False)
    location = db.Column(db.String(200), nullable=True)
    capacity = db.Column(db.Integer(), nullable=False)                  # >= 1
    waitlist_capacity = db.Column(db.Integer(), nullable=False, default=0)   # >= 0; 0 = no waitlist
    registration_closes_at = db.Column(db.DateTime(), nullable=True)    # naive UTC; NULL means start_time
    is_published = db.Column(db.Boolean(), nullable=False, default=False)
    created_at = db.Column(db.DateTime(), nullable=False, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime(), nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    translations = db.relationship('MentorshipSessionTranslation', cascade='all, delete-orphan', lazy='selectin')
    registrations = db.relationship('MentorshipRegistration', cascade='all, delete-orphan', passive_deletes=True)


class MentorshipSessionTranslation(db.Model):
    __tablename__ = 'mentorship_session_translation'
    id = db.Column(db.Integer(), primary_key=True)
    session_id = db.Column(db.Integer(), db.ForeignKey('mentorship_session.id', ondelete='CASCADE'), nullable=False)
    language = db.Column(db.String(2), nullable=False)
    title = db.Column(db.String(300), nullable=False)
    description = db.Column(db.Text(), nullable=True)       # Markdown
    mentor_info = db.Column(db.Text(), nullable=True)       # Markdown: names, bios, links
    __table_args__ = (db.UniqueConstraint('session_id', 'language', name='uq_mentorship_session_lang'),)


class MentorshipRegistration(db.Model):
    """A seat (status 'registered') or a waitlist place (status 'waitlisted')."""
    __tablename__ = 'mentorship_registration'
    id = db.Column(db.Integer(), primary_key=True)
    session_id = db.Column(db.Integer(), db.ForeignKey('mentorship_session.id', ondelete='CASCADE'), nullable=False)
    user_id = db.Column(db.Integer(), db.ForeignKey('app_user.id'), nullable=False)
    status = db.Column(db.String(20), nullable=False)        # 'registered' | 'waitlisted'
    created_at = db.Column(db.DateTime(), nullable=False, default=datetime.utcnow)   # waitlist order
    promoted_at = db.Column(db.DateTime(), nullable=True)    # set when moved off the waitlist
    created_by_user_id = db.Column(db.Integer(), db.ForeignKey('app_user.id'), nullable=True)   # set when an admin added it
    attended_at = db.Column(db.DateTime(), nullable=True)
    attended_by_user_id = db.Column(db.Integer(), db.ForeignKey('app_user.id'), nullable=True)
    __table_args__ = (
        db.UniqueConstraint('session_id', 'user_id', name='uq_mentorship_registration'),
        db.Index('ix_mentorship_registration_user', 'user_id'),
        db.Index('ix_mentorship_registration_session_status', 'session_id', 'status', 'created_at'),
    )
```

Cancelling deletes the row, whether it's a seat or a waitlist place; there is no `cancelled` state. A user has at most one row per session. Waitlist order is `(created_at, id)`. A session is **open for registration** when it is published and `now < (registration_closes_at or start_time)`.

### Registration rules

`MentorshipRepository.register(session_id, user_id, by_user_id=None)` runs these checks in order and returns the first failure. `registered` is the number of `registered` rows, `waitlisted` the number of `waitlisted` rows.

| Check | Self-registration | Added by a mentorship admin |
| --- | --- | --- |
| User is a confirmed guest of the event | `403 NOT_A_GUEST` | `400 MENTORSHIP_NOT_A_GUEST` |
| Session published | `404 MENTORSHIP_SESSION_NOT_FOUND` | not checked |
| Registration open (before the deadline) | `409 MENTORSHIP_REGISTRATION_CLOSED` | not checked |
| Already has a row for this session | `200`, no change, returns the current status | waitlisted → promoted to `registered` (an admin choosing someone off the waitlist); registered → `200`, no change |
| No overlap with another session the user is registered **or waitlisted** for | `409 MENTORSHIP_TIME_CLASH` (message names the other session) | not checked |
| `registered < capacity` | → `registered` | → `registered` always; the response carries `over_capacity: true` when it puts the session over |
| else `waitlisted < waitlist_capacity` | → `waitlisted` | (not reached) |
| else | `409 MENTORSHIP_SESSION_FULL` | (not reached) |

New rows are always added at the back of the waitlist. A seat isn't offered to a newcomer while anyone is waitlisted: `registered < capacity` with a non-empty waitlist only happens briefly inside the promotion transaction, so the rule above never jumps the queue.

**Promotion.** `MentorshipRepository.fill_from_waitlist(session_id)` moves the earliest waitlisted rows to `registered` (setting `promoted_at`) while `registered < capacity`, and returns the promoted rows so the caller emails them. It runs, in the same transaction, after:

- an attendee cancels a seat;
- an admin removes a registration;
- an admin raises `capacity`.

It doesn't run once the session has started; the waitlist then stays as it is. It ignores the registration deadline, since waitlisted people already joined before it. Promotion doesn't re-check time clashes: the clash rule includes waitlist places, so a promoted row can't clash with another row the user holds.

Lowering `capacity` below the current count removes nobody; the admin list shows it as over capacity, and nobody is promoted until it's back under. Lowering `waitlist_capacity` below the current waitlist removes nobody either; new people can't join until it's under.

**Concurrency.** Registration, cancellation, removal and capacity edits all first lock the session row with `SELECT ... FOR UPDATE` (`db.session.query(MentorshipSession).filter_by(id=...).with_for_update().one()`), then count, insert or delete, and promote, in one transaction. Two people taking the last seat or the last waitlist place are serialised; the second sees the updated count. SQLite ignores `FOR UPDATE`, so tests cover the rules, not the lock. The unique constraint covers a double click; the `IntegrityError` is treated as "already registered", as favourites do. The clash check isn't locked across sessions; one person racing themselves into two overlapping sessions could hold both, which is acceptable.

Cancelling (`DELETE`) is allowed by the attendee until the session's `start_time`, even after the registration deadline, so a seat can still be freed. After the start it returns `409 MENTORSHIP_SESSION_STARTED`. Mentorship admins can remove a registration at any time.

### API

All routes are `@auth_required` and registered in `api/app/routes.py` under a `# Mentorship routes` block. "Admin" below means `AppUser.is_mentorship_admin(event_id)`; everything else returns `errors.FORBIDDEN`. Times are emitted as `isoformat() + 'Z'` and accepted as ISO strings in UTC, as the programme API does.

**Attendee endpoints** (confirmed guests; mentorship admins also pass, so they can preview the attendee view):

| Method & path | Body / query | Response |
| --- | --- | --- |
| `GET /api/v1/mentorship/sessions` | `?event_id=&language=` | `{"sessions": [AttendeeSession]}`. Published sessions only, ordered by `start_time`. Sessions whose end is past are included only if the user has a row for them. |
| `PUT /api/v1/mentorship/sessions/<id>/registration` | none | `201 {"session_id": 7, "status": "registered" \| "waitlisted", "waitlist_position": 2 \| null}` (200 if they already had a row). Errors as in the table above. Queues `mentorship-registration-confirmed` or `mentorship-waitlist-joined` on 201. |
| `DELETE /api/v1/mentorship/sessions/<id>/registration` | none | `200 {"session_id": 7, "status": null}`. Idempotent. Promotes from the waitlist and queues `mentorship-waitlist-promoted` to whoever moved up. |

```json
// AttendeeSession
{
  "id": 7, "title": "Careers in ML research", "description": "...", "mentor_info": "...",
  "start_time": "2027-02-21T12:00:00Z", "end_time": "2027-02-21T13:00:00Z",
  "location": "Room 3", "capacity": 10, "seats_left": 0,
  "waitlist_capacity": 5, "waitlist_places_left": 3,
  "registration_closes_at": "2027-02-21T12:00:00Z",
  "is_open": true,
  "my_status": null,            // null | "registered" | "waitlisted"
  "my_waitlist_position": null  // 1-based, when waitlisted
}
```

Text fields are picked in the requested language, falling back to the event's first language, then any translation (the same fallback as `_serialize_session`). Registrant identities are never in the attendee payload.

**Admin endpoints:**

| Method & path | Body / query | Response |
| --- | --- | --- |
| `GET /api/v1/mentorship/admin/sessions` | `?event_id=` | `{"sessions": [AdminSession]}`. All sessions, including unpublished. `AdminSession` = `AttendeeSession` fields minus `my_*`, plus `is_published`, `registered_count`, `waitlisted_count`, `attended_count`, and `translations: {"en": {title, description, mentor_info}, ...}`. |
| `POST /api/v1/mentorship/admin/sessions` | `{event_id, start_time, end_time, location, capacity, waitlist_capacity, registration_closes_at, is_published, translations}` | `201 AdminSession` |
| `PUT /api/v1/mentorship/admin/sessions/<id>` | same fields (all present) | `200 AdminSession`. Raising `capacity` promotes from the waitlist and emails those promoted. |
| `DELETE /api/v1/mentorship/admin/sessions/<id>` | none | `200 {"deleted": true, "notified": 4}`. Queues `mentorship-session-cancelled` to everyone registered or waitlisted before deleting. |
| `GET /api/v1/mentorship/admin/sessions/<id>/registrations` | | `{"registrations": [{user_id, firstname, lastname, email, status, waitlist_position, registered_at, promoted_at, added_by_admin, attended_at}]}`: registered first (by last name), then the waitlist in order. |
| `POST /api/v1/mentorship/admin/sessions/<id>/registrations` | `{email}` | `201 {registration, over_capacity}`. Finds the user by email in the event's organisation; `404 USER_NOT_FOUND` if none; `400 MENTORSHIP_NOT_A_GUEST` if not a confirmed guest. If they are waitlisted, promotes them. Queues the confirmation email. |
| `DELETE /api/v1/mentorship/admin/sessions/<id>/registrations/<user_id>` | | `200`. No email to the removed person. Promotes from the waitlist and emails those promoted. |
| `PUT /api/v1/mentorship/admin/sessions/<id>/registrations/<user_id>/attendance` | none | `200 {attended_at}`. Sets `attended_at`/`attended_by_user_id`; idempotent (keeps the first timestamp). `404` if not registered; `409` if waitlisted (promote them first). |
| `DELETE .../attendance` | none | `200 {attended_at: null}` |
| `GET /api/v1/mentorship/admin/registrations/export` | `?event_id=&session_id=` (`session_id` optional) | `text/csv` attachment `mentorship_registrations.csv` (or `mentorship_session_<id>.csv`): `session_id, session_title, start (event local), location, firstname, lastname, email, status, waitlist_position, registered_at, attended`. One row per registration or waitlist place. |
| `POST /api/v1/mentorship/admin/messages` | `{event_id, session_ids: [7, 9], subject, body, include_waitlisted: false}` | `201 {"recipients": 23, "queued": 23, "failed": 0}`. `body` is Markdown. Goes to registered people, plus waitlisted ones when `include_waitlisted`. All sessions must belong to the event, else `400`. |

Validation on session create/update: `end_time > start_time` (`errors.SESSION_END_BEFORE_START` is reused), `capacity` an int ≥ 1, `waitlist_capacity` an int ≥ 0, `registration_closes_at` ≤ `start_time` if set, at least one translation with a non-empty title, and only languages in `event.effective_languages`. `is_published` can't be set to `false` while the session has any rows (`409 MENTORSHIP_SESSION_HAS_REGISTRATIONS`); the admin deletes it instead, which notifies people.

`event_info()` in `api/app/events/api.py` gains `'has_mentorship_sessions': <any published session for the event>`, so the frontend can decide whether to show the attendee link without another request.

### Emails

New `Group.MENTORSHIP = 'mentorship'` in `registry.py`, a new `MentorshipSessionView` in `views.py`, and five event-scoped types with en and fr defaults in `api/app/email_template/defaults/`:

| Key | Context | Sent when | Default content |
| --- | --- | --- | --- |
| `mentorship-registration-confirmed` | `session` | An attendee gets a seat by registering, or an admin adds them | "You're registered for {{ session.title }}" + the session details block + "Manage your sessions: {{ session.url }}" |
| `mentorship-waitlist-joined` | `session`, `waitlist` (`position`) | An attendee joins the waitlist | "You're on the waitlist for {{ session.title }}" + position + "We'll email you if a seat frees up." + details |
| `mentorship-waitlist-promoted` | `session` | A waitlisted attendee is moved to a seat automatically | "A seat has opened up: you're now registered for {{ session.title }}" + details + "If you can't come, please cancel so the next person gets your seat: {{ session.url }}" |
| `mentorship-session-cancelled` | `session` | An admin deletes a session that has registrations or a waitlist | "{{ session.title }} has been cancelled" + date/time/location |
| `mentorship-session-message` | `session`, `message` (`MessageView`) | An admin sends a message | Subject `{{ message.subject }}`; body `{{ message.body }}` followed by the session details block |

An admin promoting someone by adding them (the `POST .../registrations` path) sends `mentorship-registration-confirmed`, not the promoted email, since the admin chose them.

```python
class MentorshipSessionView(View):
    fields = {
        'title':       Field(STRING, ..., 'Careers in ML research'),
        'date':        Field(DATE, ..., '2027-02-21'),            # event-local date
        'start_time':  Field(STRING, ..., '14:00'),               # event-local, HH:MM
        'end_time':    Field(STRING, ..., '15:00'),
        'location':    Field(STRING, ..., 'Room 3', nullable=True),
        'mentor_info': Field(MARKDOWN, ..., 'Dr A. Mentor, ...', nullable=True),
        'description': Field(MARKDOWN, ..., '...', nullable=True),
        'url':         Field(URL, ..., 'https://baobab.deeplearningindaba.com/indaba2026/event-app/mentorship'),
    }

class MentorshipWaitlistView(View):
    fields = {'position': Field(NUMBER, ..., 2)}
```

`values(session, ctx)` picks the translation in the recipient's language (`ctx` carries it) and formats times with `event_local_datetime(..., event.timezone)`. This is how "a template that gets populated with details about the session" works: the admin writes only the message, and the template adds each recipient's own session details.

**Mentorship admins write the automatic emails.** They edit the `mentorship` group on the existing Email Templates editor rather than a new editor:

- `EmailType` gains no new field; instead `registry.py` gets `GROUP_EDITORS = {Group.MENTORSHIP: 'is_mentorship_admin'}`, naming an `AppUser` predicate that may edit a group's event-level templates besides event admins.
- `_with_event_scope` in `email_template/api.py` replaces `event_admin_required_from_path` with a check that passes event admins as today, and otherwise passes a user for whom a `GROUP_EDITORS` predicate is true for the event, with the scope restricted to those groups. A restricted scope:
  - lists only those groups' types (`_list_types`, `keys()`);
  - returns `403` for any other key on the type, template, revisions, preview, test-send and translate endpoints;
  - returns `403` on the layout endpoints (the layout is shared by every email, so stays with event admins).
- Frontend: `EmailTemplatesAdmin.js` already renders whatever `email-types` returns; for a mentorship admin who isn't an event admin it hides the layout ("Design") link. The admin page links to `/<event>/emailTemplates?group=mentorship`, and `EmailTemplatesAdmin` scrolls to and expands that group when the parameter is set. The sidebar's "Email Templates" link stays event-admin only; mentorship admins reach it from their page.

This also covers the session message wrapper (`mentorship-session-message`), so mentorship admins control the text around their messages too.

Sending lives in `api/app/mentorship/emails.py` and uses `queue_emails` with `source=('mentorship_session', session.id)` (messages use `('mentorship_message', <uuid>)`). Idempotency keys:

- confirmation: `mentorship-reg:<session_id>:<user_id>:<registration created_at as %Y%m%dT%H%M%S>` (a re-registration after cancelling gets a new email; a double click doesn't);
- waitlist joined: `mentorship-wait:<session_id>:<user_id>:<created_at>`;
- promoted: `mentorship-promo:<session_id>:<user_id>:<created_at>`;
- cancellation: `mentorship-cancel:<session_id>:<user_id>`;
- message: `mentorship-msg:<uuid4 per send>:<session_id>:<user_id>`. A person registered for two of the selected sessions gets one email per session, each with that session's details.

### Permissions

| Action | Who |
| --- | --- |
| Create, edit, publish, delete sessions | Mentorship admin: `mentorship-admin` role, event admin, or site admin |
| List registrants and waitlist, sign in, add or remove registrations, export CSV, send messages | Mentorship admin |
| Edit the `mentorship` email templates | Mentorship admin (and event admins, as for every template) |
| Edit other email templates and the email layout | Event admins only (unchanged) |
| See published sessions, register or join the waitlist, cancel own registration | Confirmed guests (`is_confirmed_guest`); mentorship admins (preview) |
| See anyone else's registration | Mentorship admin only |

`AppUser.is_mentorship_admin(event_id)` = `self._has_admin_role(event_id, 'mentorship-admin') or self.is_event_admin(event_id)`. A mentorship admin who isn't a confirmed guest can open the attendee page, but `register` still requires `is_confirmed_guest` for the registering user, so they can't register themselves unless they are guests.

A user who stops being a confirmed guest keeps their registrations (admins see them and can remove them); the attendee endpoints refuse them.

### Frontend UX

**Attendee page: `/<event>/event-app/mentorship`** — new `webapp/src/pages/eventApp/EventAppMentorship.js`, route in `EventHome.js` beside `event-app/programme`, service `webapp/src/services/mentorship/mentorship.service.js` (axios wrappers returning `{data, error}`, as `programme.service.js`).

- Sidebar: in the "Event App" section of `EventNav.js`, a `t('Mentorship')` link shown when `isConfirmedGuest && event.has_mentorship_sessions`. Home: a `QuickTile` (`fas fa-hands-helping`) under the same condition.
- Header: `t('Mentorship sessions')`.
- Two tabs: `t('Open sessions')` (sessions with `is_open`, plus full ones shown greyed) and `t('My sessions')` (registered and waitlisted, including past ones, sorted by time; waitlisted ones carry a `t('Waitlist: position {{position}}')` badge).
- Session card: title, date and time in the event's timezone (the same formatting as `ProgrammeSchedule`), location, a seats badge (`t('{{count}} seats left')`, `t('Full, {{count}} waitlist places left')`, `t('Full')`, or `t('Registration closed')`), a collapsible "About the mentor(s)" with `mentor_info` rendered as Markdown (the existing Markdown renderer used for announcements), and the description.
- Button: `t('Register')` when seats are left; `t('Join waitlist')` when full with waitlist places left; disabled with a tooltip when full with no waitlist places, closed, or clashing with one of the user's sessions (`t('This clashes with {{title}}.')`, worked out client-side from "My sessions"); `t('Cancel registration')` or `t('Leave waitlist')` when the user has a row, with a confirm dialog. After each action the list is reloaded so counts are fresh. API errors (`SESSION_FULL`, `TIME_CLASH`, ...) show their message in an inline alert above the list. After joining the waitlist an alert says `t('You are number {{position}} on the waitlist. We will email you if a seat frees up.')`.
- Empty states: `t('There are no mentorship sessions open for registration.')`, `t('You have not registered for any mentorship sessions.')`.
- A 403 on load (not a confirmed guest) shows `t('Mentorship sessions are only available to confirmed attendees.')`.

**Admin page: `/<event>/mentorshipAdmin`** — new `webapp/src/pages/mentorshipAdmin/MentorshipAdmin.js` and `MentorshipSessionDetail.js` (`/<event>/mentorshipAdmin/:sessionId`), with `MentorshipSessionForm.js` and `MentorshipMessageModal.js` components. Sidebar: a new `SidebarSection` `t('Mentorship')` with link `t('Mentorship Sessions')`, gated by a new `isMentorshipAdmin(user, event)` in `webapp/src/utils/user.js`.

- List page: `t('New session')` button; `t('Edit automatic emails')` link to `/<event>/emailTemplates?group=mentorship`; a table of sessions with checkbox, title, date/time, location, `registered / capacity` (red when over), `waitlisted / waitlist size`, attended count, published badge, and row actions Edit / Delete (confirm dialog that says how many people will be emailed). Toolbar: `t('Email registrants')` for the checked sessions and `t('Export all (CSV)')`.
- Session form (modal): start date, start time, end time (event-local, converted with `eventLocalToUtcIso` as in `ProgrammeEditor.js`), location, capacity, waitlist size (`t('Waitlist size')`, default 0, hint `t('0 means no waitlist.')`), optional registration deadline, published toggle, and per event language a tab with title, description and mentor information (`webapp/src/components/MarkdownEditor.js`). Hint: `t('Registrants are not notified automatically when you change a session. Use "Email registrants" to tell them.')`
- Detail page: session summary; registrants table (name, email, registered at, "added by admin" marker, "from waitlist" marker when `promoted_at` is set, attended) with per-row `t('Sign in')` / `t('Undo sign-in')` and `t('Remove')`; a waitlist table below it in order (position, name, email, joined at) with per-row `t('Give seat')` (calls the add endpoint, warns if over capacity) and `t('Remove')`; a client-side search box over both; an `t('Add attendee')` field taking an email (shows a warning when it puts the session over capacity); `t('Export CSV')`; `t('Email registrants')`. The sign-in button is large enough to use on a phone at the door.
- Message modal: subject and Markdown body, a `t('Also send to the waitlist')` checkbox, the number of recipients, a note `t('Each email ends with the details of the recipient\'s session.')`, Send. On success it shows `t('{{count}} emails queued.')`.

**Role admin:** add `<option value="mentorship-admin">{t('Mentorship Admin')}</option>` to `EventRoleAdminComponent.js`, and show the translated label in the roles table for this role, as `form-tester` does.

**Email templates:** `EmailTemplatesAdmin.js` gets `'mentorship'` in `GROUP_ORDER` and `mentorship: 'Mentorship'` in `GROUP_LABELS`, reads `?group=`, and hides the layout link when the user isn't an event admin. `EventHome.js` doesn't guard the `emailTemplates` routes, so no route change is needed.

### i18n, accessibility and edge cases

- Every new string goes in `webapp/public/locales/{en,fr}/translation.json`; email defaults in en and fr; error messages in `api/app/utils/errors.py` follow the existing English-only convention.
- Times are always shown in the event's timezone, labelled with it (as the programme does), so an attendee in another timezone isn't misled.
- Buttons have text labels; badges aren't colour-only (they carry text); the confirm dialogs are the existing modal component, which handles focus.
- **Session moved** after people registered: no automatic notice; see the hint on the form. A move can make two of someone's sessions clash; they stay registered for both, and admins can sort it out.
- **Session deleted:** registered and waitlisted people get the cancellation email (queued before the delete, with the session details rendered then).
- **Seat frees up after the session starts:** nobody is promoted.
- **Registration deadline later than start:** rejected by validation.
- **Event with one language:** the form shows a single language tab.

## 4. Decisions

- **Role named `mentorship-admin` ("Mentorship Admin"), with event admins included** (review): it matches every other scoped role (`programme-editor`, `comms-officer`) and needs no server-side role list.
- **A separate `mentorship_session` module, not registration on programme sessions** (review, former open question 1): keeps sessions private to confirmed guests and leaves the programme editor alone. Showing them in the programme can come later as read-only entries.
- **No limit on how many sessions an attendee registers for, only no clashes** (review, former open question 2): the per-event cap and `mentorship_config` table are gone.
- **A waitlist per session, sized by the mentorship admin** (review, former open question 3): `waitlist_capacity` on the session, `0` meaning none.
- **Freed seats go to the waitlist automatically, first come first served, with an email**: the reviewer asked for a waitlist without saying how seats are handed out; automatic promotion is what attendees expect from a waitlist and needs no admin to be watching. Admins can still give a seat to anyone on the waitlist by hand.
- **Waitlist places count for the clash rule**: an attendee can't hold a place on two overlapping sessions, so a promotion can never create a clash and never needs to skip anyone. To swap, they leave one first.
- **No promotion after the session starts**: someone emailed a seat after the start can't use it.
- **No mentor accounts** (review, former open question 4): mentors are text on the session; mentorship admins sign people in.
- **Automatic emails: registration confirmed and session cancelled, plus the two waitlist emails** (review, former open question 5): confirmation and cancellation as recommended; joining and leaving the waitlist need telling, or people won't know they have a seat.
- **No email when an attendee cancels their own registration**: they've just done it on screen; the review asked for confirmation and cancellation emails, read here as a session being cancelled, as in former open question 5.
- **Mentorship admins write the automatic emails on the existing Email Templates editor, limited to the `mentorship` group** (review): it reuses the editor, revisions, preview, test send and translation, rather than building text fields into the session form. Event-level wording with session details filled in covers every session at once.
- **Gate attendees with `is_confirmed_guest`**: it's the established "confirmed attendee" check used by every event-app feature; invited guests count, so mentors who are invited guests can register too.
- **Mentor information as translated Markdown text on the session**: the issue only asks for "information about the mentors".
- **Cancel by deleting the row**: there's no requirement for cancellation history, and it keeps the unique constraint and counts simple.
- **Lock the session row when registering, cancelling or changing capacity**: last-seat races and promotion are where correctness visibly matters to attendees.
- **Registration closes at session start unless a deadline is set**: a sensible default with one optional field for teams that need a cut-off.
- **Attendees can cancel until the session starts**: it frees seats for the waitlist or walk-ins even after registration closes.
- **Admin additions bypass capacity, deadline and clash checks**: walk-ins at the door are exactly the case where the admin needs to override; the UI warns when over capacity.
- **No unpublishing with registrations**: it would leave people registered for a session they can't see; deleting notifies them.
- **One message per send, written in one language, wrapped in a translated template**: a session message is short and written for a known group. The wrapper and session details are still in each recipient's language.
- **Messages go to registered people by default, the waitlist only when ticked**: most messages ("bring your CV") are for people who are coming.
- **Messages and CSV both**: the issue offers either; the CSV costs little and covers sending from outside tools.
- **Per-session sign-in stored on the registration, separate from event check-in**: event check-in (`Checkin`) is about entering the venue and is run by registration volunteers.
- **`has_mentorship_sessions` on the event payload**: avoids an extra request on every event page to decide whether to show one link.

## 5. Open questions

None. The review answered all five earlier questions; the decisions above that aren't marked "(review)" are my reading of the review where it didn't say, and are easy to change:

- automatic promotion from the waitlist (rather than admins choosing who gets a freed seat);
- waitlist places counting for the clash rule;
- no email when an attendee cancels their own registration.

## 6. Implementation plan

### Task 1: Models, migration, role predicate

- **Depends on:** none
- **Files:** `api/app/mentorship/__init__.py`, `api/app/mentorship/models.py`, `api/migrations/versions/<rev>_mentorship_sessions.py`, `api/app/users/models.py`, `api/app/__init__.py` or wherever models are imported for `db.create_all()` (check how `app/programme/models.py` is imported)
- **Change:** Add `MentorshipSession`, `MentorshipSessionTranslation`, `MentorshipRegistration` exactly as in §3 Data model, and a migration creating the three tables (with FK `ON DELETE CASCADE` on registration and translation `session_id`, the unique constraints and the indexes). Set `down_revision` from `flask db heads`. Add `AppUser.is_mentorship_admin(event_id)`.
- **Acceptance criteria:**
  - `flask db upgrade` succeeds on the dev DB and `\d mentorship_registration` shows the unique constraint, `status` column and cascade FK; `flask db downgrade -1` drops the tables.
  - `is_mentorship_admin` is true for the `mentorship-admin` role, event admins and site admins, false for a reviewer.
- **Tests:** `api/app/mentorship/tests/test_models.py`: role predicate cases; deleting a session removes its registrations and translations.

### Task 2: Repository, registration and waitlist rules

- **Depends on:** Task 1
- **Files:** `api/app/mentorship/repository.py`, `api/app/utils/errors.py`
- **Change:** `MentorshipRepository` with: `get_session`, `list_sessions(event_id, published_only)`, `status_counts(session_ids)` (registered, waitlisted, attended per session), `user_registrations(event_id, user_id)` (with waitlist positions), `register(session_id, user_id, by_user_id=None)` implementing the rule table in §3 Registration rules, `cancel(session_id, user_id, by_admin)`, `fill_from_waitlist(session_id)`, `set_capacity(session, capacity, waitlist_capacity)` (promotes when raised), `set_attended`/`clear_attended`, `registrations_with_users(session_id)`. Registration, cancel and capacity changes lock the session row with `with_for_update()`; `IntegrityError` on insert means already registered. `register`, `cancel` and `set_capacity` return a result object (status, `over_capacity`, the list of promoted registrations, or an error tuple) so the API layer can send emails. Add errors to `errors.py`: `MENTORSHIP_SESSION_NOT_FOUND` (404), `MENTORSHIP_REGISTRATION_CLOSED`, `MENTORSHIP_SESSION_FULL`, `MENTORSHIP_TIME_CLASH`, `MENTORSHIP_SESSION_STARTED`, `MENTORSHIP_SESSION_HAS_REGISTRATIONS`, `MENTORSHIP_NOT_REGISTERED` (409), `MENTORSHIP_NOT_A_GUEST` (400).
- **Acceptance criteria:**
  - Every row of the rule table behaves as listed for both self and admin registration.
  - Overlap means `a.start < b.end and b.start < a.end` (touching sessions don't clash), and counts both registered and waitlisted rows.
  - A full session with waitlist places puts the user on the waitlist with the right position; with none left returns `SESSION_FULL`; `waitlist_capacity = 0` never waitlists.
  - Cancelling a seat promotes the earliest waitlisted row and returns it; cancelling a waitlist place promotes nobody; raising capacity by 2 promotes 2 in order; nothing is promoted after `start_time`; lowering capacity removes nobody.
  - Admin adding a waitlisted user promotes them regardless of position; adding over capacity reports `over_capacity`.
  - Cancel after `start_time` fails for self, succeeds for admin.
- **Tests:** `tests/test_repository.py`: one test per rule and per promotion case above, plus idempotent re-register returning the current status.

### Task 3: Admin session API

- **Depends on:** Task 2
- **Files:** `api/app/mentorship/api.py`, `api/app/mentorship/emails.py` (stubs), `api/app/routes.py`, `api/app/events/api.py` (`event_info`)
- **Change:** `MentorshipAdminSessionListAPI` (GET, POST), `MentorshipAdminSessionAPI` (PUT, DELETE), with the validation in §3 API. Create `emails.py` with no-op hooks `notify_registered(registration)`, `notify_waitlisted(registration, position)`, `notify_promoted(registrations)`, `notify_session_cancelled(session)` (returns the number of people it would notify) that Task 5 fills in; PUT calls `notify_promoted` with what `set_capacity` promoted, DELETE calls `notify_session_cancelled`. Add `has_mentorship_sessions` to `event_info()`.
- **Acceptance criteria:**
  - A mentorship admin can create, list (with registered/waitlisted/attended counts and all translations), update and delete; non-admins get 403 on each.
  - Validation errors: end before start, capacity < 1, waitlist size < 0, deadline after start, no titled translation, language not in the event's languages, unpublish with registrations (409).
  - Raising capacity on a session with a waitlist promotes people (visible in the counts).
  - `GET /api/v1/event-by-key` includes `has_mentorship_sessions`, true only once a published session exists.
- **Tests:** `tests/test_admin_api.py` (capture ids in `setUp`, see `.claude/CLAUDE.md` on `DetachedInstanceError`): CRUD happy path; each validation error; capacity raise promotes; 403 for a reviewer, a confirmed guest and a no-role user; `mentorship-admin` role and event admin both allowed.

### Task 4: Attendee and registrant-management API, CSV export

- **Depends on:** Task 3
- **Files:** `api/app/mentorship/api.py`, `api/app/routes.py`
- **Change:** `MentorshipSessionListAPI` (attendee GET), `MentorshipRegistrationAPI` (PUT/DELETE, self), `MentorshipAdminRegistrationListAPI` (GET, POST by email), `MentorshipAdminRegistrationAPI` (DELETE), `MentorshipAttendanceAPI` (PUT/DELETE), `MentorshipExportAPI` (CSV via `send_file`, as `UserEventDataExportAPI`). Call the `emails.py` hooks from Task 3 wherever a seat is given, a waitlist place taken or someone promoted.
- **Acceptance criteria:**
  - Attendee list shows only published sessions, past sessions only when the user has a row, correct `seats_left`, `waitlist_places_left`, `is_open`, `my_status`, `my_waitlist_position`, and no registrant data.
  - Self register returns `registered` or `waitlisted` with a position; cancel promotes the next person; codes as in §3; a non-guest gets 403 on list and register.
  - Admins can list registrants and the waitlist in order, add by email (404 unknown email, 400 non-guest, `over_capacity` flag, promotes a waitlisted user), remove (promotes the next person), sign in and undo (409 for a waitlisted user); non-admins get 403.
  - Export returns `text/csv` with the header row in §3, including waitlisted rows with their position, filtered by `session_id` when given, times in the event's timezone.
- **Tests:** `tests/test_attendee_api.py`, `tests/test_registrations_api.py`: each of the above, including a permission case per endpoint and CSV content parsed with `csv.reader`.

### Task 5: Email types and sending

- **Depends on:** Task 4
- **Files:** `api/app/email_template/registry.py`, `api/app/email_template/views.py`, `api/app/email_template/defaults/mentorship-{registration-confirmed,waitlist-joined,waitlist-promoted,session-cancelled,session-message}.{en,fr}.md`, `api/app/mentorship/emails.py`, `api/app/mentorship/api.py`, `api/app/routes.py`
- **Change:** Add `Group.MENTORSHIP`, `MentorshipSessionView`, `MentorshipWaitlistView`, the five types and their defaults (§3 Emails). Implement the `emails.py` hooks and `send_message(event, sessions, subject, body, include_waitlisted, sender)` with `queue_emails` and the idempotency keys in §3. Add `MentorshipMessageAPI` (`POST /api/v1/mentorship/admin/messages`).
- **Acceptance criteria:**
  - Getting a seat (self or admin) queues one `mentorship-registration-confirmed` row; joining the waitlist queues one `mentorship-waitlist-joined` row with the position; a repeat PUT queues nothing more.
  - A cancellation that promotes someone queues one `mentorship-waitlist-promoted` row for them.
  - Deleting a session with 2 registered and 1 waitlisted queues 3 `mentorship-session-cancelled` rows and returns `notified: 3`.
  - Sending a message to two sessions queues one row per registered person, each rendered with its own session's title and time, plus waitlisted people only with `include_waitlisted`; a session from another event gives 400; non-admin gets 403.
  - `check_email_renders` passes for all five types in en and fr (the existing registry test, if there is one, covers the new types automatically; check `api/app/email_template/tests`).
- **Tests:** `tests/test_emails.py`: the flows above, asserting on `OutboxMessage` rows (recipient, `template_key`, subject contains the session title), French recipient gets French subject, idempotency.

### Task 6: Mentorship admins can edit the mentorship email templates

- **Depends on:** Task 5
- **Files:** `api/app/email_template/registry.py`, `api/app/email_template/api.py`, `api/app/email_template/tests/`
- **Change:** Add `GROUP_EDITORS` and the restricted-scope check in §3 Emails ("Mentorship admins write the automatic emails"). Event admins keep full access unchanged.
- **Acceptance criteria:**
  - A `mentorship-admin` user (not an event admin) gets only the `mentorship` types from `GET /api/v1/events/<id>/email-types`, and can get, save, reset, preview, test-send, translate and view revisions of a `mentorship-*` template.
  - The same user gets 403 on a non-mentorship key (e.g. `registration-confirmed`) on each of those endpoints, and on the layout endpoints.
  - A user with no role gets 403 everywhere; an event admin sees every group including `mentorship`.
- **Tests:** in `api/app/email_template/tests/`: the cases above, plus a send after a mentorship admin's edit using the edited subject.

### Task 7: Seed data for verification

- **Depends on:** Task 6
- **Files:** `api/app/utils/seed_agent.py`, `.claude/skills/verify-feature/SKILL.md` (accounts table)
- **Change:** Add account `mentorship` (`claude-mentorship@baobab.test`) with the `mentorship-admin` role on `agent-test`, and refresh (re-anchor to the event dates on each run) three mentorship sessions on `agent-test`: "Careers in ML research" (published, capacity 10, waitlist 0), "Writing your first paper" (published, capacity 1, waitlist 1), "Draft session" (unpublished). Remove all registrations on these sessions on re-run so scenarios start clean.
- **Acceptance criteria:** Running `flask seed-agent` twice leaves exactly three sessions and no registrations; the new account logs in and has the role.
- **Tests:** If `seed_agent` has tests, extend them; otherwise run it twice against the dev DB and check with `psql`.

### Task 8: Role option, nav, admin pages, email templates link

- **Depends on:** Task 7
- **Files:** `webapp/src/utils/user.js`, `webapp/src/components/EventNav.js`, `webapp/src/pages/eventHome/EventHome.js`, `webapp/src/pages/eventRoleAdmin/components/EventRoleAdminComponent.js`, `webapp/src/pages/mentorshipAdmin/{MentorshipAdmin,MentorshipSessionDetail}.js`, `webapp/src/pages/mentorshipAdmin/components/{MentorshipSessionForm,MentorshipMessageModal}.js`, `webapp/src/services/mentorship/mentorship.service.js`, `webapp/src/pages/emailTemplates/EmailTemplatesAdmin.js`, `webapp/public/locales/{en,fr}/translation.json`
- **Change:** Everything under "Admin page", "Role admin" and "Email templates" in §3 Frontend UX. Copy the look of `ProgrammeEditor.js` and `AnnouncementsAdmin.js` (cards, tables, modals) rather than inventing new styles.
- **Acceptance criteria:** `pnpm run build` passes; no untranslated strings in en or fr.
- **Verification:** scenarios 1, 2, 5, 6, 7, 9, 11.

### Task 9: Attendee page

- **Depends on:** Task 8 (shares the service file)
- **Files:** `webapp/src/pages/eventApp/EventAppMentorship.js`, `webapp/src/pages/eventHome/EventHome.js` (route + `QuickTile`), `webapp/src/components/EventNav.js`, `webapp/src/services/mentorship/mentorship.service.js`, `webapp/public/locales/{en,fr}/translation.json`
- **Change:** Everything under "Attendee page" in §3 Frontend UX.
- **Acceptance criteria:** `pnpm run build` passes; page works at 390×844.
- **Verification:** scenarios 3, 4, 8, 10.

## 7. Verification scenarios

Run after `flask seed-agent` with Task 7's data. Email can only be checked as queued `outbox_message` rows (`template_key`, `recipient`, `subject`); scenarios that mention emails are only partly checked.

Scenarios 4 and 5 need a second confirmed guest: make `claude-user@baobab.test` one by inserting an `invited_guest` row for `agent-test`, and revert it at the end.

| # | Role | Start at | Steps | Expected |
| --- | --- | --- | --- | --- |
| 1 | `event-admin` | `/agent-test/eventRoleAdmin` | Add `claude-user@baobab.test` with role "Mentorship Admin" | Role row shows "Mentorship Admin" (translated label, not the raw key). Logged in as `user`, the sidebar now has "Mentorship" → "Mentorship Sessions". Remove the role afterwards. |
| 2 | `mentorship` | `/agent-test/mentorshipAdmin` | Create "Office hours" (tomorrow 14:00–15:00, Room 3, capacity 2, waitlist 3, published, en and fr titles); edit the location | Session listed with `0 / 2` and `0 / 3`, published; edit persists after reload; times shown in the event timezone. Try end before start, and waitlist −1 → validation errors shown. |
| 3 | `guest` | `/agent-test` | Follow sidebar "Mentorship"; on "Open sessions" register for "Careers in ML research"; open "My sessions"; cancel it | Draft session isn't listed. After registering: button turns to "Cancel registration", seats left drops by 1, one `mentorship-registration-confirmed` outbox row for the guest (email). After cancelling: session gone from "My sessions", seat count restored. |
| 4 | `guest`, `user` (second guest), `mentorship` | `/agent-test/event-app/mentorship` | Guest registers for "Writing your first paper" (capacity 1, waitlist 1). `user` opens the page and clicks "Join waitlist". Guest cancels. | `user` sees "Full, 1 waitlist places left" and gets "number 1 on the waitlist"; one `mentorship-waitlist-joined` row. With the waitlist now full, the guest's view of a fresh copy of the card (log in as `mentorship`, who can preview) shows "Full" with the button disabled, and a forced `PUT` as a non-holder returns 409 `MENTORSHIP_SESSION_FULL`. After the guest cancels, `user`'s "My sessions" shows the session as registered; one `mentorship-waitlist-promoted` row for `user` (email). The admin detail page shows `user` in registrants with the "from waitlist" marker. |
| 5 | `mentorship` | `/agent-test/mentorshipAdmin/<id of Writing…>` | With `user` registered, add `claude-applicant@baobab.test` (not a guest), then the guest | Adding the applicant shows "not a confirmed guest". Adding the guest succeeds with an over-capacity warning, and the list page shows `2 / 1` in red. |
| 6 | `mentorship` | `/agent-test/mentorshipAdmin/<id of Careers…>` | With the guest registered, click "Sign in", reload, click "Undo sign-in"; click "Export CSV" | Attended timestamp shows and persists, then clears. CSV downloads with the header row (including `status`) and the guest's row. |
| 7 | `mentorship` | `/agent-test/mentorshipAdmin` | Tick two sessions with registrants, "Email registrants", subject "Reminder", body with a link, Send | Shows "N emails queued"; `outbox_message` has one `mentorship-session-message` row per registered person, subject "Reminder", body containing that session's title and time (email). |
| 8 | `user` (no roles, not a guest) | `/agent-test/event-app/mentorship` | Open the URL directly; also `PUT /api/v1/mentorship/sessions/<id>/registration` | No "Mentorship" sidebar link; page shows "only available to confirmed attendees"; API returns 403. |
| 9 | `guest` | `/agent-test/mentorshipAdmin`, `/agent-test/emailTemplates/edit/mentorship-registration-confirmed` | Open the URLs directly; also `GET /api/v1/mentorship/admin/sessions?event_id=<id>` | No admin sidebar section; pages show the API error, not session data or the template; APIs return 403. |
| 10 | `guest` | `/agent-test/event-app/mentorship?lng=fr` | Register for "Careers…", then view both tabs; try "Office hours" if it overlaps (create an overlapping session as `mentorship` first) | All labels in French; session titles in French where set. The overlapping session's button is disabled with the clash message. Repeat at 390×844: cards stack and buttons are fully visible. |
| 11 | `mentorship` | `/agent-test/mentorshipAdmin` | Click "Edit automatic emails"; open "Registration confirmed", change the subject, save; go back to the list and try `/agent-test/emailTemplates/edit/registration-confirmed` | Templates page shows only the Mentorship group, with no layout/design link; the edit saves and shows in revisions. The non-mentorship template shows a permission error. Register as the guest afterwards: the outbox row has the edited subject. Revert the template. |
| 12 | `mentorship` | `/agent-test/mentorshipAdmin` | Delete a session that has one registrant and one waitlisted | Confirm dialog says 2 people will be emailed; session disappears; two `mentorship-session-cancelled` outbox rows. |

## 8. Migration and rollout

- One migration creating `mentorship_session`, `mentorship_session_translation` and `mentorship_registration`. No backfill; existing events have no sessions, so `has_mentorship_sessions` is false and nothing new appears to attendees until a mentorship admin publishes a session.
- New email types need no migration (defaults are files in code).
- No new settings, environment variables or cron entries.
