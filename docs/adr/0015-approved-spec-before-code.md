# 0015. Judged code cites a spec already approved on main

- Status: Proposed
- Date: 2026-12-12

## Context

specs/README.md says code for a change is never merged without an approved
spec and plan for it. Until now nothing checked it: the 2026-12-10 review
(A-3) found the rule backed only by prose, and the 2026-12-11 simplicity
review (N13, wave 3.1) called the smallest linkage "needed now".

`scripts/doc_lint.py` (wave 3.1a) already checks that every spec folder has a
`spec.md` with a `status` and the required sections, and a `plan.md`. What
was missing is the link from a pull request's code to an approved spec.

## Decision

1. `pr rules` gains a fifth rule, `spec-not-approved`. When a pull request
   touches judged code (`agent-api/`, `tools/`, `contracts/`, `web/`, minus
   Markdown docs, plus Markdown under `fixtures/`), one of its commits not on
   main must carry the trailer `Spec: specs/<id>`. On the base ref,
   `specs/<id>/spec.md` must say `status: approved`, and `specs/<id>/plan.md`
   must exist.
2. The spec is read on main, never from the pull request. A spec written or
   approved in the same pull request as its code does not count. The spec
   lands first, through a review by the code owners of `specs/`.
3. No label passes the rule. `make verify` (`--local`) prints a notice
   instead of failing, because a branch may cite a spec still in review.
   The required CI check decides.
4. There is no implicit exemption for maintenance. A project writes one small
   approved spec, for example `specs/maintenance/`, that names what counts as
   maintenance (dependency bumps, lockfiles), and cites it. A reviewer adds the
   trailer to a Dependabot pull request with an empty commit. The template
   repository keeps its own maintenance spec, which is template-only, so no
   project inherits an approval it never gave.

The trailer is read with `git log` from the head as data. `pr-rules.yml`
does not change: it already fetches the head and runs main's copy of the
script.

## Strongest rejected alternative

**A `Spec:` line in the pull request description.** It is easier to edit on
a Dependabot pull request. Rejected: the workflow would have to pass
untrusted text into the job and run on `edited` events, and `make verify`
could not see it. A trailer lives in the history the check already reads.

## Consequences

Positive:

- N13 has a deterministic control, in the trusted required check.
- The spec is reviewed before the code that depends on it.

Negative:

- Every judged-code pull request needs a trailer. Dependabot pull requests
  need a reviewer commit, which stops Dependabot rebasing that branch.
- The rule checks that an approved spec exists, not that the code matches
  it. That stays the reviewer's job.
- `status: approved` is only as strong as code-owner review of `specs/`.
