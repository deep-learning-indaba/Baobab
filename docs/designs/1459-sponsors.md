# Sponsors — Design Doc

2026-12-23 · Drafted by Claude for #1459

## 1. Summary

Event admins create a profile for each of an event's sponsors: name, tier, booth, tagline, a Markdown description, website, logo, banner, categories, social links and documents. Each profile is either a draft or published. Admins link user accounts to a sponsor as **sponsor representatives** from the Event Roles page. Representatives can then edit their own sponsor's content. Attendees and representatives browse the published sponsors in a **Sponsors** directory, grouped by tier, with search and filters, and open a read-only profile page for each.

**Goals**

- An event admin can create, edit, publish, unpublish and delete sponsors, covering every field in the issue.
- An event admin can give a user the new `sponsor-rep` event role for one specific sponsor, and remove it again.
- A sponsor representative can edit their own sponsor's content, but not another sponsor's.
- Attendees and representatives see a "Sponsors" tile on the event home page and a "Sponsors" sidebar item. The directory shows cards (logo, name, tier, tagline) grouped by tier, with search and filters by tier and category.
- The profile page shows the banner, logo, description, website, social links and documents, with Open and Download buttons.
- Only published sponsors appear to attendees and representatives.

**Non-goals**

- **Registration and invitation flows for representatives.** The issue defers them. Representatives must already have an account in the organisation, as for every other event role today.
- **Leads, badge scanning by sponsors, booth check-ins, analytics.** These are not in this issue.
- **Admin-configurable tiers.** The issue fixes four tiers (Platinum, Gold, Silver, Community). They are a constant in code, so adding a tier later is a code change.
- **Approval of representative edits.** A representative's change goes live when saved (see Open question 3).
- **A public, unauthenticated sponsor endpoint** (like `/api/v1/public/organisers/<event_key>`). Nothing has asked for one yet. The API shape would make it easy to add.
- **Deleting replaced or removed blobs.** No other upload in Baobab does this (see `docs/designs/1460-venue-map.md`).
- **WYSIWYG editing.** "Rich text" is Markdown, the same as every other description in Baobab (see Decisions).

## 2. Current state

| Layer | Where | Relevant detail |
| --- | --- | --- |
| Event roles model | `api/app/events/models.py` `EventRole` (L455) | `event_id`, `user_id`, `role` (free-text `String(50)`). There is no enum. The values are listed only in the admin `<select>`. `Event.add_event_role(role, user_id)` (L206) refuses a duplicate `(user_id, role)`. |
| Role checks | `api/app/users/models.py` L96–148 | `AppUser._has_admin_role(event_id, name)` returns True for a site admin, or if a matching `EventRole` exists. `is_programme_editor`, `is_comms_officer`, etc. are built on it. |
| Event roles API | `api/app/events/api.py` `EventRoleAPI` (L982), `/api/v1/event-roles` | `@event_admin_required`. POST takes `{event_id, role, email}` (`EventRoleMixin.post_parser` in `api/app/events/mixins.py`, **CRLF line endings**) and looks the user up by email in the event's organisation. `event_role_fields` is `id, event_id, role, user_id, user` (full name). DELETE takes `event_role_id`. |
| Roles in the browser | `api/app/users/api.py` `user_info()` (L57) | The auth response carries `roles: [{event_id, role}]`. The webapp stores it in localStorage and refreshes it on load (`App.js` `authRefresh`). Roles are not in the JWT. |
| Frontend role helpers | `webapp/src/utils/user.js` | `isEventAdmin`, `isProgrammeEditor`, `isCommsOfficer`, ... each check `user.roles`. |
| Event roles page | `webapp/src/pages/eventRoleAdmin/components/EventRoleAdminComponent.js` | Table of roles (only `form-tester` has a translated label, L100) and an "Add Event Role" form: email and a role `<select>` (L134–144). Service: `webapp/src/services/events/events.service.js` L198–257. |
| Recent event-scoped CRUD module | `api/app/organisers/` | Path-scoped URLs (`/api/v1/events/<int:event_id>/...`), `request.get_json()` with manual validation, hand-written `_x_json()` serialisers, and an `organiser_editor_required` decorator that also checks the event belongs to `g.organisation` (a site admin passes `is_event_admin` for any organisation). Per-language text is stored as JSON `{lang: text}` with a `localised()` helper (`api/app/organisers/models.py`). |
| Categories | `api/app/tags/models.py` `Tag`, `TagTranslation`, `TagType` | Event-scoped tags with per-language names. The programme adds `TRACK` / `SESSION_TYPE` tags and creates them inline via `TrackListAPI` (`api/app/programme/api.py` ~L505). Adding an enum value needs a migration that recreates the `tag_type` type (`api/migrations/versions/d2b3c4e5f6a7_event_app_tag_types.py`). The Configure Tags page (`/:eventKey/tagConfig`) lists every `TagType`. |
| Uploads | `api/app/files/api.py` `FileUploadAPI`, `/api/v1/file` | POST stores a blob named by a uuid hex with the browser's content type and returns `{file_id}`. It validates nothing but size. GET is unauthenticated. Models store the 32-hex `file_id` in a string column. |
| File id validation | `api/app/events/api.py` `_resolve_venue_map_file_id()` (L112–135) | Regex `^[0-9a-f]{32}$`, then `storage.get_storage_bucket().blob(id).reload()` and a content-type whitelist. SVG is rejected because it would be served inline from the API origin. |
| Markdown | `webapp/src/components/MarkdownEditor.js`, `MarkdownRenderer.js` | Write/Preview editor and `react-markdown` renderer with no `rehype-raw`, so raw HTML is never rendered. `TranslatableFieldGroup` (`webapp/src/pages/formEditor/components/TranslatableFieldGroup.js`) takes `multiline markdown` to use the editor in each language column. |
| Upload fields | `webapp/src/pages/organisationSettings/components/ImageField.js`, `webapp/src/pages/eventConfig/components/VenueMapField.js` | Image thumbnail with Upload/Remove, and file Upload/Replace/Remove/View. `fileService.uploadFile`, `getFileURL(id, disposition, rename)` in `webapp/src/utils/files.js`, `getImage(id)` in `webapp/src/utils/images.js`. |
| Directory template | `webapp/src/pages/eventApp/ProfileBrowser.js` (`/:eventKey/app/community`) | Search input, filter `<select>`, client-side filtering, `grid grid-cols-1 sm:grid-cols-2 gap-4` of `Link` cards, chips, empty state. |
| Sidebar | `webapp/src/components/EventNav.js` | Sections by role: "Event Admin" (L89–108), "Programme", "Communications", and "Event App" for confirmed guests (L137–148). |
| Event home | `webapp/src/pages/eventHome/EventHome.js` | Quick-link `QuickTile`s (L298–320), shown only when `isConfirmedGuest`. Routes for event sub-pages are declared ~L583–1111. `EventsByKeyAPI.get` (`api/app/events/api.py` ~L822) adds per-user fields such as `venue_map_file_id` after `event_info(...)`. |
| Existing "Sponsor" text | `webapp/src/services/invitedGuests/invitedGuests.service.js:28`, `webapp/src/pages/attendance/components/AttendanceTable.js:237` | "Sponsor" is an invited-guest *role label* used for badges. It is unrelated to this feature and stays as it is. |

## 3. Design

### Data model

New module `api/app/sponsors/` (`models.py`, `api.py`, `repository.py`, `tests/`).

```python
# api/app/sponsors/models.py

class SponsorTier:
    PLATINUM = 'platinum'
    GOLD = 'gold'
    SILVER = 'silver'
    COMMUNITY = 'community'
    ORDERED = (PLATINUM, GOLD, SILVER, COMMUNITY)   # directory order


class SponsorStatus:
    DRAFT = 'draft'
    PUBLISHED = 'published'


class SocialPlatform:
    ALL = ('linkedin', 'x', 'facebook', 'instagram', 'youtube', 'github', 'other')


class SponsorDocumentType:
    ALL = ('brochure', 'presentation', 'video', 'job_posting', 'other')


sponsor_category = db.Table(
    'sponsor_category',
    db.Column('sponsor_id', db.Integer(), db.ForeignKey('sponsor.id', ondelete='CASCADE'), primary_key=True),
    db.Column('tag_id', db.Integer(), db.ForeignKey('tag.id', ondelete='CASCADE'), primary_key=True),
)


class Sponsor(db.Model):
    __tablename__ = 'sponsor'

    id = db.Column(db.Integer(), primary_key=True)
    event_id = db.Column(db.Integer(), db.ForeignKey('event.id'), nullable=False, index=True)
    name = db.Column(db.String(200), nullable=False)
    tier = db.Column(db.String(20), nullable=False)            # SponsorTier
    status = db.Column(db.String(20), nullable=False, default='draft')  # SponsorStatus
    booth_number = db.Column(db.String(20), nullable=True)
    tagline = db.Column(db.JSON(none_as_null=True), nullable=True)      # {lang: text}, ≤ 200 chars each
    description = db.Column(db.JSON(none_as_null=True), nullable=True)  # {lang: markdown}, ≤ 10,000 chars each
    website = db.Column(db.String(500), nullable=True)                  # http(s) only
    logo_file_id = db.Column(db.String(64), nullable=True)
    banner_file_id = db.Column(db.String(64), nullable=True)
    created_at = db.Column(db.DateTime(), nullable=False, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime(), nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    categories = db.relationship('Tag', secondary=sponsor_category, lazy='selectin')
    social_links = db.relationship('SponsorSocialLink', cascade='all, delete-orphan', lazy='selectin',
                                   order_by='SponsorSocialLink.sort_order')
    documents = db.relationship('SponsorDocument', cascade='all, delete-orphan', lazy='selectin',
                                order_by='SponsorDocument.sort_order')


class SponsorSocialLink(db.Model):
    __tablename__ = 'sponsor_social_link'

    id = db.Column(db.Integer(), primary_key=True)
    sponsor_id = db.Column(db.Integer(), db.ForeignKey('sponsor.id', ondelete='CASCADE'), nullable=False, index=True)
    platform = db.Column(db.String(20), nullable=False)    # SocialPlatform
    url = db.Column(db.String(500), nullable=False)        # http(s) only
    sort_order = db.Column(db.Integer(), nullable=False, default=0)


class SponsorDocument(db.Model):
    __tablename__ = 'sponsor_document'

    id = db.Column(db.Integer(), primary_key=True)
    sponsor_id = db.Column(db.Integer(), db.ForeignKey('sponsor.id', ondelete='CASCADE'), nullable=False, index=True)
    title = db.Column(db.JSON(), nullable=False)                    # {lang: text}, primary language required
    description = db.Column(db.JSON(none_as_null=True), nullable=True)
    doc_type = db.Column(db.String(20), nullable=False)             # SponsorDocumentType
    # Exactly one of file_id / url is set.
    file_id = db.Column(db.String(64), nullable=True)
    filename = db.Column(db.String(255), nullable=True)             # original name, used for Download
    url = db.Column(db.String(500), nullable=True)                  # http(s) only
    sort_order = db.Column(db.Integer(), nullable=False, default=0)
```

**Categories** reuse `Tag` with a new `TagType.SPONSOR_CATEGORY`, so they get per-language names and can be renamed or deactivated on the existing Configure Tags page. Only active `SPONSOR_CATEGORY` tags of the same event can be attached.

**Representatives** (recommended answer to Open question 1): `event_role` gains a nullable `sponsor_id`:

```python
# api/app/events/models.py, EventRole
sponsor_id = db.Column(db.Integer(), db.ForeignKey('sponsor.id', ondelete='CASCADE'), nullable=True, index=True)
```

A representative is an `EventRole(role='sponsor-rep', sponsor_id=<sponsor>)`. One user can represent several sponsors of the same event (one row each). `Event.add_event_role` compares `(user_id, role, sponsor_id)` for duplicates. Deleting a sponsor deletes its representative rows (the FK cascade, plus an explicit delete in the repository so SQLite tests behave the same).

```python
# api/app/users/models.py, AppUser
def sponsor_rep_ids(self, event_id):
    """Ids of the sponsors of this event the user represents."""
    return {r.sponsor_id for r in self.event_roles or []
            if r.event_id == event_id and r.role == 'sponsor-rep' and r.sponsor_id}

def is_sponsor_rep(self, event_id, sponsor_id=None):
    ids = self.sponsor_rep_ids(event_id)
    return bool(ids) if sponsor_id is None else sponsor_id in ids
```

`is_sponsor_rep` deliberately does not go through `_has_admin_role`, so a site admin is not counted as a representative. Admin rights are checked separately.

### API

All endpoints are `flask_restful` resources in `api/app/sponsors/api.py`, registered in `api/app/routes.py`, following the organisers module: path-scoped URLs, `request.get_json(silent=True)`, hand-written serialisers, errors from `api/app/utils/errors.py`. Every endpoint checks that the event belongs to `g.organisation`, as `organiser_editor_required` does.

| Method | Path | Who | Notes |
| --- | --- | --- | --- |
| GET | `/api/v1/events/<event_id>/sponsors?language=` | Viewer (see Permissions) | Published sponsors as cards. `include_drafts=true` adds drafts, event admins only (403 otherwise). |
| POST | `/api/v1/events/<event_id>/sponsors` | Event admin | Create. Body as PUT. Returns the full sponsor, 201. |
| GET | `/api/v1/sponsors/<id>?language=` | Viewer if published; event admin or that sponsor's rep at any status | Full profile. 404 (not 403) for a draft the caller can't see, so drafts can't be discovered. |
| PUT | `/api/v1/sponsors/<id>` | Event admin, or that sponsor's rep | Partial update: absent keys are kept. |
| DELETE | `/api/v1/sponsors/<id>` | Event admin | Deletes the sponsor, its links, documents, category links and representative roles. 204. |
| GET | `/api/v1/events/<event_id>/sponsor-categories?language=` | Viewer | Active `SPONSOR_CATEGORY` tags: `[{id, name}]`. |
| POST | `/api/v1/events/<event_id>/sponsor-categories` | Event admin | `{name: {lang: text}}`, primary language required. Same shape as `TrackListAPI.post`. 201. |

**Card shape** (list):

```json
{
  "id": 3, "name": "Acme AI", "tier": "gold", "status": "published",
  "tagline": "Machine learning for agriculture",
  "logo_file_id": "9f…", "booth_number": "B12",
  "categories": [{"id": 41, "name": "Cloud"}]
}
```

Sorted by `SponsorTier.ORDERED`, then name (case-insensitive). Text fields are localised with the organisers module's `localised(texts, language, event.primary_language)`.

**Full shape** (GET detail, PUT/POST response) adds:

```json
{
  "description": "## About us\n…",
  "website": "https://acme.example",
  "banner_file_id": "1c…",
  "social_links": [{"platform": "linkedin", "url": "https://linkedin.com/company/acme"}],
  "documents": [
    {"id": 7, "title": "Brochure", "description": null, "doc_type": "brochure",
     "file_id": "ab…", "filename": "acme-brochure.pdf", "url": null}
  ],
  "can_edit": true,
  "editable_fields": ["tagline", "description", "website", "logo_file_id", "banner_file_id", "category_ids", "social_links", "documents"]
}
```

With `?edit=true` (admin or rep only), the translatable fields come back as full `{lang: text}` objects instead of localised strings, and categories come back as `category_ids`. Event admins also get `representatives: [{event_role_id, user_id, name, email}]`.

**PUT / POST body**: any subset of

```json
{
  "name": "Acme AI", "tier": "gold", "status": "published", "booth_number": "B12",
  "tagline": {"en": "…", "fr": "…"}, "description": {"en": "…", "fr": "…"},
  "website": "https://…", "logo_file_id": "…" | null, "banner_file_id": "…" | null,
  "category_ids": [41, 42],
  "social_links": [{"platform": "linkedin", "url": "https://…"}],
  "documents": [{"title": {"en": "…"}, "description": null, "doc_type": "brochure",
                 "file_id": "…", "filename": "acme.pdf", "url": null}]
}
```

- `social_links` and `documents`, when present, **replace** the whole list in the given order. Neither list has to be edited one item at a time, and the editor sends the whole form anyway.
- POST requires `name` and `tier`. `status` defaults to `draft`.
- Validation (each failure is a 400 with a specific error, and nothing is saved):
  - `name` 1–200 chars; `tier`, `status`, `platform`, `doc_type` from their constants; `booth_number` ≤ 20.
  - `tagline` ≤ 200 and `description` ≤ 10,000 chars per language, only the event's languages kept.
  - `website`, social link `url`, document `url`: must parse with scheme `http` or `https` and a host, ≤ 500 chars. Without this, a `javascript:` URL could run when an attendee clicks it.
  - `logo_file_id`, `banner_file_id`: the venue-map check (`^[0-9a-f]{32}$`, blob exists) with content type in `{image/png, image/jpeg, image/webp, image/gif}`.
  - Document `file_id`: same check with content type in the image types plus `application/pdf`, `.docx`, `.pptx`, `.xlsx` MIME types. Exactly one of `file_id` / `url` per document. At most 20 documents and 10 social links.
  - `category_ids`: each must be an active `SPONSOR_CATEGORY` tag of the same event.
  - The file-id check is lifted out of `_resolve_venue_map_file_id` into a shared helper `app/utils/file_validation.py` `validate_file_id(file_id, allowed_types)` and reused by events and sponsors.
- **Representative edits** (recommended answer to Open question 3): a rep may send only `tagline`, `description`, `website`, `logo_file_id`, `banner_file_id`, `category_ids`, `social_links` and `documents`. A body containing `name`, `tier`, `status` or `booth_number` returns 403 `SPONSOR_FIELD_FORBIDDEN`, even if the value is unchanged. The editor never sends them for a rep.

**Event roles** (`EventRoleAPI`, `api/app/events/api.py`):

- POST accepts an optional `sponsor_id` (read from `request.get_json()`, not added to `EventRoleMixin`, which has CRLF line endings). If `role == 'sponsor-rep'`, `sponsor_id` is required and must be a sponsor of the same event (`SPONSOR_NOT_FOUND` otherwise). For any other role it must be absent.
- `event_role_fields` gains `sponsor_id` and `sponsor` (the sponsor's name).
- `user_info()` in `api/app/users/api.py` adds `sponsor_id` to each role, so the webapp can tell which sponsors a user represents.

**Event by key** (`EventsByKeyAPI.get`): adds `has_published_sponsors` (one `EXISTS` query), like `venue_map_file_id` is added there, so the home tile and sidebar item only appear for events that have sponsors.

New errors in `api/app/utils/errors.py`: `SPONSOR_NOT_FOUND` (404), `SPONSOR_INVALID` (400, with a `field` key naming the bad field), `SPONSOR_INVALID_FILE` (400), `SPONSOR_FIELD_FORBIDDEN` (403), `SPONSOR_CATEGORY_INVALID` (400).

### Permissions

"Viewer" means a confirmed guest (`attendance_repository.is_confirmed_guest`), a sponsor representative of the event, or an event admin. This is the recommended answer to Open question 2.

| Role | Directory / published profiles | Draft profiles | Edit | Create / delete / publish / tier / booth | Manage reps |
| --- | --- | --- | --- | --- | --- |
| Event admin, site admin (own org) | ✅ | ✅ | ✅ all fields | ✅ | ✅ (Event Roles page) |
| Sponsor rep | ✅ | Only their own | Own sponsor, content fields only | ❌ | ❌ |
| Confirmed guest | ✅ | ❌ (404) | ❌ | ❌ | ❌ |
| Applicant, reviewer, other logged-in user | ❌ (403) | ❌ | ❌ | ❌ | ❌ |
| Anonymous | ❌ (401) | ❌ | ❌ | ❌ | ❌ |

Logos, banners and document files are fetched through the unauthenticated `GET /api/v1/file`, as for every other upload. Only the ids are gated.

### Frontend UX

**Service**: `webapp/src/services/sponsors/sponsors.service.js` with `list(eventId, {includeDrafts})`, `get(id, {edit})`, `create(eventId, body)`, `update(id, body)`, `remove(id)`, `listCategories(eventId)`, `createCategory(eventId, name)`. Responses are `{data, error}` like the other services.

**Role helpers** in `webapp/src/utils/user.js`: `sponsorRepIds(user, event)` and `isSponsorRep(user, event)`, reading `user.roles[].sponsor_id`.

**Routes** (in `EventHome.js`, next to the other event sub-routes):

| Path | Component | Who |
| --- | --- | --- |
| `/:eventKey/sponsors` | `SponsorDirectory` | Viewers |
| `/:eventKey/sponsors/:sponsorId` | `SponsorProfile` | Viewers |
| `/:eventKey/sponsors/:sponsorId/edit` | `SponsorEditor` | Event admin, or that sponsor's rep |
| `/:eventKey/sponsorsAdmin` | `SponsorsAdmin` | Event admin |
| `/:eventKey/sponsorsAdmin/new` | `SponsorEditor` (create mode) | Event admin |

Files live in `webapp/src/pages/sponsors/`. Declare `sponsors/:sponsorId/edit` before `sponsors/:sponsorId`.

**Sidebar** (`EventNav.js`):

- "Event Admin" section: "Sponsors" → `sponsorsAdmin`, after "Organisers".
- "Event App" section (confirmed guests): "Sponsors" → `sponsors`, after "Programme", when `event.has_published_sponsors`.
- A new "Sponsor" section for reps: "Sponsors" (directory, only if they aren't a confirmed guest, so it isn't listed twice), and "Edit sponsor profile" per sponsor they represent (labelled with the sponsor name when there is more than one). Sponsor names come from a `sponsorsService.list` call the nav makes only when `isSponsorRep`.

**Home tile** (`EventInfo` in `EventHome.js`): `<QuickTile to={`/${eventKey}/sponsors`} icon="fas fa-handshake" label={t('Sponsors')} />` after "Discussion", when `isConfirmedGuest && event.has_published_sponsors`. Representatives who are not confirmed guests reach the directory from the sidebar, because the quick-links grid is the confirmed-guest event app.

**Directory** (`SponsorDirectory.js`, modelled on `ProfileBrowser.js`):

- Header "Sponsors", then a search box ("Search sponsors…", matching name, tagline and category names, case-insensitive) and two `<select>`s: "All tiers" + the four tiers, "All categories" + the event's categories. Filtering is client-side, since an event has tens of sponsors, not thousands.
- Results are grouped under tier headings (Platinum, Gold, Silver, Community) in that order. Empty groups are hidden. Cards sit in `grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4`. Platinum cards span two columns on `lg` to give the top tier more room.
- Card: logo in a fixed-height box (`object-contain`, initials on a muted background when there's no logo), name, a tier chip, the tagline clamped to two lines, and category chips. The whole card is a `Link` to the profile.
- Empty states: "No sponsors yet." when there are none, and "No sponsors match your search." when filters hide them all.
- An event admin sees a "Manage sponsors" link to `sponsorsAdmin` above the grid.

**Profile** (`SponsorProfile.js`):

- Banner across the top (`aspect-[4/1] object-cover`, hidden when absent), with the logo overlapping its lower-left edge in a white rounded box.
- Name, tier chip, "Booth {{booth}}" when set, tagline.
- Buttons: "Visit website" (new tab, `rel="noopener noreferrer"`), and social icons (`fab fa-linkedin`, `fab fa-x-twitter`, `fab fa-facebook`, `fab fa-instagram`, `fab fa-youtube`, `fab fa-github`, `fas fa-link` for other), each with an `aria-label` naming the platform.
- Category chips, then the description through `MarkdownRenderer`.
- "Documents": one row per document with a type icon, title, description, and:
  - file: "Open" (`getFileURL(file_id, 'inline')`, new tab) and "Download" (`getFileURL(file_id, 'attachment', filename)`);
  - link: "Open" only (new tab).
- "Edit profile" button when `can_edit`. A "Draft" badge when the sponsor isn't published (only admins and its reps can see a draft).
- "← All sponsors" back link.

**Admin list** (`SponsorsAdmin.js`, styled like `ResourceLinksAdmin` / `OrganisersAdmin`): a table of name, tier, status chip, booth, number of representatives, and actions (View, Edit, Delete with a confirm modal that names the sponsor and says its representatives lose the role). A "New sponsor" button, and a hint: "Link representatives on the Event Roles page." with a link.

**Editor** (`SponsorEditor.js`, one page for create, admin edit and rep edit):

- **Details** card (admin only; hidden for reps): Name, Tier, Booth number, Status (Draft / Published toggle).
- **Profile** card: Tagline (`TranslatableFieldGroup`), Description (`TranslatableFieldGroup multiline markdown`), Website, Logo and Banner (two `ImageField`s, with the hints "Square image, at least 256×256" and "Wide image, about 4:1"), Categories (checkbox chips, plus "Add category" for admins, which calls `createCategory`).
- **Social links** card: rows of platform `<select>` + URL input + remove button, and "Add link".
- **Documents** card: rows of Title and Description (`TranslatableFieldGroup`), Type `<select>`, and a File / Link toggle. File shows a `VenueMapField`-style Upload/Replace/View control. Link shows a URL input. "Add document", remove, and up/down buttons to reorder.
- **Representatives** card (admin, edit mode only): read-only list of names and emails with a link to Event Roles.
- Save sends the whole form (for a rep, without the admin-only keys). Server errors are shown next to the field named in the error's `field` key. Cancel returns to the profile, or the admin list when creating.

**Event Roles page** (`EventRoleAdminComponent.js`): adds a "Sponsor Representative" option (`sponsor-rep`). When it's selected, a required "Sponsor" `<select>` (all the event's sponsors, drafts included, from `list(eventId, {includeDrafts: true})`) appears below. The table shows "Sponsor Representative (Acme AI)" for those rows. Role labels go through a small `ROLE_LABELS` map so every role gets a translated label, not just `form-tester`. The service's `addEventRole` takes an optional `sponsorId`.

### i18n, accessibility and edge cases

- New UI strings go in `webapp/public/locales/{en,fr}/translation.json`: page titles, field labels, tier names (`Platinum`, `Gold`, `Silver`, `Community`), platform names, document type names (`Brochure`, `Presentation`, `Video`, `Job posting`, `Other`), empty states, buttons, and the error messages. Reuse existing keys (`Remove`, `Replace`, `Upload`, `Draft`, `Published`, `Search`, ...) where they exist.
- Sponsor content is per event language (`tagline`, `description`, document `title` / `description`), with fallback to the primary language. `name` is a proper noun and isn't translated.
- Cards and document buttons are real links. Logos have `alt="{{name}} logo"`. The banner is decorative (`alt=""`). Tier headings are `<h2>`.
- **A rep's account is deleted, or the rep is removed**: the `event_role` row goes, and the sponsor is unaffected.
- **A category is deactivated** on Configure Tags: it stops appearing in filters and on cards, and the editor drops it on the next save. Existing links remain in `sponsor_category`.
- **The sponsor is unpublished while an attendee has it open**: their next load gets 404, and the page shows "This sponsor isn't available." with the back link.
- **The role is assigned but the user is already logged in**: roles reach the browser on the next page load (`authRefresh`), as for every role today.

## 4. Decisions

- **New `api/app/sponsors/` module in the organisers style** (path-scoped URLs, JSON bodies, serialisers, org check): it's the newest convention, and the org check closes the site-admin-of-another-org gap.
- **Markdown for "rich text"**: Baobab already edits and renders Markdown everywhere (`MarkdownEditor`, `MarkdownRenderer`). The renderer never renders raw HTML, so stored text can't inject markup. That is the sanitisation, and no HTML sanitiser or WYSIWYG dependency is needed.
- **Server-side http(s) check on every URL**: React renders `href="javascript:…"` as given, so this is the real XSS guard for links.
- **Tiers are a fixed constant**: the issue lists exactly four. Ordering and labels live in code.
- **Categories are `Tag`s of a new `SPONSOR_CATEGORY` type**: they get translations and the Configure Tags page for free, the way programme tracks did.
- **Per-language tagline, description and document text**: events are bilingual and organisers, programme and resource links all translate their text.
- **Social links and documents are replaced as whole lists on save**: there are few of them, the editor submits the whole form, and it avoids six more endpoints.
- **Logo and banner accept PNG, JPEG, WebP and GIF; SVG is rejected**: SVG would be served inline from the API origin, as noted in the venue-map design.
- **Documents accept PDF, images and Office files, or an external link**: these cover brochures, slides and job postings. Videos are expected to be links (YouTube etc.), since uploads are capped by `FILE_SIZE_LIMIT`.
- **Directory filtering happens in the browser**: sponsor counts are small, and `ProfileBrowser` works the same way.
- **Drafts return 404 to people who can't see them**: an attendee can't tell an unpublished sponsor exists.
- **Tile and sidebar item only when the event has a published sponsor** (`has_published_sponsors`): most events have no sponsors, and an empty directory would be clutter.
- **Representatives are linked on the Event Roles page**: the issue asks for the role in Event Roles and a simple admin action. The sponsor editor lists the reps read-only.
- **One shared editor for admins and reps**: one form to maintain. The admin-only card is hidden for reps, and the server enforces the same split.
- **Sponsor delete is a hard delete that removes its reps' roles**: a draft/published toggle already covers "hide for now".

## 5. Open questions

Resolved: the maintainer chose the recommended answer (A) for all three questions in review of #1510.

1. **Where is the link between a representative and their sponsor stored?**
   - A: A nullable `sponsor_id` on `event_role`, with `role = 'sponsor-rep'`. There is one source of truth, the existing Event Roles add/remove/list endpoints and page do the work, and a user can represent several sponsors. The cost is one sponsor-specific column on a generic table.
   - B: A separate `sponsor_representative(sponsor_id, user_id)` table, plus a plain `sponsor-rep` `EventRole` kept in sync by the API. `event_role` stays generic, but the two tables can drift (for example, a role removed on the Event Roles page while the link stays). Reps would be managed on the sponsor editor rather than on Event Roles.
   - Recommendation: **A**. It matches "add it to Event Roles" literally, and nothing can drift.

2. **Who can see the Sponsors directory?**
   - A: Confirmed guests, sponsor reps and event admins, the same audience as the rest of the event app (programme, discussion, venue map).
   - B: Any logged-in user of the organisation, including applicants before selection.
   - C: Everyone, including logged-out visitors, which needs a public endpoint and routes outside the logged-in event shell.
   - Recommendation: **A**. "Attendees and reps" in the issue fits it, and it matches the event app. B is a one-line change to the viewer check if sponsors want exposure to applicants.

3. **What can a representative change, and do their changes need approval?**
   - A: Reps edit content (tagline, description, website, logo, banner, categories, social links, documents), and the change goes live when saved. Name, tier, booth and published status stay with admins.
   - B: As A, but reps can also edit the name.
   - C: Rep edits are held as a pending revision until an admin approves them. This needs a revision table and a review screen, roughly doubling the backend work.
   - Recommendation: **A**. Tier and booth are commercial decisions, and publishing is the admins' gate. Admins can still correct anything a rep writes.

## 6. Implementation plan

The work ships as one PR on `claude/feature-1459-sponsors` that says "Closes #1459". Update the branch by merging `develop`, never by rebasing. The plan assumes the recommended answers to the open questions.

### Task 1: Models, migration and shared file validation

- **Depends on:** none
- **Files:**
  - `api/app/sponsors/__init__.py`, `api/app/sponsors/models.py` (new)
  - `api/app/events/models.py` (`EventRole.sponsor_id`, `Event.add_event_role` duplicate check)
  - `api/app/users/models.py` (`sponsor_rep_ids`, `is_sponsor_rep`)
  - `api/app/tags/models.py` (`TagType.SPONSOR_CATEGORY`)
  - `api/app/utils/file_validation.py` (new), `api/app/events/api.py` (`_resolve_venue_map_file_id` uses it)
  - `api/migrations/versions/<rev>_add_sponsors.py` (new)
  - `api/app/sponsors/tests/__init__.py`, `api/app/sponsors/tests/test_models.py` (new)
- **Change:** add the models and constants from §3 Data model, the `event_role.sponsor_id` column, and the role helpers. Add `SPONSOR_CATEGORY` to `TagType`. The migration creates the four tables, adds `event_role.sponsor_id` with its FK and index, and recreates the `tag_type` enum with `SPONSOR_CATEGORY` added, copying the pattern in `d2b3c4e5f6a7_event_app_tag_types.py` (the downgrade first deletes `SPONSOR_CATEGORY` tags). Set `down_revision` from `flask db heads`. Move the blob/content-type check into `validate_file_id(file_id, allowed_types)`, which returns `None` or an error key, and make the venue-map code call it without changing behaviour. Import the sponsors models wherever other models are registered so `db.create_all()` sees them in tests.
- **Acceptance criteria:**
  - `flask db upgrade` applies the migration on the dev DB, and `flask db downgrade` then `upgrade` both succeed.
  - `Event.add_event_role('sponsor-rep', user, sponsor_id=1)` then the same call with `sponsor_id=2` both succeed, and repeating either one returns False.
  - `is_sponsor_rep(event_id, sponsor_id)` is True only for the linked sponsor, and False for a site admin with no rep role.
  - The existing venue-map tests in `api/app/events/tests.py` still pass.
- **Tests:** model tests for the duplicate rule, the helpers, cascade delete of links/documents/categories/rep roles when a sponsor is deleted, and `validate_file_id` (bad id, missing blob, wrong type, OK) with the bucket mocked.

### Task 2: Sponsors API

- **Depends on:** Task 1
- **Files:**
  - `api/app/sponsors/api.py`, `api/app/sponsors/repository.py` (new)
  - `api/app/routes.py`
  - `api/app/utils/errors.py`
  - `api/app/sponsors/tests/test_api.py` (new)
- **Change:** implement the sponsor and sponsor-category endpoints in §3 API: the viewer rule, the org check, the card and full serialisers (`?edit=true` and `representatives` included), partial PUT with list replacement, every validation rule, the rep field restriction, and 404 for hidden drafts. Reuse `localised()` from `app/organisers/models.py`, and `validate_file_id` from Task 1.
- **Acceptance criteria:**
  - An event admin can create, read, update and delete a sponsor with every field. Social links and documents come back in the order sent.
  - A confirmed guest's list contains only published sponsors, and a draft's GET returns 404 for them. `include_drafts=true` from a non-admin returns 403.
  - A rep can GET their own draft, PUT content fields on their own sponsor, and gets 403 on another sponsor and `SPONSOR_FIELD_FORBIDDEN` when sending `tier`, `name`, `status` or `booth_number`. A rep can't POST or DELETE.
  - An applicant with no guest status gets 403 on the list. A logged-out caller gets 401.
  - A site admin of another organisation gets `EVENT_NOT_FOUND`.
  - `javascript:alert(1)` as website, social URL or document URL returns 400 with the matching `field`. An SVG logo returns `SPONSOR_INVALID_FILE`. A document with both or neither of `file_id`/`url` returns 400. A category from another event, or of another tag type, returns `SPONSOR_CATEGORY_INVALID`.
  - The list is ordered Platinum, Gold, Silver, Community, then by name, and text is localised with fallback to the primary language.
- **Tests:** one or more per criterion. Mock the bucket as the venue-map tests do. Capture ids in `setUp` before the first request (see CLAUDE.md on `DetachedInstanceError`).

### Task 3: Representatives on event roles, and event flags

- **Depends on:** Task 1 (and Task 2 for the sponsor list used in tests)
- **Files:**
  - `api/app/events/api.py` (`EventRoleAPI.post`, `event_role_fields`, `EventsByKeyAPI.get`)
  - `api/app/users/api.py` (`user_info`)
  - `api/app/events/tests.py`, `api/app/users/tests.py` (or the existing test files that cover these endpoints)
- **Change:** `EventRoleAPI.post` reads `sponsor_id` from `request.get_json()` and applies the rules in §3 API (don't edit `EventRoleMixin`, which has CRLF line endings). Add `sponsor_id` and `sponsor` to `event_role_fields`, `sponsor_id` to `user_info` roles, and `has_published_sponsors` to `EventsByKeyAPI.get`.
- **Acceptance criteria:**
  - POST `{role: 'sponsor-rep', sponsor_id}` creates the role, and GET lists it with the sponsor name.
  - `sponsor-rep` without `sponsor_id`, or with a sponsor from another event, returns 400 / `SPONSOR_NOT_FOUND`. Another role with `sponsor_id` returns 400.
  - The same user can be rep for two sponsors. Adding the same pair twice returns `EVENT_ROLE_ALREADY_EXISTS`.
  - `/api/v1/authenticate` returns `sponsor_id` on the rep role and `null` on others.
  - `/api/v1/event-by-key` returns `has_published_sponsors` true only when a published sponsor exists.
  - Existing event role tests still pass.
- **Tests:** one per criterion.

### Task 4: Sponsors admin list and editor

- **Depends on:** Tasks 2 and 3
- **Files:**
  - `webapp/src/services/sponsors/sponsors.service.js` (new)
  - `webapp/src/utils/user.js`
  - `webapp/src/pages/sponsors/SponsorsAdmin.js`, `SponsorEditor.js`, `components/SocialLinksEditor.js`, `components/SponsorDocumentsEditor.js`, `sponsorConstants.js`, `index.js` (new)
  - `webapp/src/pages/eventHome/EventHome.js` (routes `sponsorsAdmin`, `sponsorsAdmin/new`, `sponsors/:sponsorId/edit`)
  - `webapp/src/components/EventNav.js` ("Sponsors" in Event Admin)
  - `webapp/public/locales/{en,fr}/translation.json`
- **Change:** build the service, role helpers, the admin list and the shared editor as in §3 Frontend UX (Admin list, Editor). Reuse `TranslatableFieldGroup`, `ImageField` and the `VenueMapField` upload pattern. The editor hides the Details card and the "Add category" button for reps, and doesn't send admin-only keys. `sponsorConstants.js` holds tiers, platforms and document types with their i18n keys and icons, shared with Task 5.
- **Acceptance criteria:**
  - An event admin can create a sponsor with every field (two social links, one uploaded PDF document, one link document, a new category), save it, reload the editor and see everything as saved.
  - Server validation errors (for example a `javascript:` website) appear next to the field.
  - Delete asks for confirmation and removes the row.
  - A rep opening `/:eventKey/sponsors/<own id>/edit` sees no Details card and can save content. Opening another sponsor's edit URL shows an access message.
  - All new text is translated in en and fr. `pnpm run build` passes.
- **Verification:** scenarios 1, 2 and 6.

### Task 5: Directory, profile page, tile and sidebar

- **Depends on:** Task 4
- **Files:**
  - `webapp/src/pages/sponsors/SponsorDirectory.js`, `SponsorProfile.js`, `components/SponsorCard.js` (new)
  - `webapp/src/pages/eventHome/EventHome.js` (routes `sponsors`, `sponsors/:sponsorId`; `QuickTile`)
  - `webapp/src/components/EventNav.js` (Event App item and the "Sponsor" section for reps)
  - `webapp/public/locales/{en,fr}/translation.json`
- **Change:** build the directory and profile as in §3 Frontend UX, add the home tile and sidebar items, gated on `has_published_sponsors` and the viewer roles.
- **Acceptance criteria:**
  - Cards are grouped by tier in order, and search and both filters combine. Both empty states appear in the right cases.
  - The profile shows banner, logo, tier, booth, tagline, website, social icons, categories, Markdown description and documents. Open and Download work for a file, Open for a link.
  - A rep who isn't a confirmed guest sees the "Sponsor" sidebar section with the directory and "Edit sponsor profile".
  - No tile or sidebar item for an event without published sponsors, or for a user who isn't a viewer.
  - No horizontal overflow at 375px width. `pnpm run build` passes.
- **Verification:** scenarios 3, 4, 5, 7 and 8.

### Task 6: Sponsor representative on the Event Roles page

- **Depends on:** Tasks 3 and 4
- **Files:**
  - `webapp/src/pages/eventRoleAdmin/components/EventRoleAdminComponent.js`
  - `webapp/src/services/events/events.service.js` (`addEventRole` takes `sponsorId`)
  - `webapp/public/locales/{en,fr}/translation.json`
- **Change:** add the "Sponsor Representative" option with the conditional Sponsor select, a `ROLE_LABELS` map for translated labels, and "Sponsor Representative (name)" in the table, as in §3 Frontend UX (Event Roles page).
- **Acceptance criteria:**
  - Choosing "Sponsor Representative" shows a required Sponsor select listing drafts and published sponsors. Submitting adds the row with the sponsor name.
  - Other roles don't show the select, and work as before.
  - Every role in the table shows a translated label.
  - `pnpm run build` passes.
- **Verification:** scenario 6.

### Whole-feature checks

- Run `api/app/sponsors`, `api/app/events`, `api/app/users` and `api/app/tags` tests, then the full suite once.
- `flask db upgrade` on the dev DB.
- Run every verification scenario below.

## 7. Verification scenarios

Data: the seed has no sponsors. Scenario 1 creates them through the UI as `event-admin` on `agent-test`: "Acme AI" (Platinum, published, logo, banner, two categories, LinkedIn and GitHub links, one uploaded PDF and one link document), "Beta Labs" (Gold, published, no logo) and "Gamma Corp" (Silver, **draft**). The verifier generates a PNG logo, a wide PNG banner and a one-page PDF (for example with Pillow). Scenario 6 makes `user` a representative of Acme AI. Scenario 8 needs a second event with no sponsors, or it can run before scenario 1.

| # | Role | Start at | Steps | Expected |
| --- | --- | --- | --- | --- |
| 1 | `event-admin` | `/agent-test/sponsorsAdmin` | Create the three sponsors above, using "Add category" for two new categories. Reload each in the editor. | All fields are saved and shown. The list shows tiers and Draft/Published status. |
| 2 | `event-admin` | `/agent-test/sponsorsAdmin/new` | Enter `javascript:alert(1)` as website and save. Then try an SVG as the logo. | An error next to Website, and nothing is created. The SVG is rejected. |
| 3 | `guest` | `/agent-test` | Tap the "Sponsors" tile. | Directory with a Platinum group (Acme AI) and a Gold group (Beta Labs). Gamma Corp (draft) is absent. Beta Labs shows initials instead of a logo. |
| 4 | `guest` | `/agent-test/sponsors` | Search "acme". Clear it, filter tier "Gold". Filter by a category only Acme has. Search "zzz". | Only Acme; only Beta; only Acme; "No sponsors match your search." |
| 5 | `guest` | `/agent-test/sponsors` | Open Acme AI. Click "Open" and "Download" on the PDF, "Open" on the link, then a social icon. | Banner, logo, tier, booth, Markdown description shown. PDF opens in a new tab and downloads with its original name. Links open in new tabs. No "Edit profile" button. |
| 6 | `event-admin` then `user` | `/agent-test/eventRoleAdmin` | Add `claude-user@baobab.test` as "Sponsor Representative" for Acme AI. Log in as `user`, open "Edit sponsor profile" from the sidebar, change the tagline, save. Then visit `/agent-test/sponsors/<Beta id>/edit`. | The role row reads "Sponsor Representative (Acme AI)". `user` sees a "Sponsor" sidebar section, the editor has no Details card, and the new tagline shows on the profile. Beta's edit URL shows an access message. |
| 7 | `applicant` | `/agent-test/sponsors` | Load the page directly. Check the home page and sidebar. | Access message. No Sponsors tile or sidebar item. |
| 8 | `guest` | Event home of an event with no published sponsors | Load the page. | No Sponsors tile or sidebar item. |
| 9 | `guest` | `/agent-test/sponsors/<Gamma id>` | Load the draft's URL directly. | "This sponsor isn't available." |
| 10 | `guest` | `/agent-test/sponsors` (375px wide) | Load the directory and Acme's profile. | Single-column cards, banner and logo fit, no horizontal scroll. |
| 11 | `guest` (French UI) | `/agent-test/sponsors` | Switch the language to French. | Tier headings, filters and buttons are in French. Sponsor text shows its French version where one was entered. |

None of these depend on email, Google Docs or Stripe. API permission rules beyond these (other organisations, rep field restriction) are covered by the Task 2 and 3 pytest tests.

## 8. Migration and rollout

- One migration creates `sponsor`, `sponsor_social_link`, `sponsor_document` and `sponsor_category`, adds the nullable `event_role.sponsor_id`, and recreates the Postgres `tag_type` enum with `SPONSOR_CATEGORY`. No backfill. Existing events have no sponsors, so no tile or sidebar item appears until an admin publishes one.
- The `tag_type` recreation briefly rewrites the `tag` column type. The table is small, so this is fine during a normal deploy.

## Noticed, not fixed

- `event_repository.remove_event_role` (`api/app/events/repository.py` L82–86) deletes by `event_role_id` alone, without checking the role belongs to the `event_id` the admin was authorised for. An admin of one event could delete a role on another event, and `EVENT_ROLE_NOT_FOUND` is never returned. This is outside this issue, and worth a separate bug.
