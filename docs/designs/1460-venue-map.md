# Venue map — Design Doc

2026-12-01 · Drafted by Claude for #1460

## 1. Summary

Organisers can upload one or more venue map images for an event, for example one per floor or building. Attendees see them in a **Venue map** section of the event home page (`/:eventKey`), with a tab per map. Tapping the image opens it full size so it can be zoomed on a phone. Programme editors and event admins manage the maps from a new **Venue maps** page.

**Goals**

- An event admin or programme editor can upload, retitle, reorder, replace and delete venue map images without a deploy.
- A confirmed guest sees the maps on the event home page and can zoom into them on a phone.
- The map still loads at the venue after the attendee has opened it once, even on poor connectivity.

**Non-goals**

- **Interactive maps** (clickable areas, pins, "you are here", links from a programme session's `venue` text to a spot on the map). These need a coordinate model and an editor. Once the plain map is in use, they could be added as a follow-up that builds on the `event_venue_map` table.
- **Embedded Google or OpenStreetMap maps for getting *to* the venue.** Admins can already add a link to one as a resource link (`/resourceLinks`).
- **A different image per language.** Maps are usually language-neutral. Only the title is translated. An admin who needs separate images can upload two maps.
- **Garbage-collecting replaced or deleted image blobs.** No other upload in Baobab does this either (see `api/app/files/api.py`).

## 2. Current state

| Layer | Where | Relevant detail |
| --- | --- | --- |
| Uploads | `api/app/files/api.py` `FileUploadAPI` (`/api/v1/file`) | POST takes multipart `file`, stores a blob named by a uuid hex and returns `{file_id}`. It has no auth, no type validation and no DB row; the only check is `FILE_SIZE_LIMIT` (50 MB in docker-compose/prod, 10 MB in `app.example.yaml`). GET proxies the blob with no auth, so access depends on the uuid being unguessable. Inline images get `Cache-Control: public, max-age=86400`. |
| Storage | `api/app/utils/storage.py` | `get_storage_bucket()`. Tests mock it with `mock.patch('app.files.api.storage.get_storage_bucket')` (`api/app/files/tests.py`). |
| Closest model | `api/app/events/models.py` `EventResourceLink` | `event_id`, `title_en`/`title_fr`, `url`, `category`, `icon`, `sort_order`, plus `get_title(language)`. This is the shape to copy. |
| Closest API | `api/app/events/api.py` `EventResourceLinkAPI` (`/api/v1/event-resource-links`) | GET/POST/PUT/DELETE with reqparse. Writes check `current_user.is_event_admin(event_id)`. `_resource_link_titles()` keeps only the titles in the event's languages. GET is `@auth_optional`. |
| Permissions | `api/app/users/models.py` | `is_programme_editor(event_id)` is true for a programme-editor role or an event admin. `attendance_repository.is_confirmed_guest(event_id, user_id)` (`api/app/attendance/repository.py:257`) is true for an invited guest, or for an accepted offer that is paid or needs no payment. It is the single gate for the event app (ticket, sidebar "Event App" section, home page content). |
| Venue sensitivity | `api/app/programme/api.py:488` `PublicProgrammeAPI` | The public programme leaves out session `venue`. The authenticated programme API includes it. |
| Home page | `webapp/src/pages/eventHome/EventHome.js` `EventInfo` (L79–334) | Confirmed guests see the header card, survey prompt, `NotificationBanner`, a quick links grid (fixed tiles plus resource links), the top 3 announcements, and `InstallHint`. `loadAppContent()` fetches the links and announcements with `Promise.all`. Everyone else sees the `EventStatus` card. |
| Admin UI pattern | `webapp/src/pages/resourceLinks/ResourceLinksAdmin.js` | A list plus an edit card with per-language title inputs (`getEventLanguages`), a `sort_order` number input, and `ConfirmModal` for deletes. |
| Image upload UI | `webapp/src/pages/organisationSettings/components/ImageField.js` | A thumbnail with Upload/Remove. It checks for an `image/*` type on the client, calls `fileService.uploadFile`, then `onChange(fileId)`. Previews use `getImage(value)` (`webapp/src/utils/images.js`), which resolves a 32-hex id via `getFileURL(id, 'inline')`. |
| Nav | `webapp/src/components/EventNav.js` ~L114 | The "Programme" section is shown when `isProgrammeEditor(user, event)` (`webapp/src/utils/user.js:60`, which includes site and event admins). It links to `/programmeEditor`. |
| Offline | `webapp/public/sw.js` | Stale-while-revalidate only for `/api/v1/(programme|announcement|profile)`. Other requests use the plain HTTP cache. |

## 3. Design

### Data model

New table `event_venue_map`, in `api/app/events/models.py` next to `EventResourceLink`:

```python
class EventVenueMap(db.Model):
    __tablename__ = 'event_venue_map'
    id = db.Column(db.Integer(), primary_key=True)
    event_id = db.Column(db.Integer(), db.ForeignKey('event.id'), nullable=False, index=True)
    title_en = db.Column(db.String(160), nullable=True)
    title_fr = db.Column(db.String(160), nullable=True)
    file_id = db.Column(db.String(64), nullable=False)   # blob name from POST /api/v1/file
    sort_order = db.Column(db.Integer(), nullable=False, default=0)
    created_at = db.Column(db.DateTime(), nullable=False, default=datetime.utcnow)

    event = db.relationship('Event', foreign_keys=[event_id])

    def get_title(self, language):
        titles = {'en': self.title_en, 'fr': self.title_fr}
        return titles.get(language) or self.title_en or self.title_fr  # may be None
```

Titles are optional. When a map has no title, the webapp shows the translated "Venue map".

### API

The resource is `EventVenueMapAPI` in `api/app/events/api.py`, routed in `api/app/routes.py` as `/api/v1/event-venue-maps`. It follows `EventResourceLinkAPI`'s parameters and response shape.

| Method | Args | Who | Result |
| --- | --- | --- | --- |
| GET | `event_id`, `language` (query) | `@auth_required`; confirmed guest **or** programme editor (includes event admin) | `200` list ordered by `sort_order, id` |
| POST | `event_id`, `file_id`, `title_en`, `title_fr`, `sort_order` (JSON) | programme editor | `201` the map |
| PUT | `id`, `event_id`, `file_id`, `title_en`, `title_fr`, `sort_order` | programme editor | `200` the map |
| DELETE | `id`, `event_id` (query) | programme editor | `200 {}` |

```json
{
  "id": 3, "event_id": 12,
  "title": "Ground floor", "title_en": "Ground floor", "title_fr": "Rez-de-chaussée",
  "file_id": "3f2a9c...", "sort_order": 0
}
```

Validation on POST and PUT:

- `file_id` must match `^[0-9a-f]{32}$`, and its blob must exist with a content type in `{image/png, image/jpeg, image/webp, image/gif}`. The check uses `storage.get_storage_bucket().blob(file_id).reload()` and reads `content_type`. A missing blob or any other type returns a new error, `EVENT_VENUE_MAP_INVALID_IMAGE` (400): "Venue maps must be PNG, JPEG, WebP or GIF images." This is needed because `POST /api/v1/file` validates nothing, and **SVG is rejected on purpose**: it would be served inline from the API origin, where scripts in it could run.
- Titles go through the same rule as `_resource_link_titles`: keep only the event's languages, strip whitespace and store empty as `NULL`. The primary-language title is **not** required. Generalise the helper into `_event_language_titles(event, args, require_primary)` rather than copying it.
- PUT and DELETE look the row up by `id` **and** `event_id`. A map from another event returns `EVENT_VENUE_MAP_NOT_FOUND` (404).
- A missing event returns `EVENT_NOT_FOUND`. A user without the permission gets `FORBIDDEN`.

### Permissions

| Role | View maps | Manage maps |
| --- | --- | --- |
| Confirmed guest (`is_confirmed_guest`) | ✅ | ❌ |
| Programme editor / event admin / site admin | ✅ | ✅ |
| Applicant, reviewer, any other logged-in user | ❌ 403 | ❌ |
| Anonymous | ❌ 401 | ❌ |

The image blob is still fetched through the unauthenticated `GET /api/v1/file`, the same as discussion attachments and org logos. The list endpoint is what's gated, so a URL can be shared but not discovered. Open question 2 asks whether viewing should be wider.

### Frontend UX

**Home page** (`EventInfo` in `EventHome.js`, confirmed-guest view only):

- `loadAppContent()` adds `eventService.getVenueMaps(event.id, language)` to its `Promise.all` and stores `venueMaps` in state.
- A new `VenueMapSection` component (`webapp/src/pages/eventHome/VenueMapSection.js`) goes **after the announcements and before `InstallHint`**, so time-sensitive announcements stay above it. If there are no maps, it renders nothing.
- Layout: a section label "Venue map", styled like the "Announcements" label (`text-xs font-bold uppercase tracking-widest`), above a white `rounded-xl border` card.
  - With more than one map, the top of the card has a row of pill buttons, one per map title, with `role="tablist"`. The first map is selected.
  - The image is `<img src={getFileURL(file_id, 'inline')} alt={title} loading="lazy" className="w-full max-h-[70vh] object-contain">`.
  - The image is wrapped in `<a href=… target="_blank" rel="noopener noreferrer">`, with an "Open full size" link under the image, so phones get native pinch-zoom.
- A "Venue map" `QuickTile` (`fas fa-map-marked-alt`) is added to the quick links grid when maps exist. It links to `#venue-map`, the section's id, because on a phone the section sits several screens below the grid.

**Admin page** `/:eventKey/venueMaps`:

- Component: `VenueMapsAdmin` in `webapp/src/pages/venueMaps/` (`VenueMapsAdmin.js`, `index.js`).
- The page is modelled on `ResourceLinksAdmin`. It has a list of maps (thumbnail, title, sort order, Edit/Delete) and an edit card with:
  - an image picker, which reuses `ImageField` imported from `pages/organisationSettings/components/ImageField.js`;
  - a title input per event language;
  - a sort order input.
- Save is disabled until an image has been uploaded. Delete asks for confirmation with `ConfirmModal`.
- The route is registered in `EventHome.js` next to `/programmeEditor`. If `!isProgrammeEditor(user, event)`, the page renders the existing string "You don't have permission to view this page." instead.
- `EventNav.js` gets a "Venue maps" link in the "Programme" section, under "Programme Editor".

**Service:** `eventService.getVenueMaps / createVenueMap / updateVenueMap / deleteVenueMap` in `webapp/src/services/events/events.service.js`, following the resource link functions.

**Offline:** add `event-venue-map` to the `isCacheableApi` regex in `webapp/public/sw.js`, so the list loads from cache when offline. The image is covered by the existing 1-day `Cache-Control` on inline images.

### i18n, accessibility and edge cases

- New strings go in `webapp/public/locales/{en,fr}/translation.json`: "Venue map", "Venue maps", "Open full size", "Add venue map", "Edit venue map", "Delete venue map", "Are you sure you want to delete this venue map?", "Map image", "Upload a PNG, JPEG, WebP or GIF image. Use a high resolution so attendees can zoom in.", "No venue maps yet.", "Title ({{language}})", "Sort order".
- The `alt` text is the map title, or "Venue map". The tabs use `aria-selected`.
- **Large images:** uploads are not resized on the client (unlike `Attachments.js`), because downscaling makes small labels unreadable. The admin hint suggests a high resolution, `FILE_SIZE_LIMIT` caps the size, and `loading="lazy"` keeps the image from delaying the rest of the home page.
- **Uploading a PDF:** `ImageField` already rejects non-images on the client, and the API rejects them too (see open question 3).
- **Admin who is not a guest:** they don't see the home section, because only confirmed guests get the event-app layout. They check the maps on the admin page.

## 4. Decisions

- **New table rather than reusing `EventResourceLink` with an uploaded URL**: maps need an image file, a preview and inline display, while links are opaque URLs shown as tiles. Mixing them would add type branching to both pages.
- **Programme editors manage maps, not only event admins**: the venue is programme data (`Session.venue`), and `is_programme_editor` already includes admins.
- **Admin entry point is a separate "Venue maps" page in the Programme nav section**: this keeps `ProgrammeEditor` unchanged, and the page is easy to fold into another one later.
- **Reuse `/api/v1/file` for storage**: the organisation-settings design (#1428) chose this, and the inline-image cache header it added is already in place.
- **Validate the image type on the server and reject SVG**: the upload endpoint validates nothing, and an inline SVG is a script vector.
- **Optional titles, with "Venue map" as the fallback**: a single-map event doesn't need to name it.
- **Open full size in a new tab instead of a custom pan/zoom viewer**: native zoom works on every phone and needs no new dependency.
- **Section placed below announcements, plus a quick tile that jumps to it**: announcements are more time-critical, and the tile keeps the map one tap away.
- **No client-side resizing**: keeps the map legible.

## 5. Open questions

1. **One map per event, or several?**
   - A: A single map, stored as a nullable column on `event` (e.g. `venue_map_file_id`) and edited on the Edit Event Details page. This is the smallest change, with no new table or admin page, but it can't handle multi-floor or multi-building venues.
   - B: Several titled maps in the `event_venue_map` table with their own admin page (this doc).
   - Recommendation: **B**. Indaba-style venues (university campuses, conference centres) usually have several floors or buildings, and moving from A to B later would need a data migration.

2. **Who should see the maps?**
   - A: Confirmed guests, programme editors and admins only (this doc). This matches the rest of the event app and the programme's choice to hide `venue` from the public.
   - B: Any logged-in user who opens the event, including applicants. This is useful for pre-event info, but the non-guest home page (`EventStatus` card) would need a new section.
   - C: Public, including the logged-out event page. This would need an unauthenticated GET, like `PublicProgrammeAPI`.
   - Recommendation: **A**. The issue is about attendees navigating the venue on site, and A needs no changes to the non-guest page.

3. **Should PDFs be accepted?** Venues often supply floor plans as PDFs.
   - A: Images only (this doc). The admin exports or screenshots the PDF to a PNG. The map renders inline everywhere and is cached for offline use.
   - B: Also accept `application/pdf`. A PDF map would show as a "Download map (PDF)" tile instead of an inline image. Mobile PDF viewing is inconsistent, and attendees would get an external viewer instead of the home page section.
   - Recommendation: **A**. Inline display is the point of the feature, and converting a PDF is a one-off task for the organiser.

## 6. Implementation plan

### Task 1: `EventVenueMap` model, migration and API

- **Depends on:** none
- **Files:**
  - `api/app/events/models.py`
  - `api/app/events/api.py`
  - `api/app/routes.py`
  - `api/app/utils/errors.py`
  - `api/migrations/versions/<rev>_add_event_venue_map.py`
  - `api/app/events/tests.py` (the module's single test file; add an `EventVenueMapApiTest` class)
- **Change:**
  - Add the `EventVenueMap` model and the migration that creates `event_venue_map`, with an index on `event_id`. Set `down_revision` to the current `flask db heads`.
  - Add `EventVenueMapAPI` with GET/POST/PUT/DELETE at `/api/v1/event-venue-maps`, following §3 API and Permissions.
  - Generalise `_resource_link_titles` into `_event_language_titles(event, args, require_primary)`. Resource links pass `True` and venue maps pass `False`, and resource link behaviour must not change.
  - Validate `file_id` with a hex regex and the blob content type through `storage.get_storage_bucket()`. Patch the storage path the module imports in tests.
  - Add the errors `EVENT_VENUE_MAP_NOT_FOUND` (404) and `EVENT_VENUE_MAP_INVALID_IMAGE` (400).
- **Acceptance criteria:**
  - Writes from a programme editor or event admin succeed. Writes from a confirmed guest, applicant or other user return 403.
  - GET returns 200 for a confirmed guest (invited guest, or accepted offer needing no payment) and for a programme editor. It returns 403 for an applicant without an accepted offer, and 401 when anonymous.
  - GET resolves `title` for the requested language, falls back as in `get_title`, and orders by `sort_order, id`.
  - POST/PUT with a non-hex `file_id`, a missing blob, or an `image/svg+xml` or `application/pdf` blob returns 400 `EVENT_VENUE_MAP_INVALID_IMAGE`.
  - PUT/DELETE with an `id` that belongs to another event returns 404.
  - A title for a language the event doesn't support is stored as `NULL`.
  - `flask db upgrade` applies the migration on the dev DB.
  - The existing resource link tests still pass.
- **Tests:** a test for each acceptance criterion, plus a create→update→delete round trip. Capture ids in `setUp` before the first request (see CLAUDE.md on `DetachedInstanceError`).

### Task 2: Venue maps admin page

- **Depends on:** Task 1
- **Files:**
  - `webapp/src/services/events/events.service.js`
  - `webapp/src/pages/venueMaps/VenueMapsAdmin.js` and `index.js`
  - `webapp/src/pages/eventHome/EventHome.js` (route only)
  - `webapp/src/components/EventNav.js`
  - `webapp/public/locales/{en,fr}/translation.json`
- **Change:**
  - Add the four service functions.
  - Build `VenueMapsAdmin` as described in §3 Frontend UX (admin page), reusing `ImageField` and following `ResourceLinksAdmin`'s structure and styling.
  - Register `/:eventKey/venueMaps`, guarded by `isProgrammeEditor`.
  - Add a "Venue maps" link under "Programme Editor" in the nav.
  - Add the i18n keys.
- **Acceptance criteria:**
  - A programme editor or admin can add a map (upload image, titles, sort order), see its thumbnail in the list, edit its title or image, and delete it after confirming.
  - Uploading a PDF shows "Only images can be uploaded here." and nothing is saved.
  - A user without the role sees no nav link and sees "You don't have permission to view this page." at the URL.
  - `pnpm run build` passes.
- **Verification:** scenarios 1, 4 and 5 below.

### Task 3: Venue map section on the event home page

- **Depends on:** Task 2 (service functions)
- **Files:**
  - `webapp/src/pages/eventHome/VenueMapSection.js`
  - `webapp/src/pages/eventHome/EventHome.js`
  - `webapp/public/sw.js`
  - `webapp/public/locales/{en,fr}/translation.json`
- **Change:**
  - Fetch the maps in `loadAppContent()`.
  - Render `VenueMapSection` after the announcements, and the "Venue map" `QuickTile` to `#venue-map` when maps exist (§3 Frontend UX, home page).
  - Add `event-venue-map` to the service worker's cacheable API regex.
- **Acceptance criteria:**
  - A confirmed guest with 0 maps sees no section and no tile.
  - With 1 map, they see the image with no tabs.
  - With 2 or more maps, they see tabs in `sort_order`, and switching tabs changes the image.
  - The image and the "Open full size" link open the image in a new tab.
  - The titles follow the UI language and fall back to "Venue map".
  - The layout has no horizontal overflow at 375px width.
  - `pnpm run build` passes.
- **Verification:** scenarios 2, 3 and 6 below.

## 7. Verification scenarios

Data: the seed has no venue maps. Scenario 1 creates them through the UI. Its two sample images are PNGs the verifier generates (for example with Pillow or a canvas), with large readable labels "Ground floor" and "First floor".

| # | Role | Start at | Steps | Expected |
| --- | --- | --- | --- | --- |
| 1 | `event-admin` | `/agent-test` | Open the sidebar Programme → "Venue maps". Add the map "Ground floor" (PNG, sort order 0) and the map "First floor" (PNG, sort order 1). Edit "First floor" to change its French title. | Both maps are listed with thumbnails in order, and the edit is saved after a reload. |
| 2 | `guest` | `/agent-test` | Scroll to the "Venue map" section. Click the "First floor" tab, then "Open full size". | The section is below the announcements, with two tabs. The image switches, and a new tab opens with the full image. |
| 3 | `guest` | `/agent-test` (375px viewport) | Tap the "Venue map" quick tile. | The page scrolls to the section. The image fits the width with no horizontal scroll. |
| 4 | `guest` | `/agent-test/venueMaps` | Open the URL directly. | "You don't have permission to view this page.", and no "Venue maps" link in the nav. |
| 5 | `event-admin` | `/agent-test/venueMaps` | Try to upload a PDF as a map image. | "Only images can be uploaded here." and no map is created. |
| 6 | `applicant` | `/agent-test` | Load the event home page. | No venue map section or tile; the `EventStatus` card is shown as before. |
| 7 | `event-admin` | `/agent-test/venueMaps` | Delete both maps and confirm. Then check scenario 2 as `guest`. | The list is empty, and the guest's home page has no section or tile. |

None of these depend on email, Google Docs or Stripe. Server-side SVG/PDF rejection and the API permission matrix are covered by the Task 1 pytest tests, not the browser.

## 8. Migration and rollout

- One additive migration creates `event_venue_map`. No backfill is needed, and existing events simply have no maps, so the home page doesn't change for them.
- The `sw.js` change reaches clients through the existing service worker update path. Until a client updates, the list just isn't cached offline.
