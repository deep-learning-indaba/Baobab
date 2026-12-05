# Improve event display on the organisation home page — Design Doc

2026-12-05 · Drafted by Claude for #1471

## 1. Summary

The **Upcoming Opportunities** cards on the signed-in home page get more useful. Each card shows whether applications are opening, open or closed. Cards for events the user is already involved in also show where they stand ("Applied", "Accepted", "Unsuccessful", ...). Cards for calls, awards and journals stop showing their placeholder start date. Within each event group, cards are ordered by application close date.

**Goals**

- Every card with an application window shows one of: **Applications opening <date>**, **Applications open · closes <date>**, **Applications closed**.
- A card for an event where the user has applied, been invited, received an outcome or received an offer shows that status as a badge.
- CALL, AWARD and JOURNAL cards no longer show "Starts <date>".
- Inside each event group, and inside "Other opportunities" (or the single flat list when there are no groups), cards are sorted by application close date.

**Non-goals**

- **Changing which events appear.** The `is_event_opening || is_event_open` filters in `Home.js` stay as they are. Hiding events whose applications have closed is a separate decision.
- **Changing the featured card, the stepper, "Past Events" or the statistics sidebar.** The issue covers only the opportunity cards.
- **Changing the event home page status block** (`components/EventStatus.js`). Its long-form texts and buttons stay. The home page uses a separate short-badge mapping (see Decisions).
- **Making the placeholder start date optional in the data model.** The date is still needed because `end_date` drives which events are "upcoming". Only the display changes.

## 2. Current state

| Layer | Where | Relevant detail |
| --- | --- | --- |
| Model | `api/app/events/models.py` `Event` L41–48 | `start_date` NOT NULL, `end_date`, `application_open`, `application_close` nullable. All are naive wall-clock times in `event.timezone`. |
| Model | `events/models.py` `check_open` L17–28, `check_opening` L30–34 | `is_application_open` is `True` when **both** dates are null. `is_application_opening` is `True` whenever `application_open` is null. So the two flags can't tell "no application window" apart from "open" on their own. |
| Status | `api/app/events/status.py` `get_event_status` | Returns `invited_guest` (role string), `application_status` (`Submitted` / `Not Submitted` / `Withdrawn` / `None`), `outcome_status` (`Status.name`: `ACCEPTED`, `REJECTED`, `WAITLIST`, `REVIEW`, `ACCEPT_W_REVISION`, `REJECT_W_ENCOURAGEMENT`), `offer_status` (`Accepted` / `Rejected` / `Expired` / `Pending`), `registration_status`. |
| API | `api/app/events/api.py` `event_info` L105–156, `EventsAPI.get` L561–576 | `GET /api/v1/events?language=` already returns `status` for every event, plus `start_date` / `application_open_date` / `application_close_date` as `"%d %B %Y"` English strings, `start_date_iso`, the `is_application_open/opening` flags and `event_group`. There's no ISO form of the application dates. |
| Tests | `api/app/events/tests.py` `EventGroupEndpointsTest` (~L2521) on `EventPayloadTestCase` | `test_events_list_includes_group_and_iso_date` is the model for list-payload tests. `ApiTestCase.add_event(...)` in `utils/testing.py` L195 takes `application_open`, `application_close`, `event_type`. |
| Home page | `webapp/src/pages/home/Home.js` | `groupUpcoming(listsByType)` (~L205) concatenates the type lists in the order events, awards, calls, programmes, journals, sorts each type by `start_date_iso`, then buckets by `event_group`. `UpcomingEventCard` (~L240) renders the type badge, language badge, title and `t('Starts') + start_date` for every type. |
| Status UI | `webapp/src/components/EventStatus.js` `mapStatus` | Priority: attendee states, invited guest, offer, outcome, application open/opening/closed. Only used on the event home page. Long sentences and buttons, so it doesn't suit a card badge. |
| UI kit | `webapp/src/components/ui/badge.jsx` | Variants `default`, `success`, `secondary`, `warning`, `destructive`, `outline`, `action`. |
| i18n | `webapp/public/locales/{en,fr}/translation.json` | Keys that already exist: `Applied`, `Invited Guest`, `Waitlist`, `Offer Expired`, `Applications Closed`, `Application Withdrawn`, `Starts`. |

## 3. Design

### API

`event_info()` in `api/app/events/api.py` gains three keys. Nothing else in the payload changes.

```python
'application_open_iso': event.application_open.isoformat() if event.application_open else None,
'application_close_iso': event.application_close.isoformat() if event.application_close else None,
'application_window': _application_window(event),   # 'opening' | 'open' | 'closed' | None
```

```python
def _application_window(event):
    """Where the event's application period stands, or None if it has no application dates."""
    if event.application_open is None and event.application_close is None:
        return None
    if event.is_application_open:
        return 'open'
    if event.application_open is not None and event.is_application_opening:
        return 'opening'
    return 'closed'
```

The window is computed on the server because the flags already handle the event's timezone. Doing it in a helper also covers the null-date edge cases in `check_open`/`check_opening`, which would be easy to get wrong in JavaScript and can't be unit-tested there.

The ISO values are naive event-local wall-clock times, the same as `start_date_iso`. They're used for sorting and, as a date only, for display.

### Frontend UX

All changes are in `webapp/src/pages/home/Home.js`.

**Card layout (`UpcomingEventCard`).** The top row keeps the type badge and language badge, and gains the user status badge (below) at its end. The bottom line of the card (`mt-auto pt-3`), where "Starts …" is now, becomes a stack of up to two rows:

1. Application window row, with an icon, if `application_window` is set:
   - `opening`: `fa-clock`, **"Applications opening {{date}}"** (`application_open_iso`).
   - `open`: `fa-door-open`, **"Applications open"**, followed by **" · Closes {{date}}"** when `application_close_iso` is set. Green text (`text-green-700`) so it stands out.
   - `closed`: `fa-lock`, **"Applications closed"**, muted.
2. Start date row: `fa-calendar-alt` "Starts {{date}}", **only** for `EVENT` and `PROGRAMME`.

The window row is hidden when the user status (below) is an outcome, offer or invitation, because the window no longer matters to them. It stays visible for `Applied`, `Application in progress` and `Withdrawn`, because they may still edit or resubmit before the close date.

**Date formatting.** New helper `formatDate(iso, language)`: takes the `YYYY-MM-DD` part of the ISO string and formats it with `toLocaleDateString(language, { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' })`, so French users see "5 mars 2027" and the browser timezone can't shift the day. The "Starts" row uses it too, from `start_date_iso`.

**User status badge.** New pure helper `getUserStatus(event)` returning `{ label, variant } | null`. The priority order matches `EventStatus.mapStatus`, without the attendee/registration states:

| Condition (first match wins) | Label | Badge variant |
| --- | --- | --- |
| `status.invited_guest` | Invited Guest | `success` |
| `offer_status == 'Accepted'` | Offer accepted | `success` |
| `offer_status == 'Pending'` | Offer received | `success` |
| `offer_status == 'Rejected'` | Offer declined | `secondary` |
| `offer_status == 'Expired'` | Offer Expired | `secondary` |
| `outcome_status == 'ACCEPTED'` | Accepted | `success` |
| `outcome_status == 'ACCEPT_W_REVISION'` | Accepted with revisions | `success` |
| `outcome_status == 'WAITLIST'` | Waitlisted | `warning` |
| `outcome_status == 'REVIEW'` | Under review | `action` |
| `outcome_status == 'REJECTED'` | Unsuccessful | `destructive` |
| `outcome_status == 'REJECT_W_ENCOURAGEMENT'` | Resubmission encouraged | `warning` |
| `application_status == 'Submitted'` | Applied | `action` |
| `application_status == 'Not Submitted'` | Application in progress | `warning` |
| `application_status == 'Withdrawn'` | Application Withdrawn | `secondary` |
| anything else, or `status` null | no badge | — |

**Ordering (`groupUpcoming`).** Concatenate the type lists, then sort them **together**, not type by type, with this comparator:

1. Window rank: `open` 0, `opening` 1, `null` 2, `closed` 3 (see open question 1).
2. `application_close_iso` ascending. Missing values sort last.
3. `start_date_iso` ascending, as a tie-break.
4. The original concatenated order (stable sort).

Then bucket by group exactly as now. The flat list used when no event has a group uses the same sort. The function's comment and name stay accurate if the argument is renamed to `lists`.

### Permissions

None change. `GET /api/v1/events` is `auth_required` and already returns the caller's own `status` per event. `EventStatus` on the event home page already shows the same outcome and offer values to the same user, so the home page shows nothing new.

### i18n, accessibility and edge cases

New keys in `en` and `fr` `translation.json`:

| Key | fr |
| --- | --- |
| `Applications opening {{date}}` | `Ouverture des candidatures le {{date}}` |
| `Applications open` | `Candidatures ouvertes` |
| `Closes {{date}}` | `Clôture le {{date}}` |
| `Applications closed` | `Candidatures closes` |
| `Offer accepted` | `Offre acceptée` |
| `Offer received` | `Offre reçue` |
| `Offer declined` | `Offre refusée` |
| `Accepted` | `Accepté(e)` |
| `Accepted with revisions` | `Accepté(e) avec révisions` |
| `Waitlisted` | `Sur liste d'attente` |
| `Under review` | `En cours d'évaluation` |
| `Unsuccessful` | `Non retenu(e)` |
| `Resubmission encouraged` | `Nouvelle soumission encouragée` |
| `Application in progress` | `Candidature en cours` |

Check each key isn't already present before adding it (some, like `Accepted`, may exist with a different meaning; reuse them only if the existing French text fits).

The window row's icon is `aria-hidden`. The text carries the meaning, so colour isn't the only signal.

Edge cases:

- An event with no application dates (for example invite-only) gets no window row, and its card may have no bottom row at all.
- A journal with only `application_open` in the past gets "Applications open" with no close date.
- `status` is null for user id 0, which the home page never sends; the helper returns null anyway.

## 4. Decisions

- **Compute `application_window` in the API, not the browser**: the flags need the event timezone, the null-date cases are subtle, and the backend can be tested.
- **Add "· Closes <date>" to the open label**: the list is sorted by close date, so showing it explains the order and is the next thing an applicant wants to know. The issue's "Applications Now Open" becomes "Applications open" to match the sentence-case style of the other labels.
- **Hide the start date for CALL, AWARD and JOURNAL; keep it for EVENT and PROGRAMME**: the issue names calls and awards. Journals have no end date and an equally arbitrary start date. Programmes run over real dates.
- **"Unsuccessful" rather than "Rejected"**: it matches the existing "Application Unsuccessful" wording in `EventStatus` and is gentler on a page every applicant sees. The issue gives "Rejected" only as an example.
- **A separate short-badge mapping instead of reusing `EventStatus`**: `EventStatus` returns sentences and buttons for one event's page. Changing it to also return badges would affect the event home page, which is out of scope.
- **Hide the window row once there's an outcome, offer or invitation**: by then the application window no longer applies to that user, and two status lines would compete.
- **Sort across types inside a group**: the issue asks for close-date order within groups. Keeping type-by-type blocks would only partly do that. The type badge still shows the type.
- **Format dates in the browser with `toLocaleDateString`**: the API's `"%d %B %Y"` strings are always English. The existing `start_date` string stays in the payload for other users of it.

## 5. Open questions

1. **Where should events with closed applications go in the order?** A plain ascending close-date sort puts them at the top of each group, because their close dates are the earliest.
   - A: Pure ascending close date, as the issue literally says. Simple, but the top of each group is filled with events the user can no longer apply to.
   - B: Open first (soonest closing first), then opening (soonest closing first), then events with no application window, then closed (most recently closed first is also possible, but ascending keeps one comparator).
   - Recommendation: **B**. It keeps close-date order within each state and puts what users can act on first. The comparator in §3 implements B.
   - **Answer (maintainer): B.**

2. **Should the user's own status also appear on the featured "active application" card?** That card already describes the application in a sentence and a pill ("Applied", "Pending Review", "Decision Made"), and some of its wording is inaccurate (for example "currently applied"). It's outside the issue, but the home page would then use two vocabularies.
   - A: Leave the featured card alone (scope as written).
   - B: Make its pill use `getUserStatus` too, so both use the same labels.
   - Recommendation: **A** for this issue, with B as a small follow-up if wanted. It keeps this change to the opportunity cards.
   - **Answer (maintainer): B.** See Task 3.

## 6. Implementation plan

### Task 1: Application window and ISO dates in the events list API

- **Depends on:** none
- **Files:** `api/app/events/api.py`, `api/app/events/tests.py`
- **Change:** Add `_application_window(event)` next to `_event_group_info` and add `application_open_iso`, `application_close_iso` and `application_window` to the dict returned by `event_info()`, exactly as in §3 API. Don't change any other key.
- **Acceptance criteria:**
  - `GET /api/v1/events?language=en` returns the three new keys for every event.
  - `application_window` is `'open'` when now is between open and close, `'opening'` when open is in the future, `'closed'` when close is in the past, and `None` when both dates are null.
  - An event with `application_open=None` and a future `application_close` is `'open'`; with a past `application_close` it is `'closed'`.
  - ISO values equal `isoformat()` of the stored datetimes, or `None`.
- **Tests:** a new `ApplicationWindowTest(ApiTestCase)` in `api/app/events/tests.py` that creates events with `add_event(..., key=..., application_open=..., application_close=...)` (distinct keys) for each case above, calls `GET api/v1/events` as a plain user of org 1 and asserts the values. Capture event ids right after creation (see CLAUDE.md on `DetachedInstanceError`). Run `python -m pytest app/events -q -p no:warnings`.

### Task 2: Home page cards show application window, user status and type-aware dates, sorted by close date

- **Depends on:** Task 1
- **Files:** `webapp/src/pages/home/Home.js`, `webapp/public/locales/en/translation.json`, `webapp/public/locales/fr/translation.json`
- **Change:**
  - Add the helpers `formatDate(iso, language)`, `getUserStatus(event)` (table in §3) and `applicationWindowRank(event)`.
  - Change `groupUpcoming` to sort the combined list with the §3 comparator (one stable sort across all types) before bucketing. The grouping logic is otherwise unchanged.
  - Change `UpcomingEventCard`: status `Badge` in the top row; window row as in §3; "Starts" row only for `EVENT`/`PROGRAMME`, formatted with `formatDate(event.start_date_iso, uiLanguage)`; hide the window row when the status comes from an invitation, offer or outcome.
  - Add the i18n keys in §3 to both locale files.
- **Acceptance criteria:**
  - `pnpm run build` in `webapp/` succeeds.
  - No CALL, AWARD or JOURNAL card shows "Starts".
  - Every card with application dates shows exactly one of the three window labels; the open label includes the close date when there is one.
  - The applicant's card for an event they applied to shows "Applied".
  - Within a group, open events come before opening ones, opening before closed, each ordered by close date ascending.
  - With the UI in French, labels and dates are in French.
  - Organisations without groups still get a flat list (now in the new order) with no headings.
- **Verification:** scenarios 1–5 below.

### Task 3: Featured application card uses the same status labels

- **Depends on:** Task 2
- **Files:** `webapp/src/pages/home/Home.js`, `webapp/public/locales/en/translation.json`, `webapp/public/locales/fr/translation.json`
- **Change:**
  - In `FeaturedEventCard`, replace the `statusPill` ternary ("Decision Made" / "Applied" / "Pending Review") with `getUserStatus(event)` from Task 2, rendered as a `Badge` with the returned `variant` (drop the `fa-dollar-sign` pill). If it returns null, render no badge.
  - Replace the sentence "Your application for this event is currently <pill lowercased>." with **"Your application has been submitted."** (`t('Your application has been submitted.')`). The featured card is only shown for a submitted application with no outcome or offer, so this is always accurate, and lowercasing labels such as "Invited Guest" would read badly.
  - Don't change which event is featured, the stepper, or the buttons.
  - Add the new key to both locale files (fr: `Votre candidature a été soumise.`). Leave the now-unused keys in the locale files.
- **Acceptance criteria:**
  - `pnpm run build` in `webapp/` succeeds.
  - The applicant's featured card for `agent-test` shows an "Applied" badge with the same look as the "Applied" badge on its opportunity card, and the new sentence.
  - In French the badge and sentence are in French.
- **Verification:** scenario 8 below.

## 7. Verification scenarios

Extra data (create through the event admin UI as `admin`, or with `psql` against the dev DB and revert afterwards):

- `call-opening`: event type CALL, start/end in the future, `application_open` in 10 days, `application_close` in 40 days.
- `award-closed`: event type AWARD, start/end in the future, `application_open` 20 days ago, `application_close` 2 days ago.
- `call-open-soon`: event type CALL, start/end in the future, applications open now, `application_close` in 5 days (closes before `agent-test`, which closes in 30 days).
- An `outcome` row with status `REJECTED` for `claude-applicant@baobab.test` on `call-open-soon`, plus a submitted application, for scenario 3. Alternatively use the outcome UI as `admin`.

| # | Role | Start at | Steps | Expected |
| --- | --- | --- | --- | --- |
| 1 | `user` | `/` | Look at Upcoming Opportunities. | `call-open-soon` shows "Applications open · Closes <date>"; `call-opening` shows "Applications opening <date>"; `award-closed` shows "Applications closed". None of the three shows "Starts". `agent-test` (EVENT) shows "Applications open · Closes …" and "Starts …". No status badges. |
| 2 | `user` | `/` | Read the order of the cards (no groups assigned). | These four appear in the relative order `call-open-soon`, `agent-test`, `call-opening`, `award-closed`. Other events in the dev data may fall between them, according to the comparator. |
| 3 | `applicant` | `/` | Look at the cards. | `agent-test` has an "Applied" badge and still shows the window row. `call-open-soon` has an "Unsuccessful" badge and no window row. |
| 4 | `guest` | `/` | Look at `agent-test`. | "Invited Guest" badge; no window row. |
| 5 | `admin` | `/eventGroups` then `/` | Put `agent-test`, `call-opening` and `award-closed` in one group; leave `call-open-soon` ungrouped. Go home. | Under the group heading: `agent-test`, `call-opening`, `award-closed` in that order. `call-open-soon` is under "Other opportunities". |
| 6 | `user` | `/`, switch language to French | Look at the cards. | Window labels and dates are in French (for example "Clôture le 5 mars 2027"). |
| 7 | `user` (negative) | `/` | Look at `agent-test`. | No status badge. `claude-user` has no application there, and another user's status never appears. |
| 8 | `applicant` | `/` | Look at the featured application card at the top. | It shows an "Applied" badge (same style as the opportunity card's) and "Your application has been submitted."; no dollar icon, no "Decision Made"/"Pending Review". |

None of these scenarios needs email, Google Docs or Stripe.

## 8. Migration and rollout

None. The API change only adds keys, and no schema changes.
