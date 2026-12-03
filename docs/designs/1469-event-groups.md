# Optional event groups — Design Doc

2026-12-03 · Drafted by Claude for #1469

## 1. Summary

Organisation admins can create **event groups** (for example "Deep Learning Indaba 2027" and "IndabaX 2027"), put them in order, and assign events to them. The home page's **Upcoming Opportunities** list then shows events under their group headings, in the group order, with ungrouped events at the end. Groups are optional: an organisation that creates no groups sees the home page exactly as it is today.

**Goals**

- An org admin can create, rename, reorder and delete event groups for their organisation.
- An org admin can assign events to a group, or take them out of one, from a single management page.
- An event's group can also be chosen on the event details page (`/<eventKey>/eventConfig`, plus the create page `/eventConfig`).
- Upcoming Opportunities on the home page is grouped by event group, in group order. Ungrouped events come last.
- Organisations without groups, and events without a group, behave exactly as they do now.

**Non-goals**

- **Nested groups, or an event in more than one group.** The issue asks for one-to-many, which is a single nullable foreign key on `event`.
- **Group landing pages, descriptions or images.** A group is only a heading and an ordering. These can be added later without changing the model.
- **Grouping the "Past Events" list.** See Decisions.
- **Using groups for permissions** (for example "admin of every event in this group"). Groups are only for display.

## 2. Current state

| Layer | Where | Relevant detail |
| --- | --- | --- |
| Model | `api/app/events/models.py` `Event` (L36–82) | `organisation_id` FK, no ordering column, no grouping. Names and descriptions live in `EventTranslation` (`{lang: text}` via `get_all_name_translations()`). `languages` is the event's ordered language codes, falling back to the organisation's. |
| Model (ordering precedent) | `EventResourceLink.sort_order` (`events/models.py` L494), `programme.Session.sort_order` | Integer `sort_order`, read with `order_by(sort_order)`. `SessionMoveAPI` (`programme/api.py` ~L320, route `routes.py` L197) renumbers the whole list 0..n after a move because legacy rows can share 0. |
| Model | `api/app/organisation/models.py` | `Organisation.languages` is a JSON list of `{code, description}`; `language_codes` returns the codes. `SUPPORTED_LANGUAGES = ('en', 'fr')`. |
| Home list API | `api/app/events/api.py` `EventsAPI.get` (L516–531) | `GET /api/v1/events?language=` returns `event_info(...)` dicts (L75–123) for `get_upcoming_for_organisation` + `get_attended_by_user_for_organisation`. Neither query has an `order_by`. |
| Event CRUD API | `api/app/events/api.py` `EventAPI` (L308–513), parser in `api/app/events/mixins.py` L15–46 (**CRLF file**) | `POST` requires `is_admin`. `PUT` requires `is_event_admin(event.id)` (true for any `is_admin`). Both use `reqparse`, so an absent key and `null` look the same. `GET ?id=` marshals `event_fields` (L126–155). |
| Org admin check | `api/app/organisation/api.py` `org_admin_required` (L82–91) | Reloads the user; requires `is_admin` **and** `user.organisation_id == g.organisation.id`. The strongest existing check; `admin_required` in `utils/auth.py` only reads the token. |
| Routes | `api/app/routes.py` | `rest_api.add_resource(...)`; events at L64–72, resource links at L173. |
| Tests | `api/app/utils/testing.py` `ApiTestCase`; `api/app/events/tests.py`; `api/app/organisation/tests.py` | Test org id 1 has domain `'org'`, which is what `g.organisation` resolves to in tests. Helpers: `add_user(..., is_admin=)`, `add_event(..., organisation_id=, event_type=)`, `add_event_role`, `get_auth_header_for`. |
| Home page | `webapp/src/pages/home/Home.js` | The only event list in the webapp. L330–337 splits the response by `event_type`; L417–428 renders one flat list: events, awards, calls, programmes, journals, each in API order. "Past Events" (L447–500) is a collapsible flat list. The admin buttons block is at L430 (`user.is_admin`): Create New Event, Email settings, Organisation settings. |
| Event details page | `webapp/src/pages/eventConfig/components/EventConfigComponent.js` | Create (`/eventConfig`, `App.js` L254) and edit (`/:eventKey/eventConfig`, `EventHome.js` L642). `FormSelect` dropdowns (`event_type` L600, `timezone` L714) use `updateEventDropDown(fieldName, dropdown)`; the select `id` must equal the field name. |
| Event service | `webapp/src/services/events/events.service.js` | `create` (L43–93) and `update` (L95–146) list every field explicitly, so a new field must be added to both. |
| Org admin pages | `webapp/src/pages/organisationSettings/OrganisationSettings.js` | Pattern for an org-admin page: `PrivateRoute` in `App.js` L290, `user.is_admin` check showing "You don't have permission to view this page.", sections in `Card`s. |
| Reorder UI | `webapp/src/pages/formEditor/components/SectionCard.js` L50–53, L109 | Up/down arrow buttons (`fa-arrow-up`/`fa-arrow-down`). There is no drag-and-drop library in `webapp/package.json`. |
| i18n | `webapp/public/locales/{en,fr}/translation.json` | Keys are English sentences. `"Move up"`, `"Delete"`, `"Other"` and the permission message already exist. "Upcoming Opportunities" has no key yet (falls back to the literal). |

## 3. Design

### Data model

New table `event_group` in `api/app/events/models.py`:

```python
class EventGroup(db.Model):
    __tablename__ = 'event_group'

    id = db.Column(db.Integer(), primary_key=True)
    organisation_id = db.Column(db.Integer(), db.ForeignKey('organisation.id'), nullable=False, index=True)
    # {language code: name}, e.g. {"en": "Deep Learning Indaba 2027", "fr": "..."}.
    # Has an entry for at least the organisation's primary language.
    name = db.Column(db.JSON(), nullable=False)
    sort_order = db.Column(db.Integer(), nullable=False, default=0)

    organisation = db.relationship('Organisation', foreign_keys=[organisation_id])
    events = db.relationship('Event', back_populates='event_group')

    def get_name(self, language):
        """The name in `language`, else the first non-empty name."""
```

New nullable column on `event`:

```python
event_group_id = db.Column(
    db.Integer(),
    db.ForeignKey('event_group.id', name='event_event_group_id_fkey', ondelete='SET NULL'),
    nullable=True, index=True)
event_group = db.relationship('EventGroup', back_populates='events', foreign_keys=[event_group_id])
```

`Event.__init__` and `Event.update` are not changed. The API sets `event.event_group_id` directly, so the long positional signatures stay as they are.

Invariant: `event.event_group.organisation_id == event.organisation_id`. The database can't enforce this, so every endpoint that sets `event_group_id` checks it (see API).

### API

All endpoints are new resources in a new `api/app/events/event_groups_api.py` (keeps `events/api.py`, already over 1,000 lines, from growing), registered in `api/app/routes.py`. Group-level errors go in `api/app/utils/errors.py`: `EVENT_GROUP_NOT_FOUND` (404) and `EVENT_GROUP_INVALID` (400, with a message).

Group JSON:

```json
{"id": 3, "name": {"en": "Deep Learning Indaba 2027", "fr": "Deep Learning Indaba 2027"}, "sort_order": 0}
```

| Method and path | Auth | Body / query | Result |
| --- | --- | --- | --- |
| `GET /api/v1/event-groups` | `auth_required` | — | The organisation's (`g.organisation.id`) groups ordered by `sort_order, id`. Any signed-in user of the organisation can read them; the event details page needs the list for event admins. |
| `POST /api/v1/event-groups` | `org_admin_required` | `{"name": {...}}` | 201 with the group. `sort_order` = current max + 1 (0 for the first). |
| `PUT /api/v1/event-groups/<int:group_id>` | `org_admin_required` | `{"name": {...}}` | 200 with the group. 404 if the group is not in `g.organisation`. |
| `DELETE /api/v1/event-groups/<int:group_id>` | `org_admin_required` | — | 200 `{}`. Sets `event_group_id = NULL` on its events in the handler (SQLite in tests doesn't enforce `ON DELETE`), deletes the group and renumbers the rest 0..n. |
| `PUT /api/v1/event-groups/order` | `org_admin_required` | `{"ordered_ids": [5, 3, 4]}` | Must be exactly the organisation's group ids, each once; otherwise 400 `EVENT_GROUP_INVALID`. Sets `sort_order` to the list index. Returns the ordered list. |
| `GET /api/v1/event-groups/events` | `org_admin_required` | `?language=` | Every event of the organisation (past and upcoming), for the management page: `[{id, key, name, event_type, start_date, end_date, event_group_id}]`, `name` resolved with `event.get_name(event.resolve_language(language))`, ordered by `start_date` descending. |
| `PUT /api/v1/event-groups/events/<int:event_id>` | `org_admin_required` | `{"event_group_id": 3 \| null}` | Assigns or clears the event's group. 404 if the event is not in `g.organisation`, 404 `EVENT_GROUP_NOT_FOUND` if the group is not. Returns the event row above. |

Flask routing matches the literal `order` and `events` segments before `<int:group_id>` because the int converter doesn't match them, so the paths don't collide.

**Name validation** (POST and PUT): `name` is a dict; keys must be in the organisation's `language_codes`; values are stripped strings of at most 100 characters (the same limit as `EventTranslation.name`); the organisation's primary language (first code) must be non-empty. Empty values for other languages are dropped. Names don't have to be unique; see Decisions.

**Changes to existing endpoints** (`api/app/events/api.py`):

- `event_fields` gains `'event_group_id': fields.Integer`.
- `event_info()` gains:
  ```python
  'event_group': None if event.event_group is None else {
      'id': event.event_group.id,
      'name': event.event_group.get_name(requested_language),
      'sort_order': event.event_group.sort_order,
  },
  ```
  `requested_language` is the `language` argument as passed in, before `event.resolve_language`, so a group heading follows the UI language rather than each event's content language.
- `EventAPI.post` and `EventAPI.put` accept an optional `event_group_id`. Read it from `request.get_json()` directly rather than `reqparse`, so that an **absent key leaves the group unchanged** and `null` clears it. Without this, any client that doesn't send the field (older bundles, scripts) would silently ungroup the event on every save. A group from another organisation returns 404 `EVENT_GROUP_NOT_FOUND`. Who may change it on `PUT` depends on open question 1; the design below assumes the recommended answer (any event admin of the event). If no `event_group_id` key is added to `EventMixin.req_parser`, the CRLF `mixins.py` doesn't need to change.

### Permissions

| Action | Who |
| --- | --- |
| Read the organisation's groups | Any signed-in user of the organisation |
| Create, rename, delete, reorder groups; list all events; assign from the management page | Org admin (`org_admin_required`: `is_admin` in the DB and the same organisation) |
| Choose the group on the event details page | Event admins of that event (open question 1); org admins already pass `is_event_admin` |

Every group lookup is filtered by `organisation_id == g.organisation.id`, so an admin of organisation A can't read or touch organisation B's groups by id.

### Frontend UX

**Service.** New `webapp/src/services/eventGroups/eventGroups.service.js` (index re-export like the other services): `getGroups()`, `createGroup(name)`, `updateGroup(id, name)`, `deleteGroup(id)`, `reorderGroups(orderedIds)`, `getOrganisationEvents()`, `assignEvent(eventId, groupId)`. Each returns `{data, error}` in the style of `events.service.js`.

**Home page (`Home.js`).** Keep the existing type split and the flat order inside each bucket. Then:

1. Build the combined list as today (`events, awards, calls, programmes, journals`).
2. If no event in it has an `event_group`, render it exactly as today (no headings).
3. Otherwise bucket by `event_group.id`, preserving the order from step 1 inside each bucket. Render buckets in ascending `event_group.sort_order`, each as an `h3` heading with the group name followed by its cards. Ungrouped events come last under the heading **"Other opportunities"**.
4. A group with no upcoming events has no bucket, so it doesn't appear.

The grouping is a small pure helper in `Home.js` (`groupUpcoming(list)`), so the render stays readable. The "Upcoming Opportunities" `h2` stays above all groups. "Past Events", the featured card and the confirmed-attendee redirect don't change.

**Event groups page.** New `webapp/src/pages/eventGroups/EventGroups.js`, route `<PrivateRoute exact path="/eventGroups" component={EventGroups} />` in `App.js` next to `/organisationSettings` (above the `/:eventKey` catch-all). Non-admins see "You don't have permission to view this page.", as on Organisation settings. Linked from a new **"Event groups"** button (icon `fa-layer-group`) in the Home admin block, after "Organisation settings".

Layout, as `Card`s:

1. **Groups.** One row per group, in order: the name in the UI language, the number of events, up and down buttons (disabled at the ends; each click calls `reorderGroups` with the new id list), an edit button that opens the name inputs inline (one `FormTextBox` per organisation language, the primary one required), and a delete button with a confirm ("Delete this group? Its events will not be deleted; they will become ungrouped."). An **"Add group"** button at the bottom opens the same inline inputs for a new group. Empty state: "No event groups yet. Events are listed without headings until you add one."
2. **Events.** Every event of the organisation from `getOrganisationEvents()`, newest first: the name, the type badge, the dates and a `FormSelect` with "No group" plus the groups in order. Changing the select calls `assignEvent` straight away and shows a brief "Saved" or the error next to the row. A filter "Show past events" (unchecked by default) hides events whose `end_date` is in the past, so the list stays short.

**Event details page (`EventConfigComponent.js`).** Below the Event Type / Travel Grant row, an **"Event group"** `FormSelect` (`id="event_group_id"`) with "No group" plus the organisation's groups, loaded with `getGroups()` in `componentDidMount`. Hidden entirely when the organisation has no groups. `updateEventDropDown` stores `null` for "No group". `events.service.js` `create` and `update` send `event_group_id`.

### i18n, accessibility and edge cases

- New keys in `en` and `fr`: "Event groups", "Event group", "No group", "Other opportunities", "Upcoming Opportunities" (already rendered, no key yet), "Add group", "Group name", "Edit group", "Delete group", "Move down", the delete confirmation, the empty state, "Show past events", "Saved", and `"{{count}} events"` (with i18next plural forms). "Move up" and "Delete" exist.
- Up/down/edit/delete icon buttons get `aria-label`s with the group name ("Move Deep Learning Indaba 2027 up").
- Group name in a language that has no entry: fall back to the first non-empty name (`EventGroup.get_name`).
- An organisation adds a language after creating groups: the new language falls back as above until an admin edits the group.
- Deleting a group while someone else has the event details page open: saving sends a deleted `event_group_id`, which returns `EVENT_GROUP_NOT_FOUND`; the page shows the error, and reloading fixes the list.
- Reordering with a stale page (another admin added a group): `ordered_ids` no longer matches, so the API returns 400 and the page reloads the list and shows "The groups changed; please try again."

## 4. Decisions

- **Groups belong to an organisation** (`organisation_id` on `event_group`): events are already per-organisation, and the issue notes some organisations won't use groups at all.
- **Name is a JSON `{lang: name}` dict**, not `name_en`/`name_fr` columns: it follows `Organisation.languages` and doesn't need a migration if a language is added. Only display uses it, so there's no need to query by name.
- **Names need not be unique**: duplicates are harmless for display, and a uniqueness check across a JSON column is awkward.
- **Deleting a group ungroups its events** rather than refusing: the events don't depend on the group for anything else.
- **Reordering by sending the full id list** (`PUT /event-groups/order`) instead of a one-step move endpoint: one request per click either way, and it rejects stale pages instead of silently mis-ordering.
- **Up/down buttons, not drag and drop**: there's no DnD library in the webapp, and the newer form editor already uses buttons.
- **Group headings only when at least one upcoming event is grouped**: organisations without groups, or whose grouped events have all ended, see the page exactly as today.
- **Ungrouped events at the end under "Other opportunities"**: the issue asks for them last; a heading keeps them from looking like part of the last group.
- **"Past Events" stays a flat list**: it's collapsed by default and only lists events the user attended, so it's usually short. Easy to add later with the same helper.
- **Absent `event_group_id` on `PUT /api/v1/event` leaves the group unchanged**: older clients would otherwise ungroup events on every save.
- **A separate "Event groups" page, not a section of Organisation settings**: Organisation settings is one form with a single Save button, while group changes save immediately row by row.
- **New endpoints in `events/event_groups_api.py`**: `events/api.py` is already over 1,000 lines.

## 5. Open questions

1. **Who can set an event's group on the event details page?**
   - A: Any event admin of that event (the page's existing gate). Simple and consistent with every other field on the page, but an event admin can put their event into another team's group and change where it appears on the org home page.
   - B: Org admins only. For other event admins the field is read-only (showing the current group), and `PUT /api/v1/event` returns 403 if a non-org-admin changes `event_group_id`. Adds one permission branch and a read-only state.
   - Recommendation: **A**. Event admins already control the event's name, dates and type, which affect the home page just as much, and org admins can always fix the group on the Event groups page. If you choose B, Task 3 adds the 403 check and Task 5 adds the read-only state.

2. **How are events ordered inside a group?**
   - A: As today: by type (events, awards, calls, programmes, journals), then API order (effectively creation order). No extra data, and organisations without groups see no change at all.
   - B: As A, but sort each bucket by `start_date` ascending. Better for groups like "IndabaX 2027" with many country events, but it also reorders the list for organisations without groups.
   - C: Manual per-event order inside each group (a `group_sort_order` column on `event` and up/down buttons per event on the Event groups page). Most control, but more UI and API.
   - Recommendation: **B**. Start date is what users scan for, and the current order is effectively arbitrary. C can be added later without changing the group model.

3. **Should groups also affect anything outside the home page?** The issue says "when displaying a list of events, like on the home page". The home page is the only event list in the webapp today.
   - A: Home page "Upcoming Opportunities" only (this design).
   - B: Also show the group name on the event's own pages (e.g. a small label above the title on the event home page), to help tell "Deep Learning Indaba 2027" and "IndabaX South Africa 2027" apart once inside an event.
   - Recommendation: **A**. The confusion the issue describes is choosing between similar names in a list; B can be added later from `event_info().event_group` without backend changes.

## 6. Implementation plan

### Task 1: EventGroup model, migration and event column

- **Depends on:** none
- **Files:** `api/app/events/models.py`, `api/migrations/versions/<rev>_event_group.py`, `api/app/utils/testing.py`, `api/app/events/tests.py`
- **Change:** Add the `EventGroup` model and `Event.event_group_id` / `Event.event_group` exactly as in "Data model" (FK name `event_event_group_id_fkey`, `ondelete='SET NULL'`, index). Implement `EventGroup.get_name(language)`: the name for `language` if non-empty, else the first non-empty value in the dict, else `''`. Add `ApiTestCase.add_event_group(name, organisation_id=1, sort_order=0)` to `testing.py`. Write the migration by hand: `down_revision` from `docker-compose run --rm -w /code/api web flask db heads`; create `event_group` (with index on `organisation_id`), add `event.event_group_id` with the named FK and an index; `downgrade` reverses it.
- **Acceptance criteria:**
  - `flask db upgrade` succeeds on the dev DB and `flask db downgrade` then `upgrade` again succeeds.
  - `\d event` shows `event_group_id` with `ON DELETE SET NULL`.
  - Existing events have `event_group_id = NULL`.
- **Tests:** `get_name` returns the requested language, falls back to the first non-empty name, and returns `''` for an empty dict. An event can be assigned to a group, and `group.events` lists it.

### Task 2: Event groups API

- **Depends on:** Task 1
- **Files:** `api/app/events/event_groups_api.py` (new), `api/app/routes.py`, `api/app/utils/errors.py`, `api/app/events/test_event_groups.py` (new; pytest collects `test_*.py`)
- **Change:** Implement the seven endpoints in the API table: `/api/v1/event-groups`, `/api/v1/event-groups/<int:group_id>`, `/api/v1/event-groups/order`, `/api/v1/event-groups/events`, `/api/v1/event-groups/events/<int:event_id>`. Import `org_admin_required` from `app.organisation.api`. Every lookup filters by `g.organisation.id`. Name validation as described under "Name validation". Delete clears `event_group_id` on its events explicitly, then renumbers the remaining groups 0..n.
- **Acceptance criteria:**
  - Org admin can create, rename, delete and reorder groups; responses match the group JSON shape.
  - `GET /api/v1/event-groups` works for a non-admin user and returns only the organisation's groups, in `sort_order`.
  - Non-admins get 403 on every write endpoint and on `GET /event-groups/events`; no token gets 401.
  - An admin of another organisation (user with `organisation_id=2`, `is_admin=True`) gets 403.
  - A group or event id from another organisation returns 404.
  - `PUT /order` with a missing, extra or duplicated id returns 400 and changes nothing.
- **Tests:** one test per acceptance criterion above, plus: name validation (missing primary language → 400, unknown language code → 400, over 100 chars → 400, empty secondary language dropped); new group gets max+1 `sort_order`; deleting a group leaves its events with `event_group_id = None` and renumbers the rest; assigning an event to a group and clearing it with `null`; `GET /event-groups/events` lists past and upcoming events of the organisation only. Capture ids right after creation (see "Avoiding DetachedInstanceError" in `.claude/CLAUDE.md`).

### Task 3: Group on the event endpoints

- **Depends on:** Task 1
- **Files:** `api/app/events/api.py`, `api/app/events/tests.py`
- **Change:** Add `event_group_id` to `event_fields`. Add `event_group` to `event_info()` as shown in "Changes to existing endpoints", using the requested language (before `resolve_language`). In `EventAPI.post` and `EventAPI.put`, read `event_group_id` from `request.get_json(silent=True) or {}`: if the key is absent leave it unchanged (POST: `None`); if `null` clear it; otherwise it must be the id of a group whose `organisation_id` equals the event's organisation, else return `EVENT_GROUP_NOT_FOUND`. Don't add it to `EventMixin.req_parser` (`mixins.py` has CRLF line endings and doesn't need to change). If open question 1 was answered B, `PUT` returns `FORBIDDEN` when a user who isn't an org admin changes the value.
- **Acceptance criteria:**
  - `GET /api/v1/event?id=` includes `event_group_id`.
  - `GET /api/v1/events?language=fr` returns `event_group: {id, name, sort_order}` with the French name for grouped events, and `null` for ungrouped ones.
  - `PUT /api/v1/event` without the key keeps the group; with `null` clears it; with another organisation's group id returns 404 and leaves it unchanged.
  - `POST /api/v1/event` with a valid `event_group_id` creates the event in that group.
- **Tests:** each acceptance criterion; existing `EventAPITest` and `EventsAPITest` still pass.

### Task 4: Grouped home page

- **Depends on:** Task 3
- **Files:** `webapp/src/pages/home/Home.js`, `webapp/public/locales/{en,fr}/translation.json`
- **Change:** Add `groupUpcoming(list)` and render the Upcoming Opportunities list as described under "Home page": no headings when nothing is grouped; otherwise group headings in `sort_order`, ungrouped last under "Other opportunities". Within each bucket order according to open question 2 (recommended: by type as today, then `start_date` ascending; `start_date` from `event_info` is `"%d %B %Y"`, so parse it with `new Date()` or sort by the ISO date if one is added). Add the "Upcoming Opportunities" and "Other opportunities" keys.
- **Acceptance criteria:**
  - With no grouped upcoming events, the section looks exactly as before.
  - With grouped events, headings appear in group order, each with its events, and ungrouped events appear last under "Other opportunities".
  - Groups with no upcoming events don't appear.
  - `pnpm run build` passes.
- **Verification:** scenarios 3, 4 and 7.

### Task 5: Event groups admin page and event details field

- **Depends on:** Task 2, Task 3
- **Files:** `webapp/src/services/eventGroups/eventGroups.service.js` (+ `index.js`), `webapp/src/pages/eventGroups/EventGroups.js` (+ `index.js`), `webapp/src/App.js`, `webapp/src/pages/home/Home.js` (admin button only), `webapp/src/pages/eventConfig/components/EventConfigComponent.js`, `webapp/src/services/events/events.service.js`, `webapp/public/locales/{en,fr}/translation.json`
- **Change:** Build the service, the `/eventGroups` page (Groups card and Events card as described under "Event groups page"), the "Event groups" button in the Home admin block, and the "Event group" select on the event details page (hidden when the organisation has no groups; sends `event_group_id`, `null` for "No group"). Add `event_group_id` to both the `create` and `update` payloads in `events.service.js`. Add all new strings to `en` and `fr`.
- **Acceptance criteria:**
  - An org admin can add, rename, reorder and delete groups, and assign events, and the changes survive a reload.
  - A non-admin visiting `/eventGroups` sees the permission message, and the Home page shows no "Event groups" button.
  - The event details page shows the group select only when groups exist, saves the choice, and saving the page leaves the group unchanged when the select isn't touched.
  - `pnpm run build` passes.
- **Verification:** scenarios 1, 2, 5, 6 and 8.

## 7. Verification scenarios

Seeded data has one upcoming event, `agent-test` (type Event). Scenarios 2–4 and 7 need a second upcoming event: create it as `admin` through "Create New Event" on the home page (key `agent-test-2`, all dates spanning today to a few months ahead), or insert it with psql and delete it afterwards. The `guest` account is redirected away from the home page, so use `user` for the applicant's view.

| # | Role | Start at | Steps | Expected |
| --- | --- | --- | --- | --- |
| 1 | `admin` | `/` | Click "Event groups". Add "Indaba 2027" and "IndabaX 2027" (with French names). Move "IndabaX 2027" up. Rename "Indaba 2027" to "Deep Learning Indaba 2027". Reload. | Both groups listed, IndabaX first, renamed name shown; order and names persist after reload. |
| 2 | `admin` | `/eventGroups` | In the Events card, set `agent-test` to "Deep Learning Indaba 2027" and `agent-test-2` to "No group". Reload. | Selects show the saved values after reload. |
| 3 | `user` | `/` | View Upcoming Opportunities. | "IndabaX 2027" doesn't appear (no events). "Deep Learning Indaba 2027" heading with `agent-test` under it, then "Other opportunities" with `agent-test-2`. |
| 4 | `admin` | `/eventGroups` | Set `agent-test` to "No group". Then as `user` open `/`. | Upcoming Opportunities is a flat list with no headings, as before the feature. |
| 5 | `event-admin` | `/agent-test/eventConfig` | Choose "IndabaX 2027" in "Event group" and save. Reopen the page. Change only the event name and save. | Group shows "IndabaX 2027" after both saves (an untouched select doesn't clear it). Under open question 1 option B, the field is read-only instead. |
| 6 | `admin` | `/eventGroups` | Delete "IndabaX 2027" and confirm. | Group gone; `agent-test` shows "No group" in the Events card; `agent-test` still exists. |
| 7 | `user` | `/` | Switch the UI language to French. | Group headings use the French names; "Other opportunities" is translated. |
| 8 | `user` | `/eventGroups` | Open the page directly. Also `POST /api/v1/event-groups` with the user's token. | Permission message, no group controls; API returns 403. No "Event groups" button on `/`. |

None of these depend on email delivery, Google Docs or Stripe.

## 8. Migration and rollout

- One migration (Task 1): creates `event_group` and adds the nullable `event.event_group_id` with `ON DELETE SET NULL`. No backfill; every existing event starts ungrouped, so the home page doesn't change until an admin creates groups and assigns events.
- No settings or feature flags. The backend can deploy before the webapp: old webapp bundles don't send `event_group_id`, and an absent key leaves the group unchanged.
- Remove `agent-test-2` (or any rows added for verification) from the dev DB afterwards.
