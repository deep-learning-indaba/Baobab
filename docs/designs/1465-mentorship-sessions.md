# Mentorship sessions — Design Doc

2026-12-23 · Drafted by Claude for #1465

## 1. Summary

A new **mentorship team** role can create mentorship sessions for an event, each with a date and time, location, mentor details and a maximum number of attendees. Confirmed attendees see the sessions still open in the event app, register for the ones they want (up to a per-event limit), see the ones they're registered for, and cancel. The team sees who is registered for each session, signs people in at the session, exports registrants as CSV, and emails registrants through the platform with a template that fills in the session details.

**Goals**

- An event admin can give someone the `mentorship-team` role in Event Roles. That person, and every event admin, can manage mentorship sessions.
- The team can create, edit, publish and delete sessions. Each session has translated title, description and mentor information, plus start and end time, location and capacity.
- The team sets one per-event cap on how many sessions an attendee may register for.
- A confirmed guest (`is_confirmed_guest`) sees the published sessions, with seats left and whether registration is still open, registers, sees their registrations, and cancels.
- Registration enforces capacity, the per-attendee cap, the registration deadline and time clashes, and holds up when two people take the last seat at the same moment.
- For each session the team can list registrants, sign them in (and undo), remove a registration, add a registration for a confirmed guest (a walk-in), and download registrants as CSV.
- The team can email the registrants of one or more sessions. Each recipient's email includes the details of their own session.
- Attendees get a confirmation email when they register, and an email if a session they're registered for is deleted (open question 5).

**Non-goals**

- **A waitlist.** A full session shows "Full". A seat freed by a cancellation goes to whoever registers next (open question 3).
- **Mentor accounts.** Mentors are described in text on the session. They don't log in to see their registrants (open question 4).
- **Showing mentorship sessions in the programme**, the public programme or the programme favourites and push reminders. They have their own page (open question 1).
- **Automatic scheduled reminder emails.** The team sends reminders when it wants to, with the message feature. The outbox supports `scheduled_at`, so scheduling can come later.
- **Feedback forms.** The team links to an existing form or an external survey in a message. Building feedback collection into sessions isn't asked for.
- **Public access.** Everything is for logged-in confirmed guests and the team only.

## 2. Current state

Nothing in Baobab models capacity, seat limits or per-session registration today. The pieces this builds on:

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
| Email types | `api/app/email_template/registry.py`, `views.py`, `defaults/<key>.<lang>.md` | A new email kind is a registry entry + a context `View` + en/fr default files; no migration. Event admins can override templates on `/<event>/emailTemplates`. `EmailTemplatesAdmin.js` has a hard-coded `GROUP_ORDER`/`GROUP_LABELS`. `views.py` field types: STRING, NUMBER, BOOLEAN, DATE, URL, MARKDOWN (no time type). |
| Sending | `api/app/email_template/service.py` `queue_email`, `queue_emails` | `queue_emails(key, [(user, context, idempotency_key)], event=, source=)` renders per recipient in their language and bulk-inserts outbox rows. The outbox cron delivers them. |
| Bulk custom message | `api/app/announcements/api.py` `_enqueue` | Announcements reach checked-in or guest-list audiences, not arbitrary lists. `admin-message` (`MessageView`: `subject`, `body`) wraps one organiser-written message. |
| CSV export | `api/app/documents/api.py` `UserEventDataExportAPI` ~L1116 (`send_file` of a `BytesIO`); frontend `documents.service.js` ~L160 (`responseType: 'blob'`, filename from `Content-Disposition`) | The pattern to copy. |
| Time helpers | `api/app/utils/datetime_utils.py` `event_local_datetime`; frontend `eventLocalToUtcIso` used in `ProgrammeEditor.js` ~L539 | Convert between event-local input and stored UTC. |
| Seed | `api/app/utils/seed_agent.py` | `agent-test` has a confirmed guest, an event admin and a no-role user, but no mentorship data and no mentorship-team account. |

## 3. Design

A new backend module `api/app/mentorship/` (`models.py`, `repository.py`, `api.py`, `emails.py`, `tests/`) and two new frontend pages. It reuses the role system, `is_confirmed_guest`, the email template registry, `queue_emails` and the outbox; it doesn't reuse programme tables (open question 1).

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
    __tablename__ = 'mentorship_registration'
    id = db.Column(db.Integer(), primary_key=True)
    session_id = db.Column(db.Integer(), db.ForeignKey('mentorship_session.id', ondelete='CASCADE'), nullable=False)
    user_id = db.Column(db.Integer(), db.ForeignKey('app_user.id'), nullable=False)
    created_at = db.Column(db.DateTime(), nullable=False, default=datetime.utcnow)
    created_by_user_id = db.Column(db.Integer(), db.ForeignKey('app_user.id'), nullable=True)   # set when the team added it
    attended_at = db.Column(db.DateTime(), nullable=True)
    attended_by_user_id = db.Column(db.Integer(), db.ForeignKey('app_user.id'), nullable=True)
    __table_args__ = (
        db.UniqueConstraint('session_id', 'user_id', name='uq_mentorship_registration'),
        db.Index('ix_mentorship_registration_user', 'user_id'),
    )


class MentorshipConfig(db.Model):
    """One row per event. No row means no per-attendee limit."""
    __tablename__ = 'mentorship_config'
    id = db.Column(db.Integer(), primary_key=True)
    event_id = db.Column(db.Integer(), db.ForeignKey('event.id'), nullable=False, unique=True)
    max_registrations_per_attendee = db.Column(db.Integer(), nullable=True)   # NULL = unlimited
    updated_at = db.Column(db.DateTime(), nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)
```

Cancelling deletes the registration row; there is no `cancelled` state. A session is **open for registration** when it is published and `now < (registration_closes_at or start_time)`.

### Registration rules

`MentorshipRepository.register(session, user_id, by_team=False)` runs these checks in order and returns the first failure:

| Check | Self-registration | Added by the team |
| --- | --- | --- |
| User is a confirmed guest of the event | `403 NOT_A_GUEST` | `400 MENTORSHIP_NOT_A_GUEST` |
| Session published | `404 MENTORSHIP_SESSION_NOT_FOUND` | not checked |
| Registration open (before the deadline) | `409 MENTORSHIP_REGISTRATION_CLOSED` | not checked |
| Already registered | `200`, no change (idempotent) | `200`, no change |
| Seats left (`count < capacity`) | `409 MENTORSHIP_SESSION_FULL` | not checked; the response carries `over_capacity: true` |
| Under the per-attendee cap | `409 MENTORSHIP_LIMIT_REACHED` | not checked |
| No overlap with another session the user is registered for | `409 MENTORSHIP_TIME_CLASH` (message names the other session) | not checked |

**Concurrency.** The capacity check and insert run in one transaction that first locks the session row with `SELECT ... FOR UPDATE` (`db.session.query(MentorshipSession).filter_by(id=...).with_for_update().one()`). Two people taking the last seat are serialised; the second sees the updated count and gets `SESSION_FULL`. SQLite ignores `FOR UPDATE`, so tests cover the rule, not the lock. The unique constraint covers a double click; the `IntegrityError` is treated as "already registered", as favourites do. The per-attendee cap isn't locked; one person racing themselves across two sessions could exceed it by one, which is acceptable.

Cancelling (`DELETE`) is allowed by the attendee until the session's `start_time`, even after the registration deadline, so a seat can still be freed. After the start it returns `409 MENTORSHIP_SESSION_STARTED`. The team can remove a registration at any time.

### API

All routes are `@auth_required` and registered in `api/app/routes.py` under a `# Mentorship routes` block. "Team" means `AppUser.is_mentorship_team(event_id)`; everything else returns `errors.FORBIDDEN`. Times are emitted as `isoformat() + 'Z'` and accepted as ISO strings in UTC, as the programme API does.

**Attendee endpoints** (confirmed guests; team members also pass, so they can preview the attendee view):

| Method & path | Body / query | Response |
| --- | --- | --- |
| `GET /api/v1/mentorship/sessions` | `?event_id=&language=` | `{"sessions": [AttendeeSession], "max_registrations": 2, "my_registration_count": 1}`. Published sessions only, ordered by `start_time`. Sessions whose end is past are included only if the user is registered for them. |
| `PUT /api/v1/mentorship/sessions/<id>/registration` | none | `201 {"session_id": 7, "registered": true}` (200 if already registered). Errors as in the table above. Queues `mentorship-registration-confirmed` on 201. |
| `DELETE /api/v1/mentorship/sessions/<id>/registration` | none | `200 {"session_id": 7, "registered": false}`. Idempotent. |

```json
// AttendeeSession
{
  "id": 7, "title": "Careers in ML research", "description": "...", "mentor_info": "...",
  "start_time": "2027-02-21T12:00:00Z", "end_time": "2027-02-21T13:00:00Z",
  "location": "Room 3", "capacity": 10, "seats_left": 3,
  "registration_closes_at": "2027-02-21T12:00:00Z",
  "is_open": true, "is_registered": false
}
```

Text fields are picked in the requested language, falling back to the event's first language, then any translation (the same fallback as `_serialize_session`). Registrant identities are never in the attendee payload.

**Team endpoints:**

| Method & path | Body / query | Response |
| --- | --- | --- |
| `GET /api/v1/mentorship/admin/sessions` | `?event_id=` | `{"sessions": [AdminSession], "max_registrations_per_attendee": 2}`. All sessions, including unpublished. `AdminSession` = `AttendeeSession` fields minus `is_registered`, plus `is_published`, `registered_count`, `attended_count`, and `translations: {"en": {title, description, mentor_info}, ...}`. |
| `POST /api/v1/mentorship/admin/sessions` | `{event_id, start_time, end_time, location, capacity, registration_closes_at, is_published, translations}` | `201 AdminSession` |
| `PUT /api/v1/mentorship/admin/sessions/<id>` | same fields (all present) | `200 AdminSession` |
| `DELETE /api/v1/mentorship/admin/sessions/<id>` | none | `200 {"deleted": true, "notified": 4}`. Queues `mentorship-session-cancelled` to each registrant before deleting. |
| `PUT /api/v1/mentorship/admin/config` | `{event_id, max_registrations_per_attendee}` (int ≥ 1 or `null`) | `200 {"max_registrations_per_attendee": 2}`. Upsert. |
| `GET /api/v1/mentorship/admin/sessions/<id>/registrations` | | `{"registrations": [{user_id, firstname, lastname, email, registered_at, added_by_team, attended_at}]}`, ordered by last name. |
| `POST /api/v1/mentorship/admin/sessions/<id>/registrations` | `{email}` | `201 {registration, over_capacity}`. Finds the user by email in the event's organisation; `404 USER_NOT_FOUND` if none; `400 MENTORSHIP_NOT_A_GUEST` if not a confirmed guest. Queues the confirmation email. |
| `DELETE /api/v1/mentorship/admin/sessions/<id>/registrations/<user_id>` | | `200`. No email. |
| `PUT /api/v1/mentorship/admin/sessions/<id>/registrations/<user_id>/attendance` | none | `200 {attended_at}`. Sets `attended_at`/`attended_by_user_id`; idempotent (keeps the first timestamp). `404` if not registered. |
| `DELETE .../attendance` | none | `200 {attended_at: null}` |
| `GET /api/v1/mentorship/admin/registrations/export` | `?event_id=&session_id=` (`session_id` optional) | `text/csv` attachment `mentorship_registrations.csv` (or `mentorship_session_<id>.csv`): `session_id, session_title, start (event local), location, firstname, lastname, email, registered_at, attended`. One row per registration. |
| `POST /api/v1/mentorship/admin/messages` | `{event_id, session_ids: [7, 9], subject, body}` | `201 {"recipients": 23, "queued": 23, "failed": 0}`. `body` is Markdown. All sessions must belong to the event, else `400`. |

Validation on session create/update: `end_time > start_time` (`errors.SESSION_END_BEFORE_START` is reused), `capacity` an int ≥ 1, `registration_closes_at` ≤ `start_time` if set, at least one translation with a non-empty title, and only languages in `event.effective_languages`. `is_published` can't be set to `false` while the session has registrations (`409 MENTORSHIP_SESSION_HAS_REGISTRATIONS`); the team deletes it instead, which notifies people. Lowering `capacity` below the current count is allowed and removes nobody; the admin list shows it as over capacity.

`event_info()` in `api/app/events/api.py` gains `'has_mentorship_sessions': <any published session for the event>`, so the frontend can decide whether to show the attendee link without another request.

### Emails

New `Group.MENTORSHIP = 'mentorship'` in `registry.py`, a new `MentorshipSessionView` in `views.py`, and three event-scoped types with en and fr defaults in `api/app/email_template/defaults/`:

| Key | Context | Sent when | Default content |
| --- | --- | --- | --- |
| `mentorship-registration-confirmed` | `session` | An attendee registers, or the team adds them | "You're registered for {{ session.title }}" + the session details block + "Manage your sessions: {{ session.url }}" |
| `mentorship-session-cancelled` | `session` | The team deletes a session that has registrations | "{{ session.title }} has been cancelled" + date/time/location |
| `mentorship-session-message` | `session`, `message` (`MessageView`) | The team sends a message | Subject `{{ message.subject }}`; body `{{ message.body }}` followed by the session details block |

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
```

`values(session, ctx)` picks the translation in the recipient's language (`ctx` carries it) and formats times with `event_local_datetime(..., event.timezone)`. This is how "a template that gets populated with details about the session" works: the team writes only the message, and the template adds each recipient's own session details. Event admins can change the wrapper and the two automatic emails on the existing Email Templates page. `EmailTemplatesAdmin.js` gets `'mentorship'` in `GROUP_ORDER` and `mentorship: 'Mentorship'` in `GROUP_LABELS`.

Sending lives in `api/app/mentorship/emails.py` and uses `queue_emails` with `source=('mentorship_session', session.id)` (messages use `('mentorship_message', <uuid>)`). Idempotency keys:

- confirmation: `mentorship-reg:<session_id>:<user_id>:<registration created_at as %Y%m%dT%H%M%S>` (a re-registration after cancelling gets a new email; a double click doesn't);
- cancellation: `mentorship-cancel:<session_id>:<user_id>`;
- message: `mentorship-msg:<uuid4 per send>:<session_id>:<user_id>`. A person registered for two of the selected sessions gets one email per session, each with that session's details.

### Permissions

| Action | Who |
| --- | --- |
| Create, edit, publish, delete sessions; set the per-attendee cap | Mentorship team: `mentorship-team` role, event admin, or site admin |
| List registrants, sign in, add or remove registrations, export CSV, send messages | Mentorship team |
| See published sessions, register, cancel own registration | Confirmed guests (`is_confirmed_guest`); mentorship team (preview) |
| See anyone else's registration | Mentorship team only |
| Edit the email templates | Event admins (existing Email Templates permission) |

`AppUser.is_mentorship_team(event_id)` = `self._has_admin_role(event_id, 'mentorship-team') or self.is_event_admin(event_id)`. A team member who isn't a confirmed guest can open the attendee page, but `register` still requires `is_confirmed_guest` for the registering user, so the team can't register themselves unless they are guests.

A user who stops being a confirmed guest keeps their registrations (the team sees them and can remove them); the attendee endpoints refuse them.

### Frontend UX

**Attendee page: `/<event>/event-app/mentorship`** — new `webapp/src/pages/eventApp/EventAppMentorship.js`, route in `EventHome.js` beside `event-app/programme`, service `webapp/src/services/eventApp/mentorship.service.js` (axios wrappers returning `{data, error}`, as `programme.service.js`).

- Sidebar: in the "Event App" section of `EventNav.js`, a `t('Mentorship')` link shown when `isConfirmedGuest && event.has_mentorship_sessions`. Home: a `QuickTile` (`fas fa-hands-helping`) under the same condition.
- Header: `t('Mentorship sessions')`, and when a cap is set a line `t('You have registered for {{count}} of {{max}} sessions.')`.
- Two tabs: `t('Open sessions')` (sessions with `is_open`, plus full ones shown greyed) and `t('My sessions')` (`is_registered`, including past ones, sorted by time).
- Session card: title, date and time in the event's timezone (the same formatting as `ProgrammeSchedule`), location, a seats badge (`t('{{count}} seats left')`, `t('Full')`, or `t('Registration closed')`), a collapsible "About the mentor(s)" with `mentor_info` rendered as Markdown (the existing Markdown renderer used for announcements), and the description.
- Button: `t('Register')`, disabled with a tooltip when full, closed, or the cap is reached (`t('You have reached the maximum number of sessions.')`); `t('Cancel registration')` when registered, with a confirm dialog. After each action the list is reloaded so seat counts are fresh. API errors (`SESSION_FULL`, `TIME_CLASH`, ...) show their message in an inline alert above the list.
- Empty states: `t('There are no mentorship sessions open for registration.')`, `t('You have not registered for any mentorship sessions.')`.
- A 403 on load (not a confirmed guest) shows `t('Mentorship sessions are only available to confirmed attendees.')`.

**Team page: `/<event>/mentorshipAdmin`** — new `webapp/src/pages/mentorshipAdmin/MentorshipAdmin.js` and `MentorshipSessionDetail.js` (`/<event>/mentorshipAdmin/:sessionId`), with `MentorshipSessionForm.js` and `MentorshipMessageModal.js` components. Sidebar: a new `SidebarSection` `t('Mentorship')` with link `t('Mentorship Sessions')`, gated by a new `isMentorshipTeam(user, event)` in `webapp/src/utils/user.js`.

- List page: a settings card with `t('Maximum sessions per attendee')` (number input, empty = no limit, saves on blur); `t('New session')` button; a table of sessions with checkbox, title, date/time, location, `registered / capacity` (red when over), attended count, published badge, and row actions Edit / Delete (confirm dialog that says how many registrants will be emailed). Toolbar: `t('Email registrants')` for the checked sessions and `t('Export all (CSV)')`.
- Session form (modal): start date, start time, end time (event-local, converted with `eventLocalToUtcIso` as in `ProgrammeEditor.js`), location, capacity, optional registration deadline, published toggle, and per event language a tab with title, description and mentor information (`webapp/src/components/MarkdownEditor.js`).
- Detail page: session summary, registrants table (name, email, registered at, "added by team" marker, attended), a client-side search box, per-row `t('Sign in')` / `t('Undo sign-in')` and `t('Remove')`, an `t('Add attendee')` field taking an email (shows a warning when it puts the session over capacity), `t('Export CSV')`, and `t('Email registrants')`. The sign-in button is large enough to use on a phone at the door.
- Message modal: subject and Markdown body, the number of recipients, a note `t('Each email ends with the details of the recipient\'s session.')`, Send. On success it shows `t('{{count}} emails queued.')`.

**Role admin:** add `<option value="mentorship-team">{t('Mentorship Team')}</option>` to `EventRoleAdminComponent.js`, and show the translated label in the roles table for this role, as `form-tester` does.

### i18n, accessibility and edge cases

- Every new string goes in `webapp/public/locales/{en,fr}/translation.json`; email defaults in en and fr; error messages in `api/app/utils/errors.py` follow the existing English-only convention.
- Times are always shown in the event's timezone, labelled with it (as the programme does), so an attendee in another timezone isn't misled.
- Buttons have text labels; badges aren't colour-only (they carry text); the confirm dialogs are the existing modal component, which handles focus.
- **Session moved** after people registered: no automatic notice. The team sends a message, and the edit modal says so in a hint (`t('Registrants are not notified automatically. Use "Email registrants" to tell them.')`).
- **Session deleted:** registrants get the cancellation email (queued before the delete, with the session details rendered then).
- **Registration deadline later than start:** rejected by validation.
- **Cap lowered below what someone already has:** their existing registrations stay; they can't add more until under the cap.
- **Event with one language:** the form shows a single language tab.

## 4. Decisions

- **A new `mentorship-team` role, with event admins included**: it matches every other scoped role (`programme-editor`, `comms-officer`) and needs no server-side role list.
- **Gate attendees with `is_confirmed_guest`**: it's the established "confirmed attendee" check used by every event-app feature; invited guests count, so mentors who are invited guests can register too.
- **Mentor information as translated Markdown text on the session**: the issue only asks for "information about the mentors"; linking `programme_speaker` would tie this to the programme and add an editor for little gain.
- **Cancel by deleting the row**: there's no requirement for cancellation history, and it keeps the unique constraint and counts simple.
- **Lock the session row when registering**: last-seat races are the one place correctness visibly matters to attendees.
- **Reject overlapping registrations for self-registration**: someone can't attend two sessions at once, and it stops one person holding two seats in the same slot. The team can override.
- **Registration closes at session start unless a deadline is set**: a sensible default with one optional field for teams that need a cut-off.
- **Attendees can cancel until the session starts**: it frees seats for walk-ins even after registration closes.
- **Team additions bypass capacity, deadline, cap and clash checks**: walk-ins at the door are exactly the case where the team needs to override; the UI warns when over capacity.
- **No unpublishing with registrations**: it would leave people registered for a session they can't see; deleting notifies them.
- **One message per send, written in one language, wrapped in a translated template**: announcements need per-language bodies because they go to thousands; a session message is short and written by the team for a known group. The wrapper and session details are still in each recipient's language.
- **Messages and CSV both**: the issue offers either; the CSV costs little and covers sending from outside tools.
- **Per-session sign-in stored on the registration, separate from event check-in**: event check-in (`Checkin`) is about entering the venue and is run by registration volunteers.
- **`has_mentorship_sessions` on the event payload**: avoids an extra request on every event page to decide whether to show one link.

## 5. Open questions

1. **Separate module, or registration added to programme sessions?**
   - A: A new `mentorship_session` table and pages, as designed — mentorship stays private to confirmed guests (programme `GET`s and the public programme expose every session), and capacity, sign-in and emails don't complicate the programme editor. Sessions don't appear in the programme or get push reminders.
   - B: Add `capacity`, `registration_required` and a registration table to `programme_session`, and filter mentorship sessions out of the public programme — one schedule for attendees and reuse of speakers and reminders, but every programme endpoint and the editor need registration-aware changes and a privacy filter.
   - Recommendation: A. If attendees should also see their mentorship sessions in the programme, that can be added later as read-only entries.

2. **What does the per-attendee cap count?**
   - A: One number per event: total registrations (as designed).
   - B: Sessions grouped (e.g. by day or by a "round"), with a cap per group — handles "one session per day", but adds a grouping concept to the model and UI.
   - Recommendation: A, unless the mentorship team already runs rounds. The time-clash rule already stops double-booking a slot.

3. **Should full sessions have a waitlist?**
   - A: No waitlist (as designed); freed seats are first come, first served, and the team can add walk-ins over capacity.
   - B: A waitlist with automatic promotion and an email when a seat frees up — needs a status column, ordering, a promotion rule on cancel and capacity edits, and another email type.
   - Recommendation: A for the first version.

4. **Do mentors need their own access?**
   - A: No (as designed); mentors are text on the session, and the mentorship team signs people in.
   - B: Link each session to mentor user accounts, who can see their own registrant list and sign people in for their sessions only.
   - Recommendation: A. B is a contained follow-up (a `mentorship_session_mentor` table and a per-session permission check) if the team wants mentors to run their own sign-in.

5. **Which automatic emails should go out?**
   - A: Registration confirmation and session-cancelled emails (as designed); everything else is sent by the team.
   - B: No automatic emails; the team sends everything.
   - C: A, plus an automatic reminder (e.g. 24 hours before) using the outbox's `scheduled_at`.
   - Recommendation: A. Confirmation is what attendees expect after signing up; C can be added once the team knows what it wants the reminder to say.

## 6. Implementation plan

### Task 1: Models, migration, role predicate

- **Depends on:** none
- **Files:** `api/app/mentorship/__init__.py`, `api/app/mentorship/models.py`, `api/migrations/versions/<rev>_mentorship_sessions.py`, `api/app/users/models.py`, `api/app/__init__.py` or wherever models are imported for `db.create_all()` (check how `app/programme/models.py` is imported)
- **Change:** Add `MentorshipSession`, `MentorshipSessionTranslation`, `MentorshipRegistration`, `MentorshipConfig` exactly as in §3 Data model, and a migration creating the four tables (with FK `ON DELETE CASCADE` on registration and translation `session_id`, the unique constraints and the user index). Set `down_revision` from `flask db heads`. Add `AppUser.is_mentorship_team(event_id)`.
- **Acceptance criteria:**
  - `flask db upgrade` succeeds on the dev DB and `\d mentorship_registration` shows the unique constraint and cascade FK; `flask db downgrade -1` drops the tables.
  - `is_mentorship_team` is true for the `mentorship-team` role, event admins and site admins, false for a reviewer.
- **Tests:** `api/app/mentorship/tests/test_models.py`: role predicate cases; deleting a session removes its registrations and translations.

### Task 2: Repository and registration rules

- **Depends on:** Task 1
- **Files:** `api/app/mentorship/repository.py`, `api/app/utils/errors.py`
- **Change:** `MentorshipRepository` with: `get_session`, `list_sessions(event_id, published_only)`, `registered_counts(session_ids)`, `attended_counts(session_ids)`, `user_registrations(event_id, user_id)`, `register(session_id, user_id, by_user_id=None)` implementing the rule table in §3 Registration rules (row lock with `with_for_update()`, `IntegrityError` as already registered), `cancel(session_id, user_id, by_team)`, `set_attended`/`clear_attended`, `get_config`/`set_max_registrations`, `registrations_with_users(session_id)`. Add the new errors to `errors.py`: `MENTORSHIP_SESSION_NOT_FOUND` (404), `MENTORSHIP_REGISTRATION_CLOSED`, `MENTORSHIP_SESSION_FULL`, `MENTORSHIP_LIMIT_REACHED`, `MENTORSHIP_TIME_CLASH`, `MENTORSHIP_SESSION_STARTED`, `MENTORSHIP_SESSION_HAS_REGISTRATIONS` (409), `MENTORSHIP_NOT_A_GUEST` (400). `register` returns a result object (`created`, `over_capacity`, or an error tuple) rather than committing in the middle of validation.
- **Acceptance criteria:**
  - Every row of the rule table behaves as listed for both self and team registration.
  - Overlap means `a.start < b.end and b.start < a.end` (touching sessions don't clash).
  - Cancel after `start_time` fails for self, succeeds for team.
- **Tests:** `tests/test_repository.py`: one test per rule (non-guest, unpublished, closed by default deadline and by explicit deadline, full, cap reached, cap NULL = unlimited, clash, touching not a clash, idempotent re-register, team bypasses each check and reports over capacity, cancel before/after start).

### Task 3: Team session and config API

- **Depends on:** Task 2
- **Files:** `api/app/mentorship/api.py`, `api/app/routes.py`, `api/app/events/api.py` (`event_info`)
- **Change:** `MentorshipAdminSessionListAPI` (GET, POST), `MentorshipAdminSessionAPI` (PUT, DELETE — the delete calls a `notify_session_cancelled` hook that Task 5 fills in; for now a no-op function in `api/app/mentorship/emails.py` returning 0), `MentorshipConfigAPI` (PUT), with the validation in §3 API. Add `has_mentorship_sessions` to `event_info()`.
- **Acceptance criteria:**
  - Team member can create, list (with counts and all translations), update and delete; non-team users get 403 on each.
  - Validation errors: end before start, capacity < 1, deadline after start, no titled translation, language not in the event's languages, unpublish with registrations (409).
  - `GET /api/v1/event-by-key` includes `has_mentorship_sessions`, true only once a published session exists.
- **Tests:** `tests/test_admin_api.py` (capture ids in `setUp`, see `.claude/CLAUDE.md` on `DetachedInstanceError`): CRUD happy path; each validation error; 403 for a reviewer, a confirmed guest and a no-role user; `mentorship-team` role and event admin both allowed; config upsert and `null`.

### Task 4: Attendee and registrant-management API, CSV export

- **Depends on:** Task 3
- **Files:** `api/app/mentorship/api.py`, `api/app/routes.py`
- **Change:** `MentorshipSessionListAPI` (attendee GET), `MentorshipRegistrationAPI` (PUT/DELETE, self), `MentorshipAdminRegistrationListAPI` (GET, POST by email), `MentorshipAdminRegistrationAPI` (DELETE), `MentorshipAttendanceAPI` (PUT/DELETE), `MentorshipExportAPI` (CSV via `send_file`, as `UserEventDataExportAPI`). Registration calls a `notify_registered(registration)` hook in `emails.py` (no-op until Task 5).
- **Acceptance criteria:**
  - Attendee list shows only published sessions, past sessions only when registered, correct `seats_left`, `is_open`, `is_registered`, `max_registrations`, `my_registration_count`, and no registrant data.
  - Self register/cancel return the codes in §3; a non-guest gets 403 on list and register.
  - Team can list registrants, add by email (404 unknown email, 400 non-guest, `over_capacity` flag), remove, sign in and undo; non-team get 403.
  - Export returns `text/csv` with the header row in §3, filtered by `session_id` when given, times in the event's timezone.
- **Tests:** `tests/test_attendee_api.py`, `tests/test_registrations_api.py`: each of the above, including a permission case per endpoint and CSV content parsed with `csv.reader`.

### Task 5: Email types and sending

- **Depends on:** Task 4
- **Files:** `api/app/email_template/registry.py`, `api/app/email_template/views.py`, `api/app/email_template/defaults/mentorship-{registration-confirmed,session-cancelled,session-message}.{en,fr}.md`, `api/app/mentorship/emails.py`, `api/app/mentorship/api.py`, `api/app/routes.py`
- **Change:** Add `Group.MENTORSHIP`, `MentorshipSessionView`, the three types and their defaults (§3 Emails). Implement `notify_registered`, `notify_session_cancelled` and `send_message(event, sessions, subject, body, sender)` with `queue_emails` and the idempotency keys in §3. Add `MentorshipMessageAPI` (`POST /api/v1/mentorship/admin/messages`).
- **Acceptance criteria:**
  - Registering (self or team) queues one `mentorship-registration-confirmed` outbox row; a repeat PUT queues nothing more.
  - Deleting a session with 3 registrants queues 3 `mentorship-session-cancelled` rows and returns `notified: 3`.
  - Sending a message to two sessions queues one row per registration, each rendered with its own session's title and time; a session from another event gives 400; non-team gets 403.
  - `check_email_renders` passes for all three types in en and fr (the existing registry test, if there is one, covers the new types automatically; check `api/app/email_template/tests`).
  - The types appear in `GET /api/v1/events/<id>/email-types`.
- **Tests:** `tests/test_emails.py`: the three flows, asserting on `OutboxMessage` rows (recipient, `template_key`, subject contains the session title), French recipient gets French subject, idempotency.

### Task 6: Seed data for verification

- **Depends on:** Task 5
- **Files:** `api/app/utils/seed_agent.py`, `.claude/skills/verify-feature/SKILL.md` (accounts table)
- **Change:** Add account `mentorship` (`claude-mentorship@baobab.test`) with the `mentorship-team` role on `agent-test`, and refresh (re-anchor to the event dates on each run) three mentorship sessions on `agent-test`: "Careers in ML research" (published, capacity 10), "Writing your first paper" (published, capacity 1), "Draft session" (unpublished). Set the cap to 2. Remove any registrations of the seeded guest on re-run so scenarios start clean.
- **Acceptance criteria:** Running `flask seed-agent` twice leaves exactly three sessions and no registrations for `claude-guest@baobab.test`; the new account logs in and has the role.
- **Tests:** If `seed_agent` has tests, extend them; otherwise run it twice against the dev DB and check with `psql`.

### Task 7: Role option, nav, and team pages

- **Depends on:** Task 5
- **Files:** `webapp/src/utils/user.js`, `webapp/src/components/EventNav.js`, `webapp/src/pages/eventHome/EventHome.js`, `webapp/src/pages/eventRoleAdmin/components/EventRoleAdminComponent.js`, `webapp/src/pages/mentorshipAdmin/{MentorshipAdmin,MentorshipSessionDetail}.js`, `webapp/src/pages/mentorshipAdmin/components/{MentorshipSessionForm,MentorshipMessageModal}.js`, `webapp/src/services/mentorship/mentorship.service.js`, `webapp/src/pages/emailTemplates/EmailTemplatesAdmin.js`, `webapp/public/locales/{en,fr}/translation.json`
- **Change:** Everything under "Team page" and "Role admin" in §3 Frontend UX, plus the `mentorship` email group label. Copy the look of `ProgrammeEditor.js` and `AnnouncementsAdmin.js` (cards, tables, modals) rather than inventing new styles.
- **Acceptance criteria:** `pnpm run build` passes; no untranslated strings in en or fr.
- **Verification:** scenarios 1, 2, 4, 5, 6, 8.

### Task 8: Attendee page

- **Depends on:** Task 7 (shares the service file)
- **Files:** `webapp/src/pages/eventApp/EventAppMentorship.js`, `webapp/src/pages/eventHome/EventHome.js` (route + `QuickTile`), `webapp/src/components/EventNav.js`, `webapp/src/services/mentorship/mentorship.service.js`, `webapp/public/locales/{en,fr}/translation.json`
- **Change:** Everything under "Attendee page" in §3 Frontend UX.
- **Acceptance criteria:** `pnpm run build` passes; page works at 390×844.
- **Verification:** scenarios 3, 4, 7.

## 7. Verification scenarios

Run after `flask seed-agent` with Task 6's data. Email can only be checked as queued `outbox_message` rows (`template_key`, `recipient`, `subject`).

| # | Role | Start at | Steps | Expected |
| --- | --- | --- | --- | --- |
| 1 | `event-admin` | `/agent-test/eventRoleAdmin` | Add `claude-user@baobab.test` with role "Mentorship Team" | Role row shows "Mentorship Team" (translated label, not the raw key). Logged in as `user`, the sidebar now has "Mentorship" → "Mentorship Sessions". Remove the role afterwards. |
| 2 | `mentorship` | `/agent-test/mentorshipAdmin` | Create "Office hours" (tomorrow 14:00–15:00, Room 3, capacity 2, published, en and fr titles); set "Maximum sessions per attendee" to 2; edit the location | Session listed with `0 / 2`, published; edit persists after reload; times shown in the event timezone. Try end before start → validation error shown. |
| 3 | `guest` | `/agent-test` | Follow sidebar "Mentorship"; on "Open sessions" register for "Careers in ML research"; open "My sessions"; cancel it | Draft session isn't listed. After registering: button turns to "Cancel registration", seats left drops by 1, "1 of 2 sessions" shown, one `mentorship-registration-confirmed` outbox row for the guest. After cancelling: session gone from "My sessions", seat count restored. |
| 4 | `guest`, then `mentorship`, then `user` | `/agent-test/event-app/mentorship` | Setup: make `claude-user@baobab.test` a second confirmed guest by inserting an `invited_guest` row for `agent-test` (revert at the end). Guest registers for "Writing your first paper" (capacity 1). `user` opens the page. As the team, on that session's detail page, add `claude-applicant@baobab.test` (not a guest), then `claude-user@baobab.test` | Guest's registration succeeds. For `user` the session shows "Full" with Register disabled, and a forced API `PUT` returns 409. Adding the applicant shows "not a confirmed guest". Adding `user` succeeds with an over-capacity warning, and the list page shows `2 / 1` in red. |
| 5 | `mentorship` | `/agent-test/mentorshipAdmin/<id of Careers…>` | With the guest registered, click "Sign in", reload, click "Undo sign-in"; click "Export CSV" | Attended timestamp shows and persists, then clears. CSV downloads with the header row and the guest's row. |
| 6 | `mentorship` | `/agent-test/mentorshipAdmin` | Tick two sessions with registrants, "Email registrants", subject "Reminder", body with a link, Send | Shows "N emails queued"; `outbox_message` has one `mentorship-session-message` row per registration, subject "Reminder", body containing that session's title and time. |
| 7 | `user` (no roles, not a guest) | `/agent-test/event-app/mentorship` | Open the URL directly; also `PUT /api/v1/mentorship/sessions/<id>/registration` | No "Mentorship" sidebar link; page shows "only available to confirmed attendees"; API returns 403. |
| 8 | `guest` | `/agent-test/mentorshipAdmin` | Open the URL directly; also `GET /api/v1/mentorship/admin/sessions?event_id=<id>` | No team sidebar section; page shows the API error, not session data; API returns 403. |
| 9 | `guest` | `/agent-test/event-app/mentorship?lng=fr` | View both tabs | All labels in French; session titles in French where set. Repeat at 390×844: cards stack and buttons are fully visible. |
| 10 | `mentorship` | `/agent-test/mentorshipAdmin` | Delete a session that has one registrant | Confirm dialog says 1 registrant will be emailed; session disappears; one `mentorship-session-cancelled` outbox row. |

## 8. Migration and rollout

- One migration creating `mentorship_session`, `mentorship_session_translation`, `mentorship_registration` and `mentorship_config`. No backfill; existing events have no sessions, so `has_mentorship_sessions` is false and nothing new appears to attendees until a team publishes a session.
- New email types need no migration (defaults are files in code).
- No new settings, environment variables or cron entries.
