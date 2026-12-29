# Sign-up for programme sessions — Design Doc

2026-12-23 · Drafted by Claude for #1465 · Revised 2026-12-29 to build sign-up into programme sessions, after review

## 1. Summary

Programme sessions (the existing `programme_session`, edited in the Programme Editor and shown in the event-app Programme) can be marked **sign-up required**. Such a session gets an optional capacity, an optional waitlist size and an optional sign-up deadline. Confirmed attendees sign up for it from the Programme page, join the waitlist when it is full, and cancel. Programme editors see who has signed up, sign people in at the session, add and remove people, export a CSV and email the people signed up. A freed seat goes to the first person on the waitlist, who is emailed.

Nothing in this is specific to mentorship. A mentorship session is a programme session with a mentor as its speaker and sign-up turned on. Lunches, sponsor events, ideathon sessions, presentations and pitches are the same thing with different titles. Sessions that run in parallel are already supported by the programme (same start time, different sessions), and attendees choose between them.

**Goals**

- A programme editor can turn on "sign-up required" for any session, with capacity, waitlist size and deadline.
- A confirmed guest (`is_confirmed_guest`) sees on each such session whether sign-up is open, the seats and waitlist places left, signs up or joins the waitlist, sees their own sign-ups and cancels.
- No limit on how many sessions an attendee signs up for, but no two overlapping sessions (including waitlist places).
- Sign-up enforces capacity, waitlist size, the deadline and time clashes, and holds up when two people take the last seat at once.
- A freed seat goes to the first person on the waitlist, who is emailed.
- Programme editors can list sign-ups and the waitlist per session, sign people in (and undo), remove a sign-up, add a confirmed guest directly (a walk-in), download CSV, and email the people signed up with each recipient's own session details filled in.
- Programme editors write the automatic emails on the existing Email Templates editor.

**Non-goals**

- **A dedicated "mentorship" feature, role or page.** See section 2, "Fit with existing features".
- **Mentor accounts.** Mentors are `Speaker` records on the session, as for any other session. They don't log in to see their sign-ups.
- **Hidden sessions.** The programme has no draft state, and this doesn't add one. Sessions with sign-up are as visible as any other session.
- **Favourites and reminders.** Signing up doesn't star the session or schedule push reminders. Both stay as they are.
- **Automatic scheduled reminder emails.** Editors send reminders when they like with the message feature. The outbox supports `scheduled_at`, so scheduling can come later.
- **Per-session email wording.** Automatic emails are written once per event and fill in each session's details.
- **Changing public programme visibility.** The public programme gets one boolean per session and no counts or names.

## 2. Current state

### Fit with existing features

**General need:** an organiser marks some parallel or timed items on the event programme as needing sign-up, and manages who is signed up inside Baobab.

| Candidate | Provides | Lacks |
| --- | --- | --- |
| Programme sessions (`programme_session`, `ProgrammeEditor.js`, `EventAppProgramme.js`) | Times, venue, translated title and description, speakers, session types, tracks, parallel sessions, the page attendees already use, the `programme-editor` role, public and favourite views | Capacity, sign-up, waitlist, attendance per session |
| Programme favourites (`SessionFavourite`) | A per-user, per-session row with a unique constraint, gated by `is_confirmed_guest` | Capacity, status, ordering, admin visibility. A favourite is a private bookmark, not a seat |
| Event registration forms and offers | Capacity-like flows for the event itself | Per-session seats; forms and offers are per event |
| Event-day check-in (`Attendance`, `Checkin`) | Admission to the venue | Per-session attendance |
| Email templates, outbox, announcements | Per-recipient rendering and delivery | Audience "people signed up for session X" |

**Shape: extend.** Sign-up becomes a capability of programme sessions: four columns on `programme_session`, one new table for the sign-ups themselves, and additions to the programme APIs and pages. The earlier draft built a separate `mentorship_session` module. It duplicated the session model (times, translations, venue, speakers) and the programme UI, and hid its sessions from the programme. Extending needs a new table only because no existing table can hold a seat with a status, a position and an attendance time.

**Abstraction check.** The new columns live on `programme_session`, not `event`, so they only appear where a programme exists. They are named for the capability (`signup_required`, `capacity`), not a use case. The new table `programme_session_signup` is justified above. The two new pages (sign-up overview and per-session sign-ups) exist because nothing today lists the people attached to a session.

### What exists

| Layer | Where | Relevant detail |
| --- | --- | --- |
| Programme sessions | `api/app/programme/models.py` `Session` | Times are **naive UTC** `DateTime`; `venue`; translations in `programme_session_translation` (title, description); speakers, session type and track tags as child tables; `sort_order` within a parallel group. No capacity or sign-up. |
| Programme API | `api/app/programme/api.py` `SessionListAPI` (GET list, POST), `SessionAPI` (GET, PUT, DELETE), `PublicProgrammeAPI` | PUT replaces the whole session. Writes need `AppUser.is_programme_editor(event_id)` (`programme-editor` role or event admin). GETs are `@auth_required` with no event check; the public API omits venue and speaker contact details. |
| Favourites | `SessionFavouriteAPI`, `models.py` `SessionFavourite` | The pattern for a unique `(session_id, user_id)` row with `ON DELETE CASCADE`, `IntegrityError` treated as idempotent, gated by `is_confirmed_guest`. |
| Programme editor UI | `webapp/src/pages/eventApp/ProgrammeEditor.js` (~1,165 lines) | Session form with venue, times (event-local, `eventLocalToUtcIso`), type, tracks, speakers, translations. Route `/<event>/programmeEditor` in `EventHome.js` ~L933; sidebar "Programme" section in `EventNav.js` ~L116, gated by `isProgrammeEditor`. |
| Programme attendee UI | `webapp/src/pages/eventApp/EventAppProgramme.js` | Sessions by day with parallel groups, filter chips (session type, "My favourites"), search, session cards with a favourite star. Service `webapp/src/services/eventApp/programme.service.js`. |
| Roles | `api/app/users/models.py` (`is_programme_editor` ~L138), `webapp/src/utils/user.js` | Role names aren't validated server-side. |
| Confirmed attendee | `AttendanceRepository.is_confirmed_guest(event_id, user_id)` | Invited guest not rejected, or accepted offer paid or free. Frontend gets it from `GET /api/v1/confirmed-guest` (`isConfirmedGuest` in `EventHome` state; `EventAppProgramme` already uses it for favourites). |
| Email types | `api/app/email_template/registry.py` (`Group`, `EmailType`), `views.py`, `defaults/<key>.<lang>.md` | A new kind is a registry entry, a context `View` and en/fr default files; no migration. Field types: STRING, NUMBER, BOOLEAN, DATE, URL, MARKDOWN. |
| Email template editing | `api/app/email_template/api.py` `_with_event_scope` (~L483) wraps every event-level endpoint (types, template, revisions, preview, test send, translate, layout) in `event_admin_required_from_path`. Frontend `webapp/src/pages/emailTemplates/` (`GROUP_ORDER`, `GROUP_LABELS`). | Only event admins can edit event templates today. |
| Sending | `api/app/email_template/service.py` `queue_email`, `queue_emails` | `queue_emails(key, [(user, context, idempotency_key)], event=, source=)` renders per recipient in their language and bulk-inserts outbox rows. |
| Bulk custom message | `api/app/announcements/api.py` `_enqueue`; `admin-message` (`MessageView`: `subject`, `body`) | Announcements reach checked-in or guest-list audiences, not arbitrary lists. |
| CSV export | `api/app/documents/api.py` `UserEventDataExportAPI` ~L1116; frontend `documents.service.js` ~L160 | `send_file` of a `BytesIO`; blob download in the browser. |
| Time helpers | `api/app/utils/datetime_utils.py` `event_local_datetime`; frontend `eventLocalToUtcIso` | |
| Seed | `api/app/utils/seed_agent.py` | `agent-test` has an event admin and a confirmed guest, no programme sessions and no `programme-editor` account. |

## 3. Design

No new backend module. Sign-up code goes in `api/app/programme/` (`signup.py` for the rules, `signup_emails.py` for sending, tests in `test_signup*.py`), next to the code it extends.

### Data model

New columns on `programme_session` (all default to "no sign-up", so existing sessions are unchanged):

```python
signup_required = db.Column(db.Boolean(), nullable=False, default=False, server_default=sa.false())
capacity = db.Column(db.Integer(), nullable=True)                     # >= 1; NULL = no limit
waitlist_capacity = db.Column(db.Integer(), nullable=False, default=0, server_default='0')   # >= 0; 0 = no waitlist
signup_closes_at = db.Column(db.DateTime(), nullable=True)            # naive UTC; NULL means start_time
signups = db.relationship('SessionSignup', cascade='all, delete-orphan', passive_deletes=True)
```

`capacity`, `waitlist_capacity` and `signup_closes_at` only matter when `signup_required` is true. The API stores `NULL`/`0` for them when it is false. A `NULL` capacity never fills, so it never has a waitlist.

New table:

```python
class SessionSignup(db.Model):
    """A seat (status 'registered') or a waitlist place (status 'waitlisted')."""
    __tablename__ = 'programme_session_signup'
    id = db.Column(db.Integer(), primary_key=True)
    session_id = db.Column(db.Integer(), db.ForeignKey('programme_session.id', ondelete='CASCADE'), nullable=False)
    user_id = db.Column(db.Integer(), db.ForeignKey('app_user.id'), nullable=False)
    status = db.Column(db.String(20), nullable=False)        # 'registered' | 'waitlisted'
    created_at = db.Column(db.DateTime(), nullable=False, default=datetime.utcnow)   # waitlist order
    promoted_at = db.Column(db.DateTime(), nullable=True)    # set when moved off the waitlist
    created_by_user_id = db.Column(db.Integer(), db.ForeignKey('app_user.id'), nullable=True)   # set when an editor added it
    attended_at = db.Column(db.DateTime(), nullable=True)
    attended_by_user_id = db.Column(db.Integer(), db.ForeignKey('app_user.id'), nullable=True)
    __table_args__ = (
        db.UniqueConstraint('session_id', 'user_id', name='uq_session_signup'),
        db.Index('ix_session_signup_user', 'user_id'),
        db.Index('ix_session_signup_session_status', 'session_id', 'status', 'created_at'),
    )
```

Cancelling deletes the row; there is no `cancelled` state. A user has at most one row per session. Waitlist order is `(created_at, id)`. A session is **open for sign-up** when `signup_required` and `now < (signup_closes_at or start_time)`.

### Sign-up rules

`SessionSignupRepository.sign_up(session_id, user_id, by_user_id=None)` runs these checks in order and returns the first failure. `registered` is the number of `registered` rows, `waitlisted` the number of `waitlisted` rows.

| Check | Self sign-up | Added by a programme editor |
| --- | --- | --- |
| User is a confirmed guest of the event | `403 NOT_A_GUEST` | `400 SIGNUP_NOT_A_GUEST` |
| Session has `signup_required` | `409 SIGNUP_NOT_REQUIRED` | same |
| Sign-up open (before the deadline) | `409 SIGNUP_CLOSED` | not checked |
| Already has a row for this session | `200`, no change, returns the current status | waitlisted → promoted to `registered` (an editor choosing someone off the waitlist); registered → `200`, no change |
| No overlap with another session the user is registered **or waitlisted** for | `409 SIGNUP_TIME_CLASH` (message names the other session) | not checked |
| `capacity` is NULL or `registered < capacity` | → `registered` | → `registered` always; the response carries `over_capacity: true` when it puts the session over |
| else `waitlisted < waitlist_capacity` | → `waitlisted` | (not reached) |
| else | `409 SIGNUP_SESSION_FULL` | (not reached) |

New rows are always added at the back of the waitlist. A seat isn't offered to a newcomer while anyone is waitlisted: `registered < capacity` with a non-empty waitlist only happens briefly inside the promotion transaction.

Overlap means `a.start_time < b.end_time and b.start_time < a.end_time`, so back-to-back sessions don't clash. Only sessions the user has a sign-up row for are compared; overlapping sessions without sign-up are ignored, since attendees can't attend two sessions at once but aren't committed to them.

**Promotion.** `fill_from_waitlist(session_id)` moves the earliest waitlisted rows to `registered` (setting `promoted_at`) while `registered < capacity`, and returns the promoted rows so the caller emails them. It runs, in the same transaction, after:

- an attendee cancels a seat;
- an editor removes a sign-up;
- an editor raises `capacity` (or clears it).

It doesn't run once the session has started; the waitlist then stays as it is. It ignores the deadline, since waitlisted people joined before it. Promotion doesn't re-check clashes: the clash rule includes waitlist places, so a promoted row can't clash with another row the user holds.

Lowering `capacity` below the current count removes nobody; the editor list shows the session as over capacity, and nobody is promoted until it's back under. Lowering `waitlist_capacity` below the current waitlist removes nobody either; new people can't join until it's under.

**Concurrency.** Sign-up, cancellation, removal and capacity edits first lock the session row (`db.session.query(Session).filter_by(id=...).with_for_update().one()`), then count, insert or delete, and promote, in one transaction. Two people taking the last seat are serialised. SQLite ignores `FOR UPDATE`, so tests cover the rules, not the lock. The unique constraint covers a double click; the `IntegrityError` is treated as "already signed up", as favourites do. The clash check isn't locked across sessions; one person racing themselves into two overlapping sessions could hold both, which is acceptable.

Cancelling is allowed for the attendee until the session's `start_time`, even after the deadline, so a seat can still be freed. After the start it returns `409 SIGNUP_SESSION_STARTED`. Editors can remove a sign-up at any time.

**Editing a session.** `PUT /programme/sessions/<id>` accepts the four new fields. Setting `signup_required` to false while the session has any sign-ups is `409 SIGNUP_SESSION_HAS_SIGNUPS`; deleting the session notifies people instead. Changing capacity runs the lock-and-promote path above. Moving a session's time doesn't notify anyone.

### API

Existing programme routes in `api/app/programme/api.py` change as below; the new routes are added to `api/app/routes.py` in the `# Programme routes` block. "Editor" means `AppUser.is_programme_editor(event_id)`; everything else returns `errors.FORBIDDEN`. Times are emitted as `isoformat() + 'Z'` and accepted as ISO strings in UTC, as today.

**Changes to existing endpoints**

| Endpoint | Change |
| --- | --- |
| `GET /api/v1/programme/sessions` and `GET .../sessions/<id>` | `_serialize_session` adds the fields below. Counts are visible to every logged-in user (they are not personal data); `my_*` fields are for the calling user. |
| `POST` / `PUT /api/v1/programme/sessions` | Accept `signup_required`, `capacity`, `waitlist_capacity`, `signup_closes_at`. Validation: `capacity` int ≥ 1 or null; `waitlist_capacity` int ≥ 0 and 0 when `capacity` is null; `signup_closes_at` ≤ `start_time` when set; the fields are ignored (stored as NULL/0) when `signup_required` is false. |
| `DELETE /api/v1/programme/sessions/<id>` | Queues `programme-session-cancelled` to everyone signed up or waitlisted before deleting; the response gains `notified`. |
| `GET /api/v1/public/programme/<event_key>` | Adds `signup_required` only. |

```json
// added to each session in GET /programme/sessions
{
  "signup_required": true,
  "capacity": 10, "seats_left": 0,                // capacity and seats_left are null when there is no limit
  "waitlist_capacity": 5, "waitlist_places_left": 3,
  "signup_closes_at": "2027-02-21T12:00:00Z",
  "signup_open": true,
  "registered_count": 10, "waitlisted_count": 2,
  "my_signup": null,            // null | "registered" | "waitlisted"
  "my_waitlist_position": null  // 1-based, when waitlisted
}
```

Fields are present with `signup_required: false` and nulls on sessions without sign-up. Names of other attendees are never in this payload.

**Attendee endpoints** (confirmed guests; editors also pass so they can preview):

| Method & path | Response |
| --- | --- |
| `PUT /api/v1/programme/sessions/<id>/signup` | `201 {"session_id": 7, "status": "registered" \| "waitlisted", "waitlist_position": 2 \| null}` (200 if they already had a row). Errors as in the rule table. Queues `programme-signup-confirmed` or `programme-signup-waitlisted` on 201. |
| `DELETE /api/v1/programme/sessions/<id>/signup` | `200 {"session_id": 7, "status": null}`. Idempotent. Promotes from the waitlist and queues `programme-signup-promoted` to whoever moved up. |

**Editor endpoints**

| Method & path | Body / query | Response |
| --- | --- | --- |
| `GET /api/v1/programme/sessions/<id>/signups` | | `{"signups": [{user_id, firstname, lastname, email, status, waitlist_position, signed_up_at, promoted_at, added_by_editor, attended_at}]}`: registered first (by last name), then the waitlist in order. |
| `POST /api/v1/programme/sessions/<id>/signups` | `{email}` | `201 {signup, over_capacity}`. Finds the user by email in the event's organisation; `404 USER_NOT_FOUND` if none; `400 SIGNUP_NOT_A_GUEST` if not a confirmed guest. Waitlisted people are promoted. Queues the confirmation email. |
| `DELETE /api/v1/programme/sessions/<id>/signups/<user_id>` | | `200`. No email to the removed person. Promotes from the waitlist and emails those promoted. |
| `PUT /api/v1/programme/sessions/<id>/signups/<user_id>/attendance` | none | `200 {attended_at}`. Idempotent (keeps the first timestamp). `404` if not signed up; `409` if waitlisted. |
| `DELETE .../attendance` | none | `200 {attended_at: null}` |
| `GET /api/v1/programme/signups/export` | `?event_id=&session_id=` (`session_id` optional) | `text/csv` attachment `session_signups.csv` (or `session_signups_<id>.csv`): `session_id, session_title, start (event local), venue, firstname, lastname, email, status, waitlist_position, signed_up_at, attended`. One row per sign-up or waitlist place. |
| `POST /api/v1/programme/signups/messages` | `{event_id, session_ids: [7, 9], subject, body, include_waitlisted: false}` | `201 {"recipients": 23, "queued": 23, "failed": 0}`. `body` is Markdown. All sessions must belong to the event, else `400`. |

`GET /api/v1/programme/sessions` already lists every session an editor needs for the overview page, with counts, so there is no separate overview endpoint.

### Emails

New `Group.PROGRAMME = 'programme'` in `registry.py`, a new `ProgrammeSessionView` in `views.py`, and five event-scoped types with en and fr defaults in `api/app/email_template/defaults/`:

| Key | Context | Sent when | Default content |
| --- | --- | --- | --- |
| `programme-signup-confirmed` | `session` | An attendee gets a seat by signing up, or an editor adds them | "You're signed up for {{ session.title }}" + the session details block + "Manage your sign-ups: {{ session.url }}" |
| `programme-signup-waitlisted` | `session`, `waitlist` (`position`) | An attendee joins the waitlist | "You're on the waitlist for {{ session.title }}" + position + "We'll email you if a seat frees up." + details |
| `programme-signup-promoted` | `session` | A waitlisted attendee is moved to a seat automatically | "A seat has opened up: you're now signed up for {{ session.title }}" + details + "If you can't come, please cancel so the next person gets your seat: {{ session.url }}" |
| `programme-session-cancelled` | `session` | A session with sign-ups or a waitlist is deleted | "{{ session.title }} has been cancelled" + date/time/venue |
| `programme-session-message` | `session`, `message` (`MessageView`) | An editor sends a message | Subject `{{ message.subject }}`; body `{{ message.body }}` followed by the session details block |

An editor promoting someone by adding them sends `programme-signup-confirmed`, not the promoted email.

```python
class ProgrammeSessionView(View):
    fields = {
        'title':       Field(STRING, ..., 'Careers in ML research'),
        'date':        Field(DATE, ..., '2027-02-21'),            # event-local date
        'start_time':  Field(STRING, ..., '14:00'),               # event-local, HH:MM
        'end_time':    Field(STRING, ..., '15:00'),
        'venue':       Field(STRING, ..., 'Room 3', nullable=True),
        'speakers':    Field(STRING, ..., 'Dr A. Mentor', nullable=True),   # names, comma-separated
        'description': Field(MARKDOWN, ..., '...', nullable=True),
        'url':         Field(URL, ..., 'https://baobab.deeplearningindaba.com/indaba2026/event-app/programme?session=7'),
    }

class SignupWaitlistView(View):
    fields = {'position': Field(NUMBER, ..., 2)}
```

`values(session, ctx)` picks the translation in the recipient's language and formats times with `event_local_datetime(..., event.timezone)`. The editor writes only the message; the template adds each recipient's own session details. The URL uses the `?session=` parameter `EventAppProgramme` already reads.

**Programme editors write the automatic emails.** They edit the `programme` group on the existing Email Templates editor:

- `registry.py` gets `GROUP_EDITORS = {Group.PROGRAMME: 'is_programme_editor'}`, naming an `AppUser` predicate that may edit a group's event-level templates besides event admins.
- `_with_event_scope` in `email_template/api.py` passes event admins as today, and otherwise a user for whom a `GROUP_EDITORS` predicate is true, with the scope restricted to those groups. A restricted scope lists only those groups' types, returns `403` for any other key on the type, template, revisions, preview, test-send and translate endpoints, and returns `403` on the layout endpoints (the layout is shared by every email).
- Frontend: `EmailTemplatesAdmin.js` gets `'programme'` in `GROUP_ORDER` and `programme: 'Programme'` in `GROUP_LABELS`, hides the layout ("Design") link for users who aren't event admins, and expands the group named by `?group=`. The sidebar's "Email Templates" link stays event-admin only; editors reach it from the sign-ups page.

Sending lives in `api/app/programme/signup_emails.py` and uses `queue_emails` with `source=('programme_session', session.id)` (messages use `('programme_message', <uuid>)`). Idempotency keys:

- confirmation: `signup:<session_id>:<user_id>:<created_at as %Y%m%dT%H%M%S>` (a new sign-up after cancelling gets a new email; a double click doesn't);
- waitlisted: `signup-wait:<session_id>:<user_id>:<created_at>`;
- promoted: `signup-promo:<session_id>:<user_id>:<created_at>`;
- cancellation: `session-cancel:<session_id>:<user_id>`;
- message: `session-msg:<uuid4 per send>:<session_id>:<user_id>`. A person signed up for two selected sessions gets one email per session.

### Permissions

| Action | Who |
| --- | --- |
| Turn sign-up on or off, set capacity, waitlist and deadline | Programme editor (`programme-editor` role, event admin, or site admin), through the existing session form |
| List sign-ups and waitlist, sign in, add or remove people, export CSV, send messages | Programme editor |
| Edit the `programme` email templates | Programme editor (and event admins, as for every template) |
| Edit other email templates and the layout | Event admins only (unchanged) |
| Sign up, join the waitlist, cancel own sign-up | Confirmed guests (`is_confirmed_guest`) |
| See anyone else's sign-up | Programme editor only |

No new role. Anyone who can run the programme can run its sign-ups. See open question 1.

A user who stops being a confirmed guest keeps their sign-ups (editors see them and can remove them); the attendee endpoints refuse them.

### Frontend UX

**Attendee: Programme page** (`EventAppProgramme.js`, no new route or sidebar link):

- Session cards with `signup_required` get a sign-up block: a badge (`t('{{count}} seats left')`, `t('Full, {{count}} waitlist places left')`, `t('Full')`, `t('Sign-up closed')`, or `t('Sign-up required')` when there is no limit), and a button: `t('Sign up')` when seats are left; `t('Join waitlist')` when full with places left; disabled with a tooltip when full with none, closed, or clashing (`t('This clashes with {{title}}.')`, worked out client-side from the user's sessions); `t('Cancel sign-up')` or `t('Leave waitlist')` when the user has a row, with a confirm dialog. Waitlisted cards carry `t('Waitlist: position {{position}}')`. Buttons show only when `isConfirmedGuest`; other users see the badge.
- A new filter chip `t('My sign-ups')` beside "My favourites" shows the user's registered and waitlisted sessions, including past ones.
- After each action the sessions reload so counts are fresh. API errors (`SIGNUP_SESSION_FULL`, `SIGNUP_TIME_CLASH`, ...) show their message in an inline alert (`role="alert"`), like `favouriteError`. After joining the waitlist: `t('You are number {{position}} on the waitlist. We will email you if a seat frees up.')`.
- Parallel sessions display as they do now; sign-up needs no layout change.

**Editor: session form** (`ProgrammeEditor.js`): a "Sign-up" section with a `t('Sign-up required')` toggle revealing capacity (`t('Leave empty for no limit.')`), `t('Waitlist size')` (hint `t('0 means no waitlist.')`), and optional `t('Sign-up closes')` (event-local, converted with `eventLocalToUtcIso`). Hint: `t('People signed up are not notified automatically when you change a session. Use "Email sign-ups" to tell them.')`. Session rows with sign-up show `registered / capacity` (red when over) and a `t('Sign-ups')` link.

**Editor: new pages**, under the Programme sidebar section (`EventNav.js`, `isProgrammeEditor`) with link `t('Session Sign-ups')`:

- `/<event>/programmeEditor/signups` (`webapp/src/pages/eventApp/SessionSignupsAdmin.js`): table of sessions with sign-up required (checkbox, title, date/time, venue, `registered / capacity`, waitlisted, attended). Toolbar: `t('Email sign-ups')` for the checked sessions, `t('Export all (CSV)')`, `t('Edit automatic emails')` (link to `/<event>/emailTemplates?group=programme`).
- `/<event>/programmeEditor/signups/:sessionId` (`SessionSignupDetail.js`): session summary; a table of people (name, email, signed up at, "added by editor" marker, "from waitlist" marker, attended) with per-row `t('Sign in')` / `t('Undo sign-in')` and `t('Remove')`; the waitlist in order with `t('Give seat')` and `t('Remove')`; a search box; `t('Add attendee')` by email (warns when over capacity); `t('Export CSV')`; `t('Email sign-ups')`. The sign-in button is large enough to use on a phone at the door.
- A shared message modal (`components/SessionMessageModal.js`): subject, Markdown body, `t('Also send to the waitlist')`, recipient count, a note `t("Each email ends with the details of the recipient's session.")`; success shows `t('{{count}} emails queued.')`.
- Service functions go in `programme.service.js`.

### i18n, accessibility and edge cases

- Every new string goes in `webapp/public/locales/{en,fr}/translation.json`; email defaults in en and fr; error messages in `api/app/utils/errors.py` follow the existing English-only convention.
- Times are shown in the event's timezone, labelled with it, as the programme already does.
- Badges carry text, not only colour; confirm dialogs use the existing modal component.
- **Session moved** after people signed up: no automatic notice (see the form hint). A move can make two of someone's sessions clash; they stay signed up for both.
- **Session deleted:** signed-up and waitlisted people get the cancellation email, queued before the delete with the details rendered then.
- **Seat frees up after the session starts:** nobody is promoted.
- **Deadline later than start:** rejected by validation.
- **No capacity (open sign-up):** the session only records who plans to come; no seat counts, no waitlist.

## 4. Decisions

- **Sign-up is a capability of programme sessions, not a mentorship feature** (review): mentorship sessions, lunches, sponsor events, ideathon sessions, presentations and pitches are programme sessions with sign-up on. Replaces the earlier `mentorship_session` module and role.
- **No new role; programme editors manage sign-ups**: they already own the sessions, and splitting "edit the session" from "manage its sign-ups" invites two people editing one thing. See open question 1.
- **Four columns on `programme_session` and one new table**: no existing table can hold a seat with a status, a waitlist position and an attendance time.
- **Mentors are `Speaker`s on the session**: the programme already has speakers with bios and photos, so the earlier `mentor_info` text is gone.
- **No draft state**: the programme has none, and sessions with sign-up behave like every other session. People who want one can add it for all sessions later.
- **`capacity` may be empty (no limit)**: lunches and pitches often need a head count, not a cap.
- **No limit on how many sessions an attendee signs up for, only no clashes** (review). Clashes are checked only against sessions the user holds a sign-up or waitlist place for.
- **A waitlist per session, sized by the editor** (review): `waitlist_capacity`, `0` meaning none.
- **Freed seats go to the waitlist automatically, first come first served, with an email**: the review asked for a waitlist without saying how seats are handed out; automatic promotion needs no editor to be watching. Editors can still give a seat to anyone on the waitlist.
- **Waitlist places count for the clash rule**: a promotion can then never create a clash. To swap, an attendee leaves one first.
- **No promotion after the session starts**: someone emailed a seat after the start can't use it.
- **Programme editors write the automatic emails on the existing editor, limited to the `programme` group** (review, generalised): reuses the editor, revisions, preview, test send and translation. `GROUP_EDITORS` makes the mechanism available to other groups later.
- **Automatic emails: sign-up confirmed, waitlisted, promoted and session cancelled** (review): joining and leaving the waitlist need telling or people won't know they have a seat. No email when an attendee cancels their own sign-up, since they've just done it on screen.
- **Gate attendees with `is_confirmed_guest`**: the established "confirmed attendee" check, as for favourites.
- **Cancel by deleting the row**: no requirement for history; it keeps the unique constraint and counts simple.
- **Lock the session row when signing up, cancelling or changing capacity**: last-seat races and promotion are where correctness visibly matters.
- **Sign-up closes at session start unless a deadline is set**: sensible default with one optional field.
- **Attendees can cancel until the session starts**: frees seats for the waitlist or walk-ins even after sign-up closes.
- **Editor additions bypass capacity, deadline and clash checks**: walk-ins are where the editor needs to override; the UI warns when over capacity.
- **No turning sign-up off while people are signed up**: it would orphan them; deleting the session notifies them.
- **Counts are visible to all logged-in users; names only to editors**: counts drive the "seats left" badge; they identify nobody.
- **Messages: one per send, in one language, wrapped in a translated template; registered people by default, waitlist only when ticked.**
- **Messages and CSV both**: the CSV costs little and covers sending from outside tools.
- **Per-session sign-in stored on the sign-up, separate from event check-in**: event check-in is about entering the venue.
- **Signing up doesn't favourite the session or add reminders**: keeps two features independent; can be joined later.

## 5. Open questions

1. **Who manages sign-ups?** This draft uses the existing `programme-editor` role, so the person running mentorship sign-ups can also edit the whole programme. The earlier draft had a separate Mentorship Admin role, which fitted a single feature but not a general one.
   - **A (recommended):** programme editors only. No new role; one place to manage a session.
   - **B:** also add a narrower role (for example `session-signup-manager`) that can see and manage sign-ups and write the `programme` emails but can't edit sessions. About one extra `AppUser` predicate and role option, plus checks on the sign-up endpoints.
   - **C:** let the organiser grant the role per session. Larger; I'd only do it if you expect many separate session owners.

## 6. Implementation plan

### Task 1: Model, migration, `GROUP_EDITORS` predicate hook

- **Depends on:** none
- **Files:** `api/app/programme/models.py`, `api/migrations/versions/<rev>_programme_session_signup.py`
- **Change:** Add the four columns to `Session` and `SessionSignup` as in §3 Data model. Migration adds the columns (with server defaults so existing rows get `false`/`0`) and the table with FK `ON DELETE CASCADE`, the unique constraint and the indexes. Set `down_revision` from `flask db heads`.
- **Acceptance criteria:** `flask db upgrade` succeeds on the dev DB; existing sessions have `signup_required = false`; `flask db downgrade -1` removes the table and columns; deleting a session removes its sign-ups.
- **Tests:** `api/app/programme/test_signup_models.py`: defaults on a new session; cascade delete.

### Task 2: Sign-up rules and repository

- **Depends on:** Task 1
- **Files:** `api/app/programme/signup.py`, `api/app/utils/errors.py`
- **Change:** `SessionSignupRepository` with `status_counts(session_ids)`, `user_signups(event_id, user_id)` (with waitlist positions), `sign_up`, `cancel(session_id, user_id, by_editor)`, `fill_from_waitlist`, `set_capacity(session, capacity, waitlist_capacity)` (promotes when raised or cleared), `set_attended`/`clear_attended`, `signups_with_users(session_id)`. All state changes lock the session row. Results carry the status, `over_capacity` and the promoted rows so the API layer can send emails. Errors: `SIGNUP_NOT_REQUIRED`, `SIGNUP_CLOSED`, `SIGNUP_SESSION_FULL`, `SIGNUP_TIME_CLASH`, `SIGNUP_SESSION_STARTED`, `SIGNUP_SESSION_HAS_SIGNUPS`, `SIGNUP_NOT_SIGNED_UP` (409), `SIGNUP_NOT_A_GUEST` (400).
- **Acceptance criteria:**
  - Every row of the rule table behaves as listed for self and editor sign-up.
  - Overlap is `a.start < b.end and b.start < a.end`, counting registered and waitlisted rows; sessions without a sign-up row never clash.
  - A full session with waitlist places waitlists in order; with none returns `SIGNUP_SESSION_FULL`; `waitlist_capacity = 0` never waitlists; `capacity = NULL` never fills.
  - Cancelling a seat promotes the earliest waitlisted row; cancelling a waitlist place promotes nobody; raising capacity by 2 promotes 2 in order; clearing capacity promotes everyone; nothing is promoted after `start_time`; lowering capacity removes nobody.
  - Editor adding a waitlisted user promotes them; adding over capacity reports `over_capacity`.
  - Cancel after `start_time` fails for self, succeeds for an editor.
- **Tests:** `test_signup_repository.py`: one test per rule and promotion case, plus idempotent re-sign-up.

### Task 3: Session fields and attendee endpoints

- **Depends on:** Task 2
- **Files:** `api/app/programme/api.py`, `api/app/programme/signup_emails.py` (no-op hooks), `api/app/routes.py`
- **Change:** Accept and validate the four fields in session POST/PUT (§3 API); add the signup fields to `_serialize_session` (including `my_*` for the caller) and `signup_required` to the public serialiser; `PUT`/`DELETE .../signup` (`SessionSignupAPI`); session DELETE calls `notify_session_cancelled`. `signup_emails.py` gets no-op hooks `notify_confirmed`, `notify_waitlisted`, `notify_promoted`, `notify_session_cancelled` (returns how many people it would notify) for Task 5.
- **Acceptance criteria:** as in §3 API for the changed endpoints: validation errors (capacity < 1, waitlist < 0, deadline after start, waitlist with no capacity, turning sign-up off with sign-ups → 409); session payload shows seats, `signup_open`, `my_signup`; self sign-up returns `registered` or `waitlisted` with a position; cancel promotes the next person; a non-guest gets 403 on sign-up; non-editors can't change sign-up fields; sessions without sign-up are unchanged in behaviour.
- **Tests:** `test_signup_api.py` (capture ids in `setUp`; see `.claude/rules/backend.md` on `DetachedInstanceError`): each of the above plus permission cases.

### Task 4: Editor endpoints and CSV export

- **Depends on:** Task 3
- **Files:** `api/app/programme/api.py`, `api/app/routes.py`
- **Change:** `SessionSignupListAPI` (GET, POST by email), `SessionSignupEntryAPI` (DELETE), `SessionAttendanceAPI` (PUT, DELETE), `SignupExportAPI` (CSV via `send_file`, as `UserEventDataExportAPI`). Call the email hooks.
- **Acceptance criteria:** editors list people and the waitlist in order, add by email (404 unknown, 400 non-guest, `over_capacity`, promotes a waitlisted user), remove (promotes the next), sign in and undo (409 for a waitlisted user); non-editors get 403; export returns `text/csv` with the header row in §3, filtered by `session_id` when given, times in the event timezone.
- **Tests:** `test_signup_editor_api.py`: each of the above, with CSV parsed by `csv.reader`.

### Task 5: Email types, sending and messages

- **Depends on:** Task 4
- **Files:** `api/app/email_template/registry.py`, `views.py`, `defaults/programme-{signup-confirmed,signup-waitlisted,signup-promoted,session-cancelled,session-message}.{en,fr}.md`, `api/app/programme/signup_emails.py`, `api/app/programme/api.py`, `api/app/routes.py`
- **Change:** `Group.PROGRAMME`, the views, the five types and defaults (§3 Emails); implement the hooks and `send_message`; add `SignupMessageAPI`.
- **Acceptance criteria:**
  - A seat (self or editor) queues one `programme-signup-confirmed` row; joining the waitlist queues one `programme-signup-waitlisted` row with the position; a repeat PUT queues nothing.
  - A cancellation that promotes someone queues one `programme-signup-promoted` row for them.
  - Deleting a session with 2 registered and 1 waitlisted queues 3 `programme-session-cancelled` rows and returns `notified: 3`.
  - A message to two sessions queues one row per registered person rendered with that session's title and time, plus waitlisted people only with `include_waitlisted`; a session from another event gives 400; non-editor 403.
  - All five types render in en and fr (check how `api/app/email_template/tests` covers the registry).
- **Tests:** `test_signup_emails.py`: the flows above, asserting on `OutboxMessage` rows; a French recipient gets a French subject; idempotency.

### Task 6: Programme editors can edit the `programme` email templates

- **Depends on:** Task 5
- **Files:** `api/app/email_template/registry.py`, `api/app/email_template/api.py`, `api/app/email_template/tests/`
- **Change:** `GROUP_EDITORS` and the restricted-scope check (§3 Emails).
- **Acceptance criteria:** a `programme-editor` user who isn't an event admin gets only the `programme` types and can get, save, reset, preview, test-send, translate and view revisions of a `programme-*` template; gets 403 on any other key and on the layout endpoints; a no-role user gets 403 everywhere; an event admin sees every group.
- **Tests:** the cases above, plus a send using the edited subject.

### Task 7: Seed data

- **Depends on:** Task 6
- **Files:** `api/app/utils/seed_agent.py`, `.claude/skills/verify-feature/SKILL.md` (accounts table)
- **Change:** Add account `programme-editor` (`claude-programme-editor@baobab.test`) with the `programme-editor` role on `agent-test`. Refresh, anchored to the event dates on each run, three programme sessions: "Careers in ML research" (sign-up, capacity 10, waitlist 0), "Writing your first paper" (sign-up, capacity 1, waitlist 1, parallel with the first) and "Opening keynote" (no sign-up). Remove all sign-ups on them on re-run.
- **Acceptance criteria:** running `flask seed-agent` twice leaves exactly these three sessions and no sign-ups; the new account has the role.

### Task 8: Editor UI

- **Depends on:** Task 7
- **Files:** `webapp/src/pages/eventApp/ProgrammeEditor.js`, `SessionSignupsAdmin.js`, `SessionSignupDetail.js`, `components/SessionMessageModal.js`, `webapp/src/pages/eventApp/index.js`, `EventHome.js`, `webapp/src/components/EventNav.js`, `webapp/src/services/eventApp/programme.service.js`, `webapp/src/pages/emailTemplates/EmailTemplatesAdmin.js`, `webapp/public/locales/{en,fr}/translation.json`
- **Change:** "Editor" sections of §3 Frontend UX and the email templates changes. Copy the look of `ProgrammeEditor.js` and `AnnouncementsAdmin.js`.
- **Acceptance criteria:** `pnpm run build` passes; no untranslated strings in en or fr.
- **Verification:** scenarios 1, 2, 5, 6, 7, 9, 11, 12.

### Task 9: Attendee UI

- **Depends on:** Task 8 (shares the service file)
- **Files:** `webapp/src/pages/eventApp/EventAppProgramme.js`, `programme.service.js`, `webapp/public/locales/{en,fr}/translation.json`
- **Change:** "Attendee" section of §3 Frontend UX.
- **Acceptance criteria:** `pnpm run build` passes; page works at 390×844.
- **Verification:** scenarios 3, 4, 8, 10.

## 7. Verification scenarios

Run after `flask seed-agent` with Task 7's data. Email can only be checked as queued `outbox_message` rows (`template_key`, `recipient`, `subject`); scenarios mentioning emails are only partly checked.

Scenarios 4 and 5 need a second confirmed guest: make `claude-user@baobab.test` one by inserting an `invited_guest` row for `agent-test`, and revert it at the end.

| # | Role | Start at | Steps | Expected |
| --- | --- | --- | --- | --- |
| 1 | `programme-editor` | `/agent-test/programmeEditor` | Create "Office hours" (tomorrow 14:00–15:00, Room 3, sign-up required, capacity 2, waitlist 3, en and fr titles); edit the venue. Try capacity 0 and waitlist −1. | Session shows `0 / 2`; edit persists after reload; times in the event timezone. Validation errors shown. Turning sign-up off works while nobody is signed up. |
| 2 | `programme-editor` | `/agent-test/programmeEditor` | Create a session with sign-up on and capacity empty | Saved; attendee view shows "Sign-up required" with no seat count. |
| 3 | `guest` | `/agent-test/event-app/programme` | Sign up for "Careers in ML research"; open "My sign-ups"; cancel | Button turns to "Cancel sign-up", seats left drops by 1, one `programme-signup-confirmed` outbox row (email). After cancelling, the session leaves "My sign-ups" and the seat count is restored. "Opening keynote" has no sign-up controls. |
| 4 | `guest`, `user` (second guest), `programme-editor` | `/agent-test/event-app/programme` | Guest signs up for "Writing your first paper" (capacity 1, waitlist 1). `user` clicks "Join waitlist". Guest cancels. | `user` sees "Full, 1 waitlist places left", then "number 1 on the waitlist"; one `programme-signup-waitlisted` row. With the waitlist full, a third viewer sees "Full" with the button disabled. After the guest cancels, `user`'s "My sign-ups" shows it as signed up; one `programme-signup-promoted` row (email). The detail page shows `user` with the "from waitlist" marker. |
| 5 | `programme-editor` | `/agent-test/programmeEditor/signups/<id of Writing…>` | With `user` signed up, add `claude-applicant@baobab.test` (not a guest), then the guest | Applicant: "not a confirmed guest". Guest: added with an over-capacity warning; the overview shows `2 / 1` in red. |
| 6 | `programme-editor` | `/agent-test/programmeEditor/signups/<id of Careers…>` | With the guest signed up, "Sign in", reload, "Undo sign-in"; "Export CSV" | Attended timestamp shows, persists, then clears. CSV has the header row (including `status`) and the guest's row. |
| 7 | `programme-editor` | `/agent-test/programmeEditor/signups` | Tick two sessions with people, "Email sign-ups", subject "Reminder", body with a link, Send | "N emails queued"; one `programme-session-message` row per signed-up person, subject "Reminder", body containing that session's title and time (email). |
| 8 | `user` (no roles, not a guest) | `/agent-test/event-app/programme` | View the page; `PUT /api/v1/programme/sessions/<id>/signup` | Badges visible, no sign-up buttons; API returns 403. |
| 9 | `guest` | `/agent-test/programmeEditor/signups`, `/agent-test/emailTemplates/edit/programme-signup-confirmed` | Open directly; also `GET /api/v1/programme/sessions/<id>/signups` | No editor sidebar section; pages show the API error, not people or template; API returns 403. |
| 10 | `guest` | `/agent-test/event-app/programme?lng=fr` | Sign up for "Careers…"; then try "Office hours" if it overlaps (create an overlapping one as the editor first). Repeat at 390×844. | Labels in French; titles in French where set; the overlapping session's button is disabled with the clash message; cards stack, buttons fully visible. |
| 11 | `programme-editor` | `/agent-test/programmeEditor/signups` | "Edit automatic emails"; change the subject of "Sign-up confirmed", save; try `/agent-test/emailTemplates/edit/registration-confirmed` | Only the Programme group, no layout link; the edit saves and appears in revisions. The other template shows a permission error. A new guest sign-up uses the edited subject. Revert the template. |
| 12 | `programme-editor` | `/agent-test/programmeEditor` | Delete a session with one signed-up and one waitlisted person; try turning sign-up off on another with a signed-up person | Confirm dialog says 2 people will be emailed; two `programme-session-cancelled` rows. Turning off is refused with a message. |

## 8. Migration and rollout

- One migration: four columns on `programme_session` (server defaults `false`/`0`) and the `programme_session_signup` table. No backfill; existing sessions don't require sign-up, so nothing changes for attendees until an editor turns it on.
- New email types need no migration (defaults are files in code).
- No new settings, environment variables or cron entries.
