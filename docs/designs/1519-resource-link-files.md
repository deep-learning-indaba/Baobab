# Resource links to uploaded files — Design Doc

2026-12-30 · Drafted by Claude for #1519

## 1. Summary

An event admin can create a resource link that points at a file they upload (a PDF or an image), not only at a web address. Confirmed guests see it as a tile in the quick links on the event home page, like any other resource link, and tapping it opens the file in a new tab. The venue map field on Edit Event Details, and the `event.venue_map_file_id` column behind it, are removed; existing venue maps become resource links.

**Goals**

- An event admin can add, replace or remove an uploaded file on a resource link from the Resource Links page, without hosting the file elsewhere.
- Every event that has a venue map today keeps showing it to guests after the deploy, as a resource link.
- No venue-map-specific code is left on the event model, the event API or Edit Event Details.

**Non-goals**

- **Several files on one link, or folders of files.** One link, one file. An admin adds more links.
- **Showing the file inside the page** (embedded PDF, image viewer). The tile opens the file in a new tab, as the venue map did.
- **A per-language file.** Titles are per language; the file is shared. Same as `url` today.
- **Deleting replaced or orphaned blobs.** No upload in Baobab does this (`api/app/files/api.py`).
- **Changing `EventAppHome`** (`webapp/src/pages/eventApp/EventAppHome.js`). It lists resource links but isn't routed anywhere, so changes there would never be seen. See "Noticed" in §8.

## 2. Current state

| Layer | Where | Relevant detail |
| --- | --- | --- |
| Resource link model | `api/app/events/models.py` `EventResourceLink` (table `event_resource_link`) | `event_id`, `title_en`, `title_fr` (only the event's languages are set), `url` (`String(1024)`, **NOT NULL**), `category`, `icon`, `sort_order`, `created_at`. `get_title(language)` falls back across languages. |
| Resource link API | `api/app/events/api.py` `EventResourceLinkAPI` (`/api/v1/event-resource-links`) | GET is **`@auth_optional`**: anyone, logged in or not, can list an event's links by `event_id`, ordered by `sort_order` only. POST/PUT/DELETE need `current_user.is_event_admin(event_id)`. POST and PUT parse `url` as `required=True`. PUT overwrites every field it is sent (it is a full replacement, except `sort_order`). Titles go through `_resource_link_titles`. The response dict is built by hand in three places. |
| Resource link admin page | `webapp/src/pages/resourceLinks/ResourceLinksAdmin.js` | Route `/:eventKey/resourceLinks`, sidebar "Resource Links" (`EventNav.js`). A list with edit/delete, and a form with titles per event language, `URL` (required), `Category`, `Sort Order` and an icon picker. Client checks: primary-language title and URL required. |
| Home page tiles | `webapp/src/pages/eventHome/EventHome.js` `EventInfo` | For confirmed guests only: built-in `QuickTile`s, then the venue map tile, then one `<a target="_blank">` tile per resource link (`href={link.url}`, fallback icon `fas fa-link`). Links load through `eventService.getResourceLinks(event.id, language)`. |
| Venue map column | `api/app/events/models.py` `Event.venue_map_file_id` | Added by migration `3e9a6b1f4d27` (design `docs/designs/1460-venue-map.md`). **On `master`**, so production events may have values. |
| Venue map API | `api/app/events/api.py` | `VENUE_MAP_FILE_ID_PATTERN`, `VENUE_MAP_CONTENT_TYPES`, `_resolve_venue_map_file_id()` (hex id + blob exists + content type in PDF/PNG/JPEG/WebP/GIF), used in `EventAPI.post` / `put`; `event_fields['venue_map_file_id']`; `EventAPI.get` blanks it for non-admins; `EventsByKeyAPI.get` returns it to confirmed guests and event admins only. Error `EVENT_VENUE_MAP_INVALID_FILE` in `api/app/utils/errors.py`. About 15 tests in `api/app/events/tests.py`. |
| Venue map UI | `webapp/src/pages/eventConfig/components/VenueMapField.js`, `EventConfigComponent.js`, `webapp/src/services/events/events.service.js`, `EventHome.js` | Upload / view / replace / remove field with client-side type check; `venue_map_file_id` in `updatedEvent` and `optionalFields`; the service sends it on create/update; the home page tile uses `getFileURL(id, 'inline')` and icon `fas fa-map-marked-alt`. |
| Uploads | `api/app/files/api.py` `FileUploadAPI` (`/api/v1/file`) | POST stores a blob named by a uuid hex with the browser's content type, checks only `FILE_SIZE_LIMIT`, returns `{file_id}`. GET is unauthenticated; `disposition=inline` serves the stored content type inline; `rename` sets the filename in `Content-Disposition`. |
| Upload helpers | `webapp/src/services/file/file.service.js`, `webapp/src/utils/files.js` | `fileService.uploadFile(file)` → `{fileId, error}`; `getFileURL(fileId, disposition, rename)`. |
| Confirmed guest check | `api/app/attendance/repository.py` `AttendanceRepository.is_confirmed_guest(event_id, user_id)` | Gate for the event app; already used by `EventsByKeyAPI` for the venue map. |

### Fit with existing features

**General need:** event admins attach a file that confirmed guests can open from the event home page.

| Existing feature | Already provides | Lacks |
| --- | --- | --- |
| Resource links | Admin CRUD page, per-language titles, icon, ordering, tiles on the event home page for confirmed guests | A target other than a typed URL |
| Venue map (`event.venue_map_file_id`) | File upload with server-side type check, a home page tile | Title, icon and ordering; more than one file; it is named for one use case and only makes sense for in-person events, yet sits on the shared `event` model and Edit Event Details |
| File upload (`/api/v1/file`) | Blob storage and serving | Anything that shows the file to guests |
| Documents (`/documentsAdmin`) | Templated per-user documents (letters, certificates) | Static files shared with all guests; a different job |

**Shape:** Extend resource links with an "uploaded file" target, and remove the venue map. This is what the issue asks for, and it is the shape `.claude/CLAUDE.md` uses as its own example. A venue map becomes one resource link among others, titled and iconed by the admin.

**Abstraction check:**

- `event_resource_link.file_id` and `file_name` describe where a link goes, not what the file is, so they serve venue maps, handbooks, visa letters, call guidelines or journal templates alike. Resource links already exist for every event type, and the admin page is in the shared event sidebar.
- No new endpoint or page: the existing resource link API and admin page gain the option.
- Removing `event.venue_map_file_id` takes an in-person-only field off the shared model.

## 3. Design

### Data model

`event_resource_link` gains two nullable columns, and `url` becomes nullable. Exactly one of `url` and `file_id` is set.

```python
# api/app/events/models.py, EventResourceLink
url = db.Column(db.String(1024), nullable=True)        # was NOT NULL
file_id = db.Column(db.String(64), nullable=True)      # blob name from POST /api/v1/file
file_name = db.Column(db.String(255), nullable=True)   # original filename, shown to admins and used as the download name
```

A table-level check constraint `ck_event_resource_link_target`: `(url IS NULL) <> (file_id IS NULL)`. The API enforces the same rule, so the constraint only guards against other writers.

`event.venue_map_file_id` is dropped.

The file's content type isn't stored: it is validated on save, and the browser gets it from the blob when the file is opened.

### API

**`EventResourceLinkAPI` (`/api/v1/event-resource-links`)**

POST and PUT bodies:

```jsonc
{
  "event_id": 12,
  "title_en": "Venue map", "title_fr": "Plan du lieu",
  // exactly one of:
  "url": "https://...",
  "file_id": "3f2a...e9",          // 32 hex chars, from POST /api/v1/file
  "file_name": "venue-map.pdf",    // optional, only with file_id
  "category": null, "icon": "fas fa-map-marked-alt", "sort_order": 0
}
```

- `url` becomes `required=False`; `file_id` and `file_name` are new optional arguments on both parsers.
- After `strip()`, empty strings count as absent. If neither or both of `url` and `file_id` are present, return the new `EVENT_RESOURCE_LINK_TARGET_REQUIRED` (400): "A resource link needs either a URL or an uploaded file."
- `file_id` is validated as the venue map was: matches `^[0-9a-f]{32}$`, the blob exists (`storage.get_storage_bucket().blob(file_id).reload()`, `NotFound` → invalid), and its `content_type` is in the allowed set (PDF, PNG, JPEG, WebP, GIF; open question 2, decided A). Otherwise return the new `EVENT_RESOURCE_LINK_INVALID_FILE` (400): "The file must be a PDF, PNG, JPEG, WebP or GIF file." The venue map helper is turned into `_validate_resource_link_file(file_id)` next to `_resource_link_titles`; the `VENUE_MAP_*` names go.
- `file_name` is reduced to its basename (strip anything up to the last `/` or `\`), stripped and truncated to 255 characters; stored only when `file_id` is set, otherwise `None`.
- PUT stays a full replacement: a PUT with `url` clears `file_id` and `file_name`, and a PUT with `file_id` clears `url`.
- Every response (GET items, POST, PUT) gains `file_id` and `file_name`, with `url` `null` for file links. The three hand-built dicts become one `_resource_link_dict(link, language)` helper.
- GET orders by `sort_order, id`, so links with the same `sort_order` keep a stable order (the migrated venue map links rely on this; see §8).
- GET is `@auth_required`; it returns 403 `FORBIDDEN` unless the user is an event admin or a confirmed guest (open question 1, decided A). The event-not-found check stays first.

**`EventAPI` and `EventsByKeyAPI`**: remove `venue_map_file_id` from `event_fields`, the masking in `EventAPI.get`, the reads in `post` / `put`, and the block in `EventsByKeyAPI.get`. Remove `EVENT_VENUE_MAP_INVALID_FILE`.

### Permissions

| Role | Lists links (GET) | Creates / edits / deletes |
| --- | --- | --- |
| Event admin / site admin | ✅ | ✅ |
| Confirmed guest | ✅ | ❌ |
| Other logged-in user | ❌ (403) | ❌ |
| Anonymous | ❌ (401) | ❌ |

The file itself is served by the unauthenticated `GET /api/v1/file`, as the venue map, org logos and discussion attachments are. Only the id is gated (if at all).

### Frontend UX

**Shared upload field.** `VenueMapField.js` moves to `webapp/src/components/FileUploadField.js` and becomes generic:

```jsx
<FileUploadField
  id="resource_link_file"
  label={t('File')}
  value={fileId}              // blob id or null
  fileName={fileName}         // shown as the "view" link text when set
  accept={['application/pdf', 'image/png', 'image/jpeg', 'image/webp', 'image/gif']}
  hint={t('PDF or image (PNG, JPEG, WebP, GIF).')}
  typeError={t('Only PDF or image files can be uploaded here.')}
  onChange={(fileId, fileName) => ...}   // (null, null) on Remove
/>
```

Behaviour is unchanged from the venue map field: hidden file input, "Upload file" / "Replace" / "Remove" buttons, "Uploading…" while busy, client-side type check, upload error under the field. The "view" link text is `fileName` when known, otherwise "View current file".

**Resource Links admin page** (`ResourceLinksAdmin.js`)

- Above the URL field, a two-option segmented control labelled **Link to** with **Web address** and **Uploaded file**. New links default to Web address; editing a link selects the option matching it (`file_id` set → Uploaded file).
- Web address shows the existing URL input. Uploaded file shows `FileUploadField` in the same `md:col-span-2` slot. Switching keeps both values in local state, but only the selected one is sent; the other is sent as `null`.
- Client checks: Web address needs a URL ("URL is required", existing string); Uploaded file needs a file ("Upload a file", new).
- `EMPTY_LINK` and `openEdit` gain `target: 'url' | 'file'`, `file_id`, `file_name`.
- In the list, a file link shows `file_name` (or "Uploaded file" when it has none) with a `fas fa-paperclip` icon in place of the URL text, linking to `getFileURL(file_id, 'inline', file_name)`.

**Event home page** (`EventInfo` in `EventHome.js`)

- Delete the venue map `QuickTile`.
- Resource link tiles get their `href` from a new helper `resourceLinkHref(link)` in `webapp/src/pages/resourceLinks/resourceLinkHref.js`: `link.url` for a web link, else `getFileURL(link.file_id, 'inline', link.file_name || undefined)`. The admin list uses it too.
- The fallback icon for a file link without an icon is `fas fa-file-alt`; web links keep `fas fa-link`.

**Edit Event Details** (`EventConfigComponent.js`): remove the `VenueMapField` import and usage, `venue_map_file_id` from the initial `updatedEvent` and `optionalFields`. In `events.service.js`, remove the two `venue_map_file_id` spreads.

### i18n, accessibility and edge cases

- New strings in `webapp/public/locales/{en,fr}/translation.json`: "Link to", "Web address", "Uploaded file", "File", "Upload file", "View current file", "Upload a file", and both new API error messages. Reuse the existing "Replace", "Remove", "Uploading…", "PDF or image (PNG, JPEG, WebP, GIF).", "Only PDF or image files can be uploaded here.".
- Remove strings used only by the venue map: "Venue Map", "Upload venue map", "View current map", "The venue map must be a PDF, PNG, JPEG, WebP or GIF file.". Keep "Venue map" only if something else uses it (grep first).
- The segmented control is a pair of radio inputs in a `fieldset` with a `legend`, so it is keyboard and screen-reader operable.
- **Admin removes the file on a link:** the form requires a file or a switch to Web address before saving, so a link can't end up with no target.
- **Large files:** capped by `FILE_SIZE_LIMIT`, as before.
- **Unsafe types:** SVG and HTML are rejected on the server, because `disposition=inline` would serve them from the API origin where scripts could run. The client `accept` list is only a hint.

## 4. Decisions

- **`file_id` + `file_name` columns on `event_resource_link`, `url` made nullable** (not a URL to the file stored in `url`): a stored file URL would embed the API host, which differs between environments, and couldn't be validated as an upload.
- **Exactly one of `url` / `file_id`, enforced in the API and by a check constraint**: a link with both or neither has no clear meaning on the home page.
- **Store the original filename**: admins see "venue-map.pdf" instead of a hex id, and downloads get a readable name. Not stored as a separate content type, because validation happens on save.
- **Migrate every existing venue map into a resource link, then drop the column**: the column is on `master`, so production events may have maps that guests use today. Dropping without migrating would lose them silently.
- **Migrated link: title_en "Venue map", title_fr "Plan du lieu", icon `fas fa-map-marked-alt`, sort_order 0, no `file_name`**: same label and icon guests see today. Both titles are set because working out each event's languages in SQL (they can inherit from the organisation) isn't worth it; `get_title` picks the right one, and the admin form only shows the event's languages.
- **Order GET by `sort_order, id`**: today ties have no defined order. With this, a migrated venue map (sort_order 0, newest id) appears after existing sort_order-0 links rather than first as it did. Admins can lower other links' order if they want it first. Easy to change if the reviewer wants it first.
- **Keep the venue map's validation rules (hex id, blob exists, PDF/PNG/JPEG/WebP/GIF)** unless open question 2 widens the list.
- **Move `VenueMapField` to a generic `components/FileUploadField.js`** instead of writing a new upload field: same behaviour, reusable.
- **Leave `docs/designs/1460-venue-map.md` as it is**: design docs record what was decided at the time.
- **Downgrade of the migration re-adds `event.venue_map_file_id` empty and deletes file links**: `url` has to become NOT NULL again, and copying back would guess which link was the map. Downgrade is for development only.

## 5. Open questions

1. **Who can list an event's resource links?** `GET /api/v1/event-resource-links` is `@auth_optional`, so anyone, even logged out, can list an event's links by id. The UI only shows them to confirmed guests and admins. The venue map's file id was deliberately hidden from everyone else; once maps are resource links, that protection goes unless the GET changes.
   - A: Restrict GET to event admins and confirmed guests (`is_event_admin` or `AttendanceRepository.is_confirmed_guest`), `@auth_required`; others get 403. Matches what the UI shows and keeps the venue map's protection. Breaks anything that reads links anonymously; nothing in the webapp does.
   - B: Leave GET open, as today. Venue map ids become listable by any visitor who knows the event id; the files were already fetchable by anyone holding the URL.
   - Recommendation: A. Resource links are guest material (WiFi details, handbooks, venue maps), and the change only closes an access path the UI never uses.
   - **Decided: A** (maintainer review on #1524).

2. **Which file types can be uploaded?**
   - A: PDF and raster images (PNG, JPEG, WebP, GIF), as the venue map allowed. All open inline in a new tab, no extra metadata needed.
   - B: A, plus Word, Excel and PowerPoint (`.docx/.xlsx/.pptx` and the legacy types). These must be served with `disposition=attachment`, so the link has to know the file's type: store a `file_content_type` column and pick the disposition from it.
   - Recommendation: A for now. PDF covers sharing documents; an admin can export office files to PDF. B can be added later without changing anything in A.
   - **Decided: A** (maintainer review on #1524).

## 6. Implementation plan

### Task 1: File targets on resource links, venue map migrated and removed (backend)

- **Depends on:** none
- **Files:**
  - `api/app/events/models.py`
  - `api/app/events/api.py`
  - `api/app/utils/errors.py`
  - `api/migrations/versions/<rev>_resource_link_files.py` (new)
  - `api/app/events/tests.py`
- **Change:**
  - `EventResourceLink`: make `url` nullable; add `file_id` (`String(64)`) and `file_name` (`String(255)`), both nullable; add `__table_args__ = (db.CheckConstraint('(url IS NULL) <> (file_id IS NULL)', name='ck_event_resource_link_target'),)`; accept `file_id` and `file_name` in `__init__` (default `None`), with `url` defaulting to `None`.
  - `Event`: remove `venue_map_file_id`.
  - Migration (`down_revision` = current `flask db heads`). **Upgrade:** add `file_id` and `file_name`; alter `url` to nullable; `INSERT INTO event_resource_link (event_id, title_en, title_fr, url, file_id, file_name, category, icon, sort_order, created_at) SELECT id, 'Venue map', 'Plan du lieu', NULL, venue_map_file_id, NULL, NULL, 'fas fa-map-marked-alt', 0, now() FROM event WHERE venue_map_file_id IS NOT NULL AND venue_map_file_id <> ''`; create the check constraint; drop `event.venue_map_file_id`. **Downgrade:** add `event.venue_map_file_id` back (nullable, empty); drop the constraint; delete rows where `url IS NULL`; alter `url` to NOT NULL; drop `file_name` and `file_id`.
  - `EventResourceLinkAPI` as in §3 API: `url` optional; `file_id` / `file_name` on POST and PUT parsers; the one-target rule (`EVENT_RESOURCE_LINK_TARGET_REQUIRED`); `_validate_resource_link_file(file_id)` built from `_resolve_venue_map_file_id` (`EVENT_RESOURCE_LINK_INVALID_FILE`); basename-and-truncate `file_name`; full-replacement PUT clears the unused target; one `_resource_link_dict(link, language)` used by GET, POST and PUT, including `file_id` and `file_name`; GET ordered by `sort_order, id`.
  - GET permission (open question 1, decided A): `@auth_required`, 403 `FORBIDDEN` unless event admin or `AttendanceRepository.is_confirmed_guest(event_id, user_id)`; event-not-found check stays first.
  - Remove all venue map code from `api.py` (`VENUE_MAP_*`, `_resolve_venue_map_file_id`, `event_fields` entry, `EventAPI.get` masking, `post`/`put` reads, `EventsByKeyAPI.get` block) and `EVENT_VENUE_MAP_INVALID_FILE` from `errors.py`, plus any imports only they used.
- **Acceptance criteria:**
  - An event admin can POST a link with a `file_id` of an existing PDF or PNG blob; the response and GET return `file_id`, `file_name` and `url: null`.
  - POST or PUT with neither or both of `url` / `file_id` returns 400 `EVENT_RESOURCE_LINK_TARGET_REQUIRED`.
  - A non-hex `file_id`, a missing blob, or an `image/svg+xml` or `text/html` blob returns 400 `EVENT_RESOURCE_LINK_INVALID_FILE`, and on PUT leaves the stored link unchanged.
  - `file_name` `"C:\\fakepath\\map.pdf"` is stored as `"map.pdf"`; a `file_name` sent with a `url` is not stored.
  - PUT switching a file link to a URL clears `file_id` and `file_name`, and vice versa.
  - Existing URL-only POST/PUT/DELETE behaviour and non-admin 403s are unchanged.
  - GET returns links with equal `sort_order` in id order.
  - GET: a confirmed guest and an event admin get 200; a logged-in user who isn't a confirmed guest gets 403; an anonymous request gets 401.
  - `grep -rn venue_map api/app` finds nothing. `flask db upgrade` applies on the dev DB, and an event with a `venue_map_file_id` before the upgrade has a matching resource link after it; `flask db downgrade` then `upgrade` both succeed.
- **Tests:** in `EventResourceLinkAPITest`, one per criterion above. Mock storage with `mock.patch('app.events.api.storage.get_storage_bucket')`, returning a blob whose `content_type` the test sets and whose `reload()` raises `google.cloud.exceptions.NotFound` for the missing case (the existing venue map tests show the pattern; move what applies and delete the rest). Add a model-level test that inserting a link with both or neither target raises `IntegrityError`. Update `test_create_resource_link_as_admin` etc. for the new response keys. Capture ids in `setUp` before the first request (`DetachedInstanceError`, see `.claude/rules/backend.md`). Verify the data migration by hand on the dev DB, since pytest doesn't run migrations: set `venue_map_file_id` on `agent-test`, downgrade one revision first if needed, upgrade, check the row, then remove the link you created.

### Task 2: Generic upload field and file links on the Resource Links admin page

- **Depends on:** Task 1
- **Files:**
  - `webapp/src/components/FileUploadField.js` (new, from `webapp/src/pages/eventConfig/components/VenueMapField.js`)
  - `webapp/src/pages/eventConfig/components/VenueMapField.js` (delete)
  - `webapp/src/pages/eventConfig/components/EventConfigComponent.js`
  - `webapp/src/services/events/events.service.js`
  - `webapp/src/pages/resourceLinks/ResourceLinksAdmin.js`
  - `webapp/src/pages/resourceLinks/resourceLinkHref.js` (new)
  - `webapp/public/locales/{en,fr}/translation.json`
- **Change:** build `FileUploadField` and `resourceLinkHref` as in §3 Frontend UX; add the "Link to" control and file mode to the admin form and list; send `url` / `file_id` / `file_name` with the unused target as `null`. Remove the venue map field from Edit Event Details and the service. Add and remove translations as in §3 i18n.
- **Acceptance criteria:**
  - An event admin can create a link with "Uploaded file", upload a PDF, save, and see the file name in the list; clicking it opens the PDF in a new tab.
  - Editing that link opens with "Uploaded file" selected and the file shown; "Replace" swaps the file; switching to "Web address", entering a URL and saving turns it into a web link.
  - Saving "Uploaded file" with no file shows "Upload a file"; picking an `.svg` shows "Only PDF or image files can be uploaded here." and doesn't upload.
  - Existing web links still create, edit and delete as before.
  - Edit Event Details has no venue map field, and saving the event still works.
  - No `venue_map` or `VenueMapField` left in `webapp/src` (`grep -rn`).
  - `pnpm run build` in `webapp/` passes.
- **Verification:** scenarios 1, 2, 4, 5, 7.

### Task 3: File link tiles on the event home page

- **Depends on:** Task 2 (uses `resourceLinkHref`)
- **Files:**
  - `webapp/src/pages/eventHome/EventHome.js`
- **Change:** remove the venue map `QuickTile` (and the `getFileURL` import if unused); use `resourceLinkHref(link)` for resource link tiles; fallback icon `fas fa-file-alt` for file links without an icon.
- **Acceptance criteria:**
  - A confirmed guest sees a file link as a tile among the resource links; it opens the file in a new tab.
  - Web link tiles behave as before.
  - No horizontal overflow at 375px width.
  - `pnpm run build` passes.
- **Verification:** scenarios 3, 6.

## 7. Verification scenarios

Data: the seed has no resource links. Scenario 1 creates one. The verifier generates a small PNG (for example with Pillow) and a one-page PDF with a visible label. Scenario 6 also needs a web link, created in the same way.

| # | Role | Start at | Steps | Expected |
| --- | --- | --- | --- | --- |
| 1 | `event-admin` | `/agent-test/resourceLinks` | "Add Resource Link", title "Venue map", "Link to: Uploaded file", upload the PDF, pick the map icon, Save. | The list shows "Venue map" with the PDF's file name; clicking the name opens the PDF in a new tab. |
| 2 | `event-admin` | `/agent-test/resourceLinks` | Edit "Venue map": "Uploaded file" is selected; "Replace" with the PNG; Save. | The list shows the PNG's name and opens the PNG. |
| 3 | `guest` | `/agent-test` | Look at the quick links; tap "Venue map". | Tile with the map icon after the built-in tiles; a new tab shows the PNG. |
| 4 | `event-admin` | `/agent-test/resourceLinks` | Add a link with "Uploaded file", try an `.svg`; then Save without a file. | "Only PDF or image files can be uploaded here.", then "Upload a file"; nothing saved. |
| 5 | `event-admin` | `/agent-test/resourceLinks` | Edit "Venue map", switch to "Web address", enter `https://example.org/map`, Save. | The list shows the URL; the guest's tile now points at it. |
| 6 | `guest` | `/agent-test` (375px viewport) | Load the page with one file link and one web link. | Both tiles fit the two-column grid, no horizontal scroll; each opens its target. |
| 7 | `event-admin` | `/agent-test/eventConfig` | Look for the venue map field; change the description; "Update Event". | No venue map field; the event saves. |
| 8 | `applicant` | `/agent-test` | Load the event home page. | No quick links or resource tiles. A direct GET to `/api/v1/event-resource-links?event_id=<id>` as this user returns 403. |

None depend on email, Google Docs or Stripe. Server-side type checks, the one-target rule and the venue map data migration are covered by Task 1's tests and manual migration check.

## 8. Migration and rollout

- One migration: adds `file_id` / `file_name`, makes `url` nullable, copies each non-empty `event.venue_map_file_id` into a resource link, adds the check constraint, drops `event.venue_map_file_id`. Backend and webapp must deploy together: an old webapp would still send `venue_map_file_id` (ignored by the new API) and would show file links with an empty `href`.
- After deploy, migrated maps appear among the resource links instead of directly after "Discussion"; ties with other sort_order-0 links put them last (see Decisions).
- Anonymous and non-guest reads of the resource link API start returning 401/403. Nothing in the webapp makes such reads.
- **Noticed, not in scope:** `EventAppHome.js` is exported from `pages/eventApp/index.js` but not routed anywhere; it could be deleted in a separate change.
