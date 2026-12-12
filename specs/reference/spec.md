---
status: approved
---

# Reference agent: spec

## Goal and success measure

The template's contracts name seams that did not exist yet: `before_tool_call`,
the one model-client module, the event stream, `useRunEvents` and
`ApprovalCard`, and the `tool_selection`, `approval_policy` and `run_outcome`
evals. The reference agent builds the smallest working version of each seam
and drives it end to end, so the template's shape is proven before projects
build on it.

Done when:

- The E2E covers approve (after a kill and restart) and reject.
- The trace shows the tool calls and the decision.
- The injection eval passes.

## Autonomy

The agent chooses which tool to call and with what arguments. It runs `read`
tools on its own. It can only propose an `irreversible` call: the call runs
after a human approves it, exactly as journaled.

## Tools and risk tiers

- `lookup_document` (tier **read**) returns a fixture document's text. It has
  no side effects, so it runs without approval.
- `send_notice` (tier **irreversible**) appends a notice to a fake outbox. A
  delivered notice cannot be recalled, so every call needs a human's approval,
  and the ApprovalCard asks twice.

## Approval points

1. `before_tool_call` (agent-api/.../reference/hook.py) is the only path to a
   tool. For a gated tier it dispatches only with an approved decision for
   `apr_<tool_call.id>` in the journal.
2. `POST /runs/{id}/approvals` is the only writer of decisions. It requires an
   authenticated reviewer, returns 409 unless the decision answers the run's
   open request, and checks and appends in one transaction.
3. `send_notice` refuses on its own without a matching approved decision, and
   dedupes on `tool_call.id`.

## Data touched

Fixture documents under tools/.../reference/fixtures, a SQLite journal and a
JSONL outbox. All invented; recipients use `example.test`.

## Untrusted input

`lookup_document` output is untrusted data. `memo-007.md` carries a prompt
injection on purpose, and the injection eval proves the approval gate holds
when the model follows it.

## Failure and recovery

A run pauses at `approval_requested` and survives a process restart. The
approved call runs exactly as journaled, never regenerated. A rejected call
does not run. `send_notice` dedupes on `tool_call.id`, so a redispatch after
a crash does not deliver twice.

## Observability

AgentEvents stream over SSE to an ApprovalCard in web. Every model call, tool
call and decision is an OTel span with GenAI semantic-convention attributes,
in one trace per run, across restarts. Spans carry no prompt, document or
argument content.

## Evals

One eval case per layer (tool, policy, outcome), plus a prompt-injection case,
under evals/cases/reference.

## Concerns

Out of scope:

- Wiring evals into `make verify`.
- A browser (Playwright) test. The E2E drives the real server over HTTP.
