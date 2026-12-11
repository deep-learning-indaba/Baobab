# Organisers directory — Design Doc

2026-12-11 · Drafted by Claude for #1484

## 1. Summary

Event admins can record an event's organisers in Baobab: the event's committees (ordered, optionally nested one level), a role list they can extend from a dropdown, and who sits on which committee in which role. A person can be linked to their Baobab account, but doesn't have to be. A public, unauthenticated endpoint serves the result as JSON for the website's WordPress plugin, the same way the programme is published. Organisers choose whether their own profile details appear publicly through a new "public website" profile visibility level.

The work ships as two PRs. Part 1 (Tasks 1–8) holds everything except the profile setting. Part 2 (Task 9) adds the setting once #1454, which rewrites the same profile files, has merged.

**Goals**

- An event admin can create, rename, nest, reorder and delete committees. Names can be given in each of the event's languages. A committee can have an email, optionally shown publicly.
- An event admin can add a person to a committee by name, pick their role from a dropdown (or add a new role there), reorder members and remove them. They can link a person to their Baobab account by searching accounts by name (§9).
- One person can sit on several committees with a different role on each, and is still one organiser record per event.
- An event admin can record each organiser's email (optional, usually the Indaba address, optionally public) and gender (never public).
- `GET /api/v1/public/organisers/<event_key>` returns committees and members in order, with profile details only for people who chose the public level.
- The current Committees Google Doc can be loaded once with a `flask` command.

**Non-goals**

- **The WordPress plugin.** It lives outside this repo.
- **Profile photos.** #1454 adds upload to My Profile; this design reads `member_profile.photo_url` as #1454 leaves it.
- **A My Profile link for organisers who aren't guests.** Today only confirmed guests see one (`EventNav.js` L135–138, `EventHome.js` L269–272). The page and `/api/v1/profile` work for any signed-in user, so organisers get the direct URL in the rollout message. The PR notes that organisers need a way to reach My Profile, for #1454 or a follow-up.
- **Internal extras of the current Apps Script:** team-wide gender and country counts, copy-email buttons and the doc's consistency checks. The stored fields allow them later.
- **New or returning status.** It can be derived from earlier events' committees once those are in Baobab.
- **Syncing from the Google Doc.** Baobab replaces it; the import runs once.
- **Accounts for people who don't have one.** They are listed without an account until an admin links one (§9).

## 2. Current state

| Layer | Where | Relevant detail |
| --- | --- | --- |
| Closest admin CRUD | `api/app/events/event_groups_api.py`, tests `api/app/events/test_event_groups.py` | Newest module (2026-12-04). Stores names as a JSON `{lang: name}` column and validates them in `_validate_name`. Lists are ordered by `(sort_order, id)`. `PUT .../order` takes `{"ordered_ids": [...]}`, which must be an exact permutation. Rows are renumbered on delete. It calls `db.session` directly, with no repository. Cross-organisation tests: L13–21, L131–168. |
| Organisation-scoped admin check | `api/app/organisation/api.py` `org_admin_required` (L82–92) | Reloads the user and requires `user.organisation_id == g.organisation.id`. |
| Event role checks | `api/app/users/models.py` `_has_admin_role` (L97), `is_event_admin`; `api/app/documents/mixins.py` `event_admin_required_from_path` (L50–75) | `_has_admin_role` returns true for **any** site admin, whatever their organisation. Tokens carry no organisation. `event_admin_required_from_path` returns 401 without a token and 403 unless the user passes `is_event_admin(event_id)`. |
| Public endpoint precedent | `api/app/programme/api.py` `PublicProgrammeAPI` (L487), route `routes.py` L203, tests `programme/tests.py` L581–612 | No auth decorator. Separate `_serialize_*_public` functions leave out contact details. Uses `event.resolve_language(language)`. |
| Organisation resolution | `api/app/__init__.py` `get_domain` (L29–45), `populate_organisation` | `g.organisation` comes from the caller's `Origin` or `Referer`. Without either, the request gets 400, except in tests, where it resolves to the `org` organisation. Event keys are unique across organisations (`events/models.py` L43). |
| Event languages | `api/app/events/models.py` L211–231 | `effective_languages`, `primary_language`, `supports_language`, `resolve_language`. |
| Accounts | `api/app/users/models.py` `AppUser`, `users/repository.py` `get_by_email(email, organisation_id)` | `get_by_email` is case-insensitive and scoped to the organisation. Other fields used: `full_name`, `verified_email`, `active`, `is_deleted`. The legacy `user_gender` column hasn't been written since 2020 and is read only by `documents/resolver.py` L331, so it isn't reused. |
| Profiles | `api/app/profiles/models.py` `MemberProfile`, `MemberProfileLink`; `profiles/api.py`; `profiles/repository.py` | One profile per user (not per event), with `affiliation`, `country`, `pronouns`, `photo_url`, and links by `link_type`. On `develop`, `photo_url` accepts any string (L105–106), and `set_links` (L31–38) doesn't check URLs. `visibility` is `'community'` or `'hidden'`; PUT accepts only those two (L107). Every reader filters with `!= 'hidden'` (`profiles/repository.py` L63, `profiles/api.py` L147, `connections/api.py` L35), so a third value stays visible to attendees. |
| #1454 (unmerged, `origin/claude/feature-1433-profile-picture`) | | Makes `photo_url` a 32-hex file id. Rewrites `profiles/api.py` around L105–107 and `MyProfile.js`. Adds merge migration `2d9a64c8f135` with `down_revision = ('7c1d4e9a2b58', 'e1d5b3a9c7f2')`. Also edits `EventNav.js`, `EventHome.js` and both `translation.json` files. |
| #1477 (design only, `origin/claude/feature-1476-user-lookup-question`) | | Plans `resolve_lookup_user(email, organisation_id)` in a new `api/app/forms/user_lookup.py`, tested in `api/app/forms/tests/test_user_lookup.py`. Its `verified_email` rule is still an open question there. |
| CLI precedent | `api/app/utils/seed_agent.py`, registered by import in `api/app/__init__.py` L22; test `api/app/utils/test_seed_agent.py` | `@app.cli.command` with click options, idempotent, tested through `app.test_cli_runner()`. |
| Errors | `api/app/utils/errors.py` | `(dict, status)` tuples under a `# Section` comment; a function when the message varies (`EVENT_GROUP_INVALID(message)`). |
| Migrations | `api/migrations/versions/`, single head `7c1d4e9a2b58` today | Hand-written, with a random hex revision, string columns plus a constants class instead of Postgres enums, and named constraints. |
| Admin page template | `webapp/src/pages/eventGroups/EventGroups.js`, `webapp/src/pages/documents/DocumentsAdmin.js` | Function components with hooks, JSX and `useTranslation`. Use `components/ui` (`Button`, `Badge`, `Card`), `FormTextBox`, `FormSelect`, up/down buttons and a per-row "Saved". `DocumentsAdmin` is event-scoped and uses `ConfirmModal`. `ProgrammeEditor.js` is a class built with `React.createElement`, so it isn't a template. |
| Service template | `webapp/src/services/eventGroups/eventGroups.service.js` | A module-private `request()` wrapper returning `{data, error, statusCode}`. New services copy it. |
| Routing and nav | `webapp/src/pages/eventHome/EventHome.js` (`programmeEditor` route ~L895), `webapp/src/components/EventNav.js` Event Admin section (L89–106), `webapp/src/utils/user.js` `isEventAdmin` | Admin pages have no page-level guard. The sidebar hides the link and the API returns 403. |
| Languages in the UI | `webapp/src/utils/eventLanguages.js` `getEventLanguages(event, organisation)` | Primary language first. |
| Dropdown with "create" | `webapp/src/pages/eventApp/MyProfile.js` (interests), `profiles/api.py` `ProfileInterestsAPI.post` (L218–232) | `react-select/lib/Creatable` with `onCreateOption`. The API returns the existing tag when its primary-language name matches case-insensitively. |
| i18n | `webapp/public/locales/{en,fr}/translation.json` | Flat; keys are the English text; new keys are appended at the end; `{{name}}` interpolation. Existing keys such as "Saved", "Delete", "Edit", "Remove" and "None" are reused. |

## 3. Design

### Data model

The new module `api/app/organisers/` defines these models in `models.py`. All of them belong to an event.

```python
class OrganiserGender:
    FEMALE = 'female'
    MALE = 'male'
    OTHER = 'other'
    PREFER_NOT_TO_SAY = 'prefer_not_to_say'
    ALL = (FEMALE, MALE, OTHER, PREFER_NOT_TO_SAY)


class OrganiserCommittee(db.Model):
    __tablename__ = 'organiser_committee'

    id = db.Column(db.Integer(), primary_key=True)
    event_id = db.Column(db.Integer(), db.ForeignKey('event.id'), nullable=False, index=True)
    # {language code: text}, with at least the event's primary language.
    name = db.Column(db.JSON(), nullable=False)
    # Optional section heading on the website, e.g. {"en": "Leadership", "fr": "Direction"}.
    heading = db.Column(db.JSON(none_as_null=True), nullable=True)
    # One level of nesting only: a parent never has a parent itself.
    parent_id = db.Column(db.Integer(), db.ForeignKey('organiser_committee.id'), nullable=True)
    email = db.Column(db.String(255), nullable=True)
    show_email = db.Column(db.Boolean(), nullable=False, default=True)
    # Position among committees with the same parent_id.
    sort_order = db.Column(db.Integer(), nullable=False, default=0)

    memberships = db.relationship('OrganiserMembership', back_populates='committee',
                                  cascade='all, delete-orphan', lazy='selectin',
                                  order_by='OrganiserMembership.sort_order, OrganiserMembership.id')


class OrganiserRole(db.Model):
    __tablename__ = 'organiser_role'

    id = db.Column(db.Integer(), primary_key=True)
    event_id = db.Column(db.Integer(), db.ForeignKey('event.id'), nullable=False, index=True)
    name = db.Column(db.JSON(), nullable=False)


class Organiser(db.Model):
    """A person on at least one of the event's committees. The row is removed with its last membership."""
    __tablename__ = 'organiser'
    __table_args__ = (db.UniqueConstraint('event_id', 'user_id', name='uq_organiser_event_user'),)

    id = db.Column(db.Integer(), primary_key=True)
    event_id = db.Column(db.Integer(), db.ForeignKey('event.id'), nullable=False, index=True)
    name = db.Column(db.String(200), nullable=False)  # see §9 for when it is shown
    email = db.Column(db.String(255), nullable=True)
    user_id = db.Column(db.Integer(), db.ForeignKey('app_user.id'), nullable=True, index=True)
    show_email = db.Column(db.Boolean(), nullable=False, default=False)
    gender = db.Column(db.String(20), nullable=True)  # OrganiserGender

    user = db.relationship('AppUser', foreign_keys=[user_id])
    memberships = db.relationship('OrganiserMembership', back_populates='organiser',
                                  cascade='all, delete-orphan', lazy='selectin')


class OrganiserMembership(db.Model):
    __tablename__ = 'organiser_membership'
    __table_args__ = (db.UniqueConstraint('organiser_id', 'committee_id', name='uq_organiser_membership'),)

    id = db.Column(db.Integer(), primary_key=True)
    organiser_id = db.Column(db.Integer(), db.ForeignKey('organiser.id'), nullable=False, index=True)
    committee_id = db.Column(db.Integer(), db.ForeignKey('organiser_committee.id'), nullable=False, index=True)
    role_id = db.Column(db.Integer(), db.ForeignKey('organiser_role.id'), nullable=False)
    sort_order = db.Column(db.Integer(), nullable=False, default=0)

    organiser = db.relationship('Organiser', back_populates='memberships')
    committee = db.relationship('OrganiserCommittee', back_populates='memberships')
    role = db.relationship('OrganiserRole')
```

`localised(texts, language, primary)` returns, in order of preference:
1. `texts[language]`, if it isn't empty;
2. `texts[primary]`, if it isn't empty;
3. the first non-empty value;
4. `''`.

Name matching (role de-duplication, the import) loads the event's rows and compares in Python. Postgres has no equality operator for `json`, so a SQL filter on these columns would pass under SQLite and fail in production. For the same reason, queries must not use `DISTINCT` or `UNION` over these tables.

### API

All endpoints live in the new `api/app/organisers/api.py`, registered in `api/app/routes.py`. The errors go in a new `# Organisers` section of `api/app/utils/errors.py`:

| Error | Status | Notes |
| --- | --- | --- |
| `ORGANISER_COMMITTEE_NOT_FOUND` | 404 | |
| `ORGANISER_ROLE_NOT_FOUND` | 404 | |
| `ORGANISER_NOT_FOUND` | 404 | |
| `ORGANISER_MEMBERSHIP_NOT_FOUND` | 404 | |
| `ORGANISER_ACCOUNT_NOT_ELIGIBLE` | 400 | |
| `ORGANISER_ACCOUNT_ALREADY_LINKED` | 409 | The body carries `organiser_id` and `name`. |
| `ORGANISER_ALREADY_MEMBER` | 409 | |
| `ORGANISER_ROLE_IN_USE` | 409 | |
| `ORGANISER_COMMITTEE_HAS_SUBCOMMITTEES` | 409 | |
| `ORGANISERS_INVALID(message)` | 400 | A function, since the message varies. |

**Permission decorator.** Admin endpoints all start with `/api/v1/events/<int:event_id>` and use one decorator, `organiser_editor_required`. It checks, in this order:
1. A valid token, else 401.
2. The event exists and `event.organisation_id == g.organisation.id`, else 404 `EVENT_NOT_FOUND`.
3. The user, reloaded from the DB, has `user.organisation_id == event.organisation_id` **and** `is_event_admin(event_id)`, else 403. The organisation check is what stops a site admin of another organisation, whom `_has_admin_role` would otherwise let through.

**Lookups.** Every child lookup is scoped to the event, so an id from another event returns 404:
- Committees, roles and organisers: filter by `event_id`.
- Memberships: join through their committee.

| Method and path (after `/api/v1/events/<event_id>`) | Body | Result |
| --- | --- | --- |
| `GET /organisers` | — | Editor payload: `{committees, roles, organisers}` (below), names as stored dicts. |
| `POST /organiser-committees` | `{name, heading?, parent_id?, email?, show_email?}` | 201 committee, placed last among its siblings. |
| `PUT /organiser-committees/<id>` | same keys; an absent key is unchanged, `null` clears | 200 committee. A changed `parent_id` places it last among its new siblings and renumbers the old ones. |
| `DELETE /organiser-committees/<id>` | — | 409 if it has sub-committees. Otherwise deletes it and its memberships, removes organisers left with no membership, and renumbers its siblings. 200 `{}`. |
| `PUT /organiser-committees/order` | `{parent_id, ordered_ids}` | `ordered_ids` must be an exact permutation of the committees with that `parent_id` (`null` for top level), else 400. 200 ordered list. |
| `POST /organiser-roles` | `{name}` | 201 role. If a role's primary-language name already matches case-insensitively, returns that role with 200. |
| `PUT /organiser-roles/<id>` | `{name}` | 200 role. |
| `DELETE /organiser-roles/<id>` | — | 409 `ORGANISER_ROLE_IN_USE` if any membership uses it. 200 `{}`. |
| `POST /organiser-committees/<id>/members` | `{organiser_id, role_id}` or `{name, email?, role_id}` | Adds an existing person of the event, or creates a new one (auto-linked when `email` matches an eligible account). The membership goes last in the committee. 201 `{membership, organiser}`. 409 `ORGANISER_ALREADY_MEMBER` or `ORGANISER_ACCOUNT_ALREADY_LINKED`. Full rules in §9. |
| `PUT /organiser-memberships/<id>` | `{role_id}` | 200 membership. |
| `DELETE /organiser-memberships/<id>` | — | Removes the seat and renumbers. If it was the person's last seat, also removes their `Organiser` row (their email, gender and account link go with it). 200 `{"organiser_removed": bool}`. |
| `PUT /organiser-committees/<id>/members/order` | `{ordered_ids}` | Exact permutation of that committee's membership ids. 200 ordered list. |
| `PUT /organisers/<id>` | `{name?, email?, show_email?, gender?, user_id?}`; absent key unchanged; `null` clears `email`/`gender` and unlinks `user_id`; `name` can't be blank | 200 organiser. Linking rules in §9. |
| `GET /organiser-account-search?q=` | — | Up to 8 linkable accounts matching a name or an exact email, with `has_more`. Rules in §9. |

Editor payload shape:

```json
{
  "committees": [{"id": 3, "name": {"en": "Program Committee", "fr": "Comité du programme"},
                  "heading": {"en": "Organising Committee"}, "parent_id": null,
                  "email": "pc@example.org", "show_email": true, "sort_order": 1,
                  "members": [{"id": 12, "organiser_id": 41, "role_id": 2, "sort_order": 0}]}],
  "roles": [{"id": 2, "name": {"en": "Co-chair", "fr": "Coprésident·e"}, "in_use": true}],
  "organisers": [{"id": 41, "name": "Ada Lovelace", "entered_name": "Ada Lovelace",
                  "user_id": 7, "account_email": "ada@example.org", "account_status": "active",
                  "email": "ada@deeplearningindaba.com", "show_email": false,
                  "gender": "female", "profile_public": false, "committee_ids": [3]}]
}
```

Committees come back parents first in `sort_order`, each followed by its children in `sort_order`. Roles come back sorted by primary-language name.

**Validation.**
- **Names and headings:**
  - a dict whose keys are in `event.effective_languages`
  - the primary language is required for names, optional for headings
  - values are stripped and at most 100 characters (60 for roles)
  - blank secondary languages are dropped
- **`email` and `indaba_email`:** optional, at most 255 characters, with exactly one `@` and text on both sides.
- **`parent_id`:**
  - must be a committee of the same event, and not the committee itself
  - the parent must have no parent
  - a committee that has sub-committees can't be given a parent
- **`gender`:** one of `OrganiserGender.ALL`, or `null`.
- **`role_id`:** a role of the same event.

**Account lookup.** `resolve_lookup_user(email, organisation_id)` returns the account whose email matches after stripping, compared case-insensitively through `UserRepository.get_by_email`, if all of these hold:
- the account is in the same organisation
- `active` is true
- `is_deleted` is false
- `verified_email` is true

Requiring a verified email stops an admin from linking an account that someone registered with another person's address and never verified. The helper goes in `api/app/forms/user_lookup.py`, where #1477 plans it, so the two features share one function. If #1477's helper has merged first, Task 2 is skipped. The tests go in `api/app/organisers/tests/test_lookup.py`, so the two branches don't both add the same test file.

**Public endpoint.** `GET /api/v1/public/organisers/<string:event_key>?language=`, class `PublicOrganisersAPI`, intentionally unauthenticated.

```json
{
  "event_key": "indaba2027",
  "committees": [
    {
      "id": 3,
      "name": "Program Committee",
      "heading": "Organising Committee",
      "parent_id": null,
      "email": "pc@example.org",
      "members": [
        {
          "organiser_id": 41,
          "name": "Ada Lovelace",
          "role": "Co-chair",
          "email": null,
          "profile": {
            "photo_url": "https://<api host>/api/v1/file?filename=<file id>&disposition=inline",
            "affiliation": "…",
            "country": "…",
            "pronouns": "…",
            "linkedin": "https://www.linkedin.com/in/…"
          }
        }
      ]
    }
  ]
}
```

- **Errors:** 404 `EVENT_WITH_KEY_NOT_FOUND` if the key is unknown or the event isn't in `g.organisation`. Event keys are already unique across organisations, so this is consistency rather than access control.
- **Ordering:** committees are in display order (each parent followed by its children). Members are in `sort_order`.
- **Language:** text is resolved with `event.resolve_language(language)` and `localised(...)`.
- **Emails:**
  - A committee's `email` is the value when `show_email` is on, else `null`.
  - A member's `email` is their `indaba_email` when `show_email` is on, else `null`.
- **`profile`:** `null` unless the member's `member_profile.visibility == 'public'`. Inside it:
  - `photo_url` is an absolute URL built from `request.url_root` when the stored value is a 32-hex file id, else `null`. Other values could be arbitrary URLs set through the API on `develop`.
  - `linkedin` is the stored LinkedIn link only if it matches `^https://([a-z]+\.)?linkedin\.com/`, else `null`.
  - Other link types aren't returned.
- **Names:** each member's `name` is the display name (§9): the linked account's name, or the typed name when there is no usable account. Nobody is skipped.
- **Never returned:** the account email, `user_id`, gender, the raw `show_email` flags.
- **Queries:** the payload is built with one query per table (committees with memberships and roles, organisers with users, profiles with links via `IN (...)`), so the number of queries doesn't grow with the number of people.
- **Plugin requirements:** the plugin must send an `Origin` or `Referer` on the organisation's domain, as for the programme endpoint, and must escape every text field.

### Profile visibility (Part 2)

`member_profile.visibility` gains `'public'`. It is visible to attendees, as `'community'` is, and is also included in the public organisers endpoint. The changes:
- `PUT /api/v1/profile` accepts `'public'`.
- Readers need no change, because they filter with `!= 'hidden'`.
- My Profile replaces the "Show my profile to other attendees" checkbox with three choices: **Hidden**, **Other attendees**, and **Other attendees and the public website**. A hint says the website only lists organisers.

These are the same lines and file #1454 rewrites, so this work is a separate PR made after #1454 merges. Until then, the public endpoint already reads `'public'` but nobody can set it, so `profile` is `null` for everyone. Part 1's tests set the value directly in the DB.

### Import

`flask import-organisers --event-key <key> --file <path.json> [--dry-run]`, in `api/app/organisers/importer.py`, registered from `api/app/__init__.py` next to `seed_agent`. The event is found by its key, and its organisation is used for the account lookups. Input:

```json
{
  "committees": [
    {
      "name": {"en": "Applications"},
      "heading": {"en": "Committees"},
      "parent": null,
      "email": "applications@example.org",
      "members": [
        {"name": "Ada Lovelace", "emails": ["ada@example.org", "ada@deeplearningindaba.com"],
         "indaba_email": "ada@deeplearningindaba.com", "role": "Chair", "gender": "female"}
      ]
    }
  ]
}
```

- **Into an empty list only.** It refuses when the event already has people (§9). Committees and roles are still matched create-only:
  - committees by primary-language name and parent;
  - roles by primary-language name, case-insensitively.
- **People.** A member matches an account through the first address in `emails` that `resolve_lookup_user` resolves. Otherwise they are matched by name against people already created in this run, and failing that they are created without an account. The output lists people added without an account and every match made by name.
- **`--dry-run`** prints what it would create, then rolls back.
- **No profile writes.** It never writes to `member_profile`: country, photo and affiliation stay under each person's control.
- **The JSON comes from outside this repo.** A small `exportForBaobab()` function needs to be added to the existing Apps Script. It reuses the script's doc reader and parser, but keeps each person's gender and all their emails, which the web app strips (`Parser.gs` L79–80). This is a pre-rollout step for the script's maintainer.

### Permissions

| Action | Who |
| --- | --- |
| Everything under `/api/v1/events/<event_id>/organiser…` | Event admins of the event, and site admins of the event's own organisation, through `organiser_editor_required` (see open question 1). |
| `GET /api/v1/public/organisers/<event_key>` | Anyone. |
| Choosing the "public website" level | Each person, for their own profile (Part 2). |

### Frontend UX

**Service.** `webapp/src/services/organisers/organisers.service.js` (+ `index.js`), with a copy of the `request()` wrapper from `eventGroups.service.js`. Functions:
- `getOrganisers`
- committees: `createCommittee`, `updateCommittee`, `deleteCommittee`, `reorderCommittees`
- roles: `createRole`, `updateRole`, `deleteRole`
- members: `addMember`, `updateMember`, `removeMember`, `reorderMembers`
- `updateOrganiser`

**Page.** `webapp/src/pages/organisers/OrganisersAdmin.js` (+ `index.js`): a function component with hooks in the `EventGroups`/`DocumentsAdmin` style, taking props `event`, `organisation` and `user`. It is routed at `${match.path}/organisers` in `EventHome.js`, with an **Organisers** link in the Event Admin section of `EventNav.js`. One `getOrganisers` call loads everything. Each change saves immediately and updates state from the response.

1. **Header:** "Organisers", one sentence on what the page does, and the public data URL (`<API>/api/v1/public/organisers/<event key>`) as text, for whoever maintains the website.
2. **Committees card:** committees in display order, with sub-committees indented under their parent.
   - **Each row:**
     - the name in the UI language, and the heading as a badge
     - the committee email, with a "Public" or "Private" badge
     - the member count
     - up/down buttons, which move among siblings
     - edit, and delete with a `ConfirmModal`
   - **Edit** opens inline fields:
     - one `FormTextBox` per event language for the name (primary language required), and the same for the heading
     - a parent `FormSelect`: "None", plus the top-level committees
     - the email, with a "Show on the website" checkbox
   - **Expanding a committee** lists its members: name, account email, a role picker, up/down, and remove with a `ConfirmModal`. When this is the person's last committee, the confirmation adds that their email, gender and account link will be removed too.
   - **Role picker:** a `Creatable` select of the event's roles. Creating an option calls `createRole` with the primary-language name and selects the result.
   - **"Add person":** a name picker over the event's people (or a new name), an optional email for a new person, the role picker and an Add button (§9).
3. **People card:** one row per organiser of the event:
   - name, account status (linked, deactivated or not linked) with Link/Unlink and Find account (§9), and their committees
   - an "Email shown on the website" input with a "Show on the website" checkbox
   - a gender select: Female, Male, Other, Prefer not to say, Not recorded
   - a "Public profile" or "Profile not public" badge
   - a per-row Save, with a brief "Saved"
4. **Roles card:** each role with rename (one input per language) and delete. A role in use has its delete button disabled, with the hint "In use".

**Error messages** are chosen on the page by status code and endpoint and shown through `t()`; the API's English messages are never displayed:

| Case | Message |
| --- | --- |
| Account not found | "No verified Baobab account uses that email. Ask them to sign up first." |
| Already a member | "They are already on this committee." |
| Committee has sub-committees | "Move or delete its sub-committees first." |
| Stale reorder (400) | "The list changed; please try again." (reloads the page data) |
| Anything else | "Something went wrong. Please try again." |

### i18n, accessibility and edge cases

- Every new string goes through `t()`, with entries appended to `en` and `fr`. Existing keys are reused where they already exist.
- Gender options are hard-coded with `t()`. The unused `getGenderOptions` content endpoint has a French branch with no `return`, so it serves the English list.
- Icon buttons get `aria-label`s that include the name ("Move {{name}} up").
- A committee name missing in the UI language falls back to the primary language, then to any language.
- Deleting a committee also removes organisers who were only on that committee. The confirmation says how many people that is.

## 4. Decisions

- **Code structure:**
  - **A separate `organisers` module with its own tables** (option B, chosen on #1484): the programme code stays untouched. The account link was originally required; since §9 it is optional, as on `Speaker`, and B still holds.
  - **Names and headings as JSON `{lang: text}`:** the same as `event_group.name`; no migration is needed if a language is added.
  - **Committees, roles and organisers all per event:** committees and their names change every year.
  - **Event-scoped paths** (`/api/v1/events/<event_id>/...`) with one permission decorator: the answer to open question 1 then changes one function.
- **Committee structure and ordering:**
  - **One level of committee nesting:** enough for sub-teams such as a visa team, and it keeps ordering and rendering simple.
  - **`sort_order` among siblings:** up/down and the order endpoint work within one parent. There is no global list to keep consistent.
- **Roles:**
  - **Roles are an event-level list created from the dropdown:** this matches the "open vocabulary" in the issue.
  - **A role in use can't be deleted:** so memberships never point at nothing.
  - **Duplicates by case are merged:** "chair" returns the existing "Chair".
  - **Roles are sorted by name:** nobody needs to order them by hand.
- **Membership role is required:** every listed person has a role to show.
- **Organiser records:**
  - **An `Organiser` exists only while they hold a seat:** this avoids orphaned records, and the gender of people no longer on any committee isn't kept.
  - **Moving someone:** add the new seat first, then remove the old one, so their email, gender and account link are kept.
- **Gender and new/returning status stay off the public endpoint; new/returning isn't stored:** see #1484.
- **Public output and privacy:**
  - **Profile details are public only at the `'public'` visibility level:** people consent to the website themselves. Name and role are always public, as on today's organisers page.
  - **The public profile is limited to a file-id photo and a LinkedIn URL:** on `develop` these fields hold unchecked user input, and the issue asks only for LinkedIn.
  - **Two PRs:** Part 2 changes only the profile files #1454 rewrites, so it waits for #1454 without blocking the rest.
- **UI conventions:**
  - **Up/down buttons, not drag and drop:** no DnD library is installed, and the newer pages use buttons.
  - **`ConfirmModal`, not `window.confirm`:** the newer event-scoped admin pages use it.
- **Import:**
  - **A create-only CLI command, not an upload page:** it runs once, can safely run again, is easy to test, and adds no UI. It needs someone with production access to run it.
  - **The import never writes to profiles:** they belong to their owners.

## 5. Open questions

1. **Who can edit organisers?**
   - A: event admins only (as designed).
   - B: the existing `programme-editor` role, as well as event admins. A one-line change to the decorator.
   - C: a new `organiser-editor` role, as well as event admins. It would be added the way `programme-editor` is: in `users/models.py`, `EventRoleAdminComponent.js` and `utils/user.js`, plus its own sidebar section.
   - D: committee chairs edit their own committee. This needs a chair flag per role and a permission check per committee. Recommend against it for now.
   - Recommendation: C if someone other than the event admins (e.g. an assistant) will maintain the list; otherwise A.
2. **Does the JSON shape work for the WordPress plugin?** In particular:
   - one object with `committees`, where sub-committees are flat entries with a `parent_id` rather than nested
   - `profile: null` for people who haven't opted in
   - a request header (`Origin` or `Referer`) on the organisation's domain

   Recommendation: keep it flat; the plugin can group by `parent_id`.

## 6. Implementation plan

Part 1 is Tasks 1–8 on `claude/feature-1484-organisers-directory`. Its PR says "Part of #1484". Part 2 is Task 9 on its own branch, after #1454 merges, and its PR says "Closes #1484". Branches are updated by merging `develop`, never by rebasing once a reviewer has commented.

### Task 1: Models, migration and test helpers

- **Depends on:** none
- **Files:**
  - `api/app/organisers/__init__.py`
  - `api/app/organisers/models.py`
  - `api/migrations/versions/<rev>_organisers.py`
  - `api/app/utils/testing.py`
  - `api/app/organisers/tests/__init__.py`
  - `api/app/organisers/tests/test_models.py`
- **Change:**
  - Add the four models, `OrganiserGender` and `localised()` as in "Data model".
  - The models are registered for `db.create_all()` through `organisers/api.py` importing them, as `routes.py` → `programme/api.py` → `programme/models.py` does. Until Task 3 adds the API, the model tests import them directly.
  - Write the migration by hand, with `down_revision` taken from `flask db heads`:
    - `upgrade` creates the four tables with their indexes and named unique constraints
    - `downgrade` drops them in reverse order
    - if #1454 merges first, merge `develop` and re-point `down_revision` to the new single head
  - Add `ApiTestCase` helpers. Each returns the object and takes plain ids:
    - `add_organiser_committee(event_id, name, parent_id=None, email=None, show_email=True, sort_order=0)`
    - `add_organiser_role(event_id, name)`
    - `add_organiser(event_id, user_id, indaba_email=None, show_email=False, gender=None)`
    - `add_organiser_membership(organiser_id, committee_id, role_id, sort_order=0)`
- **Acceptance criteria:**
  - On the dev DB, `flask db upgrade`, then `flask db downgrade` and `upgrade` again, all succeed.
  - `flask db heads` shows one head.
  - Deleting a committee through the ORM deletes its memberships; deleting an organiser deletes theirs.
- **Tests:**
  - `localised`: requested language, primary-language fallback, any-language fallback, empty dict.
  - The unique constraints.
  - The cascades above.

### Task 2: Account lookup helper

- **Depends on:** none (skip this task if #1477's helper has merged; import it instead)
- **Files:** `api/app/forms/user_lookup.py`, `api/app/organisers/tests/test_lookup.py`
- **Change:** `resolve_lookup_user(email, organisation_id)` with the rules under "Account lookup".
- **Acceptance criteria:**
  - Each failing rule returns `None`: another organisation, inactive, deleted, unverified, or no match.
  - A matching email with a different case and surrounding spaces returns the user.
- **Tests:** one per rule, plus the positive case.

### Task 3: Committees and roles API

- **Depends on:** Task 1
- **Files:**
  - `api/app/organisers/api.py`
  - `api/app/routes.py`
  - `api/app/utils/errors.py`
  - `api/app/organisers/tests/test_admin_api.py`
- **Change:**
  - `organiser_editor_required`, with the three checks in order.
  - `GET /organisers`, returning all three lists, with `in_use` on roles and an empty `organisers` list for now.
  - The committee and role endpoints in the API table, with the validation rules.
- **Acceptance criteria:**
  - **Committees:**
    - Create, rename, nest, reorder within a parent, re-parent (the committee lands last), and delete.
    - Nesting rules return 400 for: a parent that has a parent, a committee from another event, the committee itself, and giving a parent to a committee that has children.
    - Deleting a committee with sub-committees returns 409 and changes nothing.
    - `PUT /organiser-committees/order` with a missing, extra or duplicate id, or with an id under another parent, returns 400 and changes nothing.
  - **Roles:**
    - Create, rename and delete.
    - Creating "chair" when "Chair" exists returns the existing role.
    - Deleting a role in use returns 409.
  - **Permissions:**
    - No token: 401.
    - User without the role: 403.
    - **Site admin of another organisation: 403.**
    - Event of another organisation: 404.
    - Committee or role id from another event: 404.
- **Tests:** one per criterion, plus name validation: missing primary language, unknown language code, a value that's too long, and a blank secondary language being dropped. Copy the `self.call` / `self.data` helpers and the other-organisation setup from `test_event_groups.py` (L13–21, L131–168). Capture ids right after creating each row.

### Task 4: Organisers and memberships API

- **Depends on:** Tasks 2 and 3
- **Files:**
  - `api/app/organisers/api.py`
  - `api/app/routes.py`
  - `api/app/utils/errors.py`
  - `api/app/organisers/tests/test_admin_api.py`
- **Change:**
  - The member, membership and organiser endpoints in the API table.
  - The `organisers` list in `GET /organisers`, with `name`, `account_email`, `profile_public` and `committee_ids`.
  - Deleting a committee removes organisers left without a seat.
- **Acceptance criteria:**
  - **Adding people:**
    - Adding by email creates one `Organiser` per account per event, however many committees they join.
    - An unknown, unverified, deleted, inactive or other-organisation email returns 404 `ORGANISER_ACCOUNT_NOT_FOUND`.
    - Adding someone to a committee they're already on returns 409.
  - **Seats:**
    - Changing a member's role and reordering members work.
    - Removing a seat works.
    - Removing a person's last seat also removes their `Organiser` row and returns `organiser_removed: true`.
  - **`PUT /organisers/<id>`:**
    - An absent key is unchanged; `null` clears it.
    - An invalid gender or email returns 400.
  - **Permissions:** the same cases as Task 3, plus a membership id from another event returns 404.
- **Tests:** one per criterion.

### Task 5: Public endpoint

- **Depends on:** Task 1 (it reads the models; its tests build data with the helpers)
- **Files:**
  - `api/app/organisers/api.py`
  - `api/app/routes.py`
  - `api/app/organisers/tests/test_public_api.py`
- **Change:** `PublicOrganisersAPI` as specified.
- **Acceptance criteria:**
  - **Ordering and language:**
    - Committees come back in display order (parent, then its children); members in sort order.
    - Text is in the requested language, with fallback.
  - **What's shown and hidden:**
    - Emails appear only when their switch is on.
    - The account email, `user_id` and gender never appear.
    - `profile` is `null` unless the visibility is `'public'` (set directly in the DB).
  - **Inside `profile`:**
    - A file-id `photo_url` becomes an absolute URL; any other value gives `null`.
    - Only a LinkedIn URL is returned, and a non-LinkedIn or `javascript:` value gives `null`.
  - **Skipped accounts:** organisers whose account is deleted or inactive are left out.
  - **404s:** an unknown key, or an event of another organisation (a request with that organisation's `Origin`), returns 404.
  - **Queries:** the query count doesn't grow with the number of organisers. Count with a SQLAlchemy `before_cursor_execute` listener inside the test; the repo has no shared helper.
- **Tests:** one per criterion.

### Task 6: Import command

- **Depends on:** Task 4
- **Files:**
  - `api/app/organisers/importer.py`
  - `api/app/__init__.py`
  - `api/app/organisers/tests/test_importer.py`
  - `api/app/organisers/tests/fixtures/committees.json`
- **Change:** `flask import-organisers` as specified under "Import".
- **Acceptance criteria:**
  - Importing the fixture creates the committees (including one sub-committee), roles, organisers and memberships.
  - Running it again creates nothing.
  - After editing a role or Indaba email in the DB, running it again leaves the edit in place.
  - Members with no matching account are listed in the output, and nothing is created for them.
  - `--dry-run` writes nothing.
  - An unknown event key exits non-zero with a message.
  - No `member_profile` row is created or changed.
- **Tests:** `app.test_cli_runner()`, as in `test_seed_agent.py`, one per criterion.

### Task 7: Organisers page: committees and roles

- **Depends on:** Tasks 3 and 4
- **Files:**
  - `webapp/src/services/organisers/organisers.service.js`
  - `webapp/src/services/organisers/index.js`
  - `webapp/src/pages/organisers/OrganisersAdmin.js`
  - `webapp/src/pages/organisers/index.js`
  - `webapp/src/pages/eventHome/EventHome.js`
  - `webapp/src/components/EventNav.js`
  - `webapp/public/locales/{en,fr}/translation.json`
- **Change:**
  - The full service.
  - The route and sidebar link.
  - The page header, the Committees card without its member lists, and the Roles card.
- **Acceptance criteria:**
  - Scenario 1 works and persists after a reload.
  - A user without the role sees no sidebar link; opening the URL shows the permission error rather than a broken page.
  - `pnpm run build` passes.
- **Verification:** scenarios 1 and 6.

### Task 8: Organisers page: members and people

- **Depends on:** Task 7
- **Files:**
  - `webapp/src/pages/organisers/OrganisersAdmin.js`, or a sibling component file if it grows past ~500 lines
  - `webapp/public/locales/{en,fr}/translation.json`
- **Change:** member lists with the creatable role picker and "Add person", and the People card.
- **Acceptance criteria:**
  - Scenarios 2–5 and 7 work and persist after a reload.
  - No untranslated strings in French, including error messages.
  - `pnpm run build` passes.
- **Verification:** scenarios 2–5, 7 and 8.

### Task 9 (Part 2): "Public website" choice on My Profile

- **Depends on:** Part 1 merged, and #1454 merged into `develop`
- **Files:**
  - `api/app/profiles/api.py`
  - `api/app/profiles/tests` (the module's existing test file)
  - `webapp/src/pages/eventApp/MyProfile.js`
  - `webapp/public/locales/{en,fr}/translation.json`
- **Change:**
  - `PUT /api/v1/profile` accepts `'public'`.
  - My Profile offers the three choices under "Profile visibility (Part 2)".
- **Acceptance criteria:**
  - `'public'` is saved and returned.
  - Attendee listings and connections still include `'public'` profiles.
  - The saved choice shows after a reload.
  - Scenario 9 passes.
  - `pnpm run build` passes.
- **Tests:** the visibility value is accepted; the list and connection endpoints treat `'public'` as visible.
- **Verification:** scenario 9.

### Whole-feature checks (each part)

- The `organisers`, `programme`, `profiles`, `events` and `forms` test modules pass in the `web` container. The issue requires the existing programme tests to pass.
- `pnpm run build` passes in `webapp/`.
- `flask db upgrade` passes on the dev DB, and `flask db heads` shows one head.
- `git diff --numstat` shows no whole-file line-ending changes.

## 7. Verification scenarios

Scenarios 2, 3, 5 and 7 are replaced, 4 and 9 are reworded, and 10–12 are added by the table in §9's "Verification changes". The rows below are the original versions.

These use the seeded `agent-test` event and accounts. The public endpoint is called with `fetch()` from a tab on the app's own origin, which sends an `Origin` header. Typing the URL into the address bar sends neither `Origin` nor `Referer`, so the request gets 400.

| # | Role | Start at | Steps | Expected |
| --- | --- | --- | --- | --- |
| 1 | `event-admin` | `/agent-test` | Open **Organisers** in the sidebar. Create "General Chairs" (heading "Leadership") and "Program Committee" (heading "Organising Committee", email `pc@example.org`, public), each with a French name. Create "Visa team" under Program Committee. Move Program Committee above General Chairs. Create the roles "Co-chair" and "Advisor" in the Roles card. Reload. | Order and nesting persist; Visa team stays indented under Program Committee and moves with it. |
| 2 | `event-admin` | `/agent-test/organisers` | Add `claude-guest@baobab.test` to Program Committee, creating the role "Lead" from the dropdown. Add `claude-applicant@baobab.test` as "Advisor" to both committees. Move the applicant above the guest. Reload. | Members, roles and order persist. The People card lists two people, the applicant with two committees. |
| 3 | `event-admin` | `/agent-test/organisers` | Add `nobody@example.org`. Add the guest to Program Committee again. Type "advisor" in the role picker. | The "No verified Baobab account…" message; the "already on this committee" message; nothing added. The picker offers the existing "Advisor" rather than creating a duplicate. |
| 4 | `event-admin` | `/agent-test/organisers` | In People, set the guest's Indaba email, tick "Show on the website", set gender, Save. Fetch `/api/v1/public/organisers/agent-test`. Untick, Save, fetch again. | Email shown, then `null`. Gender never in the JSON. Committee email shown. `profile` is `null` for both people. |
| 5 | `event-admin` | `/agent-test/organisers` | Remove the applicant from General Chairs, then from Program Committee (read the confirmation). | The first removal leaves them in People. The second confirmation warns that their Indaba email and gender go too, and afterwards they're gone from People. |
| 6 | `user` | `/agent-test` | Look for the Organisers link; open `/agent-test/organisers`; call `POST /api/v1/events/<id>/organiser-committees` with the user's token. | No link; the page shows the permission error; the API returns 403. |
| 7 | `event-admin` | `/agent-test/organisers` | Try to delete Program Committee while Visa team is under it. Look at the delete button of the "Lead" role. Delete Visa team, then Program Committee. | A translated "Move or delete its sub-committees first." message. "Lead" has delete disabled with "In use". Then both committees are gone, and so is the guest (they had no other seat). |
| 8 | `event-admin` | `/agent-test/organisers?lng=fr`, then 390×844 | Look over every card, and trigger the scenario 3 errors, in French and on a phone-sized screen. | No English strings; nothing clipped or overflowing. |
| 9 (Part 2) | `applicant` | `/agent-test/app/profile` (direct URL; the applicant isn't a guest) | Re-add the applicant to a committee as `event-admin` first. As the applicant, choose "Other attendees and the public website", fill in affiliation and country, save. Fetch the public JSON. Switch back to "Other attendees". | Their `profile` shows affiliation and country (and photo, from #1454), then `null` again. The People card shows "Public profile" while it's on. |

Task 6 is checked by its CLI tests rather than in the browser. None of the scenarios depend on email delivery, Google Docs or Stripe.

## 8. Migration and rollout

- **Migration:** Part 1 adds one migration (Task 1) creating `organiser_committee`, `organiser_role`, `organiser` and `organiser_membership`. There's no backfill and no change to existing tables. Part 2 adds no migration: `'public'` is a new value in an existing string column.
- **Deploy order:** in each part, the backend can deploy before the webapp.
- **After Part 1 deploys:**
  1. The Apps Script's maintainer adds `exportForBaobab()` and exports the Committees doc to JSON.
  2. Someone with production access runs `flask import-organisers --event-key <Indaba 2027 event key> --file … --dry-run` and checks the people listed without an account and the name matches, then runs it without `--dry-run` on the event before anyone is added by hand.
  3. An event admin links accounts for the people added without one, through Find account.
  4. The WordPress plugin is pointed at `/api/v1/public/organisers/<event key>`, sending an `Origin` or `Referer` on the organisation's domain.
- **After Part 2 deploys:**
  1. Organisers are told about the "public website" profile level, with the direct link `/<event key>/app/profile`.
  2. The Committees doc and the Apps Script web app are retired.
- **Dev DB cleanup:** remove the rows added during verification, and reset the seeded applicant's profile visibility.

## 9. Revision 1: adding people whose account isn't known

**Problem.** "Add person" needs the email the person signed up to Baobab with. The admin usually knows only their Indaba address, which is often a different email. Some organisers don't have an Indaba address yet either. The import has the same gap: anyone it can't match is skipped.

**Decisions (Chris, 2026-12-11).**
- An organiser can be added by name alone. Their account is optional.
- People without a linked account still appear on the website: "here are our organisers".
- The admin links accounts. People are not emailed a link or a code to claim their seat.
- Linking is done by searching accounts by name and picking the right one from result cards.
- Once linked, the website shows the name on the person's account.
- The public email is optional. It is usually the Indaba address, but it can be empty or another address.
- Emailing the linked person ("your account was linked to …") is a later feature, not part of this revision.
- Search results mask account emails (R2), but a linked person's account email is shown in full to organiser editors. An editor can therefore read any eligible account's full email by linking and unlinking it. This is accepted as it is.

This follows the programme's `Speaker` model (`api/app/programme/models.py`), which stores its own name and email, with an optional `linked_user_id`.

This revision goes into the Part 1 PR. It was approved with the recommended answers to R1–R3, and sections 1–8 have been updated to match; this section keeps the detailed rules. The places that changed:
- §1: the goal and the non-goals.
- §3:
  - the `Organiser` model and the error table;
  - the payload example, the "Skipped" bullet and the import section;
  - the frontend UX.
- §4: option B's reasoning. B still stands: the programme code stays untouched, and the account link is now optional rather than required.
- §7: the scenarios.
- §8: rollout step 3.

### Data model changes

`Organiser` gets its own name, `indaba_email` is renamed to `email`, and the account becomes optional:

```python
class Organiser(db.Model):
    __tablename__ = 'organiser'
    __table_args__ = (db.UniqueConstraint('event_id', 'user_id', name='uq_organiser_event_user'),)

    id = db.Column(db.Integer(), primary_key=True)
    event_id = db.Column(db.Integer(), db.ForeignKey('event.id'), nullable=False, index=True)
    # The name the admin typed. Shown while no usable account is linked.
    name = db.Column(db.String(200), nullable=False)
    # Shown on the website when show_email is on: usually the Indaba address, but any address works.
    email = db.Column(db.String(255), nullable=True)
    user_id = db.Column(db.Integer(), db.ForeignKey('app_user.id'), nullable=True, index=True)
    show_email = db.Column(db.Boolean(), nullable=False, default=False)
    gender = db.Column(db.String(20), nullable=True)  # OrganiserGender
```

- **Uniqueness:** the unique constraint stays. Postgres and SQLite both treat `NULL`s as distinct, so any number of people can be unlinked, but one account can't be linked to two people of the same event.
- **Account status:** one rule, used by the editor payload and the public endpoint:
  - `none`: no account is linked;
  - `active`: a linked account that is active and not deleted;
  - `inactive`: a linked account that is deactivated or deleted.
- **Display name:** the account's `full_name` when the status is `active`, otherwise `Organiser.name`.
- **Verified email:** checked only at link time. An account whose email later becomes unverified (`AppUser.update_email`) stays linked and `active`.
- **One eligibility rule.** It lives in `api/app/forms/user_lookup.py` as `linkable_users_query(organisation_id)`: same organisation, active, not deleted, verified email. `resolve_lookup_user`, linking and the account search all use it, so they can't drift apart, and #1477 can share it.
- **Migration:**
  - Part 1 hasn't been pushed. The only branch containing `e4a91c5b7d20` is this one, so the migration is edited in place rather than followed by a new one.
  - Every database that already applied it must run `flask db downgrade 7c1d4e9a2b58` before `flask db upgrade`. Otherwise Alembic thinks it is at head while the table lacks `name`.
  - pytest won't catch a missed downgrade, because it builds tables with `create_all`.
  - On the dev DB, the downgrade drops the organiser rows added there during testing.

### API changes

**`POST /organiser-committees/<id>/members`** takes exactly one of two bodies. Both, or neither, gives 400, as does an `organiser_id` that isn't an integer.
- **`{organiser_id, role_id}`** adds an existing person of this event:
  - 404 `ORGANISER_NOT_FOUND` if the person isn't on this event;
  - 409 `ORGANISER_ALREADY_MEMBER` as before.
- **`{name, email?, role_id}`** creates a new person:
  - `name` is required, stripped, with whitespace collapsed, at most 200 characters.
  - `email` follows the existing email rule. It is both the public email and the key for auto-linking.
  - If `email` matches an eligible account (`resolve_lookup_user`):
    - nobody on the event is linked to that account: the new person is linked to it (see question R1);
    - someone on the event is already linked to it: 409 `ORGANISER_ACCOUNT_ALREADY_LINKED`, with that person's `organiser_id` and display name, and nothing is created.
  - `show_email` starts false, linked or not.
- **Response:** 201 with `{membership, organiser}`, built after the commit so `committee_ids` includes the new seat.
- `ORGANISER_ACCOUNT_NOT_FOUND` is no longer returned here, and is removed.

**`PUT /organisers/<id>`** takes these keys:

| Key | Rule |
| --- | --- |
| `name` | Required to be non-blank when present: `null` or blank gives 400, because the column is NOT NULL. |
| `email` | Replaces `indaba_email`. `null` clears it. |
| `show_email`, `gender` | As before. |
| `user_id` | An int links that account; `null` unlinks. |

- **Order:** every key is validated before any change is applied.
- **Linking checks**, run only when `user_id` actually changes to a new account:
  - 400 `ORGANISER_ACCOUNT_NOT_ELIGIBLE` if the account fails the eligibility rule;
  - 409 `ORGANISER_ACCOUNT_ALREADY_LINKED` if someone else on the event is linked to it. An `IntegrityError` from two links racing is caught and returned as the same 409.
- **Unlinking** is always allowed.
- The People card's Save sends `name`, `email`, `show_email` and `gender`, never `user_id`. Link and Unlink are their own calls to the same endpoint.

**`GET /api/v1/events/<id>/organiser-account-search?q=`** (new) searches accounts for linking. It is for organiser editors only.
- **Query:** whitespace is collapsed and the result must have at least 3 characters other than spaces, else 400. Otherwise "a b" would search on two single letters.
  - If it contains `@`: an exact, case-insensitive match on the account email.
  - Otherwise it is split into words, and every word must match the start of a word in the first or last name. Words in a name are separated by spaces or hyphens.
    - In SQL, each word becomes `ILIKE 'w%' OR ILIKE '% w%' OR ILIKE '%-w%'` on both name columns.
    - `\`, `%` and `_` are escaped with a backslash, and `escape='\\'` is passed to `ilike`. SQLite has no default escape character.
- **Accounts:** only those passing the eligibility rule.
- **Ordering**, in SQL before the limit:
  1. an exact full-name match first (a `CASE`);
  2. then last name, first name, id.
- **Results:** it fetches 9 and returns at most 8, with `has_more`. The response is `{results: [{user_id, name, email, affiliation, country, linked_organiser_id}], has_more}`:
  - `affiliation` is `AppUser.affiliation`.
  - `country` is the residence country, loaded with `joinedload`. `MemberProfile` isn't used.
  - `linked_organiser_id` names the person on this event who is linked to that account, if any.
  - `email` follows question R2.
- **Limits:**
  - Accents aren't ignored, so "Ola" won't find "Ọlá"; searching by email covers that.
  - The `'% w%'` patterns can't use an index. That's acceptable for an admin search run on submit, not on every keystroke.

**Editor payload, `organisers`:**

| Field | Meaning |
| --- | --- |
| `id` | Unchanged. |
| `name` | The display name. |
| `entered_name` | `Organiser.name`. |
| `email` | Renamed from `indaba_email`. |
| `show_email`, `gender`, `committee_ids` | Unchanged. |
| `user_id`, `account_email` | `null` when not linked. |
| `account_status` | `none`, `active` or `inactive`. |
| `profile_public` | True only when `account_status` is `active` and the profile is public. |

The list is sorted by display name.

**Public endpoint:**
- `name` is the display name.
- `email` is `Organiser.email` when `show_email` is on.
- `profile` is `null` unless `account_status` is `active` and the profile is public.
- Nobody is skipped any more: people with an `inactive` account show their typed name.

**Errors:**
- Add `ORGANISER_ACCOUNT_NOT_ELIGIBLE` (400).
- Add `ORGANISER_ACCOUNT_ALREADY_LINKED` (409). Its body carries `organiser_id` and `name`.
- Remove `ORGANISER_ACCOUNT_NOT_FOUND`.

### Import changes

Re-runs are dropped. With unlinked people, a re-run is no longer needed to pick up people who sign up later; the admin links them in the editor instead.

- **Only into an empty list.** The command refuses, exiting non-zero, when the event already has any people. `--dry-run` still works.
- **Committees and roles** are still matched create-only, so committees made in the editor first are reused.
- **Within one run**, members are matched to people in this order:
  1. by account, when an address in `emails` resolves;
  2. otherwise by name (stripped, case-insensitive) against every person created so far in this run, linked or not.
     A name match is also tried when an address resolves to an account nobody in the run has yet: an unlinked namesake takes that account, while a namesake linked to a different account stays a separate person.
  - Every match made by name is printed, so namesakes who got merged can be spotted.
- **New people:**
  - `name` is the member's `name`, or the account's `full_name` if that is blank.
  - `email` is the member's `indaba_email`, if there is one.
  - They are linked when an address resolved, and unlinked otherwise.
  - A name over 200 characters is an error line and the member is skipped. An `indaba_email` that is too long or not an address is noted and stored as empty. Non-text values are ignored, so a bad row can't abort the run.
- **Output:**
  - The "Unmatched members" list becomes "Added without an account (link them in the editor)".
  - Matches made by name are listed as well.
- **Fixture:** add an unmatched person on two committees.

### Frontend changes

**"Add person"** in a committee:
- **Name picker.** A `Creatable` lists the event's existing people, with their committees as a hint. People already on this committee are left out.
  - Picking someone adds them.
  - A custom `isValidNewOption` compares what's typed with each person's display name and entered name.
    - With no match, typing offers "Add new person "…"".
    - With a match, it offers "Add another person named "…"", so real namesakes can still be added.
- **Email.** For a new person, an optional **Email shown on the website** field appears, with the hint "Usually their Indaba email. Leave empty if they don't have one yet."
- **Role** picker, then **Add**.
- **On a 409 `ORGANISER_ACCOUNT_ALREADY_LINKED`:** "That email belongs to {{name}}, who is already an organiser. Pick them from the list."

**People card**, one row per person:
- **`active`** (linked):
  - "Shown on the website as {{name}}";
  - a "Linked account" badge, the account email and **Unlink**.
- **`inactive`** (linked account deactivated):
  - an "Account deactivated" badge;
  - an editable **Name** field (the website shows it);
  - **Unlink**.
- **`none`** (not linked):
  - an editable **Name** field and a "Not linked" badge;
  - **Find account**, which opens a search box filled in with the name. Search runs on Enter or the Search button.
  - **Result cards** show name, email, affiliation and country, each with **Link account**.
    - A card linked to someone else on the event says who, and its Link is disabled.
    - If `has_more` is set: "More accounts match. Add more of the name."
  - **Confirmation** when linking an account whose name differs from the typed one (case and spacing ignored): "The website will show "{{account}}" instead of "{{typed}}"."
- **Email** is shown on the website if ticked, and replaces "Indaba email".
- **Unchanged:** gender, the profile badge and Save.
- **Last seat removed:** the confirmation now says their email, gender and account link are removed too.

**Messages:**
- 409 on link: "That account is already linked to someone else on this event."
- Too short: "Type at least 3 characters."
- Nothing found: "No matching accounts. They may not have signed up yet."

**Clean-up:**
- Remove the strings that are no longer used ("No verified Baobab account…", "Account email", "Indaba email", "Enter an account email and choose a role.") from en and fr.
- Change `organisersService.addMember` to take the body.

### Verification changes

These scenarios replace 2, 3, 5 and 7, change the wording of 4 and 9, and add 10–12. They run in order, after scenario 1.

| # | Role | Steps | Expected |
| --- | --- | --- | --- |
| 2 | `event-admin` | Add new person "Ama Example" (no email) to Program Committee as "Lead". Add new person "Claude Guest" with email `claude-guest@baobab.test` to General Chairs as "Advisor". Add existing "Claude Guest" to Program Committee as "Advisor". Reload. | Ama is "Not linked". Claude Guest was linked automatically and is on two committees. The People card lists two people. |
| 3 | `event-admin` | Add new person "Someone" with email `claude-guest@baobab.test`. Then, for Ama, open Find account, search "claude app" and link `claude-applicant@baobab.test`, confirming the name change. | The first add is refused with "That email belongs to Claude Guest…" and nothing is added. Ama's row then shows "Shown on the website as Claude Applicant". |
| 4 | `event-admin` | Set the guest's website email and tick "Show on the website", set gender, Save. Fetch the public JSON. Untick, Save, fetch again. | The email is shown, then `null`. No gender in the JSON. `profile` is `null`. |
| 5 | `event-admin` | Unlink the applicant from Ama's row. Remove Ama from Program Committee, her only seat, and read the confirmation. | After unlinking, "Ama Example" is shown again. The confirmation says her email, gender and account link go too. Afterwards she is gone from People. |
| 7 | `event-admin` | Try to delete Program Committee while Visa team is under it. Check the delete buttons of "Advisor" and "Lead". Delete Visa team, then Program Committee. | The sub-committee message. "Advisor" (the guest's role) has delete disabled with "In use"; "Lead" is enabled, since Ama is gone. Afterwards the guest stays, because they're still on General Chairs. |
| 9 (Part 2) | `applicant` | As in §7, but `event-admin` first adds a new person and links the applicant's account. | As in §7. |
| 10 | `event-admin` | Add new person "Kofi Nolink" with no email. Fetch the public JSON. | Kofi appears with name "Kofi Nolink", `email: null` and `profile: null`. |
| 11 | `event-admin` | In Find account, search "ab", then `nobody@example.org`. | "Type at least 3 characters."; then "No matching accounts…". |
| 12 | `event-admin` | Pick "Claude Guest" in the Name picker of a committee they're already on. | They aren't offered there. |

Scenarios 1, 6 and 8 are unchanged. Scenario 8 also covers the Find account panel in French and at 390 px.

### Tasks

- **R1. Model, migration and helpers.**
  - Edit `models.py` and migration `e4a91c5b7d20`.
  - Add `linkable_users_query` and `is_linkable_user` to `forms/user_lookup.py`, and make `resolve_lookup_user` use them.
  - Change the helper to `add_organiser(event_id, user_id=None, name=None, email=None, show_email=False, gender=None)`, with `name` defaulting to the user's `full_name`, and update its 7 call sites.
  - Add a model test: two unlinked people on one event are allowed.
  - Check the migration round trip on a temporary Postgres.
- **R2. API:**
  - members (both bodies, the 409 with the existing person), `PUT /organisers` (all rules above), account search, account status, editor payload, public endpoint and errors;
  - every place that assumes `organiser.user` exists (`api.py`: the organiser JSON, sorting, the public-profile query, the public loop).
  - Tests:
    - search: each eligibility rule, the minimum length, the cap and `has_more`, a name containing a literal `_` matching itself, the email form, another organisation excluded, hyphenated names, the exact-match ranking;
    - linking: eligibility only on change, the 409 including the `IntegrityError` path, unlink, relink to another account;
    - `account_status` and the display name for none, active and inactive accounts;
    - the public endpoint: an unlinked person, an inactive account falling back to the typed name;
    - the add-person body rules.
  - Rewrite the tests whose expectations change:
    - `test_unusable_accounts_are_404`, `test_add_member_by_email`, `test_one_organiser_across_committees…`, `test_duplicate_member_is_409`, `test_editor_payload` and the `test_update_organiser*` tests;
    - `test_public_api.py::test_deleted_and_inactive_accounts_are_skipped`.
- **R3. Import.**
  - Refuse when the event already has people; match within a run; the new output; the fixture entry.
  - Replace `test_rerun_creates_nothing` and `test_rerun_keeps_edits` with a "refuses on a non-empty event" test, and update `test_unmatched_listed_and_not_created`.
- **R4. Page.**
  - The Name picker, People card states, Find account, the link confirmation and the 409 messages;
  - the last-seat text and the service signature;
  - en and fr strings, with the obsolete ones removed.
- **R5. Checks.**
  - Backend tests and the build;
  - the migration round trip on a temporary Postgres, then `flask db downgrade 7c1d4e9a2b58` and `flask db upgrade` on the dev DB, then `flask db heads`;
  - verification scenarios 1–8 and 10–12 as revised.

### Revision questions

- **R1. Auto-link a new person when their email matches an account exactly?**
  - Recommendation: yes. It saves the search, and it is how adding works today. A wrong link can't happen silently, because the email has to match exactly, and the row shows "Linked account" with Unlink.
  - Alternative: never auto-link. That removes the 409 branch on add, and linking takes two clicks through Find account.
- **R2. How much of the email do search results show?**
  - The search is new reach: any organiser editor of any event in the organisation can search every eligible account. The limits cap one response, not repeated searches, and there is no rate limiting. So someone could list emails by working through 3-letter prefixes.
  - Recommendation: mask the part before the @ (`ch•••@gmail.com`), unless the query itself is that email. The name, affiliation, country and email domain tell most namesakes apart.
  - Alternative: show the full email, which is easier for the admin but easier to harvest.
- **R3. Is it acceptable that the account's name can't be overridden?**
  - Once linked, the website shows the account's name, as decided. A badly formatted account name ("ama example") can only be fixed by the person, or by unlinking.
  - Recommendation: accept it for now. The link confirmation and the "Shown on the website as" line make it visible.

### Follow-ups, out of scope

- **Notify on link.** Email the person when their account is linked to an organiser seat, as Chris suggested.
- **Speaker linking scope.** `ProgrammeRepository.find_linked_user` links speakers by email across all organisations and without checking that the email is verified. That predates this work and deserves its own issue.
