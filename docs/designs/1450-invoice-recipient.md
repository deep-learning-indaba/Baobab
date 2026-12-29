# Address invoices to someone else — Design Doc

2026-12-08 · Drafted by Claude for #1450

## 1. Summary

Many attendees have their registration fee paid by an employer or sponsor, whose finance team needs an invoice addressed to the company rather than to the attendee. Applicants get a **Change invoice recipient** action next to **View Invoice** on their offer page. They enter who the invoice should be addressed to (company name, address, VAT number, ...), and Baobab regenerates the PDF with the same invoice number and amount. Event treasurers can do the same from the invoice admin list for people who email them.

**Goals**

- An applicant with an unpaid, failed or paid invoice can set a free-text "Bill to" block and download a regenerated PDF addressed to it.
- The regenerated PDF still names the attendee, so the payer can see who the invoice is for.
- A treasurer (or event admin) can set or clear the "Bill to" block on any invoice of their event from `/<event>/invoices-admin`.
- Invoice number, amount, due date, payment status, Stripe links and offer linkage are unchanged by a regeneration.

**Non-goals**

- **Changing who owns the invoice.** `customer_email`, `customer_name` and `client_reference_id` stay the applicant's. They drive access checks (`get_one_for_customer`, `get_all_for_user`) and the Stripe checkout email. Only the PDF's "Bill To" changes.
- **Stripe receipts.** Stripe's own receipt goes to `customer_email` and isn't affected.
- **Line items, amounts, currency, due date.** Changing what is billed is a different feature (cancel and reissue already covers it for treasurers).
- **A "my invoices" page.** `webapp/src/pages/invoices/Invoice.js` is a stub returning `null`. Building it is out of scope; the offer page is where applicants already find their invoice.
- **Moving bank details out of `generator._NOTES`.** Tracked by the existing TODO.

## 2. Current state

| Layer | Where | Relevant detail |
| --- | --- | --- |
| Model | `api/app/invoice/models.py` `Invoice` | `customer_email`, `customer_name` (String 200), `client_reference_id` (applicant user id as string), `iso_currency_code`, `due_date`, line items, payment statuses (newest first), payment intents, `offer_invoices`. `invoice_number` is `B{id:03d}`. No recipient/address field. |
| PDF | `api/app/invoice/generator.py` `from_invoice_model(invoice, organisation)` | Posts JSON to invoice-generator.com (external API). `to=invoice.customer_name`. `amount_paid` = total when paid, so a PDF generated after payment shows a zero balance. Supports `add_custom_field(name, value)`. |
| Service | `api/app/invoice/service.py` `issue_invoice_for_offer` | Creates the invoice, generates the PDF once, uploads it to bucket `indaba-invoices` as `invoice_<number>.pdf` (falls back to the default attachments bucket on failure), queues the `invoice` email with it attached. The PDF is never regenerated. |
| API (applicant) | `api/app/invoice/api.py` `InvoiceAPI` → `GET /api/v1/invoice?invoice_id=` | `@auth_required`, ownership by `get_one_for_customer(invoice_id, current_user.email)`. Returns `invoice_fields`. No write method. |
| API (treasurer) | `InvoiceAdminAPI` → `/api/v1/invoice-admin`, `InvoiceAdminListAPI` → `/api/v1/invoice-admin-list` | `current_user.is_event_treasurer(event_id)` (treasurer role or event admin). `PUT` takes `invoice_id`, `event_id`, `action` (`cancel` / `mark_as_paid`); `get_one_from_event` scopes the invoice to the event. |
| Offer API | `api/app/offer/api.py` `offer_info` | Exposes `invoice_id` and `invoice_number` of the first valid invoice. |
| File download | `api/app/files/api.py` `FileUploadAPI.get` → `GET /api/v1/file?filename=&bucket=` | No authentication. |
| Frontend (applicant) | `webapp/src/pages/offer/components/OfferComponent.js` ~L163–193 | When `candidate_response && !is_confirmed && !is_expired`: **Reject**, **View Invoice** (`getDownloadURL("invoice_<n>.pdf", "indaba-invoices")`), **Pay Online**. Nothing is shown once the invoice is paid. |
| Frontend (treasurer) | `webapp/src/pages/invoices/components/InvoiceAdminListComponent.js` | ReactTable of invoices; number links to `getDownloadURL("invoice_<n>", ...)` (missing `.pdf`, so the link 404s); action cell with **Mark Paid** and cancel; `ConfirmModal` for both. |
| Service (FE) | `webapp/src/services/invoices/invoices.service.js` | `getInvoice`, `getAllInvoicesForEvent`, `updateInvoice(invoiceId, eventId, action)`, ... |
| Email | `api/app/email_template/registry.py` `invoice` type, `views.InvoiceView` | Sent once on issue with the PDF attached. |
| Tests | `api/app/invoice/tests.py` | `InvoiceAdminApiTest.setUp` patches `app.utils.storage.get_storage_bucket`. Invoice factories in `app/utils/testing.py` (`add_invoice`, `add_offer_invoice`). |

## 3. Design

### Data model

One nullable column on `invoice`:

```python
class Invoice(db.Model):
    ...
    bill_to = db.Column(db.Text(), nullable=True)

    @property
    def recipient(self):
        return self.bill_to or self.customer_name
```

`NULL` means "addressed to the applicant", which is the current behaviour, so existing invoices need no backfill.

### PDF generation

`generator.from_invoice_model` changes:

```python
generator = InvoiceGenerator(sender=organisation.name, to=invoice.recipient, ...)
if invoice.bill_to:
    generator.add_custom_field(name="Attendee", value=invoice.customer_name)
```

`service.py` gets a helper that both issuing and regenerating use:

```python
def _render_and_store_pdf(invoice) -> tuple[bytes, str]:
    """Generate the PDF and save it as invoice_<number>.pdf in INVOICE_BUCKET. Returns (bytes, filename)."""

def update_bill_to(invoice: Invoice, bill_to: str | None) -> Invoice:
    """Set bill_to (normalised), regenerate and overwrite the stored PDF, commit."""
```

`issue_invoice_for_offer` keeps its current fallback (attach from the default bucket if the invoice bucket upload fails) because the email still has to go out. `update_bill_to` has no email to fall back to, so a generation or upload failure rolls back the `bill_to` change and raises `InvoiceGenerationError`, which the API returns as 500 `{"message": "Could not regenerate the invoice. Please try again later."}`. This keeps the stored PDF and the DB value in step.

Normalisation: strip each line and the whole value; empty string → `None`; reject over 500 characters or over 8 lines with 400 `INVOICE_BILL_TO_INVALID`. If the normalised value equals the stored one, return 200 without calling the generator (each call hits the paid external API).

### API

Applicant — new `PUT` on the existing `InvoiceAPI` (`/api/v1/invoice`):

```
PUT /api/v1/invoice
{ "invoice_id": 42, "bill_to": "Acme Ltd\n1 Main Road\nCape Town\nVAT 123456" }

200 → invoice_fields (now including "bill_to")
404 INVOICE_NOT_FOUND     not the caller's invoice (same lookup as GET)
400 INVOICE_CANCELED      invoice is canceled
400 INVOICE_BILL_TO_INVALID
500 regeneration failed
```

Treasurer — new action on the existing `InvoiceAdminAPI.put`:

```
PUT /api/v1/invoice-admin
{ "event_id": 7, "invoice_id": 42, "action": "update_bill_to", "bill_to": "..." }
```

Same responses, plus 403 `FORBIDDEN` when not `is_event_treasurer(event_id)`. `bill_to` is added to `InvoiceAdminMixin.put_parser` as optional (`required=False`, `default=None`).

`bill_to` is added to `invoice_fields` and `invoice_list_fields`.

### Permissions

| Who | Can change bill_to on | Check |
| --- | --- | --- |
| Applicant | Their own invoices | `get_one_for_customer(invoice_id, current_user.email)` (existing GET check) |
| Treasurer / event admin | Any invoice of the event | `is_event_treasurer(event_id)` + `get_one_from_event` |
| Anyone else | — | 404 (applicant endpoint) / 403 (admin endpoint) |

Canceled invoices can't be changed by anyone. Paid, unpaid, failed and overdue invoices can.

### Frontend UX

**Offer page** (`OfferComponent.js`)

- In the existing "accepted, not confirmed, not expired" block, add a text link **Change invoice recipient** under the **View Invoice** button.
- Add a new block for `offer.candidate_response && offer.is_confirmed && offer.invoice_id`, i.e. paid: **View Invoice** and **Change invoice recipient**, no Reject or Pay buttons. Paid attendees are the main group asking for company invoices for reimbursement.
- The link opens a modal (reuse `components/Modal`'s `ConfirmModal` pattern or a small new `InvoiceRecipientModal` in `pages/invoices/components/`) with:
  - help text: "Who should this invoice be addressed to? Include the company name, address and any tax number your finance team needs. Leave empty to address it to you.";
  - a textarea (`FormTextArea`) prefilled with the current `bill_to`, fetched with `invoiceService.getInvoice(offer.invoice_id)` when the modal opens;
  - **Save and regenerate** / **Cancel**; a spinner while saving, the server error message on failure.
- On success the modal closes and a success alert says "Your invoice has been regenerated." with a **View Invoice** link. Downloads go through the authenticated `GET /api/v1/invoice-pdf` (Task 3), served with `Cache-Control: no-store`, so the browser never shows a stale copy.

**Invoice admin list** (`InvoiceAdminListComponent.js`)

- Name cell shows `customer_name`, and below it in muted text "Billed to: <first line of bill_to>" when set.
- New pencil action button (`far fa-edit`, title "Change recipient") in the action cell for non-canceled invoices, opening the same modal component in admin mode (calls `invoiceService.updateInvoiceBillTo(invoiceId, billTo, eventId)` → admin endpoint).
- The invoice-number link downloads through the authenticated endpoint with `event_id`, so treasurers can check the regenerated file.

**Service** (`invoices.service.js`)

```js
updateInvoiceBillTo(invoiceId, billTo)            // PUT /api/v1/invoice
updateInvoiceBillToAsAdmin(invoiceId, eventId, billTo) // PUT /api/v1/invoice-admin, action=update_bill_to
```

### i18n, accessibility and edge cases

- New strings in `webapp/public/locales/{en,fr}/translation.json`: "Change invoice recipient", "Change recipient", "Invoice recipient", the help text, "Save and regenerate", "Your invoice has been regenerated.", "Billed to". The PDF itself stays English (`InvoiceGenerator.LOCALE = en_GB`), including the "Attendee" custom field label.
- Textarea has a `<label>` tied to it with `htmlFor`; the modal reuses `components/Modal` so keyboard behaviour matches the existing confirm dialogs.
- Overdue invoices: allowed, regeneration doesn't touch `due_date`.
- Concurrent edits (applicant and treasurer): last write wins; both overwrite the same PDF from the DB value they just committed.
- Offer with several valid invoices: the offer page only ever shows `offer.invoice_id` (the first valid one), same as **View Invoice** today.

## 4. Decisions

- **Keep `customer_*` and add `bill_to`**: ownership, Stripe and the invoice list all key off the applicant; only the printed recipient should change.
- **Free-text block rather than structured fields**: invoice-generator.com takes `to` as free text, and finance requirements vary by country (VAT, PO, registration numbers). See open question 1.
- **Regenerate in place, same invoice number**: payments, Stripe intents and the offer link stay attached; the amount doesn't change. See open question 2.
- **Show the attendee as a custom field when `bill_to` is set**: the payer's finance team needs to know whose fee it is.
- **Allowed after payment**: a paid invoice addressed to the employer is the most common reimbursement document; the PDF already shows the balance as paid.
- **Not allowed on canceled invoices**: nothing to pay or reimburse, and the offer page never links to them.
- **Treasurers can edit too**: people email the organisers with these requests today; the admin action lets organisers handle them without impersonating the user.
- **No email on regeneration**: the person making the change is in the browser and downloads it straight away; re-sending the `invoice` email ("please pay") to paid attendees would confuse them.
- **No-op when unchanged**: every generation is a call to a paid external API.
- **Fail closed on regeneration errors**: roll back `bill_to` so the stored PDF and DB never disagree.
- **Fix the admin list `.pdf` link in this feature**: treasurers need it to check what they regenerated; it's a one-line change in a file this feature edits.
- **No audit columns**: log `invoice_id`, user id and old/new length with `LOGGER.info`; add columns later if finance asks.

## 5. Open questions

1. **Free-text "Bill to" or structured fields?**
   - A: One textarea (`bill_to`, ≤500 chars, ≤8 lines) — simplest, covers any country's requirements, but nothing is validated or searchable.
   - B: Separate `bill_to_name`, `bill_to_address`, `bill_to_tax_number`, `purchase_order` columns — searchable and could go in exports, more UI and migration surface; the generator still flattens them into text.
   - Recommendation: A. If PO numbers are commonly needed, add one optional `purchase_order` field mapped to the generator's PO custom field.

2. **Change the existing invoice, or cancel it and issue a new one with a new number?**
   - A: Regenerate in place, same number — payments and Stripe sessions stay attached; but two different PDFs carry the same number, which some accounting practices disallow.
   - B: Cancel and issue a new invoice (new number, copies line items and due date) — clean audit trail; but only works for unpaid invoices (paid ones can't be canceled), any open Stripe checkout on the old invoice would mark the wrong invoice paid, and the offer's "first valid invoice" logic must cope.
   - Recommendation: A, unless the Indaba's accountants require a new number per addressee.

3. **Invoice PDFs are downloadable without authentication** (`GET /api/v1/file?filename=invoice_B001.pdf&bucket=indaba-invoices`, numbers are sequential). Adding company names and addresses increases what a guessed URL exposes. Should this feature also add an authenticated download?
   - A: Leave as is; track separately.
   - B: Add `GET /api/v1/invoice-pdf?invoice_id=` (owner or event treasurer) and have the offer page and admin list fetch it with `axios` (`responseType: 'blob'`) since `<a href>` can't send the auth header. Adds one backend and one frontend task.
   - Recommendation: B, since Tasks 3–4 already touch both download links. Not included in the plan until answered.

**Answers (maintainer review, 2026-12-29):** 1 → A (single `bill_to` textarea, no `purchase_order` field); 2 → A (regenerate in place, same number); 3 → B (authenticated download, Task 3 below). For 3, `GET /api/v1/file` also stops serving the `indaba-invoices` bucket; without that the authenticated endpoint wouldn't reduce what a guessed URL exposes.

## 6. Implementation plan

### Task 1: `bill_to` column, PDF recipient, and regeneration service

- **Depends on:** none
- **Files:** `api/app/invoice/models.py`, `api/app/invoice/generator.py`, `api/app/invoice/service.py`, `api/migrations/versions/<rev>_add_invoice_bill_to.py`, `api/app/invoice/tests.py`
- **Change:**
  - Add `Invoice.bill_to = db.Column(db.Text(), nullable=True)` and a `recipient` property (`bill_to or customer_name`).
  - Migration adding the nullable column; `down_revision` from `flask db heads`.
  - `generator.from_invoice_model`: `to=invoice.recipient`; when `bill_to` is set, `add_custom_field(name="Attendee", value=invoice.customer_name)`.
  - `service.py`: extract `_render_and_store_pdf(invoice)` (generate, upload to `INVOICE_BUCKET` as `invoice_<number>.pdf`, delete the temp file, return bytes + filename). `issue_invoice_for_offer` uses it and keeps its current fallback-to-attachment-bucket behaviour on upload failure. Add `normalise_bill_to(value)` (strip lines and whole value, empty → `None`, raise `InvalidBillToError` when > 500 chars or > 8 lines) and `update_bill_to(invoice, bill_to, user_id)`: raise `InvoiceCanceledError` if canceled; no-op if unchanged; otherwise set, flush, regenerate+upload; on any exception `db.session.rollback()` and raise `InvoiceGenerationError`; on success commit and `LOGGER.info`.
- **Acceptance criteria:**
  - Existing invoices have `bill_to = NULL` and generate exactly as before (`to` = customer name, no custom field).
  - `update_bill_to` with a new value overwrites `invoice_<number>.pdf` in `indaba-invoices` and persists the value.
  - Generator/upload failure leaves `bill_to` unchanged in the DB.
  - `flask db upgrade` succeeds on the dev DB.
- **Tests** (patch `app.invoice.generator.InvoiceGenerator.download` or `from_invoice_model`, and `app.utils.storage.get_storage_bucket`): recipient defaults to customer name; recipient uses bill_to and adds the Attendee custom field; normalisation (whitespace → None, too long, too many lines); update on canceled invoice raises; unchanged value doesn't call the generator; generator exception rolls back; upload target filename is `invoice_B<id>.pdf`.

### Task 2: Applicant and treasurer endpoints

- **Depends on:** Task 1
- **Files:** `api/app/invoice/api.py`, `api/app/invoice/mixins.py`, `api/app/utils/errors.py`, `api/app/invoice/tests.py`
- **Change:**
  - `InvoiceMixin`: add a `put_parser` with `invoice_id` (int, required) and `bill_to` (str, `required=False`, `default=None`).
  - `InvoiceAPI.put`: look up with `get_one_for_customer(invoice_id, current_user.email)` → 404 if missing; call `invoice_service.update_bill_to`; map `InvoiceCanceledError` → `INVOICE_CANCELED`, `InvalidBillToError` → new `INVOICE_BILL_TO_INVALID` (400), `InvoiceGenerationError` → new `INVOICE_GENERATION_FAILED` (500); return `marshal(invoice, invoice_fields)`.
  - `InvoiceAdminMixin.put_parser`: add optional `bill_to`. `InvoiceAdminAPI.put`: new `action == 'update_bill_to'` branch with the same error mapping, after the existing treasurer and event-scope checks.
  - Add `'bill_to': fields.String(default=None)` to `invoice_fields` and `invoice_list_fields`.
- **Acceptance criteria:**
  - Applicant can set and clear `bill_to` on their own unpaid and paid invoices; response includes `bill_to`.
  - Applicant gets 404 for someone else's invoice; 400 for a canceled invoice or invalid value.
  - Treasurer and event admin can set it via `action=update_bill_to`; a non-treasurer gets 403; an invoice from another event gets 404.
  - `GET /api/v1/invoice` and `/api/v1/invoice-admin-list` include `bill_to`.
- **Tests:** one test per acceptance bullet, with `ids` captured in `setUp` (see DetachedInstanceError notes in `.claude/CLAUDE.md`) and the generator and storage patched.

### Task 3: Authenticated invoice PDF download

- **Depends on:** Task 1
- **Files:** `api/app/invoice/api.py`, `api/app/invoice/mixins.py`, `api/app/invoice/service.py`, `api/app/routes.py`, `api/app/files/api.py`, `api/app/utils/errors.py`, `api/app/invoice/tests.py`, `api/app/files/tests.py` (or the existing files test module)
- **Change:**
  - New `InvoicePdfAPI` at `GET /api/v1/invoice-pdf?invoice_id=&event_id=` (`@auth_required`). Without `event_id`: `get_one_for_customer(invoice_id, current_user.email)`. With `event_id`: `is_event_treasurer(event_id)` else 403, then `get_one_from_event(event_id, invoice_id)`. Missing → 404 `INVOICE_NOT_FOUND`.
  - Serve `invoice_<number>.pdf` from `INVOICE_BUCKET` with `send_file(..., mimetype="application/pdf", as_attachment=True, attachment_filename="invoice_<number>.pdf")` and `Cache-Control: no-store`. Add `service.get_invoice_pdf(invoice) -> bytes`: download the blob; if it doesn't exist (the initial upload can fail and fall back to the attachments bucket), regenerate and store it with `_render_and_store_pdf`; a regeneration failure → 500 `INVOICE_GENERATION_FAILED`.
  - `FileUploadAPI.get` returns 404 when `bucket` is `INVOICE_BUCKET` (import the constant from `app.invoice.service`), so invoices are only reachable through the authenticated endpoint. The invoice email attaches the PDF via storage, not this URL, so it is unaffected.
- **Acceptance criteria:**
  - Owner gets the PDF bytes (200, `application/pdf`); treasurer and event admin get it with `event_id`.
  - Another user gets 404 without `event_id` and 403 with `event_id` when not a treasurer; an invoice from another event gets 404 for a treasurer.
  - Unauthenticated request → 401.
  - Missing blob triggers one regeneration and the bytes are returned.
  - `GET /api/v1/file?filename=invoice_B001.pdf&bucket=indaba-invoices` → 404; other buckets unchanged.
- **Tests:** one per acceptance bullet, storage bucket and generator patched, ids captured in `setUp`.

### Task 4: Recipient modal and offer page

- **Depends on:** Tasks 2 and 3
- **Files:** `webapp/src/services/invoices/invoices.service.js`, `webapp/src/pages/invoices/components/InvoiceRecipientModal.js` (new), `webapp/src/pages/offer/components/OfferComponent.js`, `webapp/public/locales/{en,fr}/translation.json`
- **Change:**
  - Service: `updateInvoiceBillTo(invoiceId, billTo)` and `updateInvoiceBillToAsAdmin(invoiceId, eventId, billTo)`, same `{invoice, error}` shape as the others; `downloadInvoicePdf(invoiceId, invoiceNumber, eventId?)` fetching `/api/v1/invoice-pdf` as a blob and clicking a throwaway object-URL link (same pattern as `documentsService.downloadDocument`), returning `{error}`.
  - `InvoiceRecipientModal` props: `visible`, `invoiceId`, `eventId` (admin mode when set), `initialBillTo`, `onSaved(invoice)`, `onCancel`. Textarea with label and help text, 500-char counter, **Save and regenerate** / **Cancel**, spinner, error alert. When `initialBillTo` is undefined it fetches it with `getInvoice`.
  - Offer page: **Change invoice recipient** link in the unpaid block; new paid block (`candidate_response && is_confirmed && invoice_id`) with **View Invoice** + **Change invoice recipient**; success alert after save. **View Invoice** (both blocks, and the link in the success alert) becomes a button calling `downloadInvoicePdf(offer.invoice_id, offer.invoice_number)`, showing the error in an alert on failure; it no longer uses `getDownloadURL`.
  - All new text through `t()`, with en and fr entries.
- **Acceptance criteria:**
  - `pnpm run build` in `webapp/` passes.
  - Scenarios 1–3 below pass.

### Task 5: Invoice admin list

- **Depends on:** Task 4
- **Files:** `webapp/src/pages/invoices/components/InvoiceAdminListComponent.js`, `webapp/public/locales/{en,fr}/translation.json`
- **Change:** "Billed to: <first line>" under the name when set; edit button (not on canceled — the list already hides them) opening `InvoiceRecipientModal` in admin mode with `initialBillTo` from the row; on save replace the row in `invoices`/`filteredInvoices`; the invoice-number cell becomes a link-styled button calling `downloadInvoicePdf(id, invoice_number, eventId)` (no more `getDownloadURL`), error shown in the page's existing error alert.
- **Acceptance criteria:**
  - `pnpm run build` passes.
  - Scenario 4 below passes.

## 7. Verification scenarios

The seed (`flask seed-agent`) has no event fees, offers or invoices. Before these scenarios, add for the `agent-test` event: an event fee (e.g. 100 USD), a `treasurer` event role for `claude-user@baobab.test`, and an accepted offer with `payment_required=true` for `claude-applicant@baobab.test` linked to an unpaid invoice (via `psql` or a Flask shell using `issue_invoice_for_offer`). Revert afterwards.

**External dependency:** regeneration calls invoice-generator.com and uploads to the storage emulator. If the verification environment can't reach invoice-generator.com, scenarios 1, 2 and 4 can only check the error path (alert shown, `bill_to` unchanged); mark them partially verified and confirm the success path with the backend tests.

| # | Role | Start at | Steps | Expected |
| --- | --- | --- | --- | --- |
| 1 | Applicant (unpaid invoice) | `/agent-test/offer` | Click **Change invoice recipient**, enter "Acme Ltd\n1 Main Road\nVAT 123", **Save and regenerate**; then **View Invoice** | Success alert; downloaded PDF's Bill To shows the Acme block and an "Attendee: Claude Applicant" field; same invoice number. Reopening the modal shows the saved text. |
| 2 | Applicant (paid invoice — mark it paid from the admin list first) | `/agent-test/offer` | Paid block shows **View Invoice** and **Change invoice recipient**, no Pay button; clear the text and save | PDF addressed to "Claude Applicant", no Attendee field, balance 0. |
| 3 | Applicant | `/agent-test/offer` | Enter 9 lines of text and save | Error message shown in the modal; value not saved. |
| 4 | Treasurer (`claude-user`) | `/agent-test/invoices-admin` | Click the edit button on the applicant's invoice, enter "Globex Corp", save; click the invoice number | Row shows "Billed to: Globex Corp"; the number link downloads the PDF addressed to Globex. |
| 5 | Reviewer (no treasurer role) | `/agent-test/invoices-admin` | Open the page; also `PUT /api/v1/invoice-admin` with `action=update_bill_to` using the reviewer's token | Page shows the forbidden error; API returns 403. |
| 6 | Guest (other user) | — | `PUT /api/v1/invoice` with the applicant's `invoice_id` using the guest's token | 404; applicant's `bill_to` unchanged. |
| 7 | Anonymous / guest | — | `GET /api/v1/file?filename=invoice_<n>.pdf&bucket=indaba-invoices` with no token; `GET /api/v1/invoice-pdf?invoice_id=<applicant's>` with no token and with the guest's token | 404; 401; 404. |

## 8. Migration and rollout

- One migration adding nullable `invoice.bill_to`. No backfill; `NULL` keeps today's behaviour.
- No settings or defaults per event.

### Noticed, not in scope

- `api/app/invoice/generator.py` has the invoice-generator.com API key committed in source; it should move to config/organisation settings and the key rotated.
- `PaymentsAPI.post` doesn't check that the caller owns the invoice (it uses `get_by_id`), so any signed-in user can start a Stripe checkout for any invoice id.
- `generator.py` `print`s the full request payload, which would now include the billing address, to the server log.
