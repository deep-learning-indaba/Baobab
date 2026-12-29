# Event creators for an event group — Design Doc

2026-12-23 · Drafted by Claude for #1488

## 1. Summary

Organisation admins can make a user an **event creator** for an event group (for example "IndabaX 2027"). An event creator can create events in that group, and only that group, without being an organisation admin. They become event admin of every event they create, which gives them the usual event admin pages for it.

**Goals**

- An org admin can add and remove event creators for each event group, on the existing Event groups page (`/eventGroups`).
- An event creator sees "Create New Event" on the home page and can create events whose group is one they create in.
- The creator is event admin of each event they create.
- Nothing changes for org admins, or for users without the new role.

**Non-goals**

- **Admin rights over the whole group.** An event creator gets no access to events in the group that they didn't create. See open question 1.
- **Approval of new events by an org admin.** The issue doesn't ask for it, and an org admin can already edit or reassign any event.
- **Letting event creators add other event creators.** Only org admins manage the role.
- **Emailing users when they get the role.** The org admin can tell them; an email template can be added later.
- **Fixing other weaknesses in `POST`/`PUT /api/v1/event`** (see "Noticed, not changed").

## 2. Current state

| Layer | Where | Relevant detail |
| --- | --- | --- |
| Group model | `api/app/events/models.py` `EventGroup` | Per-organisation (`organisation_id`), JSON `name`, `sort_order`. `Event.event_group_id` nullable FK with `ON DELETE SET NULL`. Built for #1469 ([design](1469-event-groups.md)), which made groups display-only. |
| Event roles | `api/app/events/models.py` `EventRole` (L455) | `(event_id, user_id, role)`, role strings such as `'admin'`, `'reviewer'`, `'registration-admin'`. `Event.add_event_role(role, user_id)` returns False for a duplicate. |
| Permission checks | `api/app/users/models.py` `AppUser._has_admin_role` (L97) | `is_admin` passes every event check. `is_event_admin(event_id)` = `is_admin` or an `'admin'` event role. `AppUser.event_roles` relationship. |
| Create event | `api/app/events/api.py` `EventAPI.post` (L403–512) | Returns 403 unless `current_user.is_admin`. `organisation_id` comes from the request body. `_resolve_event_group(organisation_id)` (L94) reads `event_group_id` from the JSON body and returns 404 `EVENT_GROUP_NOT_FOUND` for a group of another organisation. **Already calls `event.add_event_role('admin', user_id)` (L508)**, so the creator is event admin of a new event today. |
| Edit event | `EventAPI.put` (L514) | Requires `is_event_admin(event.id)`. Any event admin may change `event_group_id` (#1469 resolved question 1). |
| Group API | `api/app/events/event_groups_api.py` | `GET /api/v1/event-groups` (`auth_required`) lists the organisation's groups; writes use `org_admin_required` (`api/app/organisation/api.py` L82: `is_admin` and same organisation). `_find_group(id)` filters by `g.organisation.id`. Delete clears `event_group_id` on events explicitly (SQLite in tests doesn't enforce `ON DELETE`). |
| Session payload | `api/app/users/api.py` `user_info(user, roles)` (L57) | Returned by login, `authenticationrefresh`, signup, and guest-invitation acceptance (`invitedGuest/invitation_api.py` L153). Contains `is_admin` and `roles: [{event_id, role}]`. The webapp keeps it in `localStorage.user`; `App.js` `componentDidMount` refreshes it on every page load. |
| Frontend role helpers | `webapp/src/utils/user.js` | `isEventAdmin(user, event)` etc. read `user.is_admin` and `user.roles`. |
| Home admin buttons | `webapp/src/pages/home/Home.js` L565–586 | One `user.is_admin` block: Create New Event, Email settings, Organisation settings, Event groups. |
| Create/edit page | `webapp/src/pages/eventConfig/components/EventConfigComponent.js` | Route `/eventConfig` (`App.js` L256) is a plain `Route` with no permission check. Loads groups with `eventGroupService.getGroups()`; "Event group" select (L654) offers "No group" plus every group. `onClickCreate` (L136) calls `eventService.create` then `history.goBack()`. |
| Event groups page | `webapp/src/pages/eventGroups/EventGroups.js` | Org-admin page with a Groups card (rename, reorder, delete per row) and an Events card (assign group per event). |
| Seed | `api/app/utils/seed_agent.py` | Accounts `admin` (org admin), `user`, `event-admin`, `reviewer`, `applicant`, `guest`; one event `agent-test`, no groups. |

## 3. Design

### Data model

New table in `api/app/events/models.py`, next to `EventGroup`:

```python
class EventGroupRole(db.Model):
    __tablename__ = 'event_group_role'
    __table_args__ = (
        db.UniqueConstraint('event_group_id', 'user_id', 'role', name='event_group_role_unique'),
    )

    id = db.Column(db.Integer(), primary_key=True)
    event_group_id = db.Column(
        db.Integer(),
        db.ForeignKey('event_group.id', name='event_group_role_event_group_id_fkey', ondelete='CASCADE'),
        nullable=False, index=True)
    user_id = db.Column(db.Integer(), db.ForeignKey('app_user.id'), nullable=False, index=True)
    role = db.Column(db.String(50), nullable=False)  # only 'event-creator' for now

    event_group = db.relationship('EventGroup', foreign_keys=[event_group_id])
    user = db.relationship('AppUser', foreign_keys=[user_id])

    def __init__(self, role, user_id, event_group_id): ...

EVENT_CREATOR_ROLE = 'event-creator'
```

`AppUser` (`api/app/users/models.py`) gains:

```python
event_group_roles = db.relationship('EventGroupRole')

def is_event_creator(self, event_group_id):
    """True if the user may create events in this group (org admins always may)."""
    return self.is_admin or any(
        r.event_group_id == event_group_id and r.role == 'event-creator'
        for r in self.event_group_roles)
```

The `role` column mirrors `EventRole` so a later group-level role (for example the group admin of open question 1) needs no migration.

### API

**Managing event creators.** New resources in `api/app/events/event_groups_api.py`, registered in `api/app/routes.py`. All use `org_admin_required` and look the group up with `_find_group` (404 `EVENT_GROUP_NOT_FOUND` for another organisation's group).

| Method and path | Body | Result |
| --- | --- | --- |
| `GET /api/v1/event-groups/<int:group_id>/creators` | — | `[{user_id, firstname, lastname, email}]` ordered by last name, first name. |
| `POST /api/v1/event-groups/<int:group_id>/creators` | `{"email": "..."}` | Looks the user up with `user_repository.get_by_email(email, g.organisation.id)`. Unknown user, or one with `is_deleted` (the repository method doesn't filter those, so check in the handler) → 404 `USER_NOT_FOUND`. Already a creator → 400 `EVENT_GROUP_INVALID('This user is already an event creator for this group.')`. Otherwise 201 with the updated list. |
| `DELETE /api/v1/event-groups/<int:group_id>/creators/<int:user_id>` | — | 200 with the updated list; 404 `EVENT_GROUP_CREATOR_NOT_FOUND` (new, in `utils/errors.py`) if the user isn't a creator for the group. |

`EventGroupAPI.delete` also deletes the group's `EventGroupRole` rows before deleting the group, for the same SQLite reason as clearing `event_group_id`.

**Session payload.** `user_info()` adds:

```json
"event_group_roles": [{"event_group_id": 3, "role": "event-creator"}]
```

read from `user.event_group_roles` inside `user_info`, so all four callers get it without changes.

**Creating an event.** `EventAPI.post` replaces the `is_admin` check with:

```python
current_user = user_repository.get_by_id(user_id)
group_present, group_id, error = _resolve_event_group(args['organisation_id'])
if not current_user.is_admin:
    # Event creators must create the event in a group they create in, in their own organisation.
    if (error or group_id is None
            or str(args['organisation_id']) != str(current_user.organisation_id)
            or not current_user.is_event_creator(group_id)):
        return FORBIDDEN
```

This runs before the other validation, so a user who may not create events gets 403 and never a validation error. For org admins the existing flow is unchanged (group optional, existing `_resolve_event_group` error handling). `event.add_event_role('admin', user_id)` stays as it is and gives the creator event admin.

`EventAPI.put` does not change.

### Permissions

| Action | Who |
| --- | --- |
| List, add, remove a group's event creators | Org admin (`org_admin_required`) |
| Create an event with no group, or in any group | Org admin (unchanged) |
| Create an event in group G | Org admin, or an event creator for G in the same organisation |
| Everything on an event they created | The creator, through the `'admin'` event role added at creation |
| Events in G created by others | Unchanged: org admins and those events' own admins |

Removing someone's creator role doesn't remove the event admin roles they got for events already created; an event admin removes those on the event's roles page as for any other admin. Deleting a group removes its creator roles; events keep their admins.

### Frontend UX

**Helpers (`utils/user.js`).** `canCreateEvents(user)`: `is_admin` or any `event_group_roles` entry with role `event-creator`. `creatableGroupIds(user)`: the ids of those entries.

**Home (`Home.js`).** Split the admin block: "Create New Event" shows when `canCreateEvents(user)`; Email settings, Organisation settings and Event groups stay `user.is_admin` only.

**Create page (`EventConfigComponent.js`, create mode only).**

- If `!canCreateEvents(user)`, render "You don't have permission to view this page." instead of the form.
- For a non-admin creator, the "Event group" select lists only the groups in `creatableGroupIds(user)` (from `getGroups()`), has no "No group" option, is always shown, and starts on the first allowed group. Validation adds "Choose an event group" if none is selected.
- After a successful create, for every user: fetch `userService.authRefresh()`, store it in `localStorage.user`, then go to the new event's home `/<key>` with a full page load (`window.location.assign`). The full load makes `App` read the refreshed user, so the creator's new `'admin'` role is there and the event admin menu appears.

Edit mode doesn't change: any event admin can still change the group (as in #1469).

**Event groups page (`EventGroups.js`).** Each group row in the Groups card gets a **"Event creators"** button (icon `fa-user-plus`, label shows the count once loaded). It expands a panel under the row:

- a short explanation: "Event creators can create events in this group and become admins of the events they create.";
- the creators: name, email and a remove button (no confirmation; adding back is one step);
- an email `FormTextBox` and an "Add" button; errors (`USER_NOT_FOUND`, already a creator) show under the input;
- empty state: "No event creators. Only organisation admins can create events in this group."

The panel loads `GET .../creators` when first opened. New service functions in `webapp/src/services/eventGroups/eventGroups.service.js`: `getCreators(groupId)`, `addCreator(groupId, email)`, `removeCreator(groupId, userId)`, returning `{data, error}` like the rest of that service.

### i18n, accessibility and edge cases

- New keys in `en` and `fr`: "Event creators", "Add", "Email address", "Remove {{name}}" (aria label), "Choose an event group", the explanation and empty-state sentences above, and the two error messages if shown from the API's `message` (follow the existing pattern in `EventGroups.js`). "Create New Event" and the permission message exist.
- The expand button uses `aria-expanded` and `aria-controls`.
- A creator whose role was removed while the create page is open: the POST returns 403 and the page shows the error.
- A role granted while the user is signed in shows up on their next page load (the `authenticationrefresh` in `App.js`); no re-login needed.
- Event keys are global; a creator choosing a used key gets the existing `EVENT_KEY_IN_USE` error.
- Users of another organisation can't be added: the email lookup is scoped to `g.organisation.id`.

## 4. Decisions

- **The role is per event group, using the #1469 `EventGroup`**: the issue's "group of events (e.g. IndabaX)" is what groups already model, and it avoids a second grouping concept. See open question 2 for the yearly-group consequence.
- **New `event_group_role` table rather than reusing `event_role` with a nullable `event_id`**: every existing `EventRole` query assumes an event, and mixing the two would make them all need an extra filter.
- **Org admins manage creators, on `/eventGroups`**: that page already owns groups, and adding people to a group is an org-level decision.
- **Creators must create in a group they create in; no "No group"**: an ungrouped event would escape the scope the role is meant to limit.
- **The creator's organisation must match `organisation_id`**: `organisation_id` comes from the request body. `_resolve_event_group` already rejects a group of another organisation, but the explicit check keeps the rule visible and doesn't depend on that helper.
- **Editing the group on an existing event stays open to any event admin**: groups grant nothing on existing events (open question 1, option A), so moving one only changes the home page heading. If open question 1 goes to B, this needs revisiting.
- **Removing the creator role keeps their existing event admin roles**: those are ordinary event roles, managed on each event's roles page.
- **After creating, go to the new event's page with a full reload, for everyone**: the creator needs the refreshed session to see the event admin menu, and setting up the event is the usual next step. Org admins previously went back to the previous page.
- **Adding an org admin as a creator is allowed**: harmless, and it saves a special case.
- **No confirmation on removing a creator**: re-adding is one step.

## 5. Open questions

1. **Should an event creator also be admin of the other events in their group?**
   The issue says they "automatically become event admin of any event they create", which suggests only their own.
   - A: Only events they create. No new permission paths; everything else uses the existing event admin role. A group's creators can't see or change each other's events.
   - B: Group admin: `is_event_admin(event_id)` also passes for every event whose `event_group_id` is a group where the user has the role. Fits a regional coordinator overseeing all IndabaX events. But `_has_admin_role` would need the event's group (an extra query on every permission check), the frontend `isEventAdmin` would need the event's group, and moving an event between groups would grant or remove access, so changing an event's group would need to be locked down.
   - Recommendation: A. It's what the issue asks for, and B can be added later as a second role value in the same table.
   - **Resolved: A** (maintainer, design PR #1512).

2. **Is a yearly event group the right unit for the permission?**
   Groups from #1469 are display headings like "IndabaX 2027", so a creator would have to be re-added to "IndabaX 2028" each year.
   - A: Use event groups as they are; org admins add creators to each new group. Simple, and a yearly review of who can create events is arguably good.
   - B: Add a "copy event creators from" option when creating a group. Small addition to A.
   - C: A separate, long-lived "event category" for permissions. More model and UI for a problem that may not exist.
   - Recommendation: A. B can be added later if re-adding people becomes a chore.
   - **Resolved: A** (maintainer, design PR #1512).

## 6. Implementation plan

### Task 1: EventGroupRole model, migration and helpers

- **Depends on:** none
- **Files:** `api/app/events/models.py`, `api/app/users/models.py`, `api/migrations/versions/<rev>_event_group_role.py`, `api/app/utils/testing.py`, `api/app/events/test_event_groups.py`
- **Change:** Add `EventGroupRole` and the `EVENT_CREATOR_ROLE = 'event-creator'` constant exactly as in "Data model" (unique constraint `event_group_role_unique`, FK `event_group_role_event_group_id_fkey` with `ondelete='CASCADE'`, indexes on `event_group_id` and `user_id`). Add `AppUser.event_group_roles` and `AppUser.is_event_creator(event_group_id)`. Add `ApiTestCase.add_event_group_role(user_id, event_group_id, role='event-creator')` to `testing.py`. Write the migration by hand: `down_revision` from `docker-compose run --rm -w /code/api web flask db heads`; `downgrade` drops the table.
- **Acceptance criteria:**
  - `flask db upgrade`, then `flask db downgrade` and `upgrade` again, succeed on the dev DB.
  - `\d event_group_role` shows the unique constraint and `ON DELETE CASCADE` on `event_group_id`.
- **Tests:** `is_event_creator` is True for an org admin with no role, True for a user with the role on that group, False for a user with the role on another group, False for a user with no role.

### Task 2: Event creator management API and session payload

- **Depends on:** Task 1
- **Files:** `api/app/events/event_groups_api.py`, `api/app/routes.py`, `api/app/utils/errors.py`, `api/app/users/api.py`, `api/app/events/test_event_groups.py`, `api/app/users/tests.py`
- **Change:** Add the three `/api/v1/event-groups/<int:group_id>/creators` endpoints from the API table, all `org_admin_required`, groups looked up with `_find_group`. Add `EVENT_GROUP_CREATOR_NOT_FOUND` (404) to `errors.py`. Make `EventGroupAPI.delete` delete the group's `EventGroupRole` rows before the group. Add `event_group_roles: [{event_group_id, role}]` to `user_info()` in `users/api.py`, read from `user.event_group_roles`.
- **Acceptance criteria:**
  - An org admin can add a creator by email (case-insensitive), list creators, and remove one; responses are the creator list shape.
  - Adding an unknown email, or a user of another organisation, returns 404 `USER_NOT_FOUND`; adding the same user twice returns 400 and leaves one row.
  - Removing a user who isn't a creator returns 404.
  - A group of another organisation returns 404 on all three endpoints.
  - A non-admin gets 403 and no token gets 401 on all three.
  - Deleting a group removes its creator rows.
  - `POST /api/v1/authenticate` and `GET /api/v1/authenticationrefresh` include `event_group_roles` (empty list for a user without roles).
- **Tests:** one per acceptance criterion. Capture ids right after creation (see "Avoiding DetachedInstanceError" in `.claude/CLAUDE.md`).

### Task 3: Event creators can create events in their groups

- **Depends on:** Task 1
- **Files:** `api/app/events/api.py`, `api/app/events/tests.py`
- **Change:** In `EventAPI.post`, replace the `is_admin` check with the check shown under "Creating an event": call `_resolve_event_group(args['organisation_id'])` once, near the top; for non-admins return 403 unless there's no group error, `group_id` is not None, `args['organisation_id']` equals the user's `organisation_id`, and `current_user.is_event_creator(group_id)`. Reuse the resolved `group_id` further down (remove the second `_resolve_event_group` call). Org admin behaviour must not change. Keep `event.add_event_role('admin', user_id)`.
- **Acceptance criteria:**
  - An event creator for group G can `POST /api/v1/event` with `event_group_id = G`; the event has `event_group_id = G` and the creator has an `'admin'` `EventRole` on it.
  - The same user gets 403 with no `event_group_id`, with `null`, with a group they aren't a creator of, with a group id of another organisation, and with an `organisation_id` other than their own.
  - A user without any creator role still gets 403.
  - An org admin can still create events with and without a group (existing tests pass).
  - The created event can then be edited by the creator with `PUT /api/v1/event`.
- **Tests:** each acceptance criterion; the 403 cases also check that no event row was created.

### Task 4: Event creators UI on the Event groups page

- **Depends on:** Task 2
- **Files:** `webapp/src/services/eventGroups/eventGroups.service.js`, `webapp/src/pages/eventGroups/EventGroups.js`, `webapp/public/locales/{en,fr}/translation.json`
- **Change:** Add `getCreators`, `addCreator`, `removeCreator` to the service. In the Groups card, add the "Event creators" toggle to each row and the expandable panel described under "Event groups page" (explanation, list with remove buttons, email input with Add, inline errors, empty state). Add the strings to `en` and `fr`.
- **Acceptance criteria:**
  - An org admin can open a group's creators, add a user by email, see them listed, remove them, and the list is right after a reload.
  - Errors for an unknown email and a duplicate show under the input.
  - `pnpm run build` passes.
- **Verification:** scenarios 1, 2, 7 and 8.

### Task 5: Create New Event for event creators

- **Depends on:** Task 2, Task 3
- **Files:** `webapp/src/utils/user.js`, `webapp/src/pages/home/Home.js`, `webapp/src/pages/eventConfig/components/EventConfigComponent.js`, `webapp/public/locales/{en,fr}/translation.json`
- **Change:** Add `canCreateEvents(user)` and `creatableGroupIds(user)` to `utils/user.js`. In `Home.js`, show "Create New Event" when `canCreateEvents(user)`; keep the other admin buttons `is_admin` only. In `EventConfigComponent.js` create mode: permission message when `!canCreateEvents(user)`; for non-admins, restrict the group select to `creatableGroupIds(user)`, drop "No group", preselect the first, always show it, and require it ("Choose an event group"). After a successful create (all users), store the result of `userService.authRefresh()` in `localStorage.user` and `window.location.assign('/' + key)`. Edit mode unchanged.
- **Acceptance criteria:**
  - A user with a creator role sees "Create New Event" but not Email settings, Organisation settings or Event groups.
  - Their create page offers only their groups, with no "No group"; creating lands on `/<key>` with the event admin menu visible, without signing in again.
  - A user without the role sees no button, and `/eventConfig` shows the permission message.
  - An org admin's create page still offers "No group" and every group, and creating works.
  - `pnpm run build` passes.
- **Verification:** scenarios 3, 4, 5 and 6.

## 7. Verification scenarios

The seed has no groups and no creators; scenario 1 creates them through the UI. Use the `user` account as the event creator. Afterwards, remove the events, group and roles created here from the dev DB.

| # | Role | Start at | Steps | Expected |
| --- | --- | --- | --- | --- |
| 1 | `admin` | `/eventGroups` | Add groups "IndabaX 2027" and "Deep Learning Indaba 2027". Open "Event creators" on "IndabaX 2027" and add `claude-user@baobab.test`. Reload and reopen. | Claude User is listed under IndabaX 2027; Deep Learning Indaba 2027 shows the empty state. |
| 2 | `admin` | `/eventGroups` | In IndabaX 2027's creators, add `nobody@baobab.test`, then add `claude-user@baobab.test` again. | An error under the input each time; the list still has one entry. |
| 3 | `user` | `/` | Sign in. Look at the buttons under Upcoming Opportunities. Click "Create New Event". | Only "Create New Event" is shown (no Email settings, Organisation settings, Event groups). The Event group select lists only "IndabaX 2027", with no "No group". |
| 4 | `user` | `/eventConfig` | Fill in an event with key `agent-test-x` (dates from today to a few months ahead) and create it. | Lands on `/agent-test-x` showing the event admin menu, without signing in again. On `/`, the event is under the "IndabaX 2027" heading. `/agent-test-x/eventConfig` opens and saves a name change. |
| 5 | `event-admin` | `/` | Look for "Create New Event", then open `/eventConfig` directly. Also `POST /api/v1/event` with this user's token and `event_group_id` of IndabaX 2027. | No button; the permission message instead of the form; the API returns 403. |
| 6 | `user` | — | `POST /api/v1/event` with the user's token and `event_group_id` of "Deep Learning Indaba 2027", then with no `event_group_id`. | 403 both times; no event created. |
| 7 | `admin` | `/eventGroups` | Remove Claude User from IndabaX 2027. Then as `user`, reload `/`. | No "Create New Event" button for `user`; `user` can still open `/agent-test-x/eventConfig`. |
| 8 | `admin` | `/eventGroups` | Re-add Claude User to IndabaX 2027, then delete the IndabaX 2027 group. As `user`, reload `/`. | Group gone, `agent-test-x` ungrouped; no "Create New Event" for `user`; `user` is still admin of `agent-test-x`. |

None of these depend on email delivery, Google Docs or Stripe.

## 8. Migration and rollout

- One migration (Task 1) creating `event_group_role`. No backfill: nobody has the role until an org admin adds them, so nothing changes on deploy.
- The backend can deploy before the webapp: old bundles ignore `event_group_roles`, and creation stays org-admin-only in their UI.

## Noticed, not changed

- `POST /api/v1/event` lets an org admin pass any `organisation_id`, and `PUT /api/v1/event` lets an event admin change an event's `organisation_id`; neither is checked against the user's organisation. This design checks it for event creators only.
- The `/eventConfig` route has no permission check today and relies on the API's 403; Task 5 adds one for create mode.
