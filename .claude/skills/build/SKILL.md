---
name: build
description: Implement an approved spec (specs/<id>/spec.md with status approved, and its plan.md) - code, tests and eval cases - and run make verify. Use for "/build specs/<id>", "implement the spec for...", and in the playbook-build workflow after a spec merges as approved. Not for an unapproved spec, a change with no spec, or editing the spec itself.
metadata:
  owner: maintainers
---

# Build

Implement exactly what the approved spec and plan say. The spec is the
contract a person approved; do not change it. If it is wrong or incomplete,
stop and say so instead of building something else.

## Steps

1. Read `specs/<id>/spec.md` and check it says `status: approved`. If it
   does not, stop. Read `plan.md`, root `CLAUDE.md`, the `CLAUDE.md` of each
   folder you touch, and the `lessons/` entries for those areas.
2. Follow the plan's Files and Order. Use the area rules:
   - a tool or contract change follows the `tool-change` skill (risk tier,
     `make contracts`, the server approval gate);
   - code under `agent-api/` follows `agent-api/CLAUDE.md`, and code under
     `web/` follows `web/CLAUDE.md`.
3. Write tests with the code. Use invented records and `example.test`
   addresses only (ADR 0005).
4. Write the eval cases the spec lists under `evals/`. They go in a separate
   pull request; the playbook workflow splits them out. When you work
   locally, commit them on their own branch.
5. Run `make verify` and fix what fails. On a format failure, check for CRLF.
   After a change to `agent-api/` or `tools/`, run `make evals`. Never change
   an eval case, threshold or golden answer to make code pass.
6. Do not touch `.claude/`, `.github/`, `.githooks/`, `docs/adr/`, `intent/`,
   `specs/`, `lessons/`, any `CLAUDE.md`, `REVIEW.md`, or
   `contracts/generated/` by hand. The workflow rejects a run that does.
7. Finish with a short summary: what changed, the `make verify` result line,
   and anything the spec left open.

When you work locally, put `Spec: specs/<id>` as a trailer on a commit of the
code branch (`git commit --trailer 'Spec: specs/<id>'`), or `pr rules` fails
the pull request.
