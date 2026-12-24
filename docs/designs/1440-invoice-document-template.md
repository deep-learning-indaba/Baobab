# Invoices from document templates — Design Doc

2026-12-23 · Drafted by Claude for #1440

## 1. Summary

Invoice PDFs stop coming from the external invoice-generator.com API and are produced by the document generation pipeline that already makes certificates and invitation letters (Event Admin > Documents). Each event admin sets up an **invoice template**: a Google Doc they design, with placeholders for the invoice number, due date and totals. A table row in the Doc repeats once per line item, so invoices with several fees render properly.

**Goals**

- Invoice PDFs are generated from a Google Doc template the event admin owns, using the existing `DocumentTemplate` / `DocumentTemplateVariant` / `GeneratedDocument` machinery.
- Event admins configure the invoice template on the existing Documents pages: layout, logo, wording, bank details, language variants.
- Invoices with any number of line items render as one table row per line item.
- The `invoice-generator.com` integration (`api/app/invoice/generator.py`) and its hardcoded API key are removed.
- Invoice PDFs are downloadable only by the invoice's customer and the event's treasurers/admins.

**Non-goals**

- **Changing how invoices are created, paid or cancelled.** `Invoice`, `InvoiceLineItem`, Stripe checkout and the webhook are unchanged. This design only changes how the PDF is made, stored and served.
- **Quantities, tax or discounts on line items.** `InvoiceLineItem` has no quantity or tax today (the old generator hardcoded `quantity=1`). `{line.quantity}` is offered as a constant `1` so templates can keep the column.
- **Regenerating the PDF automatically when an invoice changes.** For example, `Offer` expiry extension (`api/app/offer/models.py` L76–80) moves `due_date` on unpaid invoices. The PDF shows its state when it was generated. A treasurer can regenerate it (Task 5).
- **Repeating rows in ordinary (non-invoice) documents.** The row-repeat mechanism is built only for `line.*` placeholders on invoice templates. It is written so it can be generalised later.
- **Google Slides invoice templates.** Invoice variants must be Google Docs. See Decisions.
- **Securing the generic `/api/v1/file` download endpoint**, which serves any blob in any bucket without authentication (see section 9).

## 2. Current state

| Layer | Where | Relevant detail |
| --- | --- | --- |
| Invoice models | `api/app/invoice/models.py` | `Invoice` (no `event_id`, linked to an offer via `OfferInvoice`), `InvoiceLineItem(name, description, amount)`, status history in `InvoicePaymentStatus`. `invoice_number` = `B{id:03d}`. |
| PDF generation | `api/app/invoice/generator.py` | Port of a python client for `invoice-generator.com`. `from_invoice_model()` posts JSON and writes a PDF to `/tmp`. Logo URL, bank details (`_NOTES`) and **an API key are hardcoded** in the file. |
| Issuing | `api/app/invoice/service.py` `issue_invoice_for_offer` | Creates the invoice, generates the PDF synchronously, uploads it as `invoice_<number>.pdf` to the `indaba-invoices` bucket (falling back to `upload_attachment`), then `queue_email('invoice', ..., attachments=[...], context={'invoice', 'offer'})`. |
| Callers | `api/app/offer/api.py` L161–170; `api/app/invoice/api.py` `InvoiceAdminAPI.post` | (1) A candidate accepting an offer with `payment_required` gets an invoice inside the `PUT /api/v1/offer` request. Any failure is caught by the broad `except` and returns `ADD_OFFER_FAILED`, *after* the offer response was committed. (2) A treasurer issues invoices for several offers at once, in a loop in one request. |
| Invoice email | `api/app/email_template/registry.py` L153, `views.py` `InvoiceView` | Email type `invoice` with `{invoice.number, due_date, total, payment_url}` and `{offer...}`. |
| PDF links | `webapp/src/pages/offer/components/OfferComponent.js` L184; `webapp/src/pages/invoices/components/InvoiceAdminListComponent.js` L171 | Both build `getDownloadURL('invoice_<number>[.pdf]', 'indaba-invoices')`, i.e. `GET /api/v1/file?filename=…&bucket=indaba-invoices`. That endpoint has no auth check, and invoice numbers are sequential. The admin list link omits `.pdf`, so it points to a blob that doesn't exist. |
| Document templates | `api/app/documents/models.py` | `DocumentTemplate` (per event, `key`, eligibility, `self_service`, `delivery_mode`, `email_template_key`, `filename_pattern`, `allow_blank_values`), `DocumentTemplateVariant` (Google file + language + tag rule + cached `detected_placeholders`), `GeneratedDocument` (one PDF: status, blob, `placeholder_snapshot`, errors, `job_id`), `DocumentGenerationJob`. |
| Placeholder resolution | `api/app/documents/resolver.py` `PlaceholderResolver` | Namespaces `profile`, `data`, `form`, `event`, `system` plus derived placeholders. Bare keys walk derived → linked forms → user data → profile → event → system. `resolve()` returns `values` (raw occurrence → text) for `replaceAllText`. Filters: `date`, `upper`, `lower`, `title`, `default`. |
| Google calls | `api/app/documents/google_client.py` `GoogleDocsClient.generate_pdf` | Drive copy → one `batchUpdate` of `replaceAllText` → Drive export PDF → delete copy. Scanning already walks table cells. |
| Pipeline | `api/app/documents/generator.py` | `generate_document()` (sync) and `_process_row()` (shared with the bulk worker in `worker.py`) run eligibility → form blockers → variant → resolve → PDF → upload to the default bucket as `documents/<event>/<template>/<uuid>.pdf` → delivery email through the outbox. |
| Documents API | `api/app/documents/api.py`, routes in `api/app/routes.py` L308–349 | Template CRUD, variants, analyse, preview, single/bulk generate, generated list, download (owner or event admin), resend, regenerate, self-service `available`/`request`. All admin endpoints require event admin. |
| Documents UI | `webapp/src/pages/documents/` | `DocumentsAdmin` (list), `DocumentTemplateEditor` with tabs Details / Template files / Linked forms / Placeholders / Generate. `MyDocuments` for attendees. |
| Permissions | `api/app/users/models.py` L120 | `is_event_treasurer` = event admin or `treasurer` role. Invoice admin endpoints use it. Documents pages use `is_event_admin`. |
| Money formatting | `api/app/email_template/engine.py` `format_money` | `1,500.00 ZAR` / `1 500,00 ZAR` for French. |

## 3. Design

### 3.1 Data model

```python
# api/app/documents/models.py
class DocumentTemplate(db.Model):
    ...
    # 'standard' | 'invoice'. An invoice template is generated only for an
    # Invoice, never on request or in bulk, and may use {invoice.*}/{line.*}.
    kind = db.Column(db.String(16), nullable=False, default='standard', server_default='standard')

class GeneratedDocument(db.Model):
    ...
    # Set for a PDF of an invoice; the invoice supplies {invoice.*}/{line.*}.
    invoice_id = db.Column(db.Integer(), db.ForeignKey('invoice.id'), nullable=True, index=True)
    invoice = db.relationship('Invoice', foreign_keys=[invoice_id])
```

- An event has at most one **active** invoice template. The template create/update API enforces this; it is not a DB constraint, so an admin can keep an inactive older one.
- `Invoice` gets a helper `event` property (`offer_invoices[0].offer.event`, or `None`) and `latest_pdf` (the newest `GENERATED` `GeneratedDocument` with this `invoice_id`).
- No change to `invoice`, `invoice_line_item` or the `indaba-invoices` bucket.

### 3.2 Placeholders

Two new reserved namespaces in `resolver.RESERVED_NAMESPACES`. Both resolve only on `kind='invoice'` templates. On a standard template they are `PLACEHOLDER_NOT_RESOLVABLE` with the message "Only available on invoice templates."

**`{invoice.*}`**, scalar, replaced everywhere like any placeholder:

| Placeholder | Value |
| --- | --- |
| `invoice.number` | `B042` |
| `invoice.issue_date` | `created_at` (date, so `|date:%d %B %Y` works; default rendering `%d %B %Y` localised as other dates) |
| `invoice.due_date` | `due_date` (date) |
| `invoice.currency` | `ZAR` |
| `invoice.total` | `format_money(total_amount, currency, language)` → `1,500.00 ZAR` |
| `invoice.total_value` | `1500.00` (no currency or grouping) |
| `invoice.amount_paid` | `format_money(total if paid else 0, …)` |
| `invoice.balance_due` | `format_money(0 if paid else total, …)` |
| `invoice.status` | Translated payment status (`Unpaid` / `Paid` / `Impayée` / `Payée` …) |
| `invoice.payment_url` | `{system_url}/payment/{id}` (same as `InvoiceView`) |
| `invoice.customer_name`, `invoice.customer_email` | From the invoice row (as at issue, not the live profile) |

**`{line.*}`**, one value per line item, only inside the repeating row (3.3):

| Placeholder | Value |
| --- | --- |
| `line.number` | 1-based position |
| `line.name`, `line.description` | From `InvoiceLineItem` (`description` blank if null, never a missing-value error) |
| `line.amount` | `format_money(amount, currency, language)` |
| `line.amount_value` | `100.00` |
| `line.quantity` | `1` |

Filters work as for any placeholder (`{invoice.due_date|date:%Y-%m-%d}`, `{line.name|upper}`). Bank details, the organisation's address and the logo go straight into the Google Doc, or come from `{event.*}` / derived placeholders. That replaces the hardcoded `_NOTES` and logo.

Resolver changes (`PlaceholderResolver.__init__(..., invoice=None)`):

- `_resolve_key` handles `namespace == 'invoice'` from an `InvoiceContext` built once from the invoice (or a sample, 3.6).
- `resolve()` leaves `line.*` occurrences out of `values` and fills a new `ResolutionResult.rows`: a list, one dict per line item, mapping raw occurrence → rendered text. The snapshot records `line_items: [{name, description, amount}, …]` for the audit trail.
- `describe_placeholders()` / `_is_defined_anywhere` treat `invoice.*` and `line.*` keys from the tables above as defined on invoice templates. Unknown keys (`invoice.vat`) stay undefined, so the Placeholders tab flags typos.

### 3.3 Repeating line-item rows (Google Docs)

The admin builds a normal table in the Doc. One row holds the `{line.*}` placeholders, for example:

| # | Item | Description | Amount |
| --- | --- | --- | --- |
| `{line.number}` | `{line.name}` | `{line.description}` | `{line.amount}` |
| | | **Total** | `{invoice.total}` |

`GoogleDocsClient.generate_pdf(file_id, file_type, replacements, repeat_rows=None)` gains a step between copying and `replaceAllText`, run only when `repeat_rows` is given:

1. `documents.get` the copy. Find the first table row (body only) any of whose cells contain `{line.`. If none is found, raise `LineItemRowNotFound` (not a `GoogleApiError`, so it is never retried), which the generator turns into `GenerationError('LINE_ITEMS_ROW_NOT_FOUND', …)`. A template with `{line.*}` outside a table therefore fails clearly instead of producing an invoice with no items. A template with no `{line.*}` at all is allowed (it can list only totals). In that case `repeat_rows` is not passed and this step is skipped.
2. One `batchUpdate`: `insertTableRow` (`insertBelow: true`, reference = the template row) `n − 1` times. Docs copies cell and paragraph formatting from the reference row into each new row.
3. `documents.get` again. For each new row *k* = 1 … n−1, working from the bottom of the document up so earlier indexes stay valid, `insertText` each cell's template text into the matching new cell, with every `{line.x…}` rewritten to `{line#k.x…}`. After that only the original row still holds unprefixed `{line.` text, so it becomes row 0 with a plain `replaceAllText` of `{line.` → `{line#0.`.
4. The normal `replaceAllText` batch then runs with `replacements` plus every `line#k.<raw>` → `rows[k][raw]`.

The `{line#k.…}` intermediate tokens never reach the PDF: any left over is a bug, and a unit test asserts the batch covers them all. Text inserted with `insertText` takes the paragraph's style but not character-level styling (bold/colour applied to only part of a cell). The admin help text says to style whole cells. Zero line items (not possible today, `InvoiceAdminAPI` requires at least one fee) would delete the template row with `deleteTableRow`.

`_scan_document` already reads table cells, so `detected_placeholders` includes the `line.*` occurrences with no change.

### 3.4 Generation flow

New module `api/app/invoice/documents.py`, the single entry point the invoice code calls:

```python
def active_invoice_template(event_id) -> DocumentTemplate | None

def request_invoice_pdf(invoice, requested_by_user_id, send_email) -> GeneratedDocument | None
    """Creates a pending GeneratedDocument(invoice_id=…) in a one-row
    DocumentGenerationJob for the bulk worker, or returns None when the
    event has no active invoice template."""

def queue_invoice_email(invoice, generated_document=None)
    """queue_email('invoice', …) with the PDF attached when
    generated_document is GENERATED, else without an attachment."""
```

Changes to `generator._process_row` / `_run_pipeline` for `generated_document.invoice_id`:

- skip eligibility and linked-form blockers. The invoice was already issued, and failing it on a tag rule would leave a customer with no PDF.
- build the resolver with `invoice=generated_document.invoice`, and pass `resolution.rows` as `repeat_rows`.
- default filename `invoice_<number>.pdf` when `filename_pattern` is empty.
- after generation, or after a **terminal** failure, call `queue_invoice_email` instead of the generic delivery email, if the row was created with email requested. A new boolean column is not needed: the job's `recipient_selection` records `{"type": "invoice", "invoice_id": …, "send_email": true}`, which the worker reads. A retryable Google failure sends nothing yet. The email goes out when the row reaches a terminal state.

`issue_invoice_for_offer` becomes: create invoice → commit → `request_invoice_pdf(invoice, user, send_email=True)` → if it returned `None` (no template), `queue_invoice_email(invoice)` straight away, without a PDF. The `/tmp` file handling, the `indaba-invoices` upload and the `generator` import go away. Delete `api/app/invoice/generator.py`.

This assumes open question 3 is answered "worker". With "synchronous", `request_invoice_pdf` would call `generate_document(…)` inline instead, and the email would be queued right after it.

### 3.5 API

| Endpoint | Change |
| --- | --- |
| `POST/PUT /api/v1/documents/templates[/<id>]` | Accept `kind` (`standard` \| `invoice`), only on create (changing kind afterwards is rejected with 400). For `invoice`: force `self_service=false`, `delivery_mode='none'`, ignore `eligibility_expression` and `email_template_key`. Reject a second active invoice template for the event (`409 INVOICE_TEMPLATE_EXISTS`). Serialise `kind`. |
| `POST …/templates/<id>/variants` | For an invoice template, reject `google_file_type='presentation'` (`400`, "Invoice templates must be Google Docs"). |
| `POST /api/v1/documents/generate`, `…/generate/preflight`, `…/generate/bulk`, `/documents/available`, `/documents/request` | Reject invoice templates (`400 INVOICE_TEMPLATE_NOT_GENERATABLE`) / exclude them from `available`. Exception: `generate` with `{"sample_invoice": true}` generates a test PDF for the requesting admin from a sample invoice (3.6). It is stored as a `GeneratedDocument` with `invoice_id=null`, never emailed, and returned for download. |
| `POST …/templates/<id>/preview` | For an invoice template, resolve against the target user's latest valid invoice for this event, or a sample invoice when they have none. Response gains `rows` and `invoice_source: 'invoice' \| 'sample'`. |
| `POST /api/v1/documents/generated/<id>/regenerate` | For a row with `invoice_id`, request a new invoice PDF (no email). |
| `POST /api/v1/documents/generated/<id>/resend` | For a row with `invoice_id`, call `queue_invoice_email(invoice, row)`. |
| **New** `GET /api/v1/invoice/pdf?invoice_id=<id>` | Customer (`invoice.customer_email == current user email`, the rule `InvoiceAPI` uses) or `is_event_treasurer(invoice.event.id)`. Serves `invoice.latest_pdf`. Otherwise falls back to the legacy blob `invoice_<number>.pdf` in `indaba-invoices` if it exists, so invoices issued before this change still download. Otherwise `404 INVOICE_PDF_NOT_AVAILABLE`. |
| **New** `POST /api/v1/invoice-admin/pdf` `{event_id, invoice_id}` | Treasurer only. Regenerates the PDF (`request_invoice_pdf(…, send_email=False)`). `400 NO_INVOICE_TEMPLATE` when the event has none. |
| `GET /api/v1/invoice-admin-list`, `GET /api/v1/invoice` | Add `pdf_status`: `generated` \| `pending` \| `failed` \| `none` (latest row's status; `none` when there is no row and no legacy blob is assumed). The admin list response is a bare array today. To keep its shape, `has_invoice_template` is added as a field on each item rather than as an envelope. |

### 3.6 Sample invoice

For preview and test generation before any real invoice exists: an unsaved `InvoiceContext` with number `B000`, today as the issue date, due date today + 14 days, the event's first fee currency (or `USD`), and one line per active `EventFee` of the event. If there are no fees, two fixed lines ("Registration fee" 100.00, "Accommodation" 250.00). Customer = the target user (preview) or the requesting admin (test PDF). Nothing is persisted except the test `GeneratedDocument`.

### 3.7 Permissions

| Action | Who |
| --- | --- |
| Create/edit the invoice template, preview, test PDF | Event admin (as for every document template today) |
| Issue / cancel / mark paid / **regenerate PDF** from the Invoices page | Treasurer or event admin (`is_event_treasurer`, unchanged) |
| Download an invoice PDF | The invoice's customer, or a treasurer/event admin of its event |
| See invoice PDFs in the template's results list, regenerate/resend there | Event admin (existing `GeneratedDocumentListAPI` rules) |

### 3.8 Frontend UX

**Documents list (`DocumentsAdmin.js`).** The "+ New document" button stays. The new-document Details tab gets a "Document type" choice, *Standard document* / *Invoice*, shown only when creating. Invoice templates show an "Invoice" badge in the list in place of "Self-service / Admin-generated only". If the event already has an active invoice template, the Invoice option is disabled with the hint "This event already has an invoice template."

**Template editor for an invoice template (`DocumentTemplateEditor.js` and tabs):**

- *Details*: hides self-service, delivery mode, email template key and eligibility. Shows a short note: "Invoices are emailed with the Invoice email (Emails page) when they are issued." Filename pattern stays, with the hint `invoice_{invoice.number}.pdf`.
- *Template files*: Google Docs only. Above the variant list, a help panel lists the `{invoice.*}` and `{line.*}` placeholders from 3.2. It explains the repeating table row and links to a sample Doc if the maintainers provide one (see section 9).
- *Linked forms*: unchanged (e.g. a billing address question on the registration form).
- *Placeholders*: unchanged component. `invoice.*`/`line.*` rows show source "invoice" / "invoice line item". The "Test with a real person" panel shows the line-item rows as a small table and labels whether a real or sample invoice was used.
- *Generate*: replaced, for invoice templates, by a "Generate test PDF" button (sample invoice, downloads the result) and the existing results table, which shows every invoice PDF generated from this template.

**Invoices admin (`InvoiceAdminListComponent.js`):**

- A warning banner when `has_invoice_template` is false: "This event has no invoice template, so invoices are emailed without a PDF. Set one up under Documents." It links to `/<event>/documentsAdmin` for event admins. Treasurers who aren't event admins get the text without the link.
- The invoice-number link downloads through the new authenticated endpoint (blob fetch, as in `documentsService.downloadDocument`), in place of `getDownloadURL`.
- A "PDF" column: *Ready* / *Generating…* / *Failed* / *None*, plus a "Regenerate PDF" action in the row's actions.

**Offer page (`OfferComponent.js`).** "View Invoice" downloads through the new endpoint. While `pdf_status` is `pending` it reads "Invoice being prepared…" and is disabled. When it is `none`/`failed` the button is hidden, and "Pay Online" still works.

### 3.9 i18n, accessibility and edge cases

- All new strings use `t()`, with en and fr entries in `webapp/public/locales/{en,fr}/translation.json`. Payment status words for `{invoice.status}` live in the backend, beside the existing `_t()` pairs.
- `{invoice.*}` dates and money follow the generated document's language (`event.resolve_language(recipient_language(user, event))`, the same language the invoice email uses), so a French variant gets `1 500,00 ZAR` and French month names.
- The invoice template is deleted or deactivated while invoices are pending: the worker finds no active variant, the row fails with `NO_MATCHING_VARIANT`, and the email goes out without a PDF (terminal failure rule).
- Treasurer batch of 50 offers: 50 one-row jobs drain over a few worker runs (`DOCUMENT_WORKER_BATCH_SIZE` / time budget). The request returns immediately.
- `Invoice` without an offer (none today): `invoice.event` is `None`. `request_invoice_pdf` logs a warning and returns `None`.
- Zero-total invoices (auto-paid at issue) still get a PDF, with `{invoice.status}` = Paid.

## 4. Decisions

- **Reuse `DocumentTemplate` with a `kind` column rather than a separate invoice-template model**: variants, scanning, preview, the results table and the worker all come for free. The cost is a few `kind == 'invoice'` branches.
- **Link PDFs with `GeneratedDocument.invoice_id`, not `Invoice.generated_document_id`**: regeneration creates new rows, and the existing audit trail stays per row. The latest row wins.
- **One active invoice template per event**: issuing must be deterministic. Language differences use variants, and tag-based variants still work (e.g. a different layout for sponsored attendees).
- **Skip eligibility and form blockers for invoice generation**: the invoice already exists and the customer needs the PDF to pay. Blocking it on a tag rule would be a silent failure.
- **Keep the existing `invoice` email type rather than the generic document email**: admins have already customised it, and it carries `{invoice.*}`/`{offer.*}` fields the generic one doesn't.
- **Send the invoice email even when the PDF fails or there is no template**: the email has the payment link and total, and holding it back would block payment. Today a PDF failure aborts issuing and, on offer acceptance, returns an error after the acceptance has been saved.
- **Google Docs only for invoice templates**: the repeating table row uses the Docs API. Slides tables would need a second implementation for little benefit.
- **Generic `{line.*}` row repeat lives in `google_client`, driven by `ResolutionResult.rows`**: it keeps the mechanism document-agnostic so it can be reused for other lists later, without designing that now.
- **Store new invoice PDFs in the default bucket under `documents/…`, not `indaba-invoices`**: same storage as every other generated document, and downloads go through an authenticated endpoint. Legacy PDFs keep working through the fallback.
- **No automatic regeneration on payment or due-date change**: the PDF records the invoice as issued, which matches today's behaviour. Treasurers can regenerate on demand.
- **Event admins configure the template. Treasurers can regenerate but not edit it**: this matches who manages Documents today, and the issue asks for event admins.
- **Delete `api/app/invoice/generator.py` outright**: with the API key gone, nothing else uses it. The maintainers should also revoke that key at invoice-generator.com, since it stays in git history (section 8).

## 5. Open questions

1. **How should multiple line items be laid out in the template?**
   - A: **Repeating table row** (3.3). The admin marks one table row with `{line.*}` and Baobab clones it per item. Each item is a proper row with aligned columns. Costs about 150 lines of Docs API code (two extra `documents.get` calls and one extra `batchUpdate` per invoice), it can only be tested against mocks in CI, and character-level styling inside the row is lost.
   - B: **Joined list placeholders**: `{invoice.line_names}`, `{invoice.line_amounts}`, … each replaced by newline-separated text (one paragraph per item) in a single cell. Works with today's `replaceAllText` and in Slides, with almost no new code. Columns only line up while no item's text wraps, so a long description breaks the alignment.
   - C: **Fixed slots** `{line1.name}` … `{line5.amount}`, blank when unused. Trivial, but leaves empty rows and caps the item count.
   - Recommendation: **A**. It is the only option that looks like a real invoice whatever the item count. B could be added cheaply alongside it as a fallback later.

2. **What happens when an invoice is issued for an event with no invoice template?**
   - A: **Issue it without a PDF** (email with payment link and total only), and warn on the Invoices page. Payment never blocks on configuration.
   - B: **Block issuing** until a template exists: `InvoiceAdminAPI` returns 400, and accepting a paid offer fails. Clear, but a candidate accepting an offer would hit an error caused by admin setup.
   - C: **Organisation-wide default template**: a Google Doc ID configured per organisation (on Organisation settings, #1428), used when the event has none. Needs a new organisation column and UI.
   - Recommendation: **A** now. C is a natural follow-up if many events forget to set one up.

3. **Generate invoice PDFs synchronously in the request, or through the bulk generation worker?**
   - A: **Worker** (3.4). Every invoice PDF is a one-row job drained by `/api/v1/tasks/document-generation`, and the email goes out when the row finishes. Offer acceptance and treasurer batches return immediately, and Google outages are retried. The email arrives up to about a minute later, and the "View Invoice" button shows "being prepared" briefly.
   - B: **Synchronous**, as today. The email is immediate and the code is simpler (no worker hook). Each invoice adds roughly 4–8 s of Google calls to the request, so a treasurer batch of 20+ offers risks the request timeout, and a Google error is only retried by hand.
   - Recommendation: **A**. The worker already exists for exactly this. The delay only affects the email, not the invoice record or payment link.

## 6. Implementation plan

### Task 1: Data model and template kind

- **Depends on:** none
- **Files:** `api/app/documents/models.py`, `api/app/invoice/models.py`, `api/migrations/versions/<rev>_invoice_document_template.py`, `api/app/documents/api.py` (template list/detail serialisers and create/update, variant create), `api/app/utils/errors.py`, `api/app/documents/tests/test_api.py` (or a new `test_invoice_templates.py`)
- **Change:** Add `DocumentTemplate.kind` (`String(16)`, not null, `server_default='standard'`) and `GeneratedDocument.invoice_id` (nullable FK to `invoice.id`, indexed) with the relationship. Add `Invoice.event` and `Invoice.latest_pdf` properties. Template create accepts `kind`. Update rejects a change of kind. For `kind='invoice'`, force `self_service=False` and `delivery_mode='none'`, and clear `eligibility_expression`/`email_template_key`. Reject a second *active* invoice template for the same event (on create, and on update that sets `is_active=true`) with a new `INVOICE_TEMPLATE_EXISTS` (409). Reject `google_file_type='presentation'` variants on invoice templates (400). Serialise `kind`. Exclude invoice templates from `DocumentAvailableAPI` and reject them in `DocumentRequestAPI`, `DocumentTemplatePreflightAPI` and `DocumentTemplateBulkGenerateAPI`, and in `DocumentGenerateAPI` unless `sample_invoice` is true (the sample path itself comes in Task 3, so return 400 for now).
- **Acceptance criteria:**
  - Migration upgrades and downgrades cleanly with `flask db upgrade` / `downgrade` on the dev DB. Existing templates get `kind='standard'`.
  - Creating an invoice template with `self_service: true` stores `false`.
  - A second active invoice template for the same event → 409. One in another event → 201.
  - The available-documents list never contains an invoice template.
- **Tests:** create invoice template (fields forced); duplicate active → 409; inactive duplicate allowed; kind change → 400; Slides variant on invoice template → 400; bulk/preflight/request on invoice template → 400; available list excludes it; non-admin create → 403.

### Task 2: Invoice placeholders in the resolver

- **Depends on:** Task 1
- **Files:** `api/app/documents/resolver.py`, new `api/app/invoice/placeholders.py` (`InvoiceContext` with `from_invoice(invoice, organisation, language)` and `sample(event, user, language)`), `api/app/documents/tests/test_resolver.py` (or new `test_invoice_placeholders.py`)
- **Change:** Add `invoice` and `line` to `RESERVED_NAMESPACES`. `PlaceholderResolver(..., invoice_context=None)`. Resolve `invoice.<key>` from the context for the keys in design 3.2. Add `ResolutionResult.rows` (list of `{raw_occurrence: rendered}` per line item) and keep `line.*` occurrences out of `values`. Add `line_items` to `snapshot`. On a standard template, or with no context, `invoice.*`/`line.*` give `PLACEHOLDER_NOT_RESOLVABLE` with "Only available on invoice templates". `describe_placeholders`/`_is_defined_anywhere` mark known invoice/line keys as defined on invoice templates. A null `line.description` renders as `''` without a missing-value error. Filters apply to both namespaces. Money uses `app.email_template.engine.format_money`.
- **Acceptance criteria:**
  - `{invoice.total}` for a 1500 ZAR invoice → `1,500.00 ZAR` (en), `1 500,00 ZAR` (fr).
  - A variant containing `{line.name}` and `{line.amount}` with 3 line items → `rows` has 3 dicts in line-item order, and `values` has no `line.` keys.
  - `{invoice.due_date|date:%Y-%m-%d}` renders the due date.
  - `{invoice.vat}` → not resolvable.
  - `InvoiceContext.sample` with no event fees gives the two fixed lines.
- **Tests:** each bullet above, plus the standard-template rejection and `describe_placeholders` output for an invoice template.

### Task 3: Repeating rows in Google Docs generation and the invoice pipeline

- **Depends on:** Task 2
- **Files:** `api/app/documents/google_client.py`, `api/app/documents/generator.py`, `api/app/documents/worker.py`, `api/app/documents/api.py` (`DocumentGenerateAPI` `sample_invoice`, `DocumentTemplatePreviewAPI`, regenerate/resend for invoice rows), `api/app/documents/tests/test_google_client.py`, `test_generation.py`, `test_worker.py`
- **Change:** `generate_pdf(..., repeat_rows=None)` implements design 3.3 (find the row containing `{line.`, `insertTableRow` × (n−1), fill the new rows with `{line#k.…}` text, rewrite the original row to `line#0`, then one `replaceAllText` batch covering scalars and every row token). It raises `LineItemRowNotFound` when `repeat_rows` is given and no table row has `{line.`. In `_run_pipeline`, when `generated_document.invoice_id` is set (or a sample context is passed): skip eligibility and blockers, build the resolver with the invoice context, pass `rows` as `repeat_rows` when the variant has `line.*` placeholders, and default the filename to `invoice_<number>.pdf`. Map `LineItemRowNotFound` to `GenerationError('LINE_ITEMS_ROW_NOT_FOUND', …)`. Skip the generic delivery email for invoice templates (`delivery_mode` is already `none`). Add the after-terminal-state hook that calls `app.invoice.documents.queue_invoice_email` when the job's `recipient_selection.send_email` is true. A stub that Task 4 fills in is fine: define the function in Task 4's module now, with a body that just logs. `DocumentGenerateAPI` with `sample_invoice: true` on an invoice template generates synchronously for the requester with `InvoiceContext.sample`, never emails, and returns the serialised row. Preview on an invoice template uses the target's latest valid invoice for the event, else the sample, and returns `rows` and `invoice_source`. Regenerate on an invoice row creates a new invoice row without email. Resend on an invoice row calls `queue_invoice_email`.
- **Acceptance criteria:**
  - With a mocked Docs service holding a 3-column table whose second row has `{line.*}`, generating for 3 items issues 2 `insertTableRow` requests and `insertText` into the 6 new cells. The final `replaceAllText` batch contains a request for every `{line#k.…}` token and no `{line.` text remains un-replaced.
  - A template with `{line.name}` in a paragraph (not a table) fails with `LINE_ITEMS_ROW_NOT_FOUND` and the temporary copy is still deleted.
  - An invoice row for a user who fails the template's tag rule still generates.
  - A worker-processed invoice row with `send_email` calls `queue_invoice_email` once on success, once on terminal failure, and not on a retryable failure with attempts left.
- **Tests:** the bullets above (Google services mocked as in the existing `test_google_client.py`); sample-invoice generate returns 201 and queues no outbox message; preview returns `invoice_source: 'sample'` for a user without invoices and `'invoice'` with one; non-admin sample generate → 403.

### Task 4: Issue invoices through the document pipeline; remove the external generator

- **Depends on:** Task 3
- **Files:** new `api/app/invoice/documents.py`, `api/app/invoice/service.py`, delete `api/app/invoice/generator.py`, `api/app/offer/api.py` (only if its exception handling needs adjusting), `api/app/invoice/tests.py`, `api/app/offer/tests.py`
- **Change:** Implement `active_invoice_template`, `request_invoice_pdf(invoice, requested_by_user_id, send_email)` (one `DocumentGenerationJob` with `recipient_selection={"type": "invoice", "invoice_id": …, "send_email": …}`, `total_count=1`, and one pending `GeneratedDocument(invoice_id=…, user_id=<offer user>, language=recipient_language(user, event))`; returns `None` when there is no active template or no event), and `queue_invoice_email(invoice, generated_document=None)` (the existing `queue_email('invoice', …)` call, attaching `Attachment(row.storage_blob_name, row.filename)` from the default bucket when the row is `GENERATED`). Rewrite `issue_invoice_for_offer` per design 3.4. Remove the `/tmp`, `INVOICE_BUCKET` upload and `generator` code. Delete `generator.py`. Make sure `grep -r invoice-generator api/` finds nothing.
- **Acceptance criteria:**
  - Accepting a paid offer, or a treasurer issuing for 3 offers, creates the invoices and one pending invoice `GeneratedDocument` each, makes no outbound HTTP call, and returns success.
  - With no invoice template, issuing queues the `invoice` email immediately with no attachment.
  - After the worker processes a row (Google mocked), exactly one `invoice` outbox message exists for that invoice, with the PDF attachment.
- **Tests:** the bullets above. Update the existing invoice/offer tests that patched storage for the old upload. Zero-total invoice still auto-paid and gets a pending PDF row.

### Task 5: Invoice PDF download and regenerate endpoints

- **Depends on:** Task 4
- **Files:** `api/app/invoice/api.py`, `api/app/invoice/mixins.py`, `api/app/routes.py`, `api/app/utils/errors.py`, `api/app/invoice/tests.py`
- **Change:** Add `GET /api/v1/invoice/pdf?invoice_id=` (`InvoicePdfAPI`): customer (email match) or treasurer of `invoice.event`. It streams `invoice.latest_pdf` from the default bucket, else the legacy `invoice_<number>.pdf` blob from `indaba-invoices` if it exists, else `404 INVOICE_PDF_NOT_AVAILABLE`. Add `POST /api/v1/invoice-admin/pdf` `{event_id, invoice_id}` (`InvoicePdfRegenerateAPI`): treasurer only. The invoice must belong to the event. Calls `request_invoice_pdf(…, send_email=False)` and returns 400 `NO_INVOICE_TEMPLATE` when it returns `None`. Add `pdf_status` to `invoice_fields` and `invoice_list_fields`, and `has_invoice_template` to each item of `InvoiceAdminListAPI` (the response stays a bare array).
- **Acceptance criteria:**
  - The customer and a treasurer get the PDF. Another applicant gets 403, as does a treasurer of a different event.
  - A legacy invoice with only an `indaba-invoices` blob still downloads.
  - Regenerate by a non-treasurer → 403. With no template → 400. Otherwise a new pending row and no email.
- **Tests:** the bullets above, with storage mocked.

### Task 6: Documents admin UI for invoice templates

- **Depends on:** Tasks 1–3
- **Files:** `webapp/src/pages/documents/DocumentsAdmin.js`, `DocumentTemplateEditor.js`, `components/DetailsTab.js`, `components/VariantsTab.js`, `components/PlaceholdersTab.js`, `components/GenerateTab.js`, `webapp/src/services/documents/documents.service.js`, `webapp/public/locales/{en,fr}/translation.json`
- **Change:** As design 3.8 "Documents list" and "Template editor": the kind choice on create (disabled when an active invoice template exists), the Invoice badge, hidden fields on Details, Docs-only plus the placeholder help panel on Template files, line-item rows and the real/sample label in the Placeholders preview, and the Generate tab replaced by "Generate test PDF" plus the results table for invoice templates. All strings translated.
- **Acceptance criteria:** `pnpm run build` passes. Standard templates look and behave exactly as before.
- **Verification:** scenarios 1, 2 and 6.

### Task 7: Invoices admin and offer page UI

- **Depends on:** Task 5
- **Files:** `webapp/src/pages/invoices/components/InvoiceAdminListComponent.js`, `webapp/src/pages/offer/components/OfferComponent.js`, `webapp/src/services/invoices/invoices.service.js`, `webapp/public/locales/{en,fr}/translation.json`
- **Change:** As design 3.8 "Invoices admin" and "Offer page": the no-template banner, authenticated blob download for invoice numbers and "View Invoice", the PDF status column, the "Regenerate PDF" action, and the pending/none states on the offer page. Remove the `getDownloadURL(… 'indaba-invoices')` uses.
- **Acceptance criteria:** `pnpm run build` passes. No `indaba-invoices` string remains in `webapp/src`.
- **Verification:** scenarios 3, 4 and 5.

## 7. Verification scenarios

The seed has no event fees, offers, invoices or treasurer. Scenarios 3–5 need an event fee on `agent-test` and an offer with `payment_required` for `claude-applicant@baobab.test`, created through the offer admin UI or API (or `psql`, recorded and reverted). Real PDF content needs Google Docs credentials and a template Doc shared with the service account. Without them, scenarios marked **(Google)** can only check the UI states and the failed-generation path.

| # | Role | Start at | Steps | Expected |
| --- | --- | --- | --- | --- |
| 1 | Event admin | `/agent-test/documentsAdmin` | + New document → type *Invoice* → key `invoice`, name "Invoice" → Save | Template saved. The Details tab hides self-service, delivery and eligibility. The list shows an "Invoice" badge. Starting another new document shows *Invoice* disabled with the hint. |
| 2 | Event admin | Invoice template → Template files / Placeholders **(Google)** | Add a Google Doc containing `{invoice.number}`, `{invoice.total}` and a table row `{line.name}` / `{line.amount}` → Analyse → Test with `claude-applicant` | Placeholders listed as defined, with source "invoice" / "invoice line item". The preview shows sample-invoice values and a line-item table, labelled "Sample invoice". Adding a Google Slides file is rejected with "Invoice templates must be Google Docs". |
| 3 | Event admin (treasurer rights) | `/agent-test/invoices-admin` | With no invoice template active (deactivate scenario 1's), issue an invoice for the applicant's offer | Banner "This event has no invoice template…". The invoice appears with PDF *None*. The outbox has an `invoice` email with no attachment. |
| 4 | Event admin | `/agent-test/invoices-admin` **(Google)** | Reactivate the template → "Regenerate PDF" on the invoice → wait for the worker (or call `/api/v1/tasks/document-generation`) → click the invoice number | PDF column goes *Generating…* → *Ready*. The download is a PDF with one row per line item and the right total. |
| 5 | Applicant | `/agent-test/offer` | Open the offer with the invoice | "View Invoice" downloads the PDF when ready (or is hidden when PDF is *None*). "Pay Online" is present either way. |
| 6 | Applicant (negative) | `/agent-test/documents` | Open My Documents | The invoice template is not listed. `GET /api/v1/invoice/pdf?invoice_id=<another user's invoice>` returns 403. |
| 7 | `user` (no roles, negative) | `/agent-test/invoices-admin` | Open the page, and call `POST /api/v1/invoice-admin/pdf` | Forbidden on both. |

## 8. Migration and rollout

- One migration: `document_template.kind` (not null, server default `'standard'`) and `generated_document.invoice_id` (nullable FK, index). No backfill. Existing invoices keep their legacy PDFs, served by the fallback in `GET /api/v1/invoice/pdf`.
- **Before deploying**, each event that will issue invoices needs an invoice template set up and tested ("Generate test PDF"). Otherwise invoices go out without a PDF (or, depending on open question 2, are blocked). The release notes should say so.
- The bank details and logo hardcoded in `generator.py` (`_NOTES`) move into the template Doc. The maintainers should copy them into the first template.
- **Revoke the invoice-generator.com API key** that is hardcoded in `api/app/invoice/generator.py`. Deleting the file doesn't remove it from git history.
- The `indaba-invoices` bucket stays for legacy PDFs. No new objects are written there.

## 9. Noticed, not changed

- `GET /api/v1/file` serves any blob from any named bucket without authentication (`api/app/files/api.py`; organisation resolution is skipped for it in `api/app/__init__.py`). Legacy invoice PDFs (`invoice_B001.pdf`, … with sequential numbers) can be fetched by anyone who guesses the name. This design stops linking to them that way, but the endpoint itself needs a separate fix.
- `InvoiceAdminListComponent` links to `invoice_<number>` without `.pdf`, so the admin link points to a blob that doesn't exist. It is superseded by Task 7.
- In `OfferAPI.put`, a failure while issuing the invoice returns `ADD_OFFER_FAILED` after the candidate's acceptance was already committed. With this design, PDF problems no longer raise there, but other failures still would.
- A sample invoice-template Google Doc, shared read-only, would make setup much easier. Someone with access to the organisation's Drive would need to create it.
