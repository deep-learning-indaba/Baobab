# Personal schedule — Design Doc

2026-12-03 · Drafted by Claude for #1467

## 1. Summary

Confirmed attendees can add programme sessions to a personal schedule ("My schedule") from the event-app Programme page, and switch the page to show only the sessions they picked. The personal schedule stores references to sessions, not copies, so when a programme editor changes a session's time, venue, title, speakers or deletes it, the personal schedule shows the change straight away. Only the attendee can see their own schedule.

**Goals**

- A confirmed attendee can add and remove any session of the event to and from their schedule with one tap.
- The Programme page has an "All sessions / My schedule" switch; "My schedule" uses the same day chips, filters, search and session cards as the full programme.
- Edits to sessions in the main programme show up in every personal schedule without any extra step; deleted sessions disappear from it.
- A user can only read and change their own schedule.

**Non-goals**

- **Notifying attendees when a session they picked changes or is removed.** Push notifications exist (`PushSubscriptionRepository`), but deciding what counts as a meaningful change and how often to notify is its own feature. See open question 2.
- **Calendar export (.ics) or sync to Google/Outlook calendars.** Useful follow-up; the data model here supports it without change.
- **Personal events that are not programme sessions** (e.g. "lunch with X"). The issue asks for choosing from the programme.
- **Sharing a schedule with other attendees** or showing "friends attending". The issue says "visible only to them".
- **Capacity limits / session sign-up.** Adding a session to a schedule is a bookmark, not a registration; it doesn't reserve a seat.

## 2. Current state

The programme feature already exists; this builds on it.

| Layer | Where | Relevant detail |
| --- | --- | --- |
| Models | `api/app/programme/models.py` | `Session` (`programme_session`: `event_id`, `session_type_id`, `venue`, `start_time`, `end_time` stored UTC, `sort_order`) with `translations`, `session_speakers`, `session_tags` relationships, all `cascade='all, delete-orphan'`. |
| Repository | `api/app/programme/repository.py` | `ProgrammeRepository.list_sessions(event_id)`, `get_session`, `delete_session` (ORM `db.session.delete`, so ORM cascades apply). |
| API | `api/app/programme/api.py`, routes in `api/app/routes.py:194-202` | `SessionListAPI` `GET /api/v1/programme/sessions?event_id=&language=` (any authenticated user); create/update/delete gated by `_is_programme_editor`. `PublicProgrammeAPI` for the unauthenticated public programme. |
| Attendee check | `api/app/attendance/repository.py:257` | `AttendanceRepository.is_confirmed_guest(event_id, user_id)`: invited guest, or offer accepted and (no payment required or paid). Used by connections, profiles and announcements, which return `errors.NOT_A_GUEST` (403) otherwise. |
| Frontend page | `webapp/src/pages/eventApp/EventAppProgramme.js` | Route `/:eventKey/event-app/programme` (`EventHome.js:884`). Loads sessions, types and tracks; client-side day, type, track and search filters; renders `ProgrammeSchedule`. |
| Shared component | `webapp/src/components/ProgrammeSchedule.js` | Groups sessions by start time; parallel sessions scroll horizontally. Accepts a `renderActions(session, ctx)` prop that renders buttons on each `SessionCard` (used by `ProgrammeEditor` for edit/move/delete). |
| Service | `webapp/src/services/eventApp/programme.service.js` | Axios wrappers returning `{ data, error }`. |
| Navigation | `webapp/src/components/EventNav.js:135-145`, `EventHome.js:269-275` | "Event App" sidebar section and home quick tiles, both shown only when `isConfirmedGuest`. |
| Seed | `api/app/utils/seed_agent.py` | `agent-test` event; `guest` account is an `InvitedGuest` (so a confirmed guest); `event-admin` has the `admin` role (so is a programme editor). No sessions are seeded. |

## 3. Design

### Data model

One new join table in `api/app/programme/models.py`:

```python
class SessionSelection(db.Model):
    __tablename__ = 'programme_session_selection'
    id = db.Column(db.Integer(), primary_key=True)
    session_id = db.Column(db.Integer(), db.ForeignKey('programme_session.id', ondelete='CASCADE'), nullable=False)
    user_id = db.Column(db.Integer(), db.ForeignKey('app_user.id', ondelete='CASCADE'), nullable=False)
    created_at = db.Column(db.DateTime(), nullable=False, default=datetime.utcnow)
    __table_args__ = (
        db.UniqueConstraint('session_id', 'user_id', name='uq_session_selection'),
        db.Index('ix_session_selection_user', 'user_id'),
    )

    def __init__(self, session_id, user_id):
        self.session_id = session_id
        self.user_id = user_id
```

and on `Session`:

```python
selections = db.relationship('SessionSelection', cascade='all, delete-orphan', lazy='select')
```

`lazy='select'` (not `selectin`) so listing sessions doesn't load every attendee's selections; it is only loaded when a session is deleted, so the ORM cascade removes the rows. `ondelete='CASCADE'` covers deletes that bypass the ORM.

No `event_id` column: the event is reached through `session.event_id`, so a selection can never point at a session of another event, and moving data stays consistent.

### API

All in `api/app/programme/api.py`, registered in `api/app/routes.py` next to the other programme routes.

```
GET    /api/v1/programme/my-schedule?event_id=<int>
  200  {"session_ids": [12, 15, 31]}
  403  NOT_A_GUEST

POST   /api/v1/programme/my-schedule/<int:session_id>
  201  {"session_id": 12}            # newly added
  200  {"session_id": 12}            # already in the schedule (idempotent)
  404  SESSION_NOT_FOUND
  403  NOT_A_GUEST                   # for the session's event

DELETE /api/v1/programme/my-schedule/<int:session_id>
  200  {"session_id": 12}            # removed, or was not there (idempotent)
  404  SESSION_NOT_FOUND
  403  NOT_A_GUEST
```

- The user is always `g.current_user['id']`; there is no `user_id` parameter, so nobody can read or change another user's schedule.
- `GET` returns ids only. The page already loads the full session list from `GET /programme/sessions`, so the client filters it by these ids; session details are always the live ones, which is what makes main-programme changes appear automatically.
- Resources: `MyScheduleAPI` (GET) and `MyScheduleSessionAPI` (POST, DELETE).
- Repository methods on `ProgrammeRepository`: `list_selected_session_ids(event_id, user_id)` (join to `Session` on `event_id`), `get_selection(session_id, user_id)`, `add_selection(selection)`, `delete_selection(selection)`.
- A concurrent double POST can hit the unique constraint; catch `IntegrityError`, roll back and return 200.

### Permissions

| Who | Read own schedule | Add/remove |
| --- | --- | --- |
| Confirmed guest of the event (`AttendanceRepository.is_confirmed_guest`) | Yes | Yes |
| Event admin / programme editor who is not a confirmed guest | No (403) | No (403) |
| Applicant, other authenticated user | No (403) | No (403) |
| Unauthenticated | 401 (`auth_required`) | 401 |

This matches the rest of the event app (connections, profiles, announcements), whose pages are also only linked for confirmed guests. Open question 1 asks whether staff should be included.

If an attendee stops being a confirmed guest (offer withdrawn), their rows stay but the API refuses access. No cleanup job.

### Frontend UX

All changes are in `EventAppProgramme.js`, `ProgrammeSchedule.js` (only if a prop is needed) and `programme.service.js`.

1. **Loading.** `componentDidMount` adds `programmeService.getMySchedule(event.id)` to the existing `Promise.all`. State gains `selectedIds` (an object `{ [sessionId]: true }`) and `view` (`'all' | 'mine'`). If the call fails (e.g. a non-guest reached the page by URL), the page works as today and the schedule controls are hidden (`scheduleAvailable: false`).
2. **View switch.** A two-option segmented control under the page title: **All sessions** / **My schedule (n)**, where n is the count of selected sessions that still exist. The choice is reflected in the URL as `?view=mine` (read on mount, written with `history.replace`) so the page can be linked and survives a reload.
3. **Add/remove button.** Passed to `ProgrammeSchedule` through the existing `renderActions` prop: a bookmark icon button on every card (`far fa-bookmark` when not selected, `fas fa-bookmark text-primary` when selected), with `aria-pressed` and an `aria-label`/`title` of "Add to my schedule" / "Remove from my schedule". It updates state optimistically and reverts with an error toast/message if the request fails.
4. **My schedule view.** Applies the existing day/type/track/search filters on top of "selected only". Day chips are computed from the selected sessions only, so days with nothing picked don't appear; if the current day has no selected sessions the first day with any is chosen. Removing a session in this view removes its card immediately.
5. **Overlaps.** In My schedule view, a selected session whose time range overlaps another selected session gets a small warning line on its card: "Overlaps with another session in your schedule". Computed client-side from start/end times. Parallel sessions in the same row are the common case; the attendee may still keep both (e.g. to decide later).
6. **Empty state.** My schedule with nothing selected: "Your schedule is empty. Tap the bookmark on a session in All sessions to add it." plus a button that switches to All sessions.
7. **Navigation.** No new route or sidebar entry; the existing Programme link and quick tile lead to the page, and the switch is at the top. (See Decisions.)

Because the cards are built from the live session list, any edit by a programme editor shows up on the next page load; a deleted session simply isn't in the list, so its id in `selectedIds` is ignored (and the count excludes it). There is no live push of changes while the page is open, the same as the main programme today.

### i18n, accessibility and edge cases

New strings (en and fr in `webapp/public/locales/{en,fr}/translation.json`), all wrapped in `t()`:

| Key (en) | fr |
| --- | --- |
| All sessions | Toutes les sessions |
| My schedule | Mon programme |
| Add to my schedule | Ajouter à mon programme |
| Remove from my schedule | Retirer de mon programme |
| Overlaps with another session in your schedule | Chevauche une autre session de votre programme |
| Your schedule is empty. Tap the bookmark on a session in All sessions to add it. | Votre programme est vide. Touchez le signet d'une session dans « Toutes les sessions » pour l'ajouter. |
| Browse all sessions | Parcourir toutes les sessions |
| Could not update your schedule. Please try again. | Impossible de mettre à jour votre programme. Veuillez réessayer. |

Edge cases:

- **Session moved to another day/time:** still selected; appears at its new time. Overlap warnings recompute.
- **Session deleted:** row removed by cascade; disappears from the schedule.
- **Session already finished:** can still be added/removed (harmless; useful for notes after the event).
- **Bookmark button inside a card that opens the detail modal on click:** the button must `stopPropagation` so it doesn't open the modal.
- **Keyboard:** the bookmark is a real `<button>`; the view switch uses buttons with `aria-pressed`.

## 4. Decisions

- **Store references to sessions, not copies**: the issue requires main-programme changes to be reflected automatically; references make that free and avoid sync logic.
- **Bookmark toggle on the existing Programme page, with an All / My schedule switch, instead of a separate page**: reuses all filters, day chips and cards, and keeps picking and viewing in one place on mobile. Easy to split into its own route later.
- **`?view=mine` in the URL**: makes the view linkable (e.g. from a future quick tile) and stable across reloads.
- **No quick tile / sidebar entry for My schedule in this version**: the Programme entry already leads there; adding one is a one-line change if wanted.
- **API returns session ids only**: the page already fetches full sessions, so a second copy of session data would be redundant and could disagree.
- **Path uses session id, no event id in POST/DELETE**: the event is derived from the session, and the guest check uses that event.
- **POST and DELETE are idempotent**: double taps and retries on flaky event Wi-Fi don't produce errors.
- **Overlapping selections are allowed, with a warning**: attendees often shortlist parallel sessions and decide on the day.
- **No limit on the number of selected sessions**: no reason to cap a bookmark list.
- **Rows kept when a user loses guest status**: harmless, restores itself if the status returns, avoids a cleanup hook in the offer code.
- **Private: no admin endpoint to view individuals' schedules**: the issue says "visible only to them". Aggregate counts are open question 3.

## 5. Open questions

1. **Who can have a personal schedule?**
   - A: Confirmed guests only (`is_confirmed_guest`) — consistent with the other event-app features; staff who also attend are usually invited guests anyway.
   - B: Confirmed guests plus anyone with an event role (admin, programme editor, …) — lets organisers and volunteers who aren't registered use it, but those users don't see the Event App navigation today, so it would also need nav changes.
   - Recommendation: A. It matches the issue ("confirmed attendees") and the existing event-app gating.

2. **Should attendees be told when a session in their schedule changes or is cancelled?**
   - A: No notifications in this version (current design). Changes appear silently on next load.
   - B: In-app "Updated" badge on cards changed since the attendee last viewed their schedule — needs a `last_viewed_at` per user/event and comparison with `Session.updated_at`; moderate extra work, no push.
   - C: Push notification to everyone who selected a session when its time, venue or existence changes — biggest value during the event, but needs debouncing (editors make many small edits) and a rule for what counts as a change.
   - Recommendation: A now, with C as a follow-up issue if organisers want it. The data model doesn't change between options.

3. **Should organisers see how many attendees picked each session (for room allocation)?**
   - A: No (current design). Strictly private.
   - B: Show an aggregate count per session in the Programme Editor to programme editors only, never individual names — a small extra query and a badge on editor cards.
   - Recommendation: B is cheap and useful for room planning, but it changes what attendees' data is used for, so it should be an explicit decision. If yes, it becomes one extra task (backend count in the editor's session list + editor badge), and the UI should say "Organisers see anonymous totals".

## 6. Implementation plan

### Task 1: Session selection model, migration and API

- **Depends on:** none
- **Files:** `api/app/programme/models.py`, `api/app/programme/repository.py`, `api/app/programme/api.py`, `api/app/routes.py`, `api/migrations/versions/<rev>_programme_session_selection.py`, `api/app/programme/tests.py` (or a new `api/app/programme/test_my_schedule.py` if that reads better)
- **Change:**
  - Add the `SessionSelection` model and the `Session.selections` relationship exactly as in "Data model" above.
  - Add a migration creating `programme_session_selection` with the FKs (`ondelete='CASCADE'`), unique constraint `uq_session_selection` and index `ix_session_selection_user`. Set `down_revision` to the output of `flask db heads`; copy the file format from an existing migration.
  - Add repository methods `list_selected_session_ids(event_id, user_id)`, `get_selection(session_id, user_id)`, `add_selection(selection)`, `delete_selection(selection)`.
  - Add `MyScheduleAPI` (`GET /api/v1/programme/my-schedule?event_id=`) and `MyScheduleSessionAPI` (`POST`/`DELETE /api/v1/programme/my-schedule/<int:session_id>`) with the responses and status codes listed under "API". Gate every method on `AttendanceRepository.is_confirmed_guest(event_id, g.current_user['id'])`, returning `errors.NOT_A_GUEST`; for POST/DELETE the event is `session.event_id`. Catch `IntegrityError` on POST, roll back, return 200.
- **Acceptance criteria:**
  - A confirmed guest can POST a session id, see it in GET, DELETE it, and no longer see it.
  - POST twice returns 201 then 200 and leaves one row; DELETE of an unselected session returns 200.
  - GET only returns sessions of the requested event, and only the caller's selections.
  - Deleting a session through `DELETE /api/v1/programme/sessions/<id>` removes its selections.
  - Non-guests get 403 on all three; unknown session id gives 404.
  - `flask db upgrade` applies the migration on the dev DB (`docker-compose run --rm -w /code/api web flask db upgrade`) and `flask db downgrade` reverts it.
- **Tests:** in the style of `ProgrammeApiTest` (invited guest `guest@test.com` is already set up there; capture ids before requests, see `.claude/CLAUDE.md`):
  - add/list/remove round trip as the invited guest;
  - guest via accepted, no-payment `Offer` also allowed;
  - idempotent POST (201 then 200) and DELETE;
  - selections of user A not visible to user B (both guests);
  - selection of a session in event X not returned for event Y;
  - session update (time change) keeps the selection and GET still returns it;
  - session delete removes selection rows;
  - non-guest (`other@test.com`) gets 403 for GET, POST, DELETE; programme editor who isn't a guest gets 403;
  - 404 for missing session on POST and DELETE.

### Task 2: My schedule on the event-app Programme page

- **Depends on:** Task 1
- **Files:** `webapp/src/services/eventApp/programme.service.js`, `webapp/src/pages/eventApp/EventAppProgramme.js`, `webapp/src/components/ProgrammeSchedule.js` (only if the card needs a small change, e.g. to render a per-card warning line or to stop click propagation from actions), `webapp/public/locales/{en,fr}/translation.json`
- **Change:**
  - Service: `getMySchedule(eventId)`, `addToMySchedule(sessionId)`, `removeFromMySchedule(sessionId)`, same `{ data, error }` shape as the other functions.
  - Page: load selections alongside sessions; add `view` and `selectedIds` state; All sessions / My schedule (n) switch synced to `?view=mine`; bookmark toggle via `renderActions` with optimistic update and error message; My schedule filtering, day chips from selected sessions, overlap warning, empty state — all as described under "Frontend UX". Hide all schedule controls if `getMySchedule` fails.
  - Add the en/fr strings from the i18n table.
- **Acceptance criteria:**
  - `pnpm run build` in `webapp/` succeeds.
  - Bookmarking a card does not open the session detail modal.
  - With the page reloaded, the selection and `?view=mine` persist.
  - No untranslated new strings in fr.
- **Verification:** scenarios 1–6 below.

## 7. Verification scenarios

Setup for all scenarios: run `flask seed-agent`. Seed has no programme sessions, so scenario 1 creates them through the Programme Editor (this also exercises the editor flow used in scenario 4).

| # | Role | Start at | Steps | Expected |
| --- | --- | --- | --- | --- |
| 1 | Event admin (`event-admin`) | `/agent-test/programmeEditor` | Create three sessions on the event's first day: "Session A" 09:00–10:00, "Session B" 09:00–10:00 (parallel), "Session C" 11:00–12:00, and one "Session D" on the second day 09:00–10:00. | Sessions appear in the editor. |
| 2 | Guest (`guest`) | `/agent-test/event-app/programme` | Tap the bookmark on Session A and Session C. Switch to **My schedule**. Reload the page. | Bookmarks show as filled; switch reads "My schedule (2)"; My schedule shows only A and C on day 1, no day-2 chip; after reload, URL has `?view=mine` and the same two sessions show. Tapping the bookmark doesn't open the detail modal. |
| 3 | Guest | My schedule view | Switch to All sessions, bookmark Session B, return to My schedule. | A and B both show a "Overlaps with another session in your schedule" note; C doesn't. |
| 4 | Event admin, then Guest | `/agent-test/programmeEditor` | As admin, move Session C to 14:00–15:00 and rename it "Session C (moved)"; delete Session B. As guest, open My schedule. | Shows Session A (no overlap warning now) and "Session C (moved)" at 14:00; Session B gone; count is 2. |
| 5 | Guest | My schedule view | Remove all bookmarks. | Empty-state message and "Browse all sessions" button, which switches to All sessions. |
| 6 | Applicant (`applicant`, not a confirmed guest) | `/agent-test/event-app/programme` (typed URL) | Load the page. | Full programme shows as today; no bookmark buttons and no All/My schedule switch. A direct `GET /api/v1/programme/my-schedule?event_id=<id>` with the applicant's token returns 403. |
| 7 | Guest, French | `/agent-test/event-app/programme` with language set to French | Look at the switch, bookmark tooltips and empty state. | All new strings are in French. |

None of these depend on email, Google Docs or Stripe.

## 8. Migration and rollout

- One additive migration creating `programme_session_selection`. No backfill; existing events start with empty personal schedules.
- No settings or feature flag: the controls appear for every event that has a programme, only to confirmed guests.
- Deploy order: backend (with migration) before or together with the webapp. A webapp deployed first would hide the controls because `getMySchedule` fails, so the order is not critical.
