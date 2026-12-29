# Venue map — Design Doc

2026-12-01 · Drafted by Claude for #1460 · Revised 2026-12-07 after review

## 1. Summary

An event admin uploads one venue map, either an image or a PDF, on the **Edit Event Details** page. Confirmed guests get a **Venue map** button in the quick links on the event home page (`/:eventKey`), which opens the file in a new browser tab.

**Goals**

- An event admin can upload, replace or remove the venue map for an event without a deploy.
- A confirmed guest can open the map from the event home page in one tap, on a phone or a laptop.

**Non-goals**

- **More than one map per event.** The reviewer asked for a single map. An admin with several floor plans can combine them into one PDF.
- **Showing the map inside the page** (inline image, embedded PDF, tabs, zoom viewer). The button opens the file in a new tab, and the browser or phone handles viewing and zooming.
- **A sidebar entry or a separate admin page.** The map is set on Edit Event Details, and attendees reach it from the home page button only.
- **Offline caching of the map.** The service worker is not changed. Images get the existing 1-day `Cache-Control` from the file endpoint, PDFs don't.
- **Interactive maps** (pins, clickable areas, links from a session's `venue`), and **a map per language**.
- **Deleting replaced blobs.** No other upload in Baobab does this either (see `api/app/files/api.py`).

## 2. Current state

| Layer | Where | Relevant detail |
| --- | --- | --- |
| Event model | `api/app/events/models.py` `Event` | Has an `image` column (`String(255)`, nullable) holding a URL for event cards. `Event.update(...)` takes every field positionally, and the journal path uses `update_journal_event(...)` in `api/app/events/api.py`. |
| Event admin API | `api/app/events/api.py` `EventAPI` (`/api/v1/event`) | GET is `@auth_required` with **no role check**: any logged-in user can read `marshal(event, event_fields)`. POST needs a site admin, PUT needs `current_user.is_event_admin(event.id)`. Both parse `EventMixin.req_parser` (`api/app/events/mixins.py`, **CRLF line endings**), where optional fields like `image` default to `None`. |
| Event for home page | `api/app/events/api.py` `EventsByKeyAPI` (`/api/v1/event-by-key`) | Returns `event_info(user_id, event, status, language)`, a dict also used by `EventsAPI` for the home page cards. Any logged-in user can call it. |
| Confirmed guest check | `api/app/attendance/repository.py` `is_confirmed_guest(event_id, user_id)` | True for an invited guest, or an accepted offer that is paid or needs no payment. It's the gate for the whole event app. The webapp gets it from `attendanceService.isConfirmedGuest` in `EventHome.js`. |
| Uploads | `api/app/files/api.py` `FileUploadAPI` (`/api/v1/file`) | POST takes multipart `file`, stores a blob named by a uuid hex with the browser's content type, and returns `{file_id}`. It validates nothing except `FILE_SIZE_LIMIT`. GET has no auth. With `disposition=inline` it serves the stored content type inline, so images and PDFs both open in the browser. |
| Storage | `api/app/utils/storage.py` | `get_storage_bucket()`. Tests mock it with `mock.patch('app.files.api.storage.get_storage_bucket')` (`api/app/files/tests.py`). |
| Edit page | `webapp/src/pages/eventConfig/components/EventConfigComponent.js` | Route `/:eventKey/eventConfig` (sidebar "Edit Event Details"), and `/eventConfig` for creating an event. Loads with `eventService.getEvent(id)`, keeps the whole event in `state.updatedEvent`, and sends all of it with `eventService.update` / `create`. The "Support Contact Email" and "Event Image URL" fields sit in a two-column grid just above "Event Key Dates". |
| Upload helpers | `webapp/src/services/file/file.service.js`, `webapp/src/utils/files.js` | `fileService.uploadFile(file)` returns `{fileId, error}`. `getFileURL(fileId, 'inline')` builds the file URL. `webapp/src/pages/organisationSettings/components/ImageField.js` is an image-only Upload/Remove field to copy the look from. |
| Home page | `webapp/src/pages/eventHome/EventHome.js` `EventInfo` | For confirmed guests, a quick links grid of `QuickTile`s (Ticket, Profile, Scan Badge, Programme, Discussion) followed by resource link tiles. `QuickTile` with `external` renders `<a target="_blank" rel="noopener noreferrer">`. |

## 3. Design

### Data model

One nullable column on `event`:

```python
# api/app/events/models.py, Event
venue_map_file_id = db.Column(db.String(64), nullable=True)  # blob name from POST /api/v1/file
```

No new table. The file's type is not stored; the browser gets it from the blob's content type when it opens the file.

### API

**`EventAPI` (`/api/v1/event`)**

- `event_fields` gains `venue_map_file_id`.
- **GET** returns the real value only when `current_user.is_event_admin(event.id)`, and `null` otherwise. `EventAPI.get` has no role check, so without this any logged-in user could find the map.
- **POST and PUT** accept `venue_map_file_id` in the JSON body. It is read from `request.get_json()`, not added to `EventMixin.req_parser`, because the parser can't tell a missing key from `null`:
  - key absent: keep the stored value;
  - `null` or `""`: remove the map;
  - a string: validate it, then store it.

  The field is set on `event` directly after `event.update(...)` / `update_journal_event(...)` (or after the constructor on POST), so the positional `update` signature doesn't change.
- **Validation:** the id must match `^[0-9a-f]{32}$`, and the blob must exist with a content type in `{image/png, image/jpeg, image/webp, image/gif, application/pdf}`. The check does `storage.get_storage_bucket().blob(file_id).reload()` and reads `content_type`, as `FileUploadAPI.get` does. Otherwise PUT/POST returns a new error `EVENT_VENUE_MAP_INVALID_FILE` (400): "The venue map must be a PDF, PNG, JPEG, WebP or GIF file." SVG is rejected because it would be served inline from the API origin, where scripts in it could run.

**`EventsByKeyAPI` (`/api/v1/event-by-key`)**

The response gains `venue_map_file_id`. It holds the value when the user is a confirmed guest (`attendance_repository.is_confirmed_guest(event.id, user_id)`) or an event admin, and `null` otherwise. Add it in `EventsByKeyAPI.get` after calling `event_info(...)`, not inside `event_info`, so the events list (`EventsAPI`) doesn't make an extra guest query per event.

### Permissions

| Role | Sees the button / gets the file id | Sets the map |
| --- | --- | --- |
| Confirmed guest | ✅ | ❌ |
| Event admin / site admin | ✅ id in the API; the button only if also a confirmed guest | ✅ |
| Applicant, reviewer, other logged-in user | ❌ (`null`) | ❌ |

The file itself is fetched through the unauthenticated `GET /api/v1/file`, the same as org logos and discussion attachments. Only the id is gated, so a shared link works but the map can't be found from the event API.

### Frontend UX

**Edit Event Details** (`EventConfigComponent.js`)

- A new **Venue map** field under the "Support Contact Email" / "Event Image URL" row, in a new component `webapp/src/pages/eventConfig/components/VenueMapField.js` (props `value`, `onChange`).
- With no map: an "Upload venue map" button and the hint "PDF or image (PNG, JPEG, WebP, GIF)."
- With a map: a "View current map" link (`getFileURL(value, 'inline')`, new tab), a "Replace" button and a "Remove" button.
- The file input has `accept="application/pdf,image/png,image/jpeg,image/webp,image/gif"`. Other types are rejected on the client with "Only PDF or image files can be uploaded here." and not uploaded. While uploading, the button shows "Uploading…" and is disabled. An upload error is shown under the field.
- `onChange(fileId)` sets `updatedEvent.venue_map_file_id`. Remove sets it to `null`. Nothing is saved until the admin clicks "Update Event" / "Create Event", as for every other field.
- `venue_map_file_id: null` is added to the initial `updatedEvent` state and to `optionalFields`.

**Event home page** (`EventInfo` in `EventHome.js`)

- When `isConfirmedGuest` and `event.venue_map_file_id` are set, add a tile after "Discussion" and before the resource link tiles:

  ```jsx
  <QuickTile to={getFileURL(event.venue_map_file_id, 'inline')} icon="fas fa-map-marked-alt" label={t('Venue map')} external />
  ```

- Otherwise nothing changes.

### i18n, accessibility and edge cases

- New strings in `webapp/public/locales/{en,fr}/translation.json`: "Venue map", "Venue Map" (the field label, matching the title case of nearby labels), "Upload venue map", "View current map", "Replace", "Remove", "Uploading…", "PDF or image (PNG, JPEG, WebP, GIF).", "Only PDF or image files can be uploaded here.", and the error message `EVENT_VENUE_MAP_INVALID_FILE` returns. Reuse any of these that already exist.
- The tile is an `<a>` with a visible label, so screen readers announce it as "Venue map, link".
- **Large files:** capped by `FILE_SIZE_LIMIT`. Nothing is loaded until the guest taps the tile.
- **PDF on a phone:** opens in the browser's viewer (iOS, Chrome on Android) or downloads, depending on the device. That is acceptable for a tap-to-open map.
- **Admin removes the map:** the tile disappears on the guest's next page load. The old blob stays in storage but is no longer referenced.

## 4. Decisions

- **One `venue_map_file_id` column on `event`, set on Edit Event Details** (review answer to open question 1): a single map was asked for, and it needs no new table or admin page.
- **Confirmed guests only** (review answer to open question 2): matches the rest of the event app.
- **A home page button that opens the file in a new tab, no embedding and no sidebar entry** (review): simplest option, and the device's own viewer handles zooming.
- **Accept PDF, PNG, JPEG, WebP and GIF; reject SVG** (review said "image or PDF"): these are the common map formats that are safe to serve inline. Easy to narrow if only PNG and PDF are wanted.
- **The button is a `QuickTile` placed after "Discussion"**: it looks like the other links and stays near the top of a phone screen.
- **Absent key keeps the value, `null` removes it**: any other PUT caller that doesn't know the field can't wipe it by accident, and the map can still be removed.
- **GET `/api/v1/event` hides the id from non-admins, and `/api/v1/event-by-key` shows it only to guests and admins**: both endpoints are open to any logged-in user.
- **Validate the file type on the server**: the upload endpoint checks nothing, and the client's `accept` is only a hint.
- **Open with `disposition=inline`**: images and PDFs then open in the tab instead of downloading.

## 5. Open questions

None. The review answered the three questions in the first draft.

## 6. Implementation plan

### Task 1: `venue_map_file_id` on the event model and API

- **Depends on:** none
- **Files:**
  - `api/app/events/models.py`
  - `api/app/events/api.py`
  - `api/app/utils/errors.py`
  - `api/migrations/versions/<rev>_add_event_venue_map_file_id.py`
  - `api/app/events/tests.py`
- **Change:**
  - Add the nullable `venue_map_file_id` column (`String(64)`) and a migration that adds and drops it. Set `down_revision` to the current `flask db heads`.
  - Add `venue_map_file_id` to `event_fields`. In `EventAPI.get`, return `null` for it unless the user is an event admin.
  - In `EventAPI.post` and `EventAPI.put`, read `venue_map_file_id` from `request.get_json()` with the absent / `null`-or-`""` / string rules in §3 API. Validate a string with a hex regex and the blob content type through `storage.get_storage_bucket()`, and set it on the event before the commit. Don't change `EventMixin` (it has CRLF line endings) or the `Event.update` signature.
  - Add `EVENT_VENUE_MAP_INVALID_FILE` (400) to `errors.py`.
  - In `EventsByKeyAPI.get`, add `venue_map_file_id` to the response for a confirmed guest or event admin, and `null` otherwise.
- **Acceptance criteria:**
  - An event admin's PUT with a valid PDF or PNG blob id stores it. GET `/api/v1/event` then returns it to that admin and `null` to a non-admin.
  - A PUT without the key keeps the stored value. A PUT with `null` or `""` clears it.
  - A PUT with a non-hex id, a missing blob, or an `image/svg+xml` or `text/html` blob returns 400 `EVENT_VENUE_MAP_INVALID_FILE` and leaves the stored value unchanged.
  - A non-admin's PUT still returns 403.
  - POST (site admin) accepts the field with the same validation.
  - `/api/v1/event-by-key` returns the id to a confirmed guest (invited guest) and to an event admin, and `null` to an applicant without an accepted offer.
  - Existing event API tests still pass, and `flask db upgrade` applies the migration on the dev DB.
- **Tests:** one per acceptance criterion in `api/app/events/tests.py`. Mock the bucket with `mock.patch('app.events.api.storage.get_storage_bucket')` (or wherever the module imports `storage` from), returning a blob whose `content_type` the test sets and whose `reload()` raises `google.cloud.exceptions.NotFound` for the missing-blob case. Capture ids in `setUp` before the first request (see CLAUDE.md on `DetachedInstanceError`).

### Task 2: Venue map field on Edit Event Details

- **Depends on:** Task 1
- **Files:**
  - `webapp/src/pages/eventConfig/components/VenueMapField.js` (new)
  - `webapp/src/pages/eventConfig/components/EventConfigComponent.js`
  - `webapp/public/locales/{en,fr}/translation.json`
- **Change:** build `VenueMapField` and place it in the form as in §3 Frontend UX (Edit Event Details). Use `fileService.uploadFile` and `getFileURL`, styled like `ImageField`.
- **Acceptance criteria:**
  - An event admin can upload a PDF or PNG, save, reload the page and see "View current map", which opens the file in a new tab.
  - "Replace" uploads a new file, and the link changes to it after saving.
  - "Remove" then "Update Event" clears the map, and the field shows "Upload venue map" after a reload.
  - Picking a `.txt` or `.svg` file shows "Only PDF or image files can be uploaded here." and doesn't upload.
  - Editing other fields without touching the map keeps the map.
  - `pnpm run build` passes.
- **Verification:** scenarios 1, 4 and 5.

### Task 3: Venue map button on the event home page

- **Depends on:** Task 1
- **Files:**
  - `webapp/src/pages/eventHome/EventHome.js`
  - `webapp/public/locales/{en,fr}/translation.json`
- **Change:** add the "Venue map" `QuickTile` as in §3 Frontend UX (Event home page).
- **Acceptance criteria:**
  - A confirmed guest sees the tile after "Discussion" when the event has a map, and it opens the file in a new tab.
  - There is no tile when the event has no map, and none for a user who is not a confirmed guest.
  - The label follows the UI language.
  - The grid has no horizontal overflow at 375px width.
  - `pnpm run build` passes.
- **Verification:** scenarios 2, 3, 6 and 7.

## 7. Verification scenarios

Data: the seed has no venue map. Scenario 1 uploads one. The verifier generates a small PNG (for example with Pillow) and a one-page PDF with a visible "Venue map" label.

| # | Role | Start at | Steps | Expected |
| --- | --- | --- | --- | --- |
| 1 | `event-admin` | `/agent-test/eventConfig` | Upload the PNG as the venue map, click "Update Event", go back to Edit Event Details. | "View current map" is shown and opens the PNG in a new tab. |
| 2 | `guest` | `/agent-test` | Look at the quick links, tap "Venue map". | The tile is after "Discussion". A new tab opens showing the PNG. |
| 3 | `guest` | `/agent-test` (375px viewport) | Load the page. | The tile fits the two-column grid, with no horizontal scroll. |
| 4 | `event-admin` | `/agent-test/eventConfig` | Click "Replace", upload the PDF, click "Update Event". As `guest`, tap "Venue map". | The new tab shows the PDF (or the browser's PDF viewer). |
| 5 | `event-admin` | `/agent-test/eventConfig` | Try to upload a `.svg` file. | "Only PDF or image files can be uploaded here." and the stored map is unchanged. |
| 6 | `applicant` | `/agent-test` | Load the event home page. | No "Venue map" tile; the `EventStatus` card shows as before. |
| 7 | `event-admin` | `/agent-test/eventConfig` | Click "Remove", then "Update Event". As `guest`, reload `/agent-test`. | No "Venue map" tile. |

None of these depend on email, Google Docs or Stripe. Server-side type rejection and the API permission rules are covered by the Task 1 pytest tests.

## 8. Migration and rollout

- One additive migration adds the nullable `event.venue_map_file_id`. No backfill. Events without a map look the same as today.
- Older webapp builds that don't send the field don't clear it, because an absent key keeps the stored value.
