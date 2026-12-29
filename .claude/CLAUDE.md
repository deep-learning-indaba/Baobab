# Baobab Project

## Assumptions and questions

- Ask before deciding anything the request doesn't settle that changes user-facing behaviour, data, permissions or the database schema. In headless agent runs, ask the way "Headless vs interactive" in `.claude/agent-workflow.md` describes.
- Decide easily reversible details yourself (naming, layout, wording), and state the assumption in your reply or PR.
- If a simpler approach exists, or the request looks wrong for Baobab, say so.

## Extend before you add

Solve the general need with existing features, not the specific request with new ones. A venue map is a file that guests open from the event home page, and resource links already put links there, so the right feature is "resource links can point to an uploaded file", not an `event.venue_map_file_id` column.

- Prefer adding a capability to an existing feature (an upload option, a new link type, a setting) over a parallel feature that duplicates its UI, permissions and API.
- `event` covers in-person events, calls, awards, programmes and journals (`EventType` in `api/app/events/models.py`). A field, setting or page that only makes sense for one of them doesn't belong on the shared model or in shared UI, and neither does a field named after one use case when a general one would serve it and others.
- A new model, column or page needs a sentence explaining why no existing feature could be extended to do the job.

## Code Comments

Write comments that explain the code as it stands, not the history of how it got there.

- No narrative framing: never write "used to", "previously", "this used to break X", "now fixes", "the bug was", "no longer does X because it used to Y". A comment is not a changelog entry — the reader has no reason to care what the code looked like before your edit.
- If a comment is documenting *why this exists as a guard*, say so as a present-tense or hypothetical fact about the code, not a past-tense story about a defect: prefer "Without this, X would happen" over "This used to cause X, which is why...". Prefer "Omitting a key here falls back to the stored value, so it can never be cleared" over "Previously omitting a key meant it could never be cleared".
- Only comment when the WHY is genuinely non-obvious: a hidden constraint, an invariant the code depends on, a workaround for a specific external limitation, or behavior that would surprise a reader. If removing the comment wouldn't confuse a future reader, don't add it.
- Never reference the current task, PR, or fix ("fixes issue where...", "added for the X flow") — that belongs in the commit message or PR description, not the code, and it rots as the codebase evolves.
- This applies to docstrings and multi-line comment blocks too, not just inline `//`/`#` comments.

## Frontend Verification

After making substantial frontend changes, or building new pages, use `/screenshot <path>` to take a screenshot and review it. The skill handles Playwright setup, auth, and has a critical review checklist to catch clipping, margin issues, and layout bugs. Do not use this for minor changes like changing alignment, unless the user has asked more than once for the same change.

There is no frontend unit-test suite. Verify frontend changes with `pnpm run build` in `webapp/` (catches import and syntax errors), then by driving the app: `/screenshot` for a single page, the `verify-feature` skill for multi-step flows.

## Automated workflow

Skills for working from GitHub issues: `fix-bug`, `small-change`, `design-feature`, `implement-feature`, `verify-feature`, and `respond` for maintainers' `@claude` comments, in `.claude/skills/`. Subagents are in `.claude/agents/`. The shared rules (labels, branches, budgets, headless behaviour, safety) are in `.claude/agent-workflow.md`. GitHub runs them from `.github/workflows/claude-agent.yml`.

Supporting scripts in `scripts/agent/`:

- `start-env.sh` / `stop-env.sh`: start a complete environment (compose services, migrations, seed data, Vite, Playwright). Used by the workflow; locally it can run beside the dev stack under its own `COMPOSE_PROJECT_NAME` and ports (see the script header).
- `publish-screenshots.sh`: commits screenshots to the `agent-artifacts` branch and prints image links for PR comments.

`flask seed-agent` (`api/app/utils/seed_agent.py`) creates the `agent-test` event and one account per role, all with the password in `BAOBAB_TEST_PASSWORD`. It is safe to re-run; it refreshes the event dates so the event stays open. Locally: `docker-compose exec -T -e BAOBAB_TEST_PASSWORD web sh -c "cd /code/api && flask seed-agent"`.

## Translations
The application supports i18n. Whenever you add new text to the front-end, make sure it is wrapped in "t" from react-i18next, and ensure that you add the translations to the translation.json files in webapp/public/locales for en and fr.

## Backend

Write tests for any new backend functionality. How to run them, migrations, dev DB access, test-session pitfalls and CRLF files are in `.claude/rules/backend.md`, which loads when you work in `api/`.

## Architecture Notes

- Frontend: React (Vite dev server on port 8080)
- Backend: Python/Flask API on port 5000
- Both run via Docker Compose — see `docker-compose.yml`
- Shared form editor components: `webapp/src/pages/createApplicationForm/components/` — used by both the application form (`/applicationform`) and review form (`/reviewForm`) editors
- Form editor CSS: `webapp/src/pages/createApplicationForm/Form.css` — all rules scoped under `.application-form-wrap` to avoid bleeding from other pages
