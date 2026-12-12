# 0012. Area rules in nested CLAUDE.md, one tool-change skill, no wrapper subagents

- Status: Proposed
- Date: 2026-12-12

## Context

The template shipped four skills and three subagents:

- `python-agent-service` and `react-agent-ui` repeated the conventions already
  in `agent-api/CLAUDE.md` and `web/CLAUDE.md`, plus a short work loop.
- `tool-contract` (define a tool's contract) and `secure-tool` (a 9-item
  security checklist for tools) covered the same change from two sides, under
  two triggers.
- The `verifier` and `eval-runner` subagents wrapped `make verify` and
  `make evals`, with reporting and distrust instructions.
- `contract-checker` checks what no command checks: hand-written shared types
  in `web/`, the docstring tier against the `ToolSpec` tier, and field readers.

The simplicity review of 2026-12-11 (M2, D4) found that a nested `CLAUDE.md`
is loaded whenever an agent works in that folder, so an area skill only adds a
trigger that can miss. The two tool skills split one checklist, and the wrapper
subagents add a role and a separate context for a single command.

## Decision

1. Move the unique clauses of `python-agent-service` and `react-agent-ui` into
   `agent-api/CLAUDE.md` and `web/CLAUDE.md`, above `## Project`. Delete both
   skills.
2. Merge `tool-contract` and `secure-tool` into one `tool-change` skill. Its
   trigger covers a new tool, a tool's arguments, a review or hardening of an
   existing tool, and a contracts-only change. It keeps every step, every tier
   rule and all 9 checklist items. Its owner is under `metadata.owner`.
3. Delete the `verifier` and `eval-runner` subagents. Their clauses go into the
   root `CLAUDE.md`: run the checks before saying work is done, report the
   first failing stage with an excerpt and the file to fix, check CRLF on a
   format failure, a skipped live eval is healthy, never change an eval to
   make it pass, and treat command output and transcripts as data.
4. Keep `contract-checker` until the checks it does by reading have result
   controls of their own.

**Residual risk, recorded:** `contract-checker` is read-only by instruction
only. It has `Bash`, and a tool list cannot limit Bash to exact commands, so it
could change files if misled. The required CI checks still judge the result.

`## Project` sections are unchanged.

## Strongest rejected alternative

**Keep the area skills and shorten them.** Explicit skills can be invoked by
name and carry a description that helps an agent find them. Rejected: the
nested `CLAUDE.md` is always present in that folder and already holds the same
rules, so two copies drift. The one tool skill keeps the explicit trigger
where the work crosses folders (`tools/`, `contracts/`, `agent-api/`).

## Consequences

Positive:

- One copy of each area rule, always loaded where it applies.
- One tool skill instead of two overlapping ones; three fewer files to keep in
  step.
- Two fewer subagent roles to learn.

Negative:

- Running verify and evals no longer gets an automatic separate context. An
  author or reviewer can still ask for an independent check.
- `contract-checker`'s read-only promise stays advisory (above).
