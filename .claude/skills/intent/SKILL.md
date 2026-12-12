---
name: intent
description: Turn a short description of a piece of work into intent/<id>.md from intent/TEMPLATE.md, and lint it. Use when someone describes what they want built or changed and there is no intent file yet ("I want...", "we need...", /intent). Not for writing the spec or plan (spec skill) or code (build skill).
metadata:
  owner: maintainers
---

# Intent

An intent says what problem to solve and how we will know it is solved. It
is the only step a person writes; merging it starts the spec pass
(docs/playbook.md).

## Steps

1. Pick an id: lower case, digits and hyphens, short and specific, for
   example `notice-retry-limit`. Check that `intent/<id>.md` and
   `specs/<id>/` do not exist yet.
2. Copy `intent/TEMPLATE.md` to `intent/<id>.md`. Fill in every key on one
   line each, and remove the template's comment lines:
   - `autonomy`: `suggest` (the agent proposes, a person acts),
     `act-with-approval` (the agent acts after a person approves each
     side effect) or `autonomous` (no approval; only for changes with no side
     effects).
   - `side_effects`: what reaches people or systems outside this repository,
     or `none`.
   - `data_touched`: which data it reads or writes. Invented records only
     (ADR 0005).
   - `success_measure`: one observable, checkable result.
3. Replace the title and write one paragraph: the problem, who has it, and
   why now. Say what is out of scope if it is not obvious.
4. Run `uv run --no-project python scripts/doc_lint.py` and fix anything it
   reports until it ends `doc lint passed`.
5. Ask the person to check the intent, then open a pull request with only
   this file. Merging it is the approval.

If the description is too vague to fill in `success_measure`, ask one
question rather than inventing a measure.
