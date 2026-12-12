# 0011. Check tool tiers on the ToolSpec objects, not with a hook

- Status: Proposed
- Date: 2026-12-12

## Context

Every tool declares a risk tier (CLAUDE.md, `tools/README.md`). Two mechanisms
checked it:

- **`tools/tests/test_tool_tiers.py`** imports every module under `tools/`,
  walks the `ToolSpec` objects it finds and re-validates each one. It reports a
  tierless spec, an unknown tier, a spec built with `model_construct`, a tier
  changed after creation, a spec missing from the registry, and a registry key
  that is not the spec's name. It runs in `make verify` and in the required
  `verify` check.
- **The `tool-risk-tier` Claude Code hook** (149 lines plus fixtures) read the
  Python an agent was about to write under `tools/src/`, looked for a tier in
  the spelling of the code and the docstring, and blocked shell commands that
  wrote tool files.

The simplicity review of 2026-12-11 (D2) found that the hook judges spelling,
not the objects that run, so it cannot see a tier set through a variable, a
helper or another module. The walker judges the result and catches every bypass
the hook was written for. The hook only gave earlier feedback, and only to
Claude Code sessions.

## Decision

Validate the final `ToolSpec` objects in the walker, and stop also parsing
Python spellings before every tool write:

1. Delete `.claude/hooks/tool-risk-tier.mjs`, its two registrations in
   `.claude/settings.json` (PreToolUse and PostToolUse) and its fixture and
   test files.
2. Keep `ToolSpec` validation, `test_tool_tiers.py`, the `contract-checker`
   subagent and every tier and approval rule. Add an explicit case for a tier
   changed with `object.__setattr__`, so all four of the review's bypasses are
   tested by name.
3. The tier written in a tool's docstring becomes reviewed guidance
   (`tool-change` skill, checklist item 1), not an automatic check.

This removes a hook, which CLAUDE.md treats as loosening `.claude/` settings.
It is allowed only through the platform approval process: this ADR, and a
`platform-approved` label from a platform owner on the pull request.

## Strongest rejected alternative

**Keep the hook for early feedback.** A tier mistake would be reported when
the file is written rather than at `make verify`. Rejected: the hook covers
only Claude Code, guesses from spelling, and needs its own parser, fixtures and
false-positive handling. The walker gives the same verdict on every route,
including a person's editor, within one local test run.

## Consequences

Positive:

- One tier check, on what actually runs, the same for people and agents.
- 175 fewer lines in `.claude/`, and one fewer hook to start on every Edit,
  Write and shell command.

Negative:

- A missing or wrong tier is reported at test or CI time, not as the file is
  written.
- Whether the docstring tier matches the `ToolSpec` tier is checked in review,
  not automatically. Choosing the right tier always needed review.
