# Test mode for forms — Design Doc

2026-12-10 · Drafted by Claude for #1480 · Revised 2026-12-12 after review

## 1. Summary

Organisers can put an application, review or registration form into **test mode**. In test mode the form stays closed to the public, but a chosen group of testers can fill it in and submit it end to end, confirmation emails included. Every response created in test mode is marked as a test response. Test responses are kept out of statistics, review assignment, offer candidates and bulk recipient lists. Test reviews can be done on real applications as well as test ones, so a review form can be tested after the application form has opened and its test applications have been deleted. An organiser can delete all of a form's test responses with one action.

**Goals**

- A form has three states an organiser can pick from: **Closed**, **Testing (testers only)** and **Open**.
- In Testing, testers can create, edit, submit and withdraw responses. Everyone else gets the same "closed" behaviour as today.
- This works for the three typed forms (application, review, registration) and for generic forms, because they all share the same response endpoints.
- Test reviews can target any submitted application, real or test, and never count towards a real application's reviews or scores.
- Test responses are visibly marked in the admin response list and left out of everything that drives real decisions.
- Organisers, like everyone else, can only fill in a form while it is Open or, as testers, in Testing.
- An organiser can delete every test response of a form, with a count shown first, without emailing the testers.

**Non-goals**

- **Legacy forms** (`ApplicationForm`, `ReviewForm`, `RegistrationForm`, used when `Event.uses_new_forms` is false). New events default to the new system (`events/models.py` L74, `default=True`). The legacy application endpoints don't even enforce their own `is_open`, so test mode there would mean fixing the legacy gating first. Legacy events can keep testing the way they do now.
- **Scheduled opening.** New-system forms open through `Form.is_open`, not through the event's date columns (`EventStatsAPI` comment, `events/api.py` ~L636). Tying test mode to dates is a separate feature.
- **Testing the outcome, offer and invitation-letter steps.** Those hang off `Outcome` / `Offer` rows keyed by user and event, not off form responses. Test mode doesn't create them or clean them up.
- **Deleting uploaded files** from test responses. The existing single-response delete doesn't delete them either. Storage cleanup applies to both and is a separate change.

## 2. Current state

| Layer | Where | Relevant detail |
| --- | --- | --- |
| Model | `api/app/forms/models.py` `Form` L253 | `is_open` (bool, default true) is the only open/closed switch. There's also `is_active` (hidden from users), `visibility_expression` (tag rule), `form_type` (`application` / `review` / `registration` / NULL), `stage`, `settings` JSON. |
| Model | `forms/models.py` `FormResponse` L573 | `is_submitted`, `is_withdrawn`, `linked_response_id` (review → application), `parent_response_id`. There's no test flag. |
| Gating | `forms/api.py` `FormResponseAPI.post` L867, `.put` L964, `FormResponseSubmitAPI.post` L1117 | `if not form.is_open: return errors.APPLICATIONS_CLOSED` (403). Withdraw (L1284) has no open check. |
| Gating | `forms/api.py` L874, L985, L1057 | Form-level `visibility_expression` check through `VisibilityEvaluator.check_form_visibility`. |
| Gating | `forms/lifecycle.py` `check_can_respond` | Typed forms need `event.uses_new_forms`. Reviews can't be created directly (`REVIEWS_ARE_ASSIGNED`). Registration needs an invited guest row or an accepted offer (`NOT_ELIGIBLE_TO_REGISTER`). |
| Side effects | `lifecycle.on_submitted` / `on_withdrawn` | Queue `application-submitted` (plus every event admin for journals), `registration-received` and `withdrawal` emails. |
| Structure | `forms/api.py` `FormStructureAPI.get` L548 | The renderer loads this. It returns `serialize_form` (includes `is_open`). Non-admins need `is_active` and visibility. |
| Review | `forms/api.py` `FormReviewAssignmentAPI.post` L2112 | Picks random submitted, non-withdrawn applications for a reviewer by email, creates review `FormResponse`s, adds the `reviewer` role (`_ensure_reviewer_role`) and emails `reviews-assigned`. |
| Review | `forms/api.py` `FormResponseReviewsAdminAPI` L2423 | Per-application reviewer list (`get`), assign one reviewer by email (`post`, refuses if that reviewer already has a non-withdrawn review of it) and remove an unsubmitted assignment (`delete`, looks the review up by reviewer and application with `.first()`). Used by `applicationFormResponse/ApplicationFormResponsePage.js`. |
| Review | `forms/reviews_api.py` `ReviewerAssignmentListAPI` L64, `ReviewerAssignmentDetailAPI` L109, reviewer history ~L180 | Reviewer queue, detail and submitted-review history. Returns `is_open` of the review form. |
| Admin access to closed forms | `applicationModel/api.py` `ApplicationFormAPI.get` L122; `FormRenderer.js` `isPreview` L496, L542; `forms/api.py` `FormStructureAPI.get` L559 | Legacy only: event admins can load the legacy application form outside the event's application dates. New system: no admin bypass for filling in. Admins get the same 403 `APPLICATIONS_CLOSED` from create, edit and submit. The editor's **Preview** renders a closed form read-only with a warning and can't submit. `FormStructureAPI.get` lets admins read inactive or tag-hidden forms, which is viewing, not responding. |
| Delete | `forms/api.py` `FormResponseDetailAdminAPI.delete` L1700 | Event admin hard-deletes one response, cascades its reviews, unlinks other links and always queues `form-response-deleted` to the respondent. Refuses review-form responses. |
| Queries over responses | `forms/stats.py`, `forms/review_dashboard.py`, `forms/api.py` (`_filtered_admin_response_query`, `FormResponseStatsAPI`, `FormResponseExportAPI`, `EventFormResponsesSummaryAPI`, `FormReviewSummaryAPI`), `offer/api.py` `_submitted_applicants` L441, `users/repository.py` `_application_responses` L41, `documents/recipients.py` `_user_ids_with_form_submitted` L39, `documents/eligibility.py` L44 | Places that treat responses as real applicants. Each needs a test filter (see Design). |
| Roles | `api/app/users/models.py` L104–145, `events/models.py` `EventRole` L452 | String roles: `admin`, `reviewer`, `treasurer`, `registration-admin`, `registration-volunteer`, `programme-editor`, `comms-officer`, `form-viewer`. `_has_admin_role` lets site admins (`AppUser.is_admin`) pass every role check. |
| Frontend | `webapp/src/pages/formEditor/components/FormSettingsPanel.js` ~L180 | "Form Status" section: toggles **Form is open** and **Form is active**. |
| Frontend | `webapp/src/pages/formRenderer/FormRenderer.js` L496, L542 | When `!form.is_open`, shows "This form is currently closed for submissions." (preview gets a warning banner instead). |
| Frontend | `webapp/src/pages/applicationForm/Application.js` L11, `registration/Registration.js` L37 | `/apply` redirects new-system events to `/<event>/forms/<application_form_id>` with no date check. `/registration` checks `event.is_registration_open` (dates) before redirecting. |
| Frontend | `webapp/src/pages/formReviews/ReviewQueuePage.js` L63, `ReviewPage.js` L215 | Closed banner when `!data.is_open`. The review is read-only when `!data.review_form.is_open`. |
| Frontend | `webapp/src/pages/formConfig/components/FormTypeCard.js` L109, `formManagement/components/FormManagementComponent.js` L149 | Open / Closed badge per form. |
| Frontend | `webapp/src/pages/formResponseList/components/FormResponseListComponent.js` | Admin response list (filters, per-response delete). |
| Frontend | `webapp/src/pages/eventRoleAdmin/components/EventRoleAdminComponent.js` L134 | Role `<select>` with one `<option>` per role. |

## 3. Design

### Data model

Two new columns. No new tables.

```python
# Form
# True while the form is closed to the public but open to testers.
# Ignored when is_open is True.
test_mode = db.Column(db.Boolean(), nullable=False, default=False, server_default='false')

# FormResponse
# Set once, at creation, when the response was created through test access.
is_test = db.Column(db.Boolean(), nullable=False, default=False, server_default='false')
```

The form's state is derived from the pair:

| `is_open` | `test_mode` | State | Who can respond |
| --- | --- | --- | --- |
| false | false | Closed | nobody |
| false | true | Testing | testers |
| true | any | Open | everyone allowed today |

`Form.is_open` keeps its meaning, so every existing reader (`EventStatsAPI`, `FormTypeCard`, reviewer queue, ...) still treats a form in Testing as closed, which is correct for the public. When the form is set to Open, the API also clears `test_mode`, so the stored pair stays unambiguous.

A response is a test response because of **how it was created**, not because of who created it. Using the flag, rather than deriving it from "the respondent is a tester", means:

- an organiser who later applies for real while the form is open isn't hidden;
- removing someone's tester role doesn't turn their test data into real data.

### Who is a tester

A new event role **`form-tester`**, plus every event admin. Site admins pass too, through `_has_admin_role`.

```python
# api/app/users/models.py
def is_form_tester(self, event_id):
    return self._has_admin_role(event_id, 'form-tester') or self.is_event_admin(event_id)
```

This matches how the other roles (`form-viewer`, `comms-officer`) are granted, so organisers add testers on the existing **Event Roles** page. Being a tester gives no admin rights.

### Access rules

A new helper in `forms/lifecycle.py` is the single place that decides test access:

```python
def has_test_access(form, user_id):
    """True when `form` is in Testing and `user_id` is a tester of its event."""
    if form.is_open or not form.test_mode:
        return False
    user = user_repository.get_by_id(user_id)
    return bool(user and user.is_form_tester(form.event_id))
```

How the response endpoints in `forms/api.py` change:

| Endpoint | Today | With test mode |
| --- | --- | --- |
| `FormResponseAPI.post` (create) | 403 if `!is_open` | Allowed if `has_test_access`; the new response gets `is_test=True`. |
| `FormResponseAPI.put` (edit) | 403 if `!is_open` | Allowed if `has_test_access` and the response belongs to the caller (already checked). |
| `FormResponseSubmitAPI.post` | 403 if `!is_open` | Allowed if `has_test_access`. |
| `FormResponseWithdrawAPI.post` | no open check | unchanged |
| Form-level `visibility_expression` (create, edit, get, structure) | enforced | Skipped when `has_test_access`, so testers can try a tag-restricted form without holding the tag. Section and question tag rules still apply to the tester's own tags. |
| `check_can_respond`, registration eligibility | invited guest or accepted offer required | Skipped when `has_test_access`, so organisers can test registration without an offer. |
| `check_can_respond`, review create | always 403 | unchanged; test reviews come from assignment (below). |

Replace the repeated `if not form.is_open: return errors.APPLICATIONS_CLOSED` with one helper:

```python
def check_open_for(form, user_id):
    """APPLICATIONS_CLOSED unless the form is open, or in Testing for this tester."""
```

Pass a `test_access` flag into `check_can_respond(form, user_id, creating=False, test_access=False)` rather than having it look up the user again.

A test response created in Testing **stays editable by its tester only while the form is in Testing**. Once the form is Open, the tester edits it under the normal rules; it is still flagged `is_test`. Once the form is Closed, nobody can edit it, the same as any other response.

`multiple_responses=False` still applies. A tester who wants to apply for real after the form opens deletes their test response first (or the organiser bulk-deletes all test responses).

### Admin access to closed forms

Test mode is the only way anyone, organisers included, fills in a form that isn't Open. In the new form system this needs no removal: `FormResponseAPI.post`/`put` and `FormResponseSubmitAPI.post` already return 403 to admins on a closed form, and `check_open_for` becomes the single place that decides. Two related behaviours stay as they are:

- **Editor Preview** (`FormRenderer` with `isPreview`) keeps rendering a closed form read-only with its warning banner. It never submits, so it isn't a way to fill in the form. Its banner text gains a pointer to test mode: "…submissions are disabled. Switch the form to Testing to try submitting it."
- **Legacy `ApplicationFormAPI.get`** (`applicationModel/api.py` L122) still lets event admins load a legacy application form outside the application dates. It is legacy-only and out of scope (see Non-goals), and it only loads the form; legacy response endpoints don't check dates for anyone.

### Testing reviews

Reviewers can't create review responses; organisers assign them. Testing a review form therefore means assigning **test reviews** to testers. A test review can be of **any submitted application, real or test**, so an organiser who built and tested the application form, deleted its test responses and opened it can still test the review form against real applications.

A test review is a review `FormResponse` with `is_test=True`. It is set at assignment and never changes, like any other test response.

**Bulk assignment.** `FormReviewAssignmentAPI.post` takes an optional `"test": true`:

- When `test` is false (the default), nothing changes for real reviewers, except that test data is ignored: candidates exclude test applications, and test reviews count neither towards `num_reviews_required` ("fully assigned") nor towards "already assigned to this reviewer". Real reviewers never get a test application, and a test review never uses up a real review slot.
- When `test` is true:
  - the review form must be in Testing and the reviewer must be a tester (400 otherwise);
  - candidates are all submitted, non-withdrawn applications, **real and test**, excluding the reviewer's own and any application this reviewer already has a review of (real or test);
  - the `num_reviews_required` cap is not applied, so several testers can review the same application;
  - the created reviews get `is_test=True`.

**Single assignment.** `FormResponseReviewsAdminAPI` (the reviewer panel on an application's admin page) takes the same flag:

- `post` accepts `"test": true`, with the same Testing and tester checks. The "already assigned" check for a real assignment ignores the reviewer's test reviews; for a test assignment it counts any review by that reviewer.
- `get` returns `is_test` per review, so test reviews are badged and their scores aren't mistaken for real ones.
- `delete` accepts `is_test` (default false) to pick which of the reviewer's reviews to remove. A test review can be removed even after it is submitted; a real one still can't.

`_ensure_reviewer_role` still runs as it does today. `_require_reviewer` in `reviews_api.py` already admits event admins, so this only adds a role for non-admin `form-tester`s. Removing test data doesn't remove that role, because the person may be a real reviewer too.

A non-admin tester assigned a test review of a real application sees that applicant's answers, exactly as a reviewer does. Assignment is an explicit admin action naming the person, the same trust decision as assigning a real reviewer.

`ReviewerAssignmentListAPI` and `ReviewerAssignmentDetailAPI` add `test_access: bool` (from `has_test_access(review_form, user)`) next to `is_open`. They also add `is_test` per assignment, and the reviewer history adds `is_test` per review, so the UI can label test reviews.

### Emails

Test responses fire the normal `on_submitted` / `on_withdrawn` emails to the tester. Seeing the confirmation email is part of testing a form. Two exceptions:

- **Journal admin copy.** For `EventType.JOURNAL`, `application-submitted` also goes to every event admin. For a test response, skip the admin copies; the tester still gets theirs.
- **Deletion notice.** Deleting test responses (single or bulk) never queues `form-response-deleted`.

`reviews-assigned` is still sent on a test assignment, because it is part of the review flow.

### Excluding test responses

Add one query helper and use it wherever responses stand for real people:

```python
# api/app/forms/system.py
def exclude_test(query):
    return query.filter(FormResponse.is_test == False)  # noqa: E712
```

| Call site | Behaviour |
| --- | --- |
| `forms/stats.py` (`application_stats`, `count_unallocated_reviews`, `review_stats`, `registration_stats`) | Exclude, on both the application and the review side. Dashboard counts are real only, and a test review of a real application doesn't make it look allocated. |
| `forms/review_dashboard.py` | Exclude test reviews and test applications. A real application's scores and review count come from real reviews only. |
| `forms/api.py` `FormReviewAssignmentAPI.get`/`post` (non-test), `FormReviewSummaryAPI`, `EventFormResponsesSummaryAPI`, `FormResponseStatsAPI` | Exclude. |
| `forms/api.py` `FormResponseReviewsAdminAPI.get`, `reviews_api.py` reviewer queue and history | Include, with `is_test` per review. These list individual reviews, not aggregates. |
| `offer/api.py` `_submitted_applicants` | Exclude. A tester must never appear as an offer candidate. |
| `users/repository.py` `_application_responses` | Exclude, so reminder emails to unsubmitted applicants don't reach testers. |
| `documents/recipients.py` `_user_ids_with_form_submitted`, `documents/eligibility.py` | Exclude. Bulk document generation goes to real respondents only. |
| `forms/api.py` `_filtered_admin_response_query` (list) | **Include**, with a new `is_test` filter (`true` / `false` / absent = all). `serialize_response_summary` and `serialize_response` add `is_test`. |
| `forms/api.py` `FormResponseExportAPI` | Exclude by default; `include_test=true` includes them and adds an "Test" column. |
| `events/status.py` `_latest_form_response` | Include. A tester sees the status of their own test application on the event page, which shows what applicants will see. |
| `documents/resolver.py` (a user's own answers into their own document) | Include. It only ever reads the caller's own responses. |

### API

**Form state.** `FormAPI.put`, `FormStructureAPI.put` and `FormListAPI.post` accept `test_mode` (bool). If the resulting `is_open` is true, `test_mode` is stored as false. `serialize_form`, `serialize_form_summary` and `EventFormConfigAPI._typed_form_data` return `test_mode` and `test_response_count` (admin serialisers only).

**Per-user access.** `FormStructureAPI.get` adds `test_access: bool` for the caller, so the renderer knows whether to show the form or the closed message without a second request.

**Bulk delete.**

```
DELETE /api/v1/forms/<form_id>/test-responses?event_id=<id>      @event_admin_required
→ 200 {"deleted": 7}
```

- Deletes every `FormResponse` of the form with `is_test=True`, with their answers and tags (existing cascades).
- If the form is an application form, it also deletes reviews linked to those responses (all of them, test or not, as the single delete does), and nulls `linked_response_id` / `parent_response_id` on other responses that point at them. Real reviews of a test application can't normally exist, since real assignment skips test applications.
- If the form is a review form, it deletes its test reviews only. The applications they review, real or test, are untouched.
- It sends no emails.
- It works in any form state.

The deletion code is shared with `FormResponseDetailAdminAPI.delete`. Move its body into `_delete_response(response)` in `forms/api.py`. The single delete also changes in two ways:

- it no longer emails when `response.is_test`;
- it allows deleting a review-form response when it `is_test`.

**Preview count.** `GET /api/v1/forms/<form_id>/responses/stats` adds `test` (count of test responses), so the delete dialog can say how many will go.

### Permissions

| Action | Who |
| --- | --- |
| Set a form to Testing / Open / Closed | Event admin (`form_admin_required`, unchanged) |
| Respond to a form in Testing | `form-tester` role, event admin, site admin |
| Fill in a form that isn't Open | Nobody, except testers while it is in Testing (no separate admin bypass) |
| Assign test reviews (bulk or per application) | Event admin; the target reviewer must be a tester |
| Bulk delete test responses | Event admin |
| See test responses in the admin list | Event admin and `form-viewer` (unchanged list access) |

### Frontend UX

**Form settings** (`FormSettingsPanel.js`, "Form Status"). Replace the **Form is open** toggle with a three-option radio group:

- **Closed**: "Nobody can submit responses."
- **Testing**: "Only event admins and form testers can submit. Their responses are marked as tests."
- **Open**: "Anyone allowed by the form's rules can submit."

When Testing is selected, show a read-only **Test link** (`/<event>/forms/<id>`) with a copy button, because the event nav doesn't show Apply / Register links while the event dates are closed. **Form is active** stays as is. `formEditor/utils/apiTransform.js` and `FormEditorPage.js` pass `test_mode` through.

**Status badges.** `FormTypeCard.js` and `FormManagementComponent.js` show a third, amber **Testing** badge next to Open / Closed. When `test_response_count > 0`, they also show "N test responses".

**Renderer** (`FormRenderer.js`). The closed message stays unless `form.test_access`. With test access, render the form normally with a sticky amber banner at the top: **"Test mode: this form isn't open yet. Your response will be marked as a test and can be deleted by the organisers."** On a submitted test response, the banner reads "This is a test response."

**Registration entry point** (`Registration.js`). Skip the `is_registration_open` date check when `event.registration_form_id` is set and the redirect target would give test access. Simplest: for new-system events, always redirect to the form and let the renderer decide (the renderer already shows a closed message). This also removes a check that disagrees with the backend for new-system events.

**Reviews** (`ReviewQueuePage.js`, `ReviewPage.js`). Use `is_open || test_access` wherever `is_open` decides between closed and editable. Test assignments show a small **Test** badge in the queue.

**Review assignment UI.** The page that calls `POST /forms/<id>/review-assignments` (`ReviewAssignmentComponent.js`) gets an **"Assign as test reviews"** checkbox. It is visible only while the review form is in Testing, and it sends `test: true`. Its help text reads: "Test reviews can be of any application, don't count towards the required number of reviews, and can be deleted later."

**Application reviewer panel** (`ApplicationFormResponsePage.js`). While the active review form is in Testing, the "Assign reviewer" input gets a **Test review** checkbox that sends `test: true`. Test reviews in the list are badged **Test**, and their remove button works even when submitted (sending `is_test: true`).

**Editor preview** (`FormRenderer.js`, `isPreview`). The closed-form warning adds "Switch the form to Testing to try submitting it."

**Response list** (`FormResponseListComponent.js`):

- A **Test** badge on test rows.
- A filter (All / Real only / Tests only).
- When the form has test responses, a **Delete test responses** button. It opens a confirmation dialog: **"Delete N test responses? This also deletes reviews of these responses. This can't be undone."** After deleting, it shows a toast with the count and refreshes the list.

**Opening a form with test data.** When an admin switches a form to Open and `test_response_count > 0`, the settings panel shows an inline notice: **"This form still has N test responses. They're excluded from statistics and review assignment, but you may want to delete them first."** It includes a **Delete test responses** link (same dialog). Opening is not blocked.

**Event roles** (`EventRoleAdminComponent.js`). Add `<option value="form-tester">{t("Form Tester")}</option>`.

### i18n, accessibility and edge cases

- New strings go in `webapp/public/locales/{en,fr}/translation.json`: the three state labels and descriptions, "Testing", "Test", "Test link", "Copy", "Form Tester", the renderer banners, the delete dialog, the open-with-tests notice, "Assign as test reviews" and its help text, "Test review", the extended preview warning, the filter labels and "{{count}} test responses" (with plurals).
- The radio group uses a `<fieldset>`/`<legend>` so screen readers announce "Form status". The banner uses `role="status"`.
- **A tester's role is removed while the form is in Testing.** Their next save returns 403, like a closed form. Their existing test responses stay flagged.
- **A form goes from Testing back to Closed.** Testers lose access. Test responses remain until deleted.
- **A review form is in Testing while the application form is Open, with no test applications left.** This works: test assignment draws from real applications too.
- **A tester is later made a real reviewer of an application they test-reviewed.** Real assignment ignores test reviews, so they get a second, real review of it. The queue shows both, the test one badged. Bulk-deleting the review form's test responses removes the test one.
- **A test review exists when the review form goes Open.** It stays in the tester's queue, badged, and stays excluded from the dashboard and scores. The "Opening a form with test data" notice applies to review forms too.
- **Withdrawn test responses** are deleted by bulk delete like any other test response.
- **Concurrency.** Bulk delete runs in one transaction. If a tester creates a response in the same instant, it either is deleted or survives intact; both are fine.

## 4. Decisions

- **New form system only**: it is the default for new events, and legacy application endpoints don't enforce `is_open`, so there is nothing to bypass.
- **`test_mode` column alongside `is_open`, not a status enum replacing it**: every existing reader of `is_open` keeps working and treats Testing as closed for the public, with no migration of existing values.
- **The test flag is set at creation and never changes**: test data stays test data if roles change, and an organiser's real response isn't hidden.
- **Testers bypass form-level visibility and registration eligibility, but not section or question tag rules**: otherwise registration and tag-restricted forms couldn't be tested. Section rules still show the tester what someone with their own tags would see.
- **Confirmation emails are sent for test responses (except journal admin copies and deletion notices)**: checking the email is part of testing, and the admin copies and deletion notices would only be noise.
- **Testers are event admins plus a new `form-tester` event role** (review, was open question 1, option B): it covers non-admin testers using the Event Roles page organisers already know.
- **Test reviews can be of real applications as well as test ones** (review, replaces open question 2): otherwise an organiser who tested the application form, deleted its test responses and opened it has nothing left to test the review form on. Test reviews are flagged instead, and excluded from every review count and score.
- **No "Mark as test" action on existing responses** (follows from the above): with test reviews allowed on real applications it isn't needed, and it would make the test flag reversible by hand.
- **No Apply / Register nav links for testers; they use the test link from form settings** (review, was open question 3, option A): it keeps test mode out of the public event pages.
- **Test mode is the only way to fill in a form that isn't Open, for admins too** (review): the new form system has no admin fill-in bypass to remove; `check_open_for` becomes the single gate. Editor Preview stays because it is read-only. The legacy `ApplicationFormAPI.get` admin bypass stays because legacy forms are out of scope.
- **Test reviews come from an explicit "test" assignment, not self-assignment**: it reuses the existing bulk and per-application assignment flows and keeps real reviewers away from test data.
- **Test reviews skip the `num_reviews_required` cap and don't fill real review slots**: several organisers usually want to try the same application, and testing must not change who real reviewers get.
- **A non-admin tester assigned a test review of a real application sees that application**: assignment is an explicit admin choice naming the person, the same trust decision as assigning a reviewer.
- **Bulk delete is a hard delete, the same as the existing single delete**: the issue asks to remove test data, and soft delete would leave yet another flag to filter on.
- **Opening a form with test responses warns but doesn't block or auto-delete**: organisers sometimes want to keep a sample, and test responses are already filtered out everywhere that matters.
- **Testers see their own test application status on the event page**: it shows them what applicants will see, and only affects their own view.
- **Export excludes test responses unless asked**: exports feed selection spreadsheets, where test rows would be mistaken for applicants.

## 5. Open questions

None. The three questions from the first draft are answered and recorded under Decisions.

## 6. Implementation plan

### Task 1: Data model and migration

- **Depends on:** none
- **Files:** `api/app/forms/models.py`, `api/migrations/versions/<rev>_form_test_mode.py`, `api/app/users/models.py`
- **Change:**
  - Add `Form.test_mode` (Boolean, not null, default False, `server_default='false'`) and `FormResponse.is_test` (same). Add `test_mode=False` to `Form.__init__`.
  - Add `AppUser.is_form_tester(event_id)`, which returns true for the `form-tester` role, event admins and site admins (use `_has_admin_role`).
  - Write a migration with both columns. Set `down_revision` to the current `flask db heads`.
- **Acceptance criteria:**
  - `flask db upgrade` succeeds on the dev DB, and existing rows read `test_mode=false` / `is_test=false`.
  - `is_form_tester` is true for the `form-tester` role, `admin` and a site admin, and false for `reviewer`, `form-viewer` and no role.
- **Tests:** in `api/app/users/tests.py` (or the existing user model test module), cover `is_form_tester` for each role above.

### Task 2: Test access on the response endpoints

- **Depends on:** Task 1
- **Files:** `api/app/forms/lifecycle.py`, `api/app/forms/api.py`, `api/app/forms/tests/` (new `test_test_mode.py`)
- **Change:**
  - Add `has_test_access(form, user_id)` and `check_open_for(form, user_id)` to `lifecycle.py`.
  - Add a `test_access` keyword to `check_can_respond`, which skips registration eligibility when true.
  - In `FormResponseAPI.post`/`put`/`get` and `FormResponseSubmitAPI.post`, replace the `is_open` checks with `check_open_for`, and skip the form-level visibility check when the user has test access.
  - Set `is_test=True` on responses created through test access.
  - Accept `test_mode` in `FormAPI.put`, `FormStructureAPI.put` and `FormListAPI.post`; when the resulting `is_open` is true, store `test_mode=False`.
  - Return `test_mode` from `serialize_form` / `serialize_form_summary` / `EventFormConfigAPI._typed_form_data`. Return `test_access` from `FormStructureAPI.get`. Return `is_test` from `serialize_response` and `serialize_response_summary`.
  - In `lifecycle.on_submitted`, skip the journal admin copies for test responses.
- **Acceptance criteria:**
  - With `is_open=false, test_mode=true`, a `form-tester` and an event admin can create, edit and submit, and the response has `is_test=true`. A user without the role gets 403 `APPLICATIONS_CLOSED`.
  - With `is_open=false, test_mode=false`, testers get 403 too, and so does an event admin (create, edit and submit). There is no admin bypass.
  - With `is_open=true`, a tester's new response has `is_test=false`.
  - A tester can create a registration response in Testing without an offer or invited guest row. A normal user without one still gets 403 in Open.
  - A tester can respond to a form whose `visibility_expression` they don't satisfy, only while it is in Testing.
  - Setting `is_open=true` with `test_mode=true` stores `test_mode=false`.
  - `GET /structure` returns `test_access` true only for testers while the form is in Testing.
- **Tests:** in `api/app/forms/tests/test_test_mode.py`, cover each criterion above, including a journal event where the admin copy isn't queued for a test submission (check the outbox). Capture ids in `setUp` (see the CLAUDE.md note on `DetachedInstanceError`).

### Task 3: Exclude test responses from real-applicant queries

- **Depends on:** Task 2
- **Files:** `api/app/forms/system.py`, `api/app/forms/stats.py`, `api/app/forms/review_dashboard.py`, `api/app/forms/api.py`, `api/app/offer/api.py`, `api/app/users/repository.py`, `api/app/documents/recipients.py`, `api/app/documents/eligibility.py`, tests next to each
- **Change:**
  - Add `exclude_test(query)` to `forms/system.py`, and apply it at every "Exclude" call site in the §3 "Excluding test responses" table. In `stats.py` and `review_dashboard.py` this means excluding test reviews as well as test applications.
  - Add an `is_test` filter to `_filtered_admin_response_query`.
  - Make `FormResponseExportAPI` exclude test responses unless `include_test=true`, and add an "Is Test" column when they are included.
  - Add a `test` count to `FormResponseStatsAPI`, and `test_response_count` to the admin form serialisers.
- **Acceptance criteria:**
  - With one real and one test submitted application, `application_stats` reports 1 submitted.
  - With a real application that has one real and one test review (both submitted), `review_stats` counts 1 completed, `count_unallocated_reviews` counts only the real review as allocated, and the review dashboard shows one review and the real review's score for that application.
  - Offer candidates list only the real applicant.
  - The unsubmitted-reminder query (`get_all_with_unsubmitted_response_for`) ignores an unsubmitted test response.
  - Document recipients for "submitted form X" exclude the tester.
  - Admin list `?is_test=true` returns only the test response, and no filter returns both, each with `is_test`.
  - Export has 1 row by default and 2 with `include_test=true`.
- **Tests:** one test per call site, in the existing test module for that area (`forms/tests`, `offer/tests.py`, `documents/tests`, `users/tests.py`).

### Task 4: Test review assignment

- **Depends on:** Task 3
- **Files:** `api/app/forms/api.py` (`FormReviewAssignmentAPI`, `FormResponseReviewsAdminAPI`), `api/app/forms/reviews_api.py`, `api/app/forms/tests/test_test_mode.py`
- **Change:**
  - `FormReviewAssignmentAPI.post` accepts `test` (bool).
    - When it is false: candidates exclude test applications, and the "fully assigned" and "already assigned to this reviewer" queries ignore test reviews.
    - When it is true: require the review form to be in Testing and the reviewer to be a tester (400 with a clear message otherwise). Draw candidates from all submitted, non-withdrawn applications, real and test, excluding the reviewer's own and any application they already have a review of (real or test). Skip the `num_reviews_required` cap. Create the reviews with `is_test=True`.
  - `FormResponseReviewsAdminAPI.post` accepts `test` with the same checks, creating an `is_test` review. For a real assignment, the "already assigned" check ignores test reviews; for a test one, it counts any review by that reviewer.
  - `FormResponseReviewsAdminAPI.get` returns `is_test` per review. `delete` accepts `is_test` (default false), filters on it, and allows removing a submitted test review.
  - `ReviewerAssignmentListAPI` returns `test_access` and `is_test` per assignment. `ReviewerAssignmentDetailAPI` returns `test_access`. The reviewer history returns `is_test` per review.
  - Review submission while the review form is in Testing works through Task 2's `check_open_for`.
- **Acceptance criteria:**
  - Non-test assignment never assigns a test application.
  - With `num_reviews_required=1` and a real application that has one test review, a non-test assignment can still assign it to a real reviewer.
  - A reviewer with a test review of a real application can still be given a real review of it, through bulk and per-application assignment.
  - Bulk test assignment draws from real applications when there are no test applications.
  - Test assignment (bulk or per application) to a non-tester returns 400.
  - Test assignment while the review form is Open returns 400.
  - Two testers can each be assigned the same application even with `num_reviews_required=1`.
  - A tester can submit a test review while the review form is in Testing; a non-test reviewer gets 403.
  - A submitted test review can be removed through `FormResponseReviewsAdminAPI.delete` with `is_test=true`; a submitted real review still returns 400.
- **Tests:** each criterion above.

### Task 5: Delete test responses

- **Depends on:** Task 3
- **Files:** `api/app/forms/api.py`, `api/app/routes.py`, `api/app/forms/tests/test_test_mode.py`
- **Change:**
  - Extract the body of `FormResponseDetailAdminAPI.delete` into `_delete_response(response)`, covering linked reviews, unlinking and the delete itself. The email stays in the endpoint and is skipped when `response.is_test`. The review-form refusal is skipped when `response.is_test`.
  - Add `FormTestResponsesAPI.delete` (`@event_admin_required`, form scoped to the event with `verify_form_event`) at `/api/v1/forms/<int:form_id>/test-responses`. It deletes every `is_test` response of the form in one transaction, queues no email, and returns `{"deleted": n}`.
- **Acceptance criteria:**
  - Bulk delete removes only `is_test` responses, plus reviews linked to deleted application responses. It nulls `linked_response_id` on non-review responses that pointed at them, leaves real responses untouched, and queues no `form-response-deleted` email.
  - Bulk delete on a review form removes its test reviews of real applications, and the real applications and their real reviews remain.
  - It returns 403 for a non-admin and for an admin of another event.
  - Single delete of a test response queues no email. Single delete of a test review succeeds; deleting a real review still returns 400.
- **Tests:** each criterion above.

### Task 6: Admin UI for form state, roles and test data

- **Depends on:** Tasks 2, 3, 5
- **Files:**
  - `webapp/src/pages/formEditor/components/FormSettingsPanel.js`, `webapp/src/pages/formEditor/utils/apiTransform.js`, `webapp/src/pages/formEditor/FormEditor.js`, `webapp/src/pages/formEditorPage/FormEditorPage.js`
  - `webapp/src/pages/formConfig/components/FormTypeCard.js`, `webapp/src/pages/formManagement/components/FormManagementComponent.js`
  - `webapp/src/pages/formResponseList/components/FormResponseListComponent.js`, `webapp/src/services/form/form.service.js` (or `services/formResponse/formResponse.service.js`, wherever the admin list calls live)
  - `webapp/src/pages/eventRoleAdmin/components/EventRoleAdminComponent.js`
  - `webapp/public/locales/{en,fr}/translation.json`
- **Change:** implement the §3 Frontend UX items:
  - the Closed / Testing / Open radio group with the test link;
  - the Testing badge and test count;
  - the open-with-tests notice;
  - the response list badge, filter and **Delete test responses** dialog;
  - the `form-tester` role option.
- **Acceptance criteria:**
  - Choosing each state and saving round-trips through the API.
  - The badge shows Testing.
  - The response list labels, filters and bulk-deletes test responses with a count in the dialog.
  - The role page can add a Form Tester.
  - Every new string is in both locale files.
  - `pnpm run build` passes.
- **Verification:** scenarios 1, 5, 6, 7, 8.

### Task 7: Respondent and reviewer UI in test mode

- **Depends on:** Tasks 4, 6
- **Files:** `webapp/src/pages/formRenderer/FormRenderer.js`, `webapp/src/pages/registration/Registration.js`, `webapp/src/pages/formReviews/ReviewQueuePage.js`, `webapp/src/pages/formReviews/ReviewPage.js`, `webapp/src/pages/formReviews/ReviewHistoryPage.js`, `webapp/src/pages/reviewAssignment/components/ReviewAssignmentComponent.js`, `webapp/src/pages/applicationFormResponse/ApplicationFormResponsePage.js`, `webapp/src/services/reviews/review.service.js` (`assignFormReviews` gains a `test` argument), `webapp/src/services/formResponse/formResponse.service.js` (`assignResponseReviewer` and `removeResponseReviewer` gain a `test` / `isTest` argument), `webapp/public/locales/{en,fr}/translation.json`
- **Change:**
  - The renderer shows the form with the test banner when `form.test_access`. The preview warning adds the pointer to Testing.
  - `Registration.js` redirects new-system events to the form without the date check.
  - The review queue, review page and review history treat `is_open || test_access` as open (queue and page) and badge test reviews.
  - The bulk assignment page has the "Assign as test reviews" checkbox while the review form is in Testing.
  - The application reviewer panel has the **Test review** checkbox while the review form is in Testing, badges test reviews and lets them be removed when submitted.
- **Acceptance criteria:**
  - A tester sees the banner and can submit. A normal user sees the closed message.
  - A tester can complete a test review of a real application, and it is badged in their queue and on the application's reviewer panel.
  - `pnpm run build` passes.
- **Verification:** scenarios 2, 3, 4, 9, 10.

## 7. Verification scenarios

The seed's `agent-test` application form is Open. Scenarios that need Testing switch it as the first step and switch it back to Open at the end. Scenario 4 also needs the `form-tester` role, which scenario 1 grants to `claude-user@baobab.test`. Remove it at the end. Scenarios 4 and 9 change the review form's state; note it first and restore it at the end. Scenario 9 relies on the seed's `reviewer` review of the `applicant` response (`seed_agent.py` L180).

| # | Role | Start at | Steps | Expected |
| --- | --- | --- | --- | --- |
| 1 | `event-admin` | `/agent-test/eventRoleAdmin` | Add role **Form Tester** for `claude-user@baobab.test`. Go to Form config, edit the application form, choose **Testing**, save. | The role appears in the list. The form card shows an amber **Testing** badge. Settings show the test link. |
| 2 | `event-admin` | test link `/agent-test/forms/<application_form_id>` | Fill in the form and submit. | The amber test-mode banner shows; submission succeeds; a confirmation email is queued (outbox row, **email delivery only partly checkable**). |
| 3 | `applicant` (no tester role) | same link | Open the form. | "This form is currently closed for submissions." There are no inputs. A direct API create returns 403. |
| 4 | `user` (now Form Tester) | same link | Fill in and submit, then as `event-admin` set the review form to **Testing**, open `/agent-test/reviewAssignment`, tick **Assign as test reviews**, assign 2 to `claude-user@baobab.test`. As `user`, open the review queue and submit one review. | The tester can apply. Both test reviews are assigned (the seeded real application and the `event-admin` test application from scenario 2 are both candidates) and badged **Test** in the queue, and are editable and submit. The `reviewer` seed account's queue doesn't contain test applications. |
| 5 | `event-admin` | `/agent-test/form-responses/<application_form_id>` | Filter **Tests only**, then **All**. Check the dashboard (`/agent-test/eventStats`). | Test rows are badged **Test**. The filter works. Dashboard submitted count matches the real responses only. |
| 6 | `event-admin` | form settings | Choose **Open**. | The notice "This form still has N test responses…" appears with a delete link. |
| 7 | `event-admin` | response list | Click **Delete test responses**, confirm. | The dialog shows the correct count. After confirming, test rows (and test reviews) are gone; the `applicant` seed response remains; no deletion email queued. |
| 8 | `user` (Form Tester, not admin) | `/agent-test/form-responses/<application_form_id>` and `/agent-test/forms/<application_form_id>/edit` | Open both URLs; call `DELETE /api/v1/forms/<id>/test-responses?event_id=<id>` from the session. | No access to the list, editor or state change; bulk delete returns 403. Being a tester grants no admin rights. |
| 9 | `event-admin` | `/agent-test/form-responses/<application_form_id>`, open the seeded `applicant` response | With the application form **Open** and no test applications left (after scenario 7), and the review form in **Testing**: in the reviewer panel tick **Test review** and assign `event-admin`'s own email (admins are testers). Submit that review from the admin's review queue. Check the reviewer panel and the review dashboard (`/agent-test/reviewDashboard`). Then delete the review form's test responses from its response list. | The test review is badged **Test** on the panel. The dashboard's completed count and the application's score are unchanged by it. After deletion, this and scenario 4's test reviews are gone, and the `applicant` response and the seeded `reviewer` review remain. |
| 10 | `event-admin` | application form settings | Set the form to **Closed**. Open `/agent-test/forms/<application_form_id>` directly. Then open the editor **Preview**. | The direct link shows "This form is currently closed for submissions." with no inputs, for the admin too. Preview shows the form read-only with the warning mentioning Testing, and no submit button. |

## 8. Migration and rollout

- One Alembic migration adds `form.test_mode` and `form_response.is_test`, both `NOT NULL` with `server_default false`. Existing forms and responses become "not test", and no backfill is needed.
- There are no settings defaults to change. Existing Open / Closed forms behave exactly as before.
- Deploy order is the normal one: migration, then API, then webapp. The webapp only reads the new keys, so an old webapp against the new API keeps working.
