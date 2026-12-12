# 0009. Security prerequisites hold before any simplification

- Status: Proposed
- Date: 2026-12-11

## Context

The simplicity review of 2026-12-11 (`docs/reviews/2026-12-11-simplicity-review.md`
in the template repository) proposes removing about 1,000 lines of guardrail
machinery (P1 to P5). Each of those removals assumes a control that enforces
the same rule on the result.
The review found that several of these controls were missing:

- **Approval was not authenticated on main.** The wave 1 fix (review
  2026-12-10, D-2) was written as PRs #20 to #22. Each was stacked on the one
  before and merged into its parent's branch after that parent had merged, so
  none reached main. `v0.1.0` shipped an approval endpoint that any caller
  could use, and its security tests were marked `xfail`. Tests that are
  expected to fail are a to-do list, not enforcement.
- **`pr rules` could not start.** GitHub blocks `pull_request_target` on public
  repositories until an Actions policy allows it, and the check was not
  required.
- **The agent ran as a code owner**, so its approval could count.
- **`memo-007.md` was classified as a doc.** `pr rules` and the
  `protect-evals-on-fix` hook exempted all Markdown. A pull request could
  change the injection fixture and the eval that judges it together.

## Decision

Keep every non-negotiable control. Before P1 starts, all of the following
must hold and be checked on the live repository:

1. **Authenticated approvals.** Every route except `/healthz` requires an
   authenticated principal. The server records who decided
   (`ApprovalDecided.decided_by`) and when, and the client can never send
   either. `approved` accepts only a JSON boolean. An irreversible call needs
   a second, confirmed approval. The tool hook and `send_notice` check these
   on the journaled decision, not on the route. `test_approval_auth.py` runs
   with no `xfail`.
2. **GitHub settings:**
   - secret scanning and push protection on;
   - a bypass-free ruleset that blocks updating or deleting any `v*` tag;
   - last-push approval;
   - private vulnerability reporting;
   - Actions pinned to commit SHAs.
3. **Trusted `pr rules`.** The repository Actions policy allows
   `pull_request_target`. The workflow runs main's copy of
   `scripts/pr_rules.py`, never the pull request's. `pr rules` is a required
   check on main, together with `verify`, `evals`, `secret scan` and
   `template self-test`. Markdown under a `fixtures/` folder counts as judged
   code; only package docs (README, `CLAUDE.md`) are exempt.
4. **The agent has its own identity.** Agent sessions run as a machine user
   with Write access through a team that is in no CODEOWNERS entry and not in
   `.github/platform-owners` (`docs/agent-identity.md`).
5. **Check before every release.** Run
   `scripts/check_repo_settings.py --required-checks --agent-login <bot> --pin-tag ...`
   with an admin token; it must report nothing off.

**One control is out of reach: secret scanning validity checks.** They need a
GitHub Secret Protection licence, which this repository does not have.
`scripts/check_repo_settings.py` no longer judges them, so that its report
can be clean. Every finding is still treated as a live secret and rotated
(ADR 0008). Validity checks would only have told us which findings were still
live. Push protection and the two gitleaks scans are unchanged. If the
licence is bought, turn the checks on and add the row back.

Land changes like the approval fix in three pull requests, one after
another, each based on main:

1. **Expand.** The new API, compatible with the old callers.
2. **Evals.** Only `evals/`, against the new API.
3. **Contract.** Make the new API required, remove the old path, remove the
   `xfail` marks.

Before asking for a merge, check that the pull request's base is `main`
(`gh pr view N --json baseRefName`).

## Strongest rejected alternative

**Simplify first, restore the controls in parallel.** It would land the
structural savings sooner. It was rejected because P2 and P5 delete hooks on
the grounds that a required check enforces the same rule. Until that check
runs, is required and rejects a planted pull request, deleting the hook
removes the only control.

## Consequences

Positive:

- The release after P0 is the first one with an approval endpoint that
  refuses anonymous callers. Projects created from `v0.1.0` must update to it.
- Every P1 to P5 removal can point to a live, required control that enforces
  the same rule.

Negative:

- Clients of the approval endpoint must send credentials, and approving an
  irreversible call takes two requests (see the CHANGELOG migration notes).
- The settings audit needs an admin token and a person to run it. CI cannot
  read these settings.
- Validity checks stay off. A secret finding is always rotated, even if the
  secret may already be dead.

## Applicability

Holds for this template and every project made from it. A project that
replaces `DevTokenAuthenticator` with its own `Authenticator` keeps every
rule in decision 1.
