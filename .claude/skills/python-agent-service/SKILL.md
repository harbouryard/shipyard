---
name: python-agent-service
description: Work on the Python agent service in agent-api/, which holds the workflow, the model steps, the approval endpoint and the run journal. Use when changing how the agent calls the model, dispatches tools, records approvals or emits events.
owner: backend
---

# Python agent service

## Rules

- One module (`model_client.py`) calls the model provider. Every other
  external system is reached through a tool in `tools/`, and that tool has a
  risk tier.
- Every tool call goes through `before_tool_call`. A tool runs only when the
  hook returns `Dispatch`, and no workflow path may skip the hook.
- An `ApprovalDecision` reaches the journal only through
  `POST /runs/{id}/approvals`. What runs is the journaled `ToolCall` the human
  approved. Never regenerate an approved call, and never change one.
- Tool output goes back to the model only as a `tool_result`.
- Spans carry no content.
- Tests and evals use `ScriptedModel`. No test may need an API key or the
  network.
- Contract types come from `contracts/`. If one is missing, add it to the
  model and run `make contracts`.

## Loop

1. Make the change, with a test beside it under `agent-api/tests/`.
2. Run `make verify PACKAGE=agent-api`. It must end with `verify passed`.
3. Run `make evals` and read each verdict. If an eval needs changing, that
   change goes in a separate pull request.
