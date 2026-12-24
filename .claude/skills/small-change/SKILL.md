---
name: small-change
description: Make a small Baobab change from a GitHub issue - one that needs no design doc, such as a wording, layout or validation tweak, showing existing data somewhere new, or a minor behaviour change - then verify it and open a PR. Use when given a small-change issue number or asked to make a small change that isn't a bug fix.
argument-hint: <issue-number>
---

# Small change #$ARGUMENTS

Read `.claude/agent-workflow.md` first; its labels, branch naming, budget and safety rules apply throughout.

## 1. Understand

1. `gh issue view $ARGUMENTS --comments`. Note what should change, the page or endpoint, the user role, and any event or form it applies to.
2. Add the `claude:in-progress` label.
3. Find the code involved. Trace from the page in `webapp/src/pages/` through its service in `webapp/src/services/` to the endpoint in `api/app/`.
4. Check whether an existing feature already meets the need, or would with a general tweak, before adding anything specific to this request (see "Extend before you add" in `.claude/CLAUDE.md`). If it already does, explain how on the issue, add `claude:blocked` instead of changing code, and stop. If the right fix is to generalise a feature rather than make the literal change asked for, and the issue doesn't settle it, treat that as a choice between approaches (step 2).
5. Write down, for yourself, what "done" looks like: the observable behaviour after the change, as one to three checkable statements. If the issue is too vague to do that, ask (see "Headless vs interactive" in the workflow doc) and stop.

## 2. Check it is small

This mode is for changes a reviewer can take in at a glance. Stop, comment on the issue explaining why, suggest relabelling it `claude:design`, and add `claude:blocked` if the change needs any of:

- a database migration or a new model;
- a new event role, permission check or change to who can see or do something;
- a new page, a new API endpoint group, or a new email or notification type;
- a choice between approaches that changes user-facing behaviour, where the issue doesn't say which.

A change that touches more than about eight files, or that you can't describe in two sentences, is probably not small either; use your judgement and say why if you go ahead.

## 3. Change

1. Create the branch `claude/change-<issue>-<slug>` from `develop`.
2. For backend behaviour changes, write the pytest test for the new behaviour first, next to the existing tests for that module, and confirm it fails before you change the code.
3. Make the smallest change that delivers the "done" statements. If you change shared code, check the other callers with grep; the change must not break them.
4. Up to 3 attempts at getting verification to pass (see Budget in the workflow doc).

## 4. Verify

- Run your new tests, then the whole test module they live in, and the module of any other caller you touched.
- For frontend changes, run `pnpm run build` in `webapp/`, then drive the changed page with a Playwright script using the helper in `.claude/skills/verify-feature/baobab_pw.js`, as the relevant role, and screenshot the result. Run the `/screenshot` review checklist on it.
- Check each "done" statement against what you observed.
- Check `git diff --stat` for unexpected files or whole-file line-ending changes.

## 5. Submit

1. Commit, push, and open a PR against `develop`:

```markdown
Closes #<issue>

## Change
<what changed, and where>

## Verification
- <each "done" statement, and how it was checked>
- Tests: <tests added or run, and results; screenshots for UI changes>

## Assumptions
<easily reversible choices you made that the issue didn't specify (naming, wording, placement), or "None">

## Noticed, not fixed
<related issues spotted, or "None">
```

2. For UI changes, publish the screenshots with `scripts/agent/publish-screenshots.sh` (see "Where things go" in the workflow doc) and post the links as a PR comment.
3. Comment on the issue with a one-line summary and the PR link. Swap `claude:in-progress` for `claude:pr-review`.
