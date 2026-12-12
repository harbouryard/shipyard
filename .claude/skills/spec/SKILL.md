---
name: spec
description: Write specs/<id>/spec.md and plan.md for an approved intent (intent/<id>.md), from specs/TEMPLATE.md and specs/PLAN_TEMPLATE.md, and lint them. Use for "/spec intent/<id>.md", "write the spec for...", and in the playbook-spec workflow after an intent merges. Not for writing the intent (intent skill) or implementing an approved spec (build skill).
metadata:
  owner: maintainers
---

# Spec

The spec makes the nine design decisions for one intent; the plan says how
to build it. A person approves both by merging them with `status: approved`.
Only then may code cite them (`pr rules`, ADR 0015).

## Steps

1. Read `intent/<id>.md`. Read root `CLAUDE.md`, the README and `CLAUDE.md`
   of every folder the change touches, the ADRs it depends on, and the
   `lessons/` entries for those areas. Read the code you will build on: a
   spec that ignores the code is wrong.
2. Create `specs/<id>/spec.md` from `specs/TEMPLATE.md`, keeping
   `status: draft`. Fill in every section; write "None" and a reason when
   one does not apply. Remove the template's comments. In particular:
   - **Tools and risk tiers:** every tool added or used, with its tier
     (`read`, `write`, `irreversible`). If unsure, the higher tier.
   - **Approval points:** where the server approval gate applies. A client,
     prompt or model output can never grant approval.
   - **Untrusted input:** which text reaches the model and how it stays data.
   - **Evals:** the cases that will judge it; they land in their own PR.
3. Create `specs/<id>/plan.md` from `specs/PLAN_TEMPLATE.md`:
   - **Files:** a table of the files to add or change, matching the
     repository layout.
   - **Order:** the PRs in landing order, code and evals separate.
   - **Risks:** each with how it is contained or detected.
   - **Proof:** the exact commands (`make verify`, tests, `make evals`) and
     their healthy output.
4. Run `uv run --no-project python scripts/doc_lint.py` until it passes.
5. Change nothing outside `specs/<id>/`. Do not set `status: approved`: the
   reviewer does that in the pull request.

When the intent is ambiguous, choose the safer reading, and record the
choice and the alternative under Concerns.
