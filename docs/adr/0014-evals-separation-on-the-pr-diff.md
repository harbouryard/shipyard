# 0014. Enforce evals separation on the pull request diff, not with a hook

- Status: Proposed
- Date: 2026-12-12

## Context

A change under `evals/` never goes in the same pull request as the code it
judges (CLAUDE.md). Two mechanisms enforced it:

- **`pr rules`** (`scripts/pr_rules.py`, `.github/workflows/pr-rules.yml`)
  compares each pull request with main and fails on `evals-with-judged-code`.
  It runs main's copy of the script under `pull_request_target`, treats the
  pull request as data, and is a required check on main. `make verify` runs
  the same rules on committed changes (`pr_rules.py --local`).
- **The `protect-evals-on-fix` Claude Code hook** (108 lines, plus a 327-line
  test and fixtures) watched an agent's edits and shell commands, and blocked
  a write that would leave the working tree changing both sides.

The simplicity review of 2026-12-11 (D3) recommended deleting the hook once
the result control was shown to work live: `pr rules` running, required, and
rejecting planted pull requests. On 2026-12-12:

- `pr rules` was required on main (ADR 0009);
- a pull request changing `evals/` and `agent-api/` failed it (#54);
- one changing `evals/` and `memo-007.md` failed it (#55);
- one changing only a README passed it (#56).

The hook also blocked harmless work: running `make evals` or `pytest evals` on
a branch that changes judged code.

## Decision

1. Enforce evals separation on the final pull request diff, in the trusted,
   required `pr rules` check. Keep `scripts/pr_rules.py`, its tests and the
   local `--local` run in `make verify`.
2. Delete `.claude/hooks/protect-evals-on-fix.mjs`, its PreToolUse and
   PostToolUse registrations, its fixture and test files and
   `scripts/tests/test_evals_guardrail.py`. Keep the shared shell parser in
   `lib.mjs`.
3. Keep every rule the hook served: separation for the submitted pull
   request, fixture Markdown counted as judged code, the no-secrets rules and
   eval immutability.

This removes a hook, which CLAUDE.md treats as loosening `.claude/` settings.
It is allowed only through the platform approval process: this ADR, and a
`platform-approved` label from a platform owner on the pull request.

**A project must have `pr rules` live before it takes this change**: the
Actions policy allows `pull_request_target`, and `pr rules` is a required
check. Without both, the hook is that project's only control.

## Strongest rejected alternative

**Keep the hook for earlier feedback.** An agent would learn at the keystroke,
not at commit or push, that a branch mixes evals and code. Rejected: it covers
only Claude Code sessions, judges a working tree rather than what is
submitted, needs its own shell parsing and fixtures, and blocked running evals
on code branches. The required check judges the only thing that matters, the
pull request, for every author.

## Consequences

Positive:

- One control, on the submitted pull request, for people and agents alike.
- 462 fewer lines, and one fewer hook on every Edit, Write and shell command.
- `make evals` runs on any branch.

Negative:

- A working tree can mix evals and code for a while. `make verify` reports it
  once it is committed, and `pr rules` blocks the merge.
- A project that has not made `pr rules` live loses its only separation
  control when it updates. The migration notes say so.
