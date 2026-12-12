# User lookup question — Design Doc

2026-12-08 · Drafted by Claude for #1476 · Revised 2026-12-12 (answers are stored as sent; checks moved to submit)

## 1. Summary

The new form system gets a **User lookup** question type (`user-lookup`). The person filling in the form types an email address. If it exactly matches a Baobab account in the event's organisation, a popup shows that person's name, and the respondent can pick it (click or Enter) to add a chip to the answer. They can add several people, up to a maximum the form creator sets in the editor. All matching happens on the server. There's no partial matching and no search by name, so the control can only confirm an email the respondent already knows. It can't be used to find accounts or harvest their details.

**Goals**

- Form creators can add a `user-lookup` question to any new-system form (application, review, registration, generic), with optional minimum and maximum counts.
- Respondents enter emails one at a time, see the matching account's name, and add or remove people.
- The frontend builds the answer from the lookup results, and drafts save it as sent, like every other question type. On submit the server checks every selected person against their account, so a submitted answer can't name an account that doesn't match.
- Answers display as names with emails everywhere answers are shown: response detail, the review panel, the pre-submit summary, confirmation emails and CSV/Sheet export.
- The lookup endpoint is scoped to one question the caller is allowed to answer, and it is rate-limited per user.

**Non-goals**

- **Notifying the selected people, or giving them access to the response.** The issue asks only for validated selection. Doing anything for the selected users (co-applicant access, emails) is a separate feature that can build on the stored `user_id`s.
- **Search by name or partial email, and autocomplete.** The issue rules these out explicitly.
- **Legacy forms** (`createApplicationForm`, `applicationForm`, `ResponsePage`, `review`). The issue says new forms only.
- **Using a `user-lookup` answer as a dependency source** in `DependencyEditor`. Conditions compare strings, which makes no sense for a JSON list of people. The type isn't added to `MULTI_VALUE_TYPES`, so it simply isn't offered.
- **Inviting people who have no account.** An email with no account gets "no account found", and nothing else happens.

## 2. Current state

| Layer | Where | Relevant detail |
| --- | --- | --- |
| Question model | `api/app/forms/models.py:449` `FormQuestion` | `type` is a free `String(50)` with no server-side allow-list. Untranslated per-question config lives in `settings` (JSON, no schema), e.g. `max_files` and `min_words`. |
| Answer model | `api/app/forms/models.py:644` `FormAnswer` | `value` is `Text`. Multi-value choices are joined with `MULTI_VALUE_SEPARATOR = ' ; '`. `multi-file` already stores a JSON array of `{name, …}`. |
| Blank check | `models.py:227` `answer_is_blank` | `None`/`''` count as blank, and `'false'` does for `single-checkbox`. `'[]'` is not blank. |
| Validation | `models.py:686` `FormAnswer.validate` | Per-type `if` branches (numeric bounds, word counts), then regex and options. Errors are the `ValidationError` enum (`required`, `invalid_option`, …). It runs **only on submit** (`FormResponseSubmitAPI.post`, `forms/api.py:1096`). |
| Save | `forms/api.py:860` POST, `:957` PUT `FormResponseAPI` | Answers are stored as sent. The only check is that the question belongs to the form. There is no per-type handling. |
| Respond permission | `forms/api.py` + `forms/lifecycle.py:35` | `form.is_open`, `VisibilityEvaluator.check_form_visibility`, `form_lifecycle.check_can_respond`. `is_admin_of_form(form)` covers editors and preview. |
| Display (server) | `forms/lifecycle.py:50` `display_value` | Per-type formatting for confirmation emails and `review_serializers.py`. `file`/`multi-file` are special-cased there. |
| Export | `forms/api.py:1424` `_build_export_columns`, `:1457` `_format_export_answer` | Only maps option labels. There's no per-type handling, so JSON values come out raw. |
| User lookup | `api/app/users/repository.py:25` `get_by_email(email, organisation_id)` | Exact, case-insensitive and organisation-scoped, but **doesn't filter** `is_deleted`, `active` or `verified_email`. Emails are unique per organisation (`org_email_unique`). |
| Rate limiting | `api/app/discussion/api.py:18,161` | No limiter library is installed. Discussion counts recent DB rows (`RATE_LIMIT_COUNT`/`RATE_LIMIT_WINDOW_SECONDS`, patched in tests). |
| Existing disclosure | `users/api.py:120,284,354` | Sign-up already returns 409 `EMAIL_IN_USE` and password reset returns 404 `USER_NOT_FOUND`, so whether an email has an account is already public. **Names are not.** That is the new exposure this design has to contain. |
| Editor type list | `webapp/src/pages/formEditor/components/QuestionTypeSelector.js:5` | `baseOptions` array (react-select). |
| Editor capabilities | `webapp/src/pages/formEditor/utils/stateUtils.js:172-231` | `hasPlaceholder`, `hasTypeSettings`, `SETTINGS_KEYS_BY_TYPE` (keys missing from it are dropped by `settingsForType`). |
| Editor settings | `webapp/src/pages/formEditor/components/QuestionSettingsEditor.js` | One `if (type === …)` branch per type. `NumberField`, `handleChange` and `minMaxError` are reusable. The `reference` branch (`min_referrals`/`max_referrals`) is the closest template. |
| Renderer | `webapp/src/pages/formRenderer/components/QuestionRenderer.js:113` | `switch (question.type)` maps types to `components/form/Form*` inputs. The `default` case shows "This question cannot be displayed". |
| Client validation | `webapp/src/pages/formRenderer/utils/validation.js:48` `validateAnswer`; `FormRenderer.js:14` `SERVER_ERROR_MESSAGES` | Server error codes are mapped to translated messages. |
| Read-only display | `formRenderer/utils/answerDisplay.js:29` `formatAnswerForDisplay`; `components/form/ResponseAnswers.js:15` `AnswerValue` | Used by `FormResponseDetailComponent`, `ApplicationFormResponsePage`, `LinkedResponsePanel` (reviewers) and the pre-submit summary. |
| Service | `webapp/src/services/form/form.service.js` | `formServices` covers `/api/v1/forms/...`. There is no user-lookup call anywhere in the webapp. |
| Seed | `api/app/utils/seed_agent.py` | The `agent-test` event (new forms) has verified accounts `claude-{admin,user,event-admin,reviewer,applicant,guest}@baobab.test`. |

## 3. Design

### Data model

**Question settings** (in `FormQuestion.settings`, so no schema change):

```json
{ "min_users": 1, "max_users": 3 }
```

Both settings are optional integers ≥ 1, with `min_users ≤ max_users`. If `max_users` is absent, there's no limit. "At least one" comes from `is_required`, so `min_users` only matters above 1.

**Answer value**: a JSON array, built by the renderer from the lookup results and saved as sent:

```json
[
  {"user_id": 42, "email": "ada@example.org", "firstname": "Ada", "lastname": "Lovelace"},
  {"user_id": 57, "email": "alan@example.org", "firstname": "Alan", "lastname": "Turing"}
]
```

`email` is the trimmed address the respondent typed, and the names come from the lookup response. Names are a snapshot taken when the person is added. This means every display path (emails, export, review serialiser, frontend) can render the answer without another query, as `multi-file` does. `user_id` is the stable key for any future feature.

`answer_is_blank` treats `'[]'` as blank for `user-lookup`. Add `JSON_LIST_QUESTION_TYPES = ('user-lookup',)` beside `BOOLEAN_QUESTION_TYPES`.

**Rate-limit log** (new table, Q2 option A):

```python
# api/app/forms/models.py
class UserLookupAttempt(db.Model):
    __tablename__ = 'user_lookup_attempt'
    id = db.Column(db.Integer(), primary_key=True)
    user_id = db.Column(db.Integer(), db.ForeignKey('app_user.id'), nullable=False, index=True)
    created_at = db.Column(db.DateTime(), nullable=False, default=datetime.utcnow, index=True)
```

The table stores only who made a lookup and when, not the email that was looked up. Rows older than the window are useless. Deleting them is a nice-to-have, not part of this design.

### Which accounts match

A single helper, `resolve_lookup_user(email, organisation_id)` in a new `api/app/forms/user_lookup.py`, returns an `AppUser` or `None`. An account matches only if **all** of these hold:

- the email is exactly equal, case-insensitively and after `strip()`, using `user_repository.get_by_email`;
- `organisation_id == form.event.organisation_id`;
- `is_deleted == False` and `active == True`;
- `verified_email == True` (see Q1).

Every failure returns the same "not found". The caller can't tell deleted, unverified, other-organisation and non-existent accounts apart.

### API

**`POST /api/v1/forms/<form_id>/questions/<question_id>/user-lookup`**, `@auth_required`, class `FormQuestionUserLookupAPI` in `api/app/forms/api.py`. It uses POST so that emails stay out of URLs and access logs.

Request: `{"email": "ada@example.org"}`

The checks run in this order:

1. The form exists. The question exists, is active, belongs to the form and has `type == 'user-lookup'`. Otherwise `404 FORM_NOT_FOUND`/`_error('Question not found', 404)`.
2. The caller may use it: `is_admin_of_form(form)` (editor preview), **or** all of these respondent checks pass: `form.is_active`, `form.is_open`, `check_form_visibility`, and `form_lifecycle.check_can_respond(form, user_id)` with `creating=False`. A reviewer working on an assigned review passes, because `creating=False` doesn't hit `REVIEWS_ARE_ASSIGNED`. Otherwise it returns the same error the response endpoints return (403/404).
3. The email is non-empty, at most 255 characters and roughly email-shaped (`^[^@\s]+@[^@\s]+\.[^@\s]+$`). Otherwise `400 {'error': 'invalid_email'}`.
4. Rate limit: if the caller already has `USER_LOOKUP_LIMIT` (60) or more attempts in the last `USER_LOOKUP_WINDOW_SECONDS` (3600), return `429 {'error': 'rate_limited', 'message': …}`. Otherwise record an attempt.
5. Resolve. If the match is the caller themselves, return `400 {'error': 'self_not_allowed'}` (Decision). If nothing matches, return `404 {'error': 'user_not_found'}`. A match returns:

```json
200 { "user_id": 42, "firstname": "Ada", "lastname": "Lovelace" }
```

The 200 response doesn't echo the email (the client already has it) and contains no other profile fields: no title, affiliation or country.

**Save.** `FormResponseAPI.post` and `.put` have no `user-lookup` handling. They store the value as sent, like every other type. The lookup endpoint is the only code that turns an email into a name, so a crafted save can't reveal anything: whatever the client writes is what it reads back. A crafted value can still name the wrong person or carry a made-up name, and submit validation catches that.

`max_users` and the other checks below aren't enforced at save time, so a draft can sit over the limit after an admin lowers it.

**Submit validation** (`FormAnswer.validate`, which already branches per type): the `user-lookup` branch adds five `ValidationError` members. It loads all the answer's accounts in one query.

| Check | Error |
| --- | --- |
| Value is not a JSON list of objects, each with an integer `user_id` and a string `email` | `invalid_user` |
| The same `user_id` appears twice | `invalid_user` |
| Any `user_id` is not an active, verified, non-deleted user of the event's organisation | `invalid_user` |
| An entry's `email` doesn't equal its account's email (case-insensitive, trimmed) | `invalid_user` |
| An entry's `firstname`/`lastname` don't equal the account's current names (Q4) | `user_details_changed` |
| Any `user_id` is the response's own `user_id` | `self_not_allowed` |
| `len < settings.min_users` | `too_few_users` |
| `len > settings.max_users` | `too_many_users` |

These checks also catch accounts deleted or changed after they were added. Submit returns only the error code, never the account's real details, so it doesn't leak names either. It is not rate-limited: each check answers yes/no for an id, email and name the caller already supplies, and the lookup endpoint is a cheaper way to ask.

**Display**

- `lifecycle.display_value` covers confirmation emails and `review_serializers`. For `user-lookup` it returns `'\n'.join('Firstname Lastname <email>')`.
- Export: `_build_export_columns` adds `'type': question.type` to each column. `_build_export_row` formats `user-lookup` columns as `'Ada Lovelace <ada@example.org> ; Alan Turing <alan@example.org>'`. Admins always get the email in exports.
- `serialize_response` is unchanged: it returns the stored JSON value, and the frontend formats it. Reviewers get the same value as admins (Q3 A), so there is no reviewer-specific stripping.

### Permissions

| Who | Lookup endpoint | Sees selected people |
| --- | --- | --- |
| Respondent who can respond to the form | ✅ (rate-limited) | Names + emails in their own response (they typed them) |
| Event admin / form admin | ✅ (preview) | Names + emails (detail, export) |
| Read-only form-response viewer | ❌ | As admins |
| Reviewer of a linked application | ✅ only on their review form's own `user-lookup` questions | Names + emails (Q3 A) |
| Anyone else, unauthenticated, wrong organisation | ❌ 401/403/404 | ❌ |

### Frontend UX

**Editor.**

- `QuestionTypeSelector.baseOptions` gets `{ value: 'user-lookup', label: t('User Lookup'), icon: 'fa-user-plus' }`, so it's available on every form type.
- In `stateUtils`, `user-lookup` is added to `hasPlaceholder` and `hasTypeSettings`, and to `SETTINGS_KEYS_BY_TYPE` as `['min_users', 'max_users']`.
- `QuestionSettingsEditor` gets a "User Lookup Settings" branch with two `NumberField`s, "Minimum Number of People" and "Maximum Number of People", using `minMaxError`. It shows the hint "Leave maximum blank for no limit."

**Renderer.** A new `webapp/src/components/form/FormUserLookup.js`, wired into `QuestionRenderer` as `case 'user-lookup'`:

```
┌───────────────────────────────────────────────┐
│ [Ada Lovelace · ada@example.org  ✕] [Alan … ✕]│  ← chips (Badge), in order added
│ ┌──────────────────────────────────┐          │
│ │ name@example.org                 │          │  ← email input (placeholder from question)
│ └──────────────────────────────────┘          │
│  ┌──────────────────────────────┐             │
│  │ 👤 Ada Lovelace (ada@example.org)  ⏎ Add │  │  ← popup once a match is found
│  └──────────────────────────────┘             │
│ 2 of 3 people added                           │
└───────────────────────────────────────────────┘
```

- The lookup fires **only** for a complete, email-shaped value. It is debounced by 600 ms after typing stops, and also fires immediately on Enter. It never fires on partial text, so the popup can't act as autocomplete.
- States:
  - *looking up*: spinner;
  - *found*: popup with `Name (email)`, where the email is the trimmed text the respondent typed (the lookup response doesn't echo it). This makes it clear the name belongs to that address even when the two look unrelated. Click or Enter adds the chip and clears the input;
  - *not found*: inline "No Baobab account was found with that email address.";
  - *self*: "You can't add yourself.";
  - *already added*: "This person has already been added." (checked on the client before any request);
  - *rate limited*: "Too many lookups. Please wait a while and try again."
- When `max_users` is reached, the input is hidden and replaced by "Maximum number of people reached". It comes back when a chip is removed.
- The value passed to `onChange` is the JSON string of `[{user_id, email, firstname, lastname}]`, built from the typed email and the lookup response, so autosave works unchanged and stores exactly this value.
- Disabled/read-only mode shows the chips without the ✕ buttons or the input.
- The popup is a `role="listbox"` with one `role="option"`. The input has `aria-expanded`/`aria-controls`, and status messages are in an `aria-live="polite"` region.
- No new library. react-select 2.3 has no workable async multi-select, and this control's behaviour (exact match only, a single result) is simpler to build directly.

**Client validation.** `validateAnswer` adds `too_few_users`/`too_many_users` checks, and `SERVER_ERROR_MESSAGES` maps `too_few_users`, `too_many_users`, `invalid_user`, `user_details_changed` and `self_not_allowed`.

**Read-only display.**

- `formatAnswerForDisplay`: parses the JSON and joins `Firstname Lastname` with ", ". It is used by the pre-submit summary.
- `ResponseAnswers.AnswerValue`: a `user-lookup` branch renders one line per person, `Ada Lovelace (ada@example.org)` (the name only if a malformed entry has no `email`).

**Service.** `formServices.lookupUser(formId, questionId, email)` → `{ user, error, status }`.

### i18n, accessibility and edge cases

New `en`/`fr` keys: "User Lookup", "User Lookup Settings", "Minimum Number of People", "Maximum Number of People", "Leave maximum blank for no limit.", "Enter an email address", "No Baobab account was found with that email address.", "You can't add yourself.", "This person has already been added.", "Too many lookups. Please wait a while and try again.", "Maximum number of people reached", "{{count}} of {{max}} people added", "Remove {{name}}", "Add", "Please add at least {{count}} people", "Please add no more than {{count}} people", "One of the selected people no longer has an account", "One of the selected people has changed their name. Remove them and add them again.".

Edge cases:

- An admin changes a question's type to or from `user-lookup` after answers exist. Old values become unparseable and display raw. This is the same as for any type change today, and submit validation reports `invalid_user`.
- A person is deleted after being added. Drafts still show the snapshot name, and submit fails with `invalid_user` so the respondent removes them. Already-submitted responses keep the snapshot.
- A user changes their email or name after being added to a draft. Submit fails (`invalid_user` or `user_details_changed`) and the respondent removes and re-adds them. After submission, the snapshot keeps the old details and `user_id` stays correct.
- Multi-language forms: names aren't translated, and the setting is per question, not per language.

## 4. Decisions

- **New question type `user-lookup` rather than a setting on `short-text`**: it needs its own value shape, renderer and validation, and it matches how `multi-file` and `country` are modelled.
- **The answer stores a snapshot `[{user_id, email, firstname, lastname}]`**: every display path (emails, export, review, frontend) works without extra joins, and `user_id` keeps a stable link for later features.
- **Save stores `user-lookup` answers as sent, with no type-specific save logic** (maintainer, PR #1477): the frontend already has the id, email and names from the lookup. Nothing on the save path turns an id or email into a name, so this opens no way round the lookup endpoint.
- **Every selected person is checked against their account on submit** (id, organisation, status, email, names, not self, no duplicates): this is where a crafted or stale draft is caught, inside the per-type `FormAnswer.validate` that already exists.
- **Duplicates are rejected on submit rather than collapsed**: validation doesn't rewrite answers, and the renderer never produces duplicates.
- **The rate limit applies to the lookup endpoint only**: it is the only place a name can be learned.
- **Exact, case-insensitive, whitespace-trimmed email match only, with a single uniform "not found"**: this is what the issue requires, and it avoids revealing *why* an account didn't match.
- **Lookup scoped to a specific `user-lookup` question the caller can respond to (or admin)**: it can't be used as a general "who owns this email" oracle by anyone with an account.
- **POST, not GET, for the lookup**: emails stay out of URLs and request logs.
- **The lookup returns only `user_id`, `firstname` and `lastname`**: the minimum needed to confirm the person.
- **The respondent can't add themselves**: the expected uses (co-applicants, nominees, team members) are about *other* people, and the respondent is already linked through `response.user_id`. This is easy to turn into a setting later.
- **Settings `min_users`/`max_users` with no maximum by default**: this mirrors `min_referrals`/`max_referrals`. A minimum is cheap to add and covers "name exactly two co-authors" (`min = max = 2`).
- **`max_users` is enforced on submit and in the UI, but not on save**: this keeps drafts saveable if an admin later lowers the limit.
- **The lookup is triggered by a debounced complete email and by Enter, never by partial input**: it gives the "pops up" UX the issue describes without autocomplete.
- **Built with plain React + the existing `Badge`, with no new dependency**: react-select 2.3's API doesn't fit an exact-match, single-result flow.
- **Not offered as a dependency source**: string-comparison conditions on a JSON list would be meaningless.
- **Rate limit of 60 lookups per user per hour**, as module constants patched in tests (the discussion pattern): that's generous for filling in a form and stops bulk enumeration.

## 5. Open questions

**Resolved by the maintainer on PR #1477:**

- **Q1: A.** Only verified, active, non-deleted accounts match. An unverified account is not a valid account. If unverified people need to be named, that calls for a free-text email field, not this control.
- **Q2: A.** A `user_lookup_attempt` table, 60 lookups per user per hour.
- **Q3: A.** Everyone who can see the answer sees name + email. There is no "reveal email" toggle.
- **From review:** the lookup popup shows `Name (email)` rather than the name alone, so a respondent can tell the name belongs to the email they typed.
- **From review (2026-12-12):** no save-time handling tied to one question type. The frontend sets the answer value from the lookup, and the server checks it on submit. This raises Q4.

**Still open:**

4. **Should submit also check that the stored names match the account?**
   - A: Yes. Submit fails with `user_details_changed` if `firstname`/`lastname` differ from the account's current names, and the respondent removes and re-adds the person. A crafted client can't put a made-up name next to a real person's email, which reviewers and admins would otherwise read as given. The cost is a rare extra step when someone renames their profile between being added and the submit.
   - B: No. Submit checks `user_id` and `email` only. The name shown is whatever the respondent's browser saved. Fewer submit failures, but a respondent who edits the request can show any name beside a real email.
   - Recommendation: **A**. The point of the control is that the name shown is the account's name, and the failure case is rare and easy to fix.

The original questions, for reference:

1. **Which accounts count as valid matches: verified only, or any non-deleted account?**
   - A: Only `verified_email = True`, `active`, `is_deleted = False`. Anyone can sign up with another person's email and pick the name shown, so an unverified account's name is attacker-controlled. The downside: someone who signed up but never clicked the verification link can't be added until they do.
   - B: Any active, non-deleted account, verified or not. Fewer "not found" surprises, but the name in the popup can't be trusted.
   - Recommendation: **A**. The control's purpose is to confirm the email belongs to a real person, and the "not found" message can suggest checking the address or asking them to verify their account.

2. **How should lookups be rate-limited?**
   - A: A `user_lookup_attempt` table counted per user per hour (60/h), as in the discussion module. It works across App Engine instances and needs a migration.
   - B: An in-process counter (dict keyed by user id). No migration, but each instance counts separately, so the real limit is 60 × instances, and it resets on deploy.
   - C: No rate limit. It relies on exact-match + authenticated + question-scoped access. That's simplest, but any account holder can script name lookups for a list of emails.
   - Recommendation: **A**. It is the only option whose limit actually holds, and the table is tiny.

3. **Should reviewers (and other non-admin viewers of a response) see the selected people's email addresses, or only their names?**
   - A: Everyone who can see the answer sees name + email. Simplest: the stored value is shown as is.
   - B: Respondent and event admins see name + email. Reviewers see names only: `review_serializers` and the reviewer response endpoints strip `email` from `user-lookup` values before returning them. This is more private, at the cost of one extra serialisation step on the reviewer paths.
   - Recommendation: **B**. Reviewers need to know *who* was named, not how to contact them, and the issue is explicit about not leaking contact details. If you choose A, Task 3 becomes simpler.

## 6. Implementation plan

Tasks 1–5 are implemented on this branch. Task 2's code follows the earlier design, which rewrote `user-lookup` answers on save. Task 6 brings it in line with the revised §3.

### Task 1: Lookup resolver, rate-limit table and lookup endpoint

- **Depends on:** none
- **Files:** `api/app/forms/models.py`, new `api/app/forms/user_lookup.py`, `api/app/forms/api.py`, `api/app/routes.py`, new migration in `api/migrations/versions/`, new `api/app/forms/tests/test_user_lookup.py`
- **Change:**
  - Add the `UserLookupAttempt` model (`user_lookup_attempt`: `id`, `user_id` FK `app_user.id` indexed, `created_at` indexed) and its migration. Get `down_revision` from `flask db heads`.
  - In `user_lookup.py`:
    - `USER_LOOKUP_LIMIT = 60` and `USER_LOOKUP_WINDOW_SECONDS = 3600`;
    - `resolve_lookup_user(email, organisation_id)` with the match rules in §3 "Which accounts match": exact case-insensitive email after strip, same organisation, `active`, not `is_deleted`, `verified_email`;
    - `is_rate_limited(user_id)`;
    - `record_attempt(user_id)`.
  - Add `FormQuestionUserLookupAPI.post(form_id, question_id)`, registered at `/api/v1/forms/<int:form_id>/questions/<int:question_id>/user-lookup`. It implements checks 1–5 in §3 API, in order, and returns the response shapes given there.
- **Acceptance criteria:**
  - A verified account in the same organisation returns `200 {user_id, firstname, lastname}` and no other keys.
  - Different case or surrounding whitespace in the email still matches. A partial email (prefix) returns 404.
  - Deleted, inactive, unverified and other-organisation accounts all return the identical `404 {'error': 'user_not_found'}` body.
  - Looking up your own email returns `400 self_not_allowed`.
  - A question that isn't `user-lookup`, is inactive, or belongs to another form returns 404.
  - A user who can't respond to the form (not visible, closed form, registration-ineligible) gets the same error code as `FormResponseAPI`. An event admin of the form succeeds even if the form is closed.
  - The 61st call within the window returns 429, and an attempt row is written per lookup.
  - `flask db upgrade` applies the migration on the dev DB.
- **Tests:** a test for each acceptance bullet above in `test_user_lookup.py`. Patch `USER_LOOKUP_LIMIT` to 2 for the rate-limit test. Capture ids in `setUp()` (see CLAUDE.md on `DetachedInstanceError`).

### Task 2: Submit validation

- **Depends on:** Task 1
- **Files:** `api/app/forms/models.py` (`ValidationError`, `JSON_LIST_QUESTION_TYPES`, `answer_is_blank`, `FormAnswer.validate`), tests in `test_user_lookup.py` and `test_answer_validation.py`
- **Change:**
  - Add `INVALID_USER`, `USER_DETAILS_CHANGED`, `SELF_NOT_ALLOWED`, `TOO_FEW_USERS` and `TOO_MANY_USERS` to `ValidationError`, and a `user-lookup` branch in `FormAnswer.validate` that applies the table in §3 "Submit validation".
  - Treat `'[]'` as blank for `user-lookup` in `answer_is_blank`.
  - No change to `FormResponseAPI.post`/`.put`.
- **Acceptance criteria:**
  - A draft saved with any JSON value for a `user-lookup` question stores it unchanged and writes no `user_lookup_attempt` rows.
  - Submit passes for entries whose `user_id`, email (any case) and names match valid accounts, within the min/max bounds.
  - Submit fails with `invalid_user` for: an unparseable value; an entry with no integer `user_id`; a duplicate `user_id`; an unknown, deleted, inactive, unverified or other-organisation account; an email that isn't that account's email.
  - Submit fails with `user_details_changed` when a name differs from the account's current name (Q4 A), and with `self_not_allowed` when an entry is the respondent.
  - Submit fails with `too_many_users` above `max_users` and `too_few_users` below `min_users`. A required question with `'[]'` fails with `required`, and an optional one with `'[]'` passes.
- **Tests:** each criterion above.

### Task 3: Display in emails, review serialisers and export

- **Depends on:** Task 2
- **Files:** `api/app/forms/lifecycle.py` (`display_value`), `api/app/forms/review_serializers.py`, `api/app/forms/api.py` (`_build_export_columns`, `_build_export_row`), tests in `test_user_lookup.py` / `test_response_export.py`
- **Change:**
  - `display_value` renders `user-lookup` as one `Firstname Lastname <email>` line per person. This covers confirmation emails and `review_serializers`.
  - Export columns carry `type`, and `user-lookup` cells are `Name <email> ; Name <email>`.
  - A stored value that isn't a JSON list (e.g. after a type change) falls back to the raw string in both, rather than raising.
  - No reviewer-specific stripping (Q3 A).
- **Acceptance criteria:**
  - CSV export of a response with two people shows `Ada Lovelace <ada@…> ; Alan Turing <alan@…>` in that question's column.
  - `answer_sections` (confirmation email) lists the people one per line.
  - `review_serializers` output for a `user-lookup` answer shows `Name <email>` lines.
  - A malformed stored value displays raw in `display_value` and export without raising.
- **Tests:** an export test, an `answer_sections` test, a review serialiser test, and a malformed-value test.

### Task 4: Editor support

- **Depends on:** none (frontend only; can run in parallel with the backend tasks)
- **Files:** `webapp/src/pages/formEditor/components/QuestionTypeSelector.js`, `webapp/src/pages/formEditor/utils/stateUtils.js`, `webapp/src/pages/formEditor/components/QuestionSettingsEditor.js`, `webapp/public/locales/{en,fr}/translation.json`
- **Change:**
  - Add the `user-lookup` option.
  - Add it to `hasPlaceholder`, `hasTypeSettings` and `SETTINGS_KEYS_BY_TYPE` (`['min_users', 'max_users']`).
  - Add a "User Lookup Settings" branch with min/max `NumberField`s (min 1), `minMaxError`, and the hint text.
- **Acceptance criteria:**
  - An admin can add a User Lookup question, set min/max, save, reload, and see the values persisted.
  - Setting min > max shows the existing min/max error.
  - Switching the type to `short-text` drops `min_users`/`max_users`.
  - `pnpm run build` passes.
- **Verification:** scenario 1.

### Task 5: Renderer control and read-only display

- **Depends on:** Tasks 1, 2, 4
- **Files:** new `webapp/src/components/form/FormUserLookup.js`, `webapp/src/pages/formRenderer/components/QuestionRenderer.js`, `webapp/src/pages/formRenderer/utils/validation.js`, `webapp/src/pages/formRenderer/FormRenderer.js` (`SERVER_ERROR_MESSAGES`), `webapp/src/pages/formRenderer/utils/answerDisplay.js`, `webapp/src/components/form/ResponseAnswers.js`, `webapp/src/services/form/form.service.js`, `webapp/public/locales/{en,fr}/translation.json`
- **Change:**
  - Add `formServices.lookupUser`.
  - Build `FormUserLookup` as described in §3 Frontend UX: chips, email input, debounced (600 ms) and Enter-triggered lookup of complete email-shaped input only, the found popup, the not-found/self/duplicate/rate-limited messages, hiding the input at `max_users`, the count hint, disabled mode, and ARIA.
  - Wire it into `QuestionRenderer` and add the client min/max validation and server error messages.
  - Add `user-lookup` branches to `formatAnswerForDisplay` and `ResponseAnswers.AnswerValue`.
- **Acceptance criteria:**
  - Typing a partial email makes no network request.
  - A complete email for a seeded account shows the `Name (email)` popup, and Enter adds a chip.
  - An unknown email shows the not-found message.
  - At `max_users`, the input is hidden.
  - Draft save and reload restores the chips.
  - Submit shows a translated error for too few people.
  - The response detail page shows `Name (email)` lines.
  - `pnpm run build` passes.
- **Verification:** scenarios 2–6.

### Task 6: Remove save-time normalisation

- **Depends on:** Tasks 1–5 (already on the branch)
- **Files:** `api/app/forms/api.py`, `api/app/forms/user_lookup.py`, `api/app/forms/models.py`, `api/app/forms/tests/test_user_lookup.py`, `webapp/src/pages/formRenderer/FormRenderer.js`, `webapp/public/locales/{en,fr}/translation.json`
- **Change:**
  - Delete `_normalise_user_lookup_answers` and its calls in `FormResponseAPI.post`/`.put`, so both store `answer_data['value']` as they do for every other type. Delete `normalise_user_lookup_answer` from `user_lookup.py`. Keep `resolve_lookup_user`, `is_rate_limited`, `record_attempt` and `format_user_lookup_entries`.
  - Extend `FormAnswer._validate_user_lookup` to the revised Task 2 rules: string `email` required, duplicates rejected, email must match the account, names must match (`user_details_changed`), the respondent (`self.response.user_id`) rejected with `self_not_allowed`. Add the two new `ValidationError` members.
  - Frontend: check `FormUserLookup` builds each entry from the trimmed typed email and the lookup's `user_id`/`firstname`/`lastname` (it should already). Map `user_details_changed` and `self_not_allowed` in `SERVER_ERROR_MESSAGES`, and drop the `user_not_found` mapping if nothing but the lookup endpoint returns it. Add the new message to `en`/`fr`.
- **Acceptance criteria:**
  - No `user-lookup` code remains on the save path: `grep -n user_lookup api/app/forms/api.py` shows only the lookup endpoint and the export/display helpers.
  - The save tests in `test_user_lookup.py` that expect rewriting, 400s, attempt rows or 429s on save are replaced by one test that a save stores the value unchanged and writes no attempts.
  - Task 2's acceptance criteria all pass.
  - `pnpm run build` passes.
- **Tests:** the Task 2 tests; the full `app/forms` module stays green.
- **Verification:** scenarios 3, 5 and 9.

## 7. Verification scenarios

Data the seed doesn't provide: before scenario 2, the event admin adds a section to the `agent-test` application form (or a new generic form) with a **User Lookup** question, settings `min_users = 1`, `max_users = 2`, and required. Scenario 1 creates it.

| # | Role | Start at | Steps | Expected |
| --- | --- | --- | --- | --- |
| 1 | `event-admin` | `/agent-test/forms/<applicationFormId>/edit` | Add question → type "User Lookup" → set minimum 3, maximum 2 → see error → set minimum 1, maximum 2 → save → reload | The type selector lists User Lookup. The min > max error shows. After reload, the question keeps type and settings. |
| 2 | `user` (no roles) | `/agent-test/forms/<applicationFormId>` | In the User Lookup field type `claude-rev` and wait 1 s | No popup, and the browser network log shows no `user-lookup` request. |
| 3 | `user` | same form | Type `CLAUDE-REVIEWER@baobab.test` → popup shows the reviewer's name → press Enter → type `claude-guest@baobab.test` → click the popup → try to type a third email | Two chips with names and emails. The input is replaced by "Maximum number of people reached". Removing a chip brings the input back. |
| 4 | `user` | same form | Type `nobody@baobab.test`. Then type `claude-user@baobab.test` (self). Then re-add an existing chip's email. | The not-found message, then "You can't add yourself.", then "already added". No chip is added. |
| 5 | `user` | same form | Add one person, save the draft, reload the page | The chip is restored from the server. Submit succeeds and the confirmation/summary shows the person's name. |
| 6 | `event-admin` | `/agent-test/form-responses/<formId>/<responseId>` for scenario 5's response; then the export button | View the response, download the CSV | The detail page shows `Name (email)`. The CSV column has `Name <email>`. |
| 7 | `reviewer` | Assigned review for a response that has a User Lookup answer (needs the response from 5 assigned to the reviewer, or the answer added to the seeded applicant's response) | Open the review | Each person is shown with name and email. |
| 8 | `user`, permission | API, through the browser console with the user's token | `POST /api/v1/forms/<id>/questions/<shortTextQuestionId>/user-lookup`; then POST to a user-lookup question on a form the user can't see (e.g. a form with a visibility expression excluding them) | 404 for the non-lookup question. 403/404 for the hidden form. No names are returned. |
| 9 | `user`, negative | Same form, browser console with the user's token | Save a draft whose user-lookup value is `[{"user_id": <reviewer id>, "email": "claude-reviewer@baobab.test", "firstname": "Fake", "lastname": "Name"}]` through `PUT /api/v1/forms/<id>/responses` (the draft's `response_id` in the body), then submit from the UI | The save succeeds and stores the value as sent. Submit fails, and the field shows the translated "changed their name" message. |

None of these depend on email delivery, Google Docs or Stripe. Scenario 5's confirmation *email* content is covered by the Task 3 unit test, not by the browser run.

## 8. Migration and rollout

- One migration that creates `user_lookup_attempt` (Q2 option A). No backfill.
- There are no changes to existing columns. Existing forms are unaffected, since the type only appears once an admin picks it.
- Deploy the backend before (or with) the frontend. The editor would otherwise let admins create a type the server can't normalise.
