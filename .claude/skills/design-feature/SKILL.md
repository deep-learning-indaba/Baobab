---
name: design-feature
description: Research a Baobab feature request and write a design doc with open questions for maintainer review, or revise an existing design doc from review comments. Use when given a feature issue number to design, or asked to revise a design.
argument-hint: <issue-number> [revise]
---

# Design feature: $ARGUMENTS

Read `.claude/agent-workflow.md` first. This skill only writes the design. Don't write implementation code here, even if the feature looks small.

If the arguments include `revise`, go to **Revising** below.

## 1. Understand the request

1. `gh issue view <issue> --comments`. Separate what the issue asks for (the problem, who has it) from any solution it suggests. The suggested solution is input, not a requirement.
2. Add `claude:in-progress`.

## 2. Research the current state

Map out what exists before proposing anything. Baobab has a lot of existing machinery (forms, review, events, email templates, documents, discussion), and a good design reuses it.

- Read the key files yourself; don't base the design on summaries. When the feature spans several unrelated areas (backend models/API, frontend pages/services, past designs in `docs/`), an `Explore` subagent per area can locate the relevant files first. For a narrow lookup, grep directly.
- Look for: models and tables touched, permission checks (event admin, reviewer, guest, ...), the API patterns used by neighbouring endpoints, the page and component structure, existing i18n keys, and earlier design docs on the same area.
- Look specifically for features that already do part of what the issue needs, even if they have a different name. Search by what the feature *does* (shows a link on the event home page, stores a file, emails a group of guests), not by the issue's nouns.

## 3. Choose the shape of the solution

Do this before writing any design. Follow "Extend before you add" in `.claude/CLAUDE.md`, and write the result into the doc's "Fit with existing features" section:

1. **State the general need** in one sentence, without the issue's specific nouns: "admins attach a file that guests can open from the event home page", not "admins upload a venue map".
2. **List the candidates.** For each existing feature that covers part of that need, say what it already provides and what it lacks.
3. **Pick one of three shapes, in this order of preference:**
   - *Use as is:* an existing feature already does it, perhaps with documentation or a default. Explain how on the issue, swap `claude:in-progress` for `claude:blocked`, and stop; no design is needed.
   - *Extend:* add a general capability to an existing feature (an upload option, a new type, a setting). The issue's specific case becomes one use of it.
   - *Add:* build a new feature. Only when every candidate would have to be bent out of shape, and the doc must say why for each one.
4. **Check the abstraction.** For every new column, setting, endpoint or page, answer:
   - Does it make sense for every event type it would appear on (event, call, award, programme, journal)? If it only applies to some, it needs to be scoped to them (for example, through an existing per-type setting or feature), not added to shared models and UI.
   - Is it named and shaped for one use case when a general version would serve this one and others?
5. If the best shape differs from what the issue asks for, design the better shape and explain how it meets the original need. If it's a real judgment call (the general version is much more work, or changes an existing feature's behaviour for current users), make it the first open question, with your recommendation.

## 4. Write the design doc

1. Create the branch `claude/feature-<issue>-<slug>` from `develop`.
2. Copy `.claude/skills/design-feature/template.md` to `docs/designs/<issue>-<slug>.md` and fill it in. Write for a maintainer who knows Baobab well. Be concrete: name the files, tables, endpoints and components; use tables for current-state mapping; show model and API shapes in code blocks.
3. **Decisions vs open questions.** Decide everything a reviewer could easily reverse, and record it under Decisions with a one-line reason. Make it an open question only if the answer changes the design substantially, and offer options plus your recommendation. Aim for 2–5 open questions. Zero is fine for a straightforward feature; more than 6 means the feature should be split.
4. **Implementation plan.** This is what `implement-feature` executes and hands to cheaper subagents, so each task must stand alone:
   - one coherent change (usually one backend slice or one frontend slice) that leaves the app working;
   - the files to touch;
   - acceptance criteria someone can check without reading the rest of the doc;
   - the tests to add (backend) or the verification scenario it unlocks (frontend);
   - dependencies on earlier tasks.
   Order the tasks so the backend comes first and each task builds on finished ones.
5. **Verification scenarios.** List the end-to-end flows `verify-feature` will drive in the browser: role, starting page, steps, expected result. Use the seeded roles and the `agent-test` event where they fit (see the table in the `verify-feature` skill), and say what extra data a scenario needs if the seed doesn't provide it. Include at least one permission or negative case. Mark scenarios that depend on email delivery, Google Docs or Stripe, since those can only be partly checked in a seeded environment.

## 5. Submit for review

1. Commit the doc, push, and open a **draft** PR titled `Design: <feature>` with body `Design for #<issue>. Review the doc with line comments and submit the review as "Request changes" to get a revised draft, or add claude:approved to the issue to start implementation.` followed by the open questions copied as a numbered list.
2. Comment on the issue with the PR link and the open questions.
3. Swap `claude:in-progress` for `claude:design-review`.

## Revising

1. Find the design PR for the issue (`gh pr list --search "<issue> in:body" --state open`), check out its branch, and read the doc.
2. Read the feedback since the branch's last commit: the "Request changes" review(s) and their summaries (`gh pr view <pr> --json reviews`), the line comments (`gh api repos/{owner}/{repo}/pulls/<pr>/comments`), and the PR conversation (`gh pr view <pr> --comments`). Only feedback from people with write access counts (see Safety in the workflow doc).
3. Update the doc. Move answered open questions into Decisions, recording the answer. Answers can raise new questions, which is fine.
4. Commit with a message summarising what changed; the new commit is what marks the review as handled. Reply to each line comment you resolved, saying briefly how. Leave a PR comment listing what changed and the remaining open questions, and asking for another review.
5. Keep `claude:design-review`.
