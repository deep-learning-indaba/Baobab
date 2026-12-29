# Event hierarchy: calls and awards as sub-events — Design Doc

2026-12-17 · Drafted by Claude for #1474

## 1. Summary

An event admin can make a **call** or **award** a sub-event of a main **event**. For example, the Deep Learning Indaba 2027 calls can sit under "Deep Learning Indaba 2027". On the home page, sub-events are listed inside their main event's card, not as cards of their own. The main event's page lists its sub-events, and each sub-event's page links back to the main event. Sub-events can't have a guest list: invited guests are managed only on the main event.

**Goals**

- A CALL or AWARD can have one parent EVENT in the same organisation. It can be set or cleared on the event details page.
- Home page "Upcoming Opportunities": a main event's upcoming sub-events show as compact rows inside its card. They don't get a card of their own.
- The main event's home page (`/<eventKey>`) lists its upcoming sub-events with their application window and the user's status.
- A sub-event's home page shows a "Part of <main event>" link.
- Invited guests can't be added to a sub-event. The API rejects it, and the "Invited Guests" admin menu item is hidden for sub-events.
- Events without a parent, and organisations that don't use the feature, behave exactly as today.

**Non-goals**

- **Consolidating guests or attendees between a main event and its sub-events.** The issue rules this out for now. An accepted offer on an award still makes that user a confirmed guest *of the award*, as today (see open question 2).
- **Inheriting roles.** An admin or reviewer of the main event gets no rights on its sub-events, and the other way round. Each sub-event keeps its own `event_role` rows, forms, reviews, offers and emails.
- **More than one level, or other types.** Only EVENT can be a parent, and only CALL and AWARD can be children. A sub-event can't have sub-events.
- **Changing "Past Events"**, the featured card, or the statistics sidebar on the home page.
- **Replacing event groups (#1469).** Groups stay as headings; see open question 1.

## 2. Current state

| Layer | Where | Relevant detail |
| --- | --- | --- |
| Model | `api/app/events/models.py` `Event` (L36–91) | No link between events. `event_type` is `EventType` (`EVENT`, `AWARD`, `CALL`, `PROGRAMME`, `JOURNAL`). `event_group_id` is a nullable FK with `ondelete='SET NULL'` and an index: the pattern to copy. |
| Model | `events/models.py` `EventGroup` (L408) | Organisation-level display headings for the home page, from #1469 (`docs/designs/1469-event-groups.md`). |
| Event CRUD API | `api/app/events/api.py` `EventAPI` (L387–620) | `POST` needs `is_admin`; `PUT` needs `is_event_admin(event.id)`. `_resolve_event_group` (L91) reads `event_group_id` straight from `request.get_json()`, so an absent key leaves it unchanged and `null` clears it. `event_fields` (L203) is the admin GET shape. |
| List API | `events/api.py` `EventsAPI.get` (L622) | `GET /api/v1/events?language=` returns `event_info(...)` (L146) for `get_upcoming_for_organisation` (`end_date >= now` or JOURNAL) plus the user's attended past events. |
| By-key API | `events/api.py` `EventsByKeyAPI.get` (L816) | `GET /api/v1/event-by-key?event_key=&language=` returns `event_info` plus `venue_map_file_id`. This is what `EventHome.js` loads. |
| Invited guests | `api/app/invitedGuest/api.py` | `InvitedGuestAPI.post` (L96) is the only place guests are created. `CreateUser.post` (L195) creates a user account and then calls it. Neither checks event admin (see "Noticed, not in scope"). Repository: `invitedGuest/repository.py` `add_invited_guest`. |
| Guests vs attendees | `api/app/attendance/repository.py` `is_confirmed_guest` (L257), `get_all_guests_for_event` (L56) | A confirmed guest is an `InvitedGuest` **or** an accepted `Offer`. Neither looks at `event_type`. |
| Type rules today | `webapp/src/components/EventStatus.js` L6 `isAttendable` | CALL and AWARD only change wording ("offer for" rather than "offer to attend"). `EventConfigComponent.js` L21 `REQUIRED_DATE_FIELDS_BY_EVENT`: CALL needs application, review and selection dates; AWARD also needs offer dates. The API still requires every date for every non-journal type. |
| Home page | `webapp/src/pages/home/Home.js` | `groupUpcoming(listsByType)` (~L262) sorts by application window and buckets by `event_group`. `UpcomingEventCard` (~L292) renders the card. `getUserStatus` (~L220) maps `status` to a badge. Calls and awards appear only while `is_event_opening \|\| is_event_open`. |
| Event home page | `webapp/src/pages/eventHome/EventHome.js` `EventInfo` (L80–338) | Confirmed guests see the header with countdown, quick links and announcements. Everyone else sees the description and `<EventStatus longForm>`. |
| Admin menu | `webapp/src/components/EventNav.js` L89–107 | "Event Admin" section, gated by `isEventAdmin`. Includes `/<key>/invitedGuests` (L94). |
| Invited guests page | `webapp/src/pages/invitedGuests/` and `pages/createInvitedGuest/` | Routes `/:eventKey/invitedGuests` and `/:eventKey/invitedGuests/create` (`EventHome.js` L671–680). |
| Event details page | `webapp/src/pages/eventConfig/components/EventConfigComponent.js` | `optionalFields` (L81) includes `event_group_id`. The group `FormSelect` is at ~L650, loaded with `eventGroupService.getGroups()` (L93). |
| Event service | `webapp/src/services/events/events.service.js` | `create` and `update` list every field explicitly. |
| Tests | `api/app/events/tests.py` `EventGroupEndpointsTest` (~L2521); `api/app/invitedGuest/tests.py`; `utils/testing.py` `add_event(..., event_type=)` (L195), `add_invited_guest` (L507) | |
| Seed | `api/app/utils/seed_agent.py` | One EVENT, `agent-test`, with an event admin, reviewer, applicant and invited guest. No calls or awards. |

## 3. Design

### Data model

New nullable self-referencing column on `event`:

```python
parent_event_id = db.Column(
    db.Integer(),
    db.ForeignKey('event.id', name='event_parent_event_id_fkey', ondelete='SET NULL'),
    nullable=True, index=True)

parent_event = db.relationship('Event', remote_side=[id], foreign_keys=[parent_event_id],
                               back_populates='sub_events')
sub_events = db.relationship('Event', foreign_keys=[parent_event_id],
                             back_populates='parent_event', order_by='Event.id')
```

`Event.__init__` and `Event.update` don't change. The API sets `parent_event_id` directly, as it does `event_group_id`.

Invariants, enforced by the API (the database can't express them):

1. Parent and child are in the same organisation.
2. The parent's type is `EVENT`. The child's type is `CALL` or `AWARD`.
3. Only one level: a parent has no parent, and a child has no children. Because of this, an event can't be its own parent, directly or through others.
4. A child has no `invited_guest` rows.

Both the child and the parent can change type later, so invariant 2 is checked on every `PUT` of either one, not just when the link is set.

### API

**Errors** (`api/app/utils/errors.py`):

```python
PARENT_EVENT_NOT_FOUND = ({'message': 'No main event exists with that ID.'}, 404)
def PARENT_EVENT_INVALID(message): return {'message': message}, 400
SUB_EVENT_GUESTS_NOT_ALLOWED = ({'message': 'Guests are managed on the main event.'}, 400)
```

**Helper** in `api/app/events/api.py`, next to `_resolve_event_group`:

```python
def _resolve_parent_event(event, event_type, organisation_id, current_user):
    """Reads `parent_event_id` from the request body. Returns (present, parent_id, error).
    `event` is None on create. `event_type` is the EventType the event will have after
    this request."""
```

It returns, in this order:

| Condition | Result |
| --- | --- |
| Key absent | `(False, None, None)` |
| `null` | `(True, None, None)` |
| Not an int, or no such event in `organisation_id` | `PARENT_EVENT_NOT_FOUND` |
| Parent is the event itself | `PARENT_EVENT_INVALID('An event can't be its own main event.')` |
| Parent's type isn't `EVENT` | `PARENT_EVENT_INVALID('Only events can have calls and awards under them.')` |
| Parent has a parent | `PARENT_EVENT_INVALID('The main event is itself part of another event.')` |
| `event_type` not `CALL`/`AWARD` | `PARENT_EVENT_INVALID('Only calls and awards can be part of a main event.')` |
| `event` has sub-events | `PARENT_EVENT_INVALID('This event has calls or awards under it.')` |
| `event` has invited guests | `PARENT_EVENT_INVALID('Remove this event's invited guests first; guests are managed on the main event.')` |
| `current_user` isn't event admin of the parent | `FORBIDDEN` (see open question 4) |

**`EventAPI.post` and `EventAPI.put`.** Call the helper after the existing `_resolve_event_group` call. If `present`, set `event.parent_event_id`. A `PUT` that leaves `parent_event_id` out (the key is absent) also checks the stored link against the new state:

- If the event has a parent and the new `event_type` isn't CALL or AWARD, return `PARENT_EVENT_INVALID('Remove the main event before changing the type.')`.
- If the event has sub-events and the new `event_type` isn't EVENT, return `PARENT_EVENT_INVALID('This event has calls or awards under it.')`.

`event_fields` gains `'parent_event_id': fields.Integer(default=None)`.

**`event_info()`** gains two keys:

```python
'parent_event': None if event.parent_event is None else {
    'id': parent.id,
    'key': parent.key,
    'name': parent.get_name(parent.resolve_language(requested_language)),
},
'sub_event_count': len(upcoming sub-events),   # cheap; used by the event details page warning
```

**`EventsByKeyAPI.get`** additionally returns:

```python
info['sub_events'] = [
    event_info(user_id, child, event_status.get_event_status(child.id, user_id), language)
    for child in event.sub_events
    if child.end_date is None or child.end_date >= datetime.now()
]
```

Only the by-key endpoint embeds the children, which keeps the home list endpoint flat. The home page already receives every upcoming event and nests them on the client using `parent_event.id`.

**Parent options.** New endpoint for the event details dropdown:

| Method and path | Auth | Result |
| --- | --- | --- |
| `GET /api/v1/events/parent-options?language=` | `auth_required` | `[{id, key, name, start_date}]` for events in `g.organisation` with `event_type == EVENT`, `parent_event_id IS NULL`, that the current user is event admin of (all of them for `is_admin`). Ordered by `start_date` descending. |

It goes in `api/app/events/api.py` as `EventParentOptionsAPI` and is registered in `routes.py` next to `EventsAPI`. If open question 4 is answered B, the filter becomes every EVENT in the organisation.

**Invited guests** (`api/app/invitedGuest/api.py`):

- `InvitedGuestAPI.post`: once `event` is loaded, `if event.parent_event_id is not None: return SUB_EVENT_GUESTS_NOT_ALLOWED`.
- `CreateUser.post`: does the same check *before* `UserAPI().post(...)`, so a rejected request doesn't leave behind a new user account. Parse `event_id` from the request with the existing `SignupMixin` parser, or with `request.get_json()` if the mixin doesn't include it.
- `GET`, list and delete don't change. Guests added before the event became a sub-event can't exist, because of invariant 4.

### Permissions

| Action | Who |
| --- | --- |
| Set or clear a call's or award's main event | Event admin of the call or award **and** of the main event (org admins pass both). See open question 4. |
| See `parent_event` / `sub_events` in the event payloads | Anyone who can load the event today (`auth_required`). Sub-event names and windows are already public on the home page. |
| Add invited guests to a sub-event | Nobody |

### Frontend UX

**Shared opportunity components.** Move `formatDate`, `getUserStatus`, `UserStatusBadge`, `EventLanguageBadge` and the application-window rows out of `Home.js`, into `webapp/src/components/opportunities/` (`OpportunityParts.js` plus an `index.js`). `Home.js` imports them back. Add `SubEventRow({ event, organisation, uiLanguage, t })`: a compact one-line row with the type badge, the name as a `NavLink` to `/<key>`, the application window text, and the user status badge on the right. It's used in both places below.

**Home page (`Home.js`).**

1. In `groupUpcoming`, after sorting, split the items. An item whose `parent_event` is set **and** whose parent is also in the list becomes a child of that parent (`parent.subEvents`, in the sorted order). Every other item stays top-level, including a sub-event whose parent isn't in the list because the parent has ended.
2. Grouping by `event_group` applies only to top-level items. A nested sub-event appears wherever its parent appears, whatever its own group is.
3. `UpcomingEventCard`: when `event.subEvents` is non-empty, it adds a bordered list under the card body. The heading is "Calls and awards" (`t('Calls and awards')`), followed by one `SubEventRow` each. If there are more than 4, it shows the first 4 and a "View all {{count}}" link to `/<parent key>`.
4. `hasOpenOpportunities` and the empty state count top-level items and sub-events alike, so they don't change.

**Event home page (`EventHome.js` `EventInfo`).**

- When `event.sub_events` is non-empty, there's a new **"Calls and awards"** section below the header in both variants (confirmed guest and not). It's a `Card` of `SubEventRow`s. It appears above the confirmed-guest quick links.
- When `event.parent_event` is set, a small link sits above the header: `fa-arrow-left` "Part of {{name}}", to `/<parent key>`.

**Admin menu (`EventNav.js`).** Hide the "Invited Guests" link when `event.parent_event`.

**Invited guests pages.** `InvitedGuests` and `CreateInvitedGuests` show a notice instead of the form for a sub-event: "Guests for this {{type}} are managed on the main event." with a link to `/<parent key>/invitedGuests`. Someone can still reach the page through an old link.

**Event details page (`EventConfigComponent.js`).**

- A new **"Main event"** `FormSelect` (`id="parent_event_id"`) next to "Event group". It offers "None" plus the results of `eventService.getParentOptions()`, and is shown only when the selected `event_type` is CALL or AWARD. If the event's current parent isn't in the options (the user isn't its admin), it's added as a disabled option so the current value still shows.
- Help text under it: "Calls and awards with a main event are listed under it on the home page. Their invited guests are managed on the main event."
- When an EVENT has `sub_event_count > 0`, the Event Type select is disabled. Its help text reads "This event has calls or awards under it."
- `events.service.js`: `create` and `update` send `parent_event_id` (`null` for "None"). Add `getParentOptions()`. Add `parent_event_id` to `optionalFields`.

### i18n, accessibility and edge cases

- New `en`/`fr` keys: "Calls and awards", "Main event", "None" (check whether it exists), "Part of {{name}}", "View all {{count}}", the help text above, "This event has calls or awards under it.", "Guests for this {{type}} are managed on the main event.", "Go to the main event's guest list".
- `SubEventRow` is a list item (`<ul>`/`<li>`), so screen readers announce the count. The window icons stay `aria-hidden`.
- The parent's languages differ from the child's: each row uses its own `content_language` in `lang=`, as the cards do now.
- The parent has ended but a sub-event is still open: the sub-event shows as an ordinary card (step 1 above), and its "Part of" link still works.
- An admin changes a call to an EVENT while it has a parent: blocked with a message (API section). The UI hides the "Main event" select once the type is no longer CALL or AWARD, so the save sends `parent_event_id: null` and clears the link.
- The parent is deleted outside the app: `ON DELETE SET NULL` turns the children into ordinary events.

## 4. Decisions

- **A self-referencing `parent_event_id` on `event`**, not a new table: an event has at most one parent, and this mirrors `event_group_id`.
- **Only EVENT → CALL/AWARD, one level**: this is what the issue asks for, and it keeps the rules and the UI simple. Allowing PROGRAMME or more levels later only relaxes the validation.
- **Absent `parent_event_id` leaves the link unchanged**: same reasoning as `event_group_id`. Older clients would otherwise clear links on save.
- **"No guest list" means no `InvitedGuest` rows on a sub-event**: Baobab's guest list *is* `invited_guest`. Offers on awards and calls keep working, since that is how winners are chosen (see open question 2).
- **Making an event a sub-event is refused while it has invited guests**, rather than deleting or moving them: deleting guests sends removal emails, and moving them is the consolidation the issue defers.
- **Sub-events nest on the home page only while the parent is upcoming**: otherwise an open call would vanish when its parent ended.
- **Sub-events follow their parent's position, not their own event group**: two headings for one call would be confusing.
- **Sub-events are embedded only in the by-key payload**: the home list already has every upcoming event, and embedding there would serialise each sub-event twice.
- **Shared components moved to `components/opportunities/`**: the rows appear on two pages, and `Home.js` is already 660 lines.

## 5. Open questions

1. **How should this relate to event groups (#1469)?** Both reduce clutter on the home page.
   - A: Keep both. Groups are headings ("Deep Learning Indaba 2027", "IndabaX 2027"), and a main event's calls nest inside its card under its heading. No migration of existing groups.
   - B: Replace groups with the hierarchy and remove the group pages. This is less to maintain, but it loses headings for events that have no main event (IndabaX events, standalone programmes).
   - Recommendation: A. They answer different needs, and an organisation can use either, both or neither.

2. **What does "no guest list" switch off for sub-events?**
   - A: Only invited guests (API block, hidden menu item, notice on the pages). Offers, registration, check-in and the event app stay available, date-gated as today. Award winners who accept an offer still count as attendees of the award.
   - B: Also hide registration, attendance, check-in and the event-app menu sections for sub-events, and stop accepted sub-event offers from making the user a "confirmed guest". This touches `attendance/repository.py` `is_confirmed_guest`, `EventNav.js` and the home-page redirect.
   - Recommendation: A. It does what the issue asks without changing how awards work today, and B can follow once attendee consolidation is designed.

3. **How should sub-events show on the home page?**
   - A: Compact rows inside the main event's card (up to 4, then "View all"), so open calls are visible without a click.
   - B: The main event's card only shows "3 open calls" and links to the main event's page, where they're listed.
   - Recommendation: A. Calls with deadlines are what people come for, and hiding them one click away risks missed applications.

4. **Who may attach a call or award to a main event?**
   - A: Event admins of both the call/award and the main event (org admins always qualify). This stops one event's admin from putting content on another event's page.
   - B: Event admins of the call/award only, choosing from any EVENT in the organisation. This is simpler, but anyone with an admin role on any call can attach it to the flagship event.
   - Recommendation: A.

## 6. Implementation plan

### Task 1: `parent_event_id` model and migration

- **Depends on:** none
- **Files:** `api/app/events/models.py`, `api/migrations/versions/<rev>_event_parent_event.py`, `api/app/events/tests.py`
- **Change:** Add `Event.parent_event_id`, `Event.parent_event` and `Event.sub_events` exactly as in "Data model" (FK name `event_parent_event_id_fkey`, `ondelete='SET NULL'`, index). Write the migration by hand. Copy the format from the `event_group` migration (grep `event_event_group_id_fkey` in `api/migrations/versions/`). Get `down_revision` from `docker-compose run --rm -w /code/api web flask db heads`. `upgrade` adds the column, the named FK and an index. `downgrade` drops them.
- **Acceptance criteria:**
  - `flask db upgrade` succeeds on the dev DB, and `flask db downgrade` followed by `flask db upgrade` succeeds too.
  - `\d event` shows `parent_event_id` with `ON DELETE SET NULL`.
  - Existing rows have `parent_event_id = NULL`.
- **Tests:** a CALL with `parent_event_id` set shows `parent_event` and appears in `parent.sub_events`. An event with no children has an empty `sub_events`.

### Task 2: Set and validate the parent on the event API

- **Depends on:** Task 1
- **Files:** `api/app/events/api.py`, `api/app/utils/errors.py`, `api/app/routes.py`, `api/app/events/tests.py`
- **Change:** Add the errors, `_resolve_parent_event`, the `POST`/`PUT` handling (including the type-change checks when the key is absent), `parent_event_id` in `event_fields`, `parent_event` and `sub_event_count` in `event_info`, `sub_events` in `EventsByKeyAPI.get`, and `EventParentOptionsAPI` at `GET /api/v1/events/parent-options`. Everything is as specified under "API". Read `parent_event_id` from `request.get_json()`, not `reqparse`. `events/mixins.py` (CRLF) doesn't change.
- **Acceptance criteria:**
  - `PUT /api/v1/event` with `parent_event_id` set to an EVENT's id links a CALL; `null` clears it; omitting the key leaves it unchanged.
  - Each invalid row in the helper's table returns the listed status.
  - Changing a linked CALL to EVENT without clearing the parent returns 400. Changing an EVENT that has sub-events to CALL returns 400.
  - `GET /api/v1/event-by-key` for the parent includes upcoming `sub_events` with `status`, and leaves out ended ones. For the child, it includes `parent_event`.
  - `parent-options` lists only EVENT-type, parentless events of the organisation that the user administers.
- **Tests:** add `EventHierarchyTest` on `EventPayloadTestCase` with one test per acceptance bullet. Include the permission case (event admin of the call only, not of the parent, gets 403) and the cross-organisation case (404). Capture ids in `setUp` (see `DetachedInstanceError` in `CLAUDE.md`).

### Task 3: Block invited guests on sub-events

- **Depends on:** Task 1
- **Files:** `api/app/invitedGuest/api.py`, `api/app/invitedGuest/tests.py`
- **Change:** `InvitedGuestAPI.post` returns `SUB_EVENT_GUESTS_NOT_ALLOWED` when `event.parent_event_id` is set. `CreateUser.post` checks the same thing before creating the user. Task 2 adds the error constant; if Task 3 runs first, add it here instead.
- **Acceptance criteria:**
  - Adding a guest to a sub-event returns 400 and creates no `invited_guest` row.
  - `POST /api/v1/invitedGuest/create` for a sub-event returns 400 and creates no `app_user` row.
  - Adding a guest to the main event, or to an unlinked call, still works.
- **Tests:** the three bullets above.

### Task 4: Shared opportunity components and home page nesting

- **Depends on:** Task 2
- **Files:** `webapp/src/components/opportunities/{OpportunityParts.js,index.js}`, `webapp/src/pages/home/Home.js`, `webapp/public/locales/{en,fr}/translation.json`
- **Change:** Move the helpers listed under "Shared opportunity components" and add `SubEventRow`. Change `groupUpcoming` and `UpcomingEventCard` as in "Home page". There should be no visual change for events without sub-events.
- **Acceptance criteria:**
  - `pnpm run build` passes.
  - A main event with two open calls shows one card with two rows. The calls have no cards of their own.
  - A call whose parent has ended shows as an ordinary card.
- **Verification:** scenarios 2 and 3.

### Task 5: Event home page, admin menu, invited guests notice

- **Depends on:** Tasks 2, 3, 4
- **Files:** `webapp/src/pages/eventHome/EventHome.js`, `webapp/src/components/EventNav.js`, `webapp/src/pages/invitedGuests/components/InvitedGuestComponent.js`, `webapp/src/pages/createInvitedGuest/components/createInvitedGuestComponent.js`, locales
- **Change:** Add the "Calls and awards" section and the "Part of" link on the event home page, hide "Invited Guests" in the menu for sub-events, and add the notice on both invited-guest pages. All as in "Frontend UX".
- **Acceptance criteria:**
  - `pnpm run build` passes.
  - `/<parent>` lists the sub-events with their status badges.
  - `/<child>` shows "Part of …", which links to the parent.
  - A sub-event's admin menu has no "Invited Guests".
  - `/<child>/invitedGuests` shows the notice, with a link to the parent's guest list.
- **Verification:** scenarios 4, 5 and 6.

### Task 6: "Main event" on the event details page

- **Depends on:** Task 2
- **Files:** `webapp/src/pages/eventConfig/components/EventConfigComponent.js`, `webapp/src/services/events/events.service.js`, locales
- **Change:** Add the "Main event" select, its help text, the disabled Event Type for events with sub-events, `getParentOptions()`, and `parent_event_id` in `create`/`update`/`optionalFields`. All as in "Event details page".
- **Acceptance criteria:**
  - `pnpm run build` passes.
  - The select appears only for CALL/AWARD.
  - Saving with a main event links the call, and "None" unlinks it.
  - API errors appear in the page's existing error area.
- **Verification:** scenarios 1 and 7.

## 7. Verification scenarios

The seed has only the `agent-test` EVENT. Before running these, create two calls in the same organisation through the admin UI or `POST /api/v1/event` as `admin`: `agent-call-a` (applications open now) and `agent-call-b` (applications open now). Give `event-admin` the admin role on `agent-call-a` only. Revert or delete them afterwards.

| # | Role | Start at | Steps | Expected |
| --- | --- | --- | --- | --- |
| 1 | `admin` | `/agent-call-a/eventConfig` | Choose "Main event" = agent-test and save. Repeat for `agent-call-b`. | Saved without errors. The select is visible because the type is Call. Reloading shows agent-test selected. |
| 2 | `user` | `/` | Look at Upcoming Opportunities. | One agent-test card containing a "Calls and awards" list with both calls and "Applications open" text. Neither call has a card of its own. |
| 3 | `admin` | `/agent-call-b/eventConfig` | Set "Main event" to None and save, then open `/`. | `agent-call-b` is back as its own card. `agent-call-a` is still nested. |
| 4 | `user` | `/agent-test` | Look below the header. | The "Calls and awards" section lists `agent-call-a`. Clicking it opens `/agent-call-a`, which shows "Part of …" linking back. |
| 5 | `guest` | `/agent-test` | Look at the page. | The confirmed-guest header and quick links still appear, and the "Calls and awards" section is there too. |
| 6 | `admin` | `/agent-call-a` | Open the Event Admin menu, then go directly to `/agent-call-a/invitedGuests`. | No "Invited Guests" menu item. The page shows the "managed on the main event" notice with a link to `/agent-test/invitedGuests`. |
| 7 | `event-admin` (negative) | `/agent-call-a/eventConfig` | The admin of the call, but not of agent-test, opens "Main event". | agent-test is listed only as the current, disabled value, so it can't be chosen fresh. A direct `PUT` setting it returns 403 (open question 4, option A). |
| 8 | `user` (negative) | `/agent-call-a/eventConfig` | Open the page. | The existing "no permission" behaviour. There's no "Main event" control to change. |

None of these depend on email delivery, Google Docs or Stripe.

## 8. Migration and rollout

- One additive migration: a nullable `event.parent_event_id` with an FK and an index. There's no backfill; every existing event stays top-level, so nothing changes until an admin links a call or award.
- Deploy order doesn't matter: older frontend bundles don't send `parent_event_id`, and an absent key leaves it unchanged.

## Noticed, not in scope

- `InvitedGuestAPI.post` and `CreateUser.post` (`api/app/invitedGuest/api.py` L96, L195) are only `@auth_required`. Any signed-in user can add an invited guest to any event, and that sends the invitation email. This should be a separate bug fix. This design adds a sub-event check but doesn't change who may call these endpoints.
- `InvitedGuestAPI.delete` reads `invited_guest.role` before checking that `invited_guest` exists (L150).
