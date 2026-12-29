# Travel booking for grant recipients — Design Doc

2026-12-01 · Drafted by Claude for #1463

## 1. Summary

Events that award travel grants get a **Travel** workspace. A new event role, **Travel Admin**, can see every travel-grant recipient in one list. For each recipient they can see the person's travel details, update the booking status (*Not started*, *Being booked*, *Waiting on information*, *Booked*), record booking details, keep internal notes, read the emails the event has sent the person and send new ones, and upload the final ticket. Recipients see their booking status and can download their ticket from a **My Travel** page.

**Goals**

- Grant tags that cover travel are marked as such, so "has a travel grant" is a fact in the data and not a guess based on the tag's name.
- Anyone with an accepted travel grant, either through an offer or as an invited guest, appears in the travel list automatically. Nobody has to add them by hand.
- Event admins can give someone a `travel-admin` role that grants access to the travel workspace and nothing else.
- For each recipient, a travel admin can:
  - track the booking status;
  - record booking details;
  - add internal notes;
  - read the person's registration answers and email history;
  - email the person;
  - upload, replace and remove travel documents.
- A recipient can see their status and booking details and download the documents shared with them, and nobody else can.

**Non-goals**

- **Booking flights from Baobab** (fare search, airline or agency integrations). Travel admins book elsewhere and record the result here.
- **Accommodation or visa tracking.** The model is about travel. Accommodation grants could reuse the same machinery later, but that is not designed here.
- **Budget reporting and reimbursements.** Booking cost is recorded (see Data model) but no reports are built on it.
- **Two-way in-app messaging.** Recipients reply by email (see open question 2).
- **Changing how invitation letters detect travel.** `invitationletter/api.py` still matches tag names (`'Travel'`, `'Transport'`). It could use the new flag later; see "Noticed, not changed".

## 2. Current state

| Layer | Where | Relevant detail |
| --- | --- | --- |
| Grant tags | `api/app/tags/models.py` | `Tag(event_id, tag_type, active)` with `TagType.GRANT`, plus names and descriptions in `TagTranslation`. Nothing marks a grant as being for travel. |
| Offer grants | `api/app/offer/models.py` `OfferTag` | `offer_id`, `tag_id`, `accepted` (nullable bool). Admins attach `grant_tags` when creating or editing an offer (`OfferAPI.post`, `OfferAdminAPI.put`). The candidate accepts or declines each grant in `OfferAPI.put`, which sets `offer.candidate_response` and each `OfferTag.accepted`. |
| Guest grants | `api/app/invitedGuest/models.py` `InvitedGuestTag` | `invited_guest_id`, `tag_id`, with no accepted flag. `InvitedGuestComponent.js` lets admins assign `REGISTRATION` and `GRANT` tags to guests. |
| Travel detection today | `api/app/invitationletter/api.py` ~L144-151 | Collects the English names of accepted offer tags (or all guest tags) and checks for `'Travel'`/`'Transport'`. This is the only place that knows about "travel". |
| Event flag | `api/app/events/models.py` L58 | `Event.travel_grant` (bool, "Awards Travel Grants" in `EventConfigComponent.js`). Returned in the event payload. |
| Travel request | `api/app/offer/api.py` `offer_info` | `requested_travel`/`requested_accommodation` come from the application answer with key `travel_grant`. |
| Roles | `api/app/events/models.py` `EventRole` | `role` is a free `String(50)`, with no enum. The checks are in `AppUser` (`api/app/users/models.py` L97-145). `_has_admin_role` lets site admins through. Each specialised role also accepts event admins (`is_programme_editor`, `is_comms_officer`, `is_form_response_viewer`). |
| Role UI | `webapp/src/pages/eventRoleAdmin/components/EventRoleAdminComponent.js` L134-143 | A hard-coded `<option>` list of role strings. |
| Role helpers (FE) | `webapp/src/utils/user.js` | `isProgrammeEditor` and similar functions mirror the backend helpers over `user.roles`. |
| Sidebar | `webapp/src/components/EventNav.js` | One `SidebarSection` per role, e.g. "Programme" for `isProgrammeEditor`. The attendee "Registration" section holds Invitation Letter, Indemnity Form and My Documents. Routes are in `webapp/src/pages/eventHome/EventHome.js`. |
| Path decorators | `api/app/documents/mixins.py` | `event_admin_required_from_path` is for `/events/<int:event_id>/...` routes. |
| File storage | `api/app/utils/storage.py`, `api/app/files/api.py` | `get_storage_bucket()`. `POST/GET /api/v1/file` has **no auth**, so anyone with the uuid can download. `GeneratedDocumentDownloadAPI` (`documents/api.py` ~L1318) is the pattern for a permission-checked download: blob name on a row, owner or admin check, then `send_file`. |
| Email history | `api/app/outbox/history.py` | `GET /api/v1/events/<event_id>/users/<user_id>/emails[/<message_id>]` and `POST .../resend` return per-user, per-event `OutboxMessage` history and hide bodies of sensitive emails. They require an event admin. **No frontend uses them yet.** |
| Ad-hoc email | `api/app/users/api.py` `EmailerAPI`, `email_template/registry.py` | The `admin-message` email type (`{'message': {subject, body}}`) wraps a one-off organiser message. `queue_email(..., source=(type, id))` sets `reply_to = event.email_from`. |
| Admin notes | `api/app/users/models.py` `UserComment` | Free-text admin comments on a user per event. The POST has no permission check and the GET requires an event admin. |
| Registration answers | Legacy: `Registration`/`RegistrationAnswer`, `GuestRegistrationAnswer` (`api/app/registration`, `api/app/invitedGuest`). New forms: `app/forms/system.py` `get_registration_form`, `get_submitted_response`. | Both systems can show a section only to grant holders: legacy `RegistrationSection.show_for_tag_id`, new `FormSection.tag_expression`. So travel-specific questions (departure city, passport name and so on) can already be asked only of travel recipients. |
| Recipient documents | `webapp/src/pages/documents/MyDocuments.js` | Lists self-service generated documents only. Nothing lets an admin give a user an arbitrary file. |
| Seed | `api/app/utils/seed_agent.py` | Accounts `admin`, `user`, `event-admin`, `reviewer`, `applicant`, `guest`. There are no grant tags and no offers. |

## 3. Design

### Who is a travel-grant recipient

A user is a recipient for event E when either of these holds:

1. **Offer:** they have an `Offer` for E with `candidate_response = True`, and an `OfferTag` on it with `accepted = True` whose tag is an active `GRANT` tag with `is_travel_grant = True`.
2. **Invited guest:** they have an `InvitedGuest` for E with an `InvitedGuestTag` whose tag is an active `GRANT` tag with `is_travel_grant = True`.

This is computed on read, in `api/app/travel/recipients.py`, so new acceptances appear without any sync job. A `travel_booking` row is created the first time a travel admin saves anything for the person. Until then the person is listed with status `not_started`.

A person can stop qualifying after a booking exists: they decline, the tag is removed, or their offer is reset. They then **stay in the list** with `eligible: false` and a "No longer has a travel grant" badge. A ticket may already have been bought, and hiding the record would lose that history. Rows with no booking simply drop out.

### Data model

New module `api/app/travel/` (`models.py`, `api.py`, `recipients.py`, `repository.py`, `tests/`).

```python
# api/app/tags/models.py — Tag
is_travel_grant = db.Column(db.Boolean(), nullable=False, default=False, server_default=db.false())
```

```python
# api/app/travel/models.py
class TravelBookingStatus:
    NOT_STARTED = 'not_started'
    BEING_BOOKED = 'being_booked'
    WAITING_ON_INFORMATION = 'waiting_on_information'
    BOOKED = 'booked'
    ALL = (NOT_STARTED, BEING_BOOKED, WAITING_ON_INFORMATION, BOOKED)


class TravelBooking(db.Model):
    __tablename__ = 'travel_booking'
    __table_args__ = (db.UniqueConstraint('event_id', 'user_id', name='uq_travel_booking_event_user'),)

    id = db.Column(db.Integer(), primary_key=True)
    event_id = db.Column(db.Integer(), db.ForeignKey('event.id'), nullable=False)
    user_id = db.Column(db.Integer(), db.ForeignKey('app_user.id'), nullable=False)
    status = db.Column(db.String(32), nullable=False, default='not_started')
    booking_reference = db.Column(db.String(100), nullable=True)
    itinerary = db.Column(db.Text(), nullable=True)          # markdown, shown to the recipient
    cost = db.Column(db.Numeric(12, 2), nullable=True)       # admin-only
    iso_currency_code = db.Column(db.String(3), nullable=True)
    created_at = db.Column(db.DateTime(), nullable=False)
    updated_at = db.Column(db.DateTime(), nullable=False)
    updated_by_user_id = db.Column(db.Integer(), db.ForeignKey('app_user.id'), nullable=True)
    status_changed_at = db.Column(db.DateTime(), nullable=True)


class TravelNote(db.Model):                                   # internal; never shown to the recipient
    __tablename__ = 'travel_note'
    id = db.Column(db.Integer(), primary_key=True)
    travel_booking_id = db.Column(db.Integer(), db.ForeignKey('travel_booking.id'), nullable=False)
    author_user_id = db.Column(db.Integer(), db.ForeignKey('app_user.id'), nullable=False)
    body = db.Column(db.Text(), nullable=False)               # ≤ 5000 chars, plain text
    created_at = db.Column(db.DateTime(), nullable=False)


class TravelDocument(db.Model):
    __tablename__ = 'travel_document'
    id = db.Column(db.Integer(), primary_key=True)
    travel_booking_id = db.Column(db.Integer(), db.ForeignKey('travel_booking.id'), nullable=False)
    label = db.Column(db.String(100), nullable=False)         # e.g. "E-ticket", "Receipt"
    filename = db.Column(db.String(255), nullable=False)      # original name, used on download
    content_type = db.Column(db.String(100), nullable=False)
    storage_blob_name = db.Column(db.String(255), nullable=False)  # travel/<event_id>/<uuid4 hex>
    visible_to_recipient = db.Column(db.Boolean(), nullable=False, default=True)
    uploaded_by_user_id = db.Column(db.Integer(), db.ForeignKey('app_user.id'), nullable=False)
    uploaded_at = db.Column(db.DateTime(), nullable=False)
```

`itinerary` is free text for now. Whether to use structured flight legs instead is open question 3.

Notes are append-only: they can be added and deleted, but not edited. That keeps a trustworthy history without an edit-audit table.

### Permissions

```python
# api/app/users/models.py
def is_travel_admin(self, event_id):
    return self._has_admin_role(event_id, 'travel-admin') or self.is_event_admin(event_id)
```

This nests the same way as the other specialised roles: event admins and site admins are travel admins too. The role gives no other access. A travel admin can't see offers, responses or the tag config.

A new decorator, `travel_admin_required_from_path`, goes in `api/app/travel/api.py`. It is modelled on `event_admin_required_from_path` but calls `is_travel_admin`, and it returns 401 without a token and 403 for the wrong role.

Every per-person endpoint (`/travel/bookings/<user_id>/...`) also checks that `user_id` is a current recipient **or** already has a `travel_booking` for the event. Otherwise it returns `404 TRAVEL_RECIPIENT_NOT_FOUND`, so the role can't be used to read arbitrary users.

**Email history.** `UserEmailHistoryAPI` and `UserEmailDetailAPI` accept a travel admin when `user_id` passes the recipient check above. `UserEmailResendAPI` stays event-admin only. A travel admin sees all of the person's event emails, not only travel ones, because filtering by "travel-related" has no reliable signal, and the context helps when booking. Sensitive bodies stay hidden, as they are today.

**Recipient endpoints** use `auth_required` and only ever read the caller's own booking. A document is downloadable by its recipient only when `visible_to_recipient` is true. Travel admins can download any document for their event.

### API

All routes go in `api/app/routes.py`. Error constants go in `api/app/utils/errors.py`.

**Travel admin**

| Method & path | Purpose |
| --- | --- |
| `GET /api/v1/events/<event_id>/travel/bookings` | List recipients. Query: `status` (one of `ALL`), `search` (name or email substring). |
| `GET /api/v1/events/<event_id>/travel/bookings/<user_id>` | One recipient's full record. |
| `PUT /api/v1/events/<event_id>/travel/bookings/<user_id>` | Partial update of booking fields. Creates the booking row if it is missing. |
| `POST /api/v1/events/<event_id>/travel/bookings/<user_id>/notes` | `{body}` → the new note. Creates the booking row if it is missing. |
| `DELETE /api/v1/events/<event_id>/travel/notes/<note_id>` | Delete a note. Allowed for the note's author or an event admin. |
| `POST /api/v1/events/<event_id>/travel/bookings/<user_id>/documents` | Multipart `file`, `label`, `visible_to_recipient` (default true), `notify` (default false). Creates the booking row if it is missing. |
| `DELETE /api/v1/events/<event_id>/travel/documents/<document_id>` | Delete the row and the blob. |
| `POST /api/v1/events/<event_id>/travel/bookings/<user_id>/message` | `{subject, body}`: queues an `admin-message` email with `source=('travel_booking', booking.id)`. Creates the booking row if it is missing. |
| `GET /api/v1/travel/documents/<document_id>/download` | Download for a travel admin of the document's event, or for the recipient when `visible_to_recipient` is true. |

List response:

```json
{
  "counts": {"not_started": 12, "being_booked": 4, "waiting_on_information": 2, "booked": 9},
  "recipients": [
    {
      "user_id": 42, "firstname": "Ada", "lastname": "Obi", "email": "ada@…",
      "source": "offer",                       // or "guest"
      "grant_names": ["Travel grant"],         // travel grant tags, in the admin's language
      "eligible": true,
      "status": "being_booked",                // "not_started" when there is no booking row
      "booking_reference": "XK3P9Q",
      "has_ticket": false,                     // any document with visible_to_recipient
      "note_count": 2,
      "updated_at": "2026-11-30T10:12:00Z"     // null when there is no booking row
    }
  ]
}
```

The list is sorted by status in the order of `TravelBookingStatus.ALL`, then by last name. `counts` covers every recipient and ignores the `status`/`search` filters, so the filter chips can show totals. With hundreds of recipients, the list is built from three queries (offer recipients, guest recipients, bookings with note and document counts) and joined in Python, not per row.

Detail response:

```json
{
  "user": {"user_id": 42, "title": "Dr", "firstname": "Ada", "lastname": "Obi", "email": "ada@…"},
  "source": "offer", "grant_names": ["Travel grant"], "eligible": true,
  "booking": {
    "id": 7, "status": "being_booked", "booking_reference": "XK3P9Q",
    "itinerary": "**Out:** LOS → KGL, 2 Aug, RW 401 …",
    "cost": "612.40", "iso_currency_code": "USD",
    "updated_at": "…", "updated_by": "Claude Admin", "status_changed_at": "…"
  },                                           // null when there is no booking row
  "notes": [{"id": 3, "body": "Passport expires in Oct", "author": "…", "author_user_id": 5, "created_at": "…"}],
  "documents": [{"id": 9, "label": "E-ticket", "filename": "ticket.pdf", "visible_to_recipient": true, "uploaded_at": "…", "uploaded_by": "…"}],
  "registration_answers": [{"section": "Travel", "question": "Departure city", "answer": "Lagos"}]
}
```

`registration_answers` comes from a helper, `registration_answers_for(event, user_id)`, in `api/app/travel/recipients.py`. It returns the person's submitted registration answers in form order, with question headlines in the admin's language and option values mapped to their labels:

- **New forms** (`event.uses_new_forms`): `form_system.get_registration_form(event)` with `get_submitted_response(form, user_id)`, active answers only.
- **Legacy, offer route:** the `Registration` for the offer and its `RegistrationAnswer`s.
- **Legacy, guest route:** the `GuestRegistration` for the event's registration form and its `GuestRegistrationAnswer`s.

It returns an empty list when the person hasn't registered. File-upload answers are shown as their file name only.

PUT body (every key optional, `null` clears a nullable field):

| Field | Validation |
| --- | --- |
| `status` | one of `TravelBookingStatus.ALL`. A change sets `status_changed_at`. |
| `booking_reference` | ≤ 100 chars |
| `itinerary` | ≤ 10 000 chars |
| `cost` | decimal ≥ 0, 2 dp |
| `iso_currency_code` | 3 uppercase letters, required when `cost` is set. Defaults to the organisation's `iso_currency_code` in the UI. |

Document upload:

- At most `FILE_SIZE_LIMIT`.
- Allowed content types: `application/pdf`, `image/png`, `image/jpeg`. Anything else returns `400 TRAVEL_DOCUMENT_TYPE_NOT_ALLOWED`.
- Stored with `storage.get_storage_bucket().blob(f"travel/{event_id}/{uuid4().hex}")`, not through `/api/v1/file`, so a ticket can't be fetched without the permission check.
- When `notify` is true and the document is visible, it queues the new `travel-document-available` email (below).

**Recipient**

| Method & path | Purpose |
| --- | --- |
| `GET /api/v1/events/<event_id>/travel/mine` | `{is_recipient, status, booking_reference, itinerary, documents: [visible only]}`. `is_recipient` is false, and the other fields are null or empty, when the caller is neither a current recipient nor has a booking. Never includes notes or cost. |

The status shown to the recipient is the same value as the admin's. "Waiting on information" tells them to check their email.

**Tag API.** `TagAPI.post`/`put` (`api/app/tags/api.py`) accept an optional `is_travel_grant` bool. `_serialize_tag` and `_serialize_tag_detail` return it. Setting it on a tag whose `tag_type` isn't `GRANT` returns `400 TAG_TRAVEL_FLAG_REQUIRES_GRANT`. Changing a tag's type away from `GRANT` clears the flag.

### Emails

New email type in `api/app/email_template/registry.py`, group `Group.REGISTRATION`, scope `Scope.EVENT`:

```python
EmailType('travel-document-available',
          _t('Travel document available', 'Document de voyage disponible'),
          _t('Sent when a travel admin shares a travel document, such as a ticket, with a grant recipient.',
             "Envoyé lorsqu'un administrateur des voyages partage un document de voyage, comme un billet, avec un bénéficiaire de bourse."),
          Group.REGISTRATION, Scope.EVENT, {'travel_document': v.TravelDocumentView})
```

`TravelDocumentView` exposes `label` and `link` (`<system_url>/<event_key>/travel`). Default templates go in `defaults/travel-document-available.{en,fr}.md`. The ticket is **not** attached. The email links to My Travel, so the file stays behind authentication.

Messages from the travel page reuse `admin-message`. Replies go to `event.email_from` like every other event email (`_message_dict` sets `reply_to`).

### Frontend UX

**Roles.** Add `<option value="travel-admin">{t("Travel Admin")}</option>` to `EventRoleAdminComponent.js`, and `isTravelAdmin(user, event)` to `webapp/src/utils/user.js`, shaped like `isProgrammeEditor`.

**Tag config.** In `TagConfigComponent.js`, when `tag_type === "GRANT"`, show a checkbox: "This grant covers travel (recipients appear in the Travel list)". It is sent as `is_travel_grant`.

**Sidebar** (`EventNav.js`):

- A "Travel" section with a "Travel Bookings" link (`/:eventKey/travelAdmin`), shown when `isTravelAdmin && event.travel_grant`.
- A "My Travel" link (`/:eventKey/travel`) in the attendee "Registration" section, shown when `event.travel_grant`. The page itself handles non-recipients.

**Travel Bookings list**: `webapp/src/pages/travelAdmin/TravelAdmin.js`, route `travelAdmin` in `EventHome.js`.

- Status filter chips with counts (All / Not started / Being booked / Waiting on information / Booked) and a search box.
- A table with columns Name, Email, Source (Offer or Invited guest), Status badge, Booking ref, Ticket ✓, Notes count and Last updated.
- A "No longer has a travel grant" badge on ineligible rows.
- Clicking a row opens the detail page.
- An empty state explains that recipients appear once a grant tag is marked as travel and the grant is accepted.

**Booking detail**: `webapp/src/pages/travelAdmin/TravelBookingDetail.js`, route `travelAdmin/:userId`. A header shows the name, email, source, grant names, eligibility and a status `<select>` that saves on change. Below it, cards:

1. **Booking**: booking reference, itinerary (`MarkdownEditor`), cost and currency, with a Save button. "Last updated by X on date" sits underneath.
2. **Travel details**: the read-only `registration_answers` grouped by section, or "Not registered yet".
3. **Documents**: an upload control (label, file, "Visible to recipient" and "Email the recipient" checkboxes), and a list with download, visibility badge and delete (with confirm).
4. **Notes**: newest first, with author and time, an add box, and delete on your own notes (event admins can delete any).
5. **Emails**:
   - The history from `GET /events/<id>/users/<user_id>/emails`: date, subject, status and template name.
   - Expanding a row loads the detail and renders `body_html` in `<iframe sandbox="" srcDoc=…>`, as `history.py` requires.
   - A "Send email" button opens a modal with subject and body (markdown). After sending, the history refreshes.

**My Travel**: `webapp/src/pages/travel/MyTravel.js`, route `travel`.

- **Non-recipients** see "You don't have a travel grant for this event."
- **Recipients** see:
  - a status card with a short explanation per status;
  - the booking reference and the itinerary (`MarkdownRenderer`);
  - a document list with download buttons.

**Services.**

- New `webapp/src/services/travel/travel.service.js`, which follows `documents.service.js` for authenticated blob downloads.
- Add `getUserEmails`, `getUserEmail` to a new `webapp/src/services/emailHistory/emailHistory.service.js`.

### i18n, accessibility and edge cases

- All strings use `t()` with English-sentence keys in `webapp/public/locales/{en,fr}/translation.json`. Status labels are translated on the frontend from the status value.
- The status select and the upload checkboxes have labels. Status badges show text as well as colour.
- **Someone with both an offer and a guest record**: they are listed once, with `source` = `offer`.
- **Inactive travel tag**: it doesn't qualify anyone. Bookings that already exist are still listed as ineligible.
- **Deleting a document** deletes the blob too. If the blob delete fails, the error is logged and the row is still deleted.
- **Re-uploading a ticket**: upload the new one and delete the old one. There is no versioning.
- **Event without `travel_grant`**: the travel endpoints still work (an admin may enable it later), but the nav links are hidden.

## 4. Decisions

- **The travel flag lives on the grant tag (`Tag.is_travel_grant`)**: grants keep using the existing offer and guest acceptance flow, and an event can have several travel grants (full, partial). Detecting travel from the tag name, as invitation letters do, breaks on renames and translations. A new `TagType` would take travel grants out of the offer accept/decline flow.
- **Recipients are computed, booking rows are created lazily**: no sync job and no stale list, and an accepted grant shows up immediately.
- **Only accepted grants on accepted offers count; payment status is ignored**: grant recipients are often exempt from fees, and booking shouldn't wait on an invoice.
- **Invited guests with a travel grant tag are included**: speakers and other guests are the most common flight bookings, and their tags already exist (`InvitedGuestTag`).
- **Ineligible people with an existing booking stay listed, flagged**: a ticket may already exist, and silently hiding it loses that.
- **Fixed four-value status, not configurable tags**: the issue names exactly these steps, and a fixed set gives filters, counts and recipient-facing labels. More values can be added in code.
- **A new `travel-admin` role that nests under event admin**: it matches `programme-editor` and `comms-officer`, and keeps travel staff away from applications, reviews and offers.
- **Dedicated `TravelNote` rather than `UserComment`**: `UserComment` is readable only by event admins and writable by anyone. Travel notes need travel-admin access and must never leak to the recipient.
- **Notes are append-only (no edit)**: the history stays trustworthy without an audit table.
- **Tickets are stored under `travel/<event_id>/` with a permission-checked download, not via `/api/v1/file`**: `/api/v1/file` is unauthenticated, and tickets carry personal data.
- **Ticket emails link to My Travel instead of attaching the file**: the file stays behind login, and the email never holds a stale copy after a re-upload.
- **Travel admins can read all of the person's event emails but not resend them**: they need the context to book, but resending (for example, an outcome email) isn't their job.
- **Recipients see the same status values as admins, but never notes or cost**: notes are internal and cost is budget data.
- **Allowed document types are PDF, PNG and JPEG**: these cover e-tickets and screenshots, and the list blocks executable uploads.
- **Pages are named "Travel Bookings" (admin) and "My Travel" (recipient)** at `/:eventKey/travelAdmin` and `/:eventKey/travel`, following the existing `offerAdmin`/`offer` naming.

## 5. Open questions

All three were answered **A** by the maintainer on the design PR (#1466):

1. No automatic email on status changes; the admin notifies via "Email the recipient" on document upload or by sending a message.
2. Correspondence uses the existing email history plus one-off `admin-message` emails, sent to the address the attendee is registered with (`AppUser.email`). Replies arrive at the event's email address.
3. Booking details are a reference, a free-text markdown itinerary, and cost with currency.

The original questions are kept below for context.

1. **Should status changes email the recipient automatically?** Marking a booking *Booked* (or *Waiting on information*) could email the recipient. As designed, only uploading a document with "Email the recipient" ticked, or sending a message, emails them.
   - A: No automatic email on status changes. The admin decides when to notify, through document upload or a message.
   - B: Automatically email the recipient on every status change, with a new `travel-status-changed` email type.
   - Recommendation: **A**. Status changes are frequent and internal ("being booked"), and automatic emails for each would be noise. The explicit notify on ticket upload covers the moment that matters.

2. **How should correspondence work?** The issue asks for "correspondence" on each record.
   - A: Show the person's event email history (the existing outbox API, which gets its first UI here) and let travel admins send one-off emails from the page. Replies arrive by email at the event's address and don't appear in Baobab.
   - B: Build a two-way in-app thread per booking that the recipient can reply to from My Travel, with email notifications, a new message model, and read state.
   - Recommendation: **A**. It reuses the outbox, `admin-message` and the per-user history API, and adds no new messaging system. B is a feature of its own, and could later build on the discussion module.

3. **How structured should the booking details be?**
   - A: Booking reference, a free-text markdown itinerary, and cost with currency, as designed above.
   - B: Structured flight legs (`travel_leg`: direction, from and to airport, depart and arrive times, airline, flight number) in addition to the reference and cost. This enables arrival-time lists for airport pickups and CSV export, but means more UI and validation.
   - Recommendation: **A** for this iteration. Agents send itineraries in very different shapes, and A is quick to record. If maintainers want airport pickup lists, B can be added as a follow-up table without changing anything here.

## 6. Implementation plan

### Task 1: Schema, models and the travel-admin role

- **Depends on:** none
- **Files:** `api/app/tags/models.py`, `api/app/travel/__init__.py` (new), `api/app/travel/models.py` (new), `api/app/users/models.py`, `api/migrations/versions/<rev>_add_travel_booking.py` (new), `api/app/travel/tests/__init__.py`, `api/app/travel/tests/test_models.py` (new)
- **Change:**
  - Add `Tag.is_travel_grant` (non-null, default false, `server_default=sa.false()`).
  - Add the `TravelBookingStatus`, `TravelBooking`, `TravelNote` and `TravelDocument` models exactly as in section 3 under "Data model". Give them relationships (`TravelBooking.notes` and `TravelBooking.documents`, ordered by `created_at` and `uploaded_at`, and `user`/`event`).
  - Import the module in `api/app/__init__.py` (or wherever other models are imported) so `db.create_all()` sees it.
  - Add `AppUser.is_travel_admin(event_id)`.
  - Write one migration with all of it. `down_revision` is the output of `flask db heads`. Copy the file format from a recent file in `api/migrations/versions/`.
- **Acceptance criteria:**
  - `flask db upgrade`, `flask db downgrade -1` and `flask db upgrade` succeed against the dev DB.
  - The existing `tag` rows have `is_travel_grant = false`.
  - `is_travel_admin` is true for a `travel-admin` role holder, an event admin and a site admin. It is false for a `registration-admin` and for a `travel-admin` of another event.
- **Tests:** `is_travel_admin` cases above. A unique constraint violation on a second booking for the same event and user.

### Task 2: Travel flag in the tag API

- **Depends on:** Task 1
- **Files:** `api/app/tags/api.py`, `api/app/tags/tests.py`, `api/app/utils/errors.py`
- **Change:**
  - `TagAPI.post` and `put` accept an optional `is_travel_grant` (bool, default false on post; on put, a missing key leaves the value unchanged).
  - Reject `true` unless `tag_type` is `GRANT` with `TAG_TRAVEL_FLAG_REQUIRES_GRANT` (400).
  - A put that changes the type away from `GRANT` sets the flag to false.
  - `_serialize_tag` and `_serialize_tag_detail` include `is_travel_grant`.
- **Acceptance criteria:**
  - A GRANT tag can be created and updated with the flag, and GET returns it.
  - Setting the flag on a RESPONSE tag returns 400.
  - Changing a flagged tag to REGISTRATION clears the flag.
- **Tests:** the three criteria, plus a put without `is_travel_grant` that keeps the stored value.

### Task 3: Recipient computation and the booking list and detail API

- **Depends on:** Task 2
- **Files:** `api/app/travel/recipients.py`, `api/app/travel/repository.py`, `api/app/travel/api.py` (new), `api/app/routes.py`, `api/app/utils/errors.py`, `api/app/travel/tests/test_api.py` (new)
- **Change:**
  - Implement the recipient rule from section 3 under "Who is a travel-grant recipient": offers with `candidate_response` true and an accepted, active, `is_travel_grant` GRANT tag, plus invited guests with such a tag. A user with both is listed once with `source='offer'`. Bookings for people who no longer qualify are included with `eligible: false`.
  - Add the `travel_admin_required_from_path` decorator, the recipient-or-booking guard (`404 TRAVEL_RECIPIENT_NOT_FOUND`), and:
    - `GET /events/<event_id>/travel/bookings` (with `status` and `search`, and `counts`);
    - `GET /events/<event_id>/travel/bookings/<user_id>`, with `registration_answers` as `[]` for now, filled in by Task 4;
    - `PUT` on the same path, with the validation table from section 3, upserting the row and setting `updated_*` and `status_changed_at`.
  - The response shapes are in section 3 under "API". The list must not issue queries per recipient.
- **Acceptance criteria:**
  - An accepted offer with an accepted travel tag is listed as `not_started`.
  - A declined grant (`accepted=False`), a pending offer, an inactive tag, or a GRANT tag without the flag is not listed.
  - A guest with a travel tag is listed with `source='guest'`.
  - After a PUT to `booked`, the list shows `booked` and `counts.booked == 1`.
  - After the grant is removed, the booked person still shows with `eligible: false`.
  - A PUT with a bad status, a negative cost, or a cost without a currency returns 400.
  - A plain user gets 403, a travel-admin of another event gets 403, and no token gets 401.
  - A travel admin requesting a non-recipient's `user_id` gets 404.
- **Tests:** one per criterion. Use `add_offer(tags=...)`, `add_invited_guest(tags=...)` and `add_tag(tag_type='GRANT')`, then set `is_travel_grant` and `OfferTag.accepted` directly. Capture ids in `setUp` (see "Avoiding DetachedInstanceError" in `.claude/CLAUDE.md`).

### Task 4: Registration answers in the booking detail

- **Depends on:** Task 3
- **Files:** `api/app/travel/recipients.py`, `api/app/travel/api.py`, `api/app/travel/tests/test_registration_answers.py` (new)
- **Change:**
  - Implement `registration_answers_for(event, user_id, language)` (the language is the caller's, from `g.current_user`/request; section 3 omits it), returning `[{section, question, answer}]` in form order:
    - new forms (`form_system.get_registration_form`, `get_submitted_response`, active answers);
    - legacy offer registrations (`Registration` via the offer, `RegistrationAnswer`);
    - legacy guest registrations (`GuestRegistration` for the event's `RegistrationForm`, `GuestRegistrationAnswer`).
  - Map choice values to option labels where the question has options.
  - Use it in the detail endpoint.
- **Acceptance criteria:**
  - For each of the three cases, the detail returns the submitted answers with question headlines, in order.
  - A person who hasn't registered gets `[]`.
  - A new-forms draft (not submitted) response is ignored.
- **Tests:** the three systems, plus the unregistered and draft cases.

### Task 5: Notes API

- **Depends on:** Task 3
- **Files:** `api/app/travel/api.py`, `api/app/routes.py`, `api/app/travel/tests/test_notes.py` (new)
- **Change:**
  - Add `POST /events/<event_id>/travel/bookings/<user_id>/notes`. The body is 1 to 5000 chars after trimming. It creates the booking row if missing and returns the note.
  - Add `DELETE /events/<event_id>/travel/notes/<note_id>`, allowed for the author or an event admin. The note must belong to a booking of that event.
  - The detail endpoint returns the notes newest first.
- **Acceptance criteria:**
  - Adding a note to a recipient with no booking creates a `not_started` booking.
  - An empty body returns 400.
  - A travel admin can delete their own note but gets 403 on another travel admin's note, which an event admin can delete.
  - A note id from another event returns 404.
- **Tests:** the criteria above, plus the role checks (plain user 403).

### Task 6: Travel documents (tickets)

- **Depends on:** Task 3
- **Files:** `api/app/travel/api.py`, `api/app/routes.py`, `api/app/utils/errors.py`, `api/app/email_template/registry.py`, `api/app/email_template/views.py`, `api/app/email_template/defaults/travel-document-available.{en,fr}.md` (new), `api/app/travel/tests/test_documents.py` (new)
- **Change:**
  - Add upload, delete and download as in section 3 under "API":
    - Storage key `travel/<event_id>/<uuid4 hex>`.
    - `FILE_SIZE_LIMIT` applies.
    - Only PDF, PNG and JPEG are accepted.
    - Download uses `send_file` with `as_attachment=True` and the original filename, like `GeneratedDocumentDownloadAPI`.
  - Add the `travel-document-available` email type with a `TravelDocumentView` (`label`, `link`). Queue it on upload when `notify` and `visible_to_recipient` are both true.
- **Acceptance criteria:**
  - A travel admin uploads a PDF and the detail lists it.
  - The recipient can download it while it's visible and gets 403 when it's hidden.
  - Another user gets 403, and a travel admin of another event gets 403.
  - A `.exe`/`application/octet-stream` upload returns 400.
  - `notify=true` queues exactly one `travel-document-available` outbox message to the recipient, and `notify=false` queues none.
  - Delete removes the row and calls blob delete.
- **Tests:** the criteria above, using the dummy or emulated storage client the existing documents and file tests use. `api/app/email_template/tests/test_defaults.py` (every type has en and fr defaults that use only declared fields) must still pass.

### Task 7: Correspondence: email history access and sending messages

- **Depends on:** Task 3
- **Files:** `api/app/outbox/history.py`, `api/app/travel/api.py`, `api/app/travel/recipients.py`, `api/app/routes.py`, `api/app/outbox/tests.py`, `api/app/travel/tests/test_messages.py` (new)
- **Change:**
  - In `history.py`, give `UserEmailHistoryAPI.get` and `UserEmailDetailAPI.get` a decorator that admits an event admin, or a travel admin when `user_id` passes the recipient-or-booking check (a helper exported from `travel/recipients.py`). `UserEmailResendAPI` is unchanged.
  - Add `POST /events/<event_id>/travel/bookings/<user_id>/message`, taking `{subject, body}` (required, subject ≤ 200 characters). It queues `admin-message` with `source=('travel_booking', booking_id)` and creates the booking row if it is missing.
- **Acceptance criteria:**
  - A travel admin can list and open a recipient's emails, and gets 403 for a non-recipient and 403 on resend.
  - An event admin's access is unchanged.
  - Sending a message creates one `OutboxMessage` with `template_key='admin-message'`, `source_type='travel_booking'` and the event's `reply_to`, and it then appears in the history list.
- **Tests:** the criteria above.

### Task 8: Recipient "mine" endpoint

- **Depends on:** Task 6
- **Files:** `api/app/travel/api.py`, `api/app/routes.py`, `api/app/travel/tests/test_mine.py` (new)
- **Change:** Add `GET /events/<event_id>/travel/mine` (`auth_required`), returning `{is_recipient, status, booking_reference, itinerary, documents}`, with visible documents only and never notes or cost. A recipient without a booking gets `status: 'not_started'`.
- **Acceptance criteria:**
  - A non-recipient gets `is_recipient: false`.
  - A recipient sees their own booking only.
  - Hidden documents, notes and cost never appear in the response.
- **Tests:** the criteria above, plus a second recipient who can't see the first one's booking.

### Task 9: Seed data for verification

- **Depends on:** Task 6
- **Files:** `api/app/utils/seed_agent.py`, `api/app/utils/test_seed_agent.py`
- **Change:**
  - Add a `travel-admin` account (`claude-travel-admin@baobab.test`) with the `travel-admin` role on `agent-test`.
  - Set `travel_grant=True` on the event.
  - Create an active GRANT tag, "Travel grant" (en and fr), with `is_travel_grant=True`.
  - Give `applicant` an offer with `candidate_response=True` and that tag `accepted=True`.
  - Attach the tag to `guest`'s `InvitedGuest`.
  - Re-running stays idempotent. It must not reset an existing booking.
- **Acceptance criteria:**
  - After `flask seed-agent`, `GET /events/<id>/travel/bookings` as the travel admin lists the applicant and the guest.
  - Running it twice creates no duplicate rows.
- **Tests:** extend `test_seed_agent.py` (role count and idempotency).

### Task 10: Frontend: role, tag flag and navigation

- **Depends on:** Task 2
- **Files:** `webapp/src/pages/eventRoleAdmin/components/EventRoleAdminComponent.js`, `webapp/src/utils/user.js`, `webapp/src/pages/tagConfig/components/TagConfigComponent.js`, `webapp/src/components/EventNav.js`, `webapp/public/locales/{en,fr}/translation.json`
- **Change:**
  - Add the "Travel Admin" role option and `isTravelAdmin`.
  - Add the "This grant covers travel" checkbox for GRANT tags, wired into the tag save payload.
  - Add the "Travel" sidebar section with "Travel Bookings" (`isTravelAdmin && event.travel_grant`) and the "My Travel" link in the Registration section (`event.travel_grant`).
  - Routes are added in Tasks 11 and 13. Until then the links may 404 inside the app.
- **Acceptance criteria:**
  - `pnpm run build` passes.
  - An event admin can assign Travel Admin.
  - The checkbox shows only for GRANT tags and its value persists.
  - A travel admin sees the Travel section but not "Event Admin".
- **Verification:** scenarios 1 and 9.

### Task 11: Frontend: Travel Bookings list

- **Depends on:** Tasks 3 and 10
- **Files:** `webapp/src/pages/travelAdmin/TravelAdmin.js` (new), `webapp/src/pages/travelAdmin/index.js` (new), `webapp/src/services/travel/travel.service.js` (new), `webapp/src/pages/eventHome/EventHome.js`, `webapp/public/locales/{en,fr}/translation.json`
- **Change:** Build the list page from section 3 under "Frontend UX": status chips with counts, search, the table, the ineligible badge and the empty state. Add the `travelAdmin` route. Without the role, the page shows a no-permission message.
- **Acceptance criteria:**
  - `pnpm run build` passes.
  - Filters and search work.
  - Clicking a row navigates to `travelAdmin/<userId>` (built in Task 12).
- **Verification:** scenarios 2 and 9.

### Task 12: Frontend: booking detail page

- **Depends on:** Tasks 4–7 and 11
- **Files:** `webapp/src/pages/travelAdmin/TravelBookingDetail.js` (new, plus `components/` for the cards), `webapp/src/services/travel/travel.service.js`, `webapp/src/services/emailHistory/emailHistory.service.js` (new), `webapp/src/pages/eventHome/EventHome.js`, `webapp/public/locales/{en,fr}/translation.json`
- **Change:** Build the detail page from section 3: the header with the status select, then the Booking, Travel details, Documents, Notes and Emails cards, with the email body rendered in `<iframe sandbox="" srcDoc>`, and the Send email modal. Reuse `MarkdownEditor`, `MarkdownRenderer`, `Modal` and `FileUpload`-style controls.
- **Acceptance criteria:**
  - `pnpm run build` passes.
  - Each card's actions round-trip and the page reflects them without a reload.
  - API validation errors show inline.
- **Verification:** scenarios 3–6.

### Task 13: Frontend: My Travel page

- **Depends on:** Tasks 8 and 10
- **Files:** `webapp/src/pages/travel/MyTravel.js` (new), `webapp/src/pages/travel/index.js` (new), `webapp/src/services/travel/travel.service.js`, `webapp/src/pages/eventHome/EventHome.js`, `webapp/public/locales/{en,fr}/translation.json`
- **Change:** Add the `travel` route and the recipient page from section 3: the non-recipient message, the status card, the reference, the rendered itinerary and the document downloads.
- **Acceptance criteria:**
  - `pnpm run build` passes.
  - A recipient sees their status and downloads a visible document.
  - A non-recipient sees the "no travel grant" message.
- **Verification:** scenarios 7 and 8.

## 7. Verification scenarios

These use the seeded `agent-test` event after Task 9. The `travel-admin` account is new. The `applicant` has an accepted offer with the "Travel grant" tag, and the `guest` has the tag too. Delete created bookings, notes and documents afterwards.

| # | Role | Start at | Steps | Expected |
| --- | --- | --- | --- | --- |
| 1 | event-admin | `/agent-test/tagConfig` | Edit "Travel grant". Untick and re-tick "This grant covers travel", then save. Open a RESPONSE tag. | The checkbox persists for the GRANT tag and isn't shown for the RESPONSE tag. |
| 2 | travel-admin | `/agent-test` | Open "Travel Bookings" in the sidebar. | The applicant (Offer) and the guest (Invited guest) are listed as Not started. The counts show 2 Not started. The sidebar has no "Event Admin" section. |
| 3 | travel-admin | `/agent-test/travelAdmin` | Open the applicant. Set the status to *Being booked*, enter a booking ref and an itinerary, and save. Add a note. Go back to the list. | The detail shows the saved values with "Last updated by". The list shows *Being booked*, the ref, and Notes = 1. The *Being booked* chip counts 1. |
| 4 | travel-admin | applicant detail | Upload a PDF labelled "E-ticket", visible, with "Email the recipient" ticked. Set the status to *Booked*. | The document is listed with a visible badge. The Emails card shows a "Travel document available" email (status pending or sent). |
| 5 | travel-admin | applicant detail | Click "Send email", enter a subject and body, and send. Expand the new row. | The email appears in the history and its body renders in the sandboxed frame. |
| 6 | travel-admin | applicant detail | Upload a `.txt` file. Save a cost without a currency. | Both show an error and nothing is saved. |
| 7 | applicant | `/agent-test/travel` | Open My Travel and download the E-ticket. | The page shows the *Booked* status, the ref, the itinerary and the E-ticket. The download returns the PDF. No notes or cost are visible. |
| 8 | user (no grant) | `/agent-test/travel` | Open My Travel. Then call `GET /api/v1/travel/documents/<id>/download` for the applicant's ticket. | The page shows "You don't have a travel grant for this event". The download returns 403. |
| 9 | reviewer | `/agent-test/travelAdmin` | Open the URL directly. | A no-permission message shows, and `GET /api/v1/events/<id>/travel/bookings` returns 403. There's no Travel section in the sidebar. |

Partly checkable: in scenarios 4 and 5, emails are only queued or sent to the local outbox, so check the `OutboxMessage` rows or the history card, not a real inbox.

## 8. Migration and rollout

- One migration adds `tag.is_travel_grant` (default false) and the `travel_booking`, `travel_note` and `travel_document` tables. No backfill is needed.
- **After deploy**, event admins must tick "This grant covers travel" on their existing travel grant tags. Until they do, the travel list is empty. The design doesn't guess from tag names. A one-off script could set the flag on GRANT tags named "Travel"/"Transport", but that is left to maintainers.
- The `travel/` blob prefix lives in the existing bucket and must **not** get the `outbox-attachments/` lifecycle deletion rule.

## Noticed, not changed

- `POST /api/v1/user-comment` (`UserCommentAPI.post`) has no permission check: any logged-in user can add a comment about any user in any event.
- `GET/POST /api/v1/file` are unauthenticated, and the GET lets the caller choose any `bucket`.
- `invitationletter/api.py` detects travel and accommodation awards by English tag name. It could use `Tag.is_travel_grant` after this lands.
