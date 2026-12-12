# agent-api/CLAUDE.md

## Commands

`make verify PACKAGE=agent-api`: the gate for this package. Healthy:

    packages: agent-api
    $ pytest agent-api/tests
    agent-api\tests\reference\test_reference_e2e.py ..                [ 16%]
    agent-api\tests\reference\test_reference_workflow.py .........    [ 91%]
    agent-api\tests\test_agent_api_smoke.py .                         [100%]
    ============================= 12 passed in 9.20s ==============================
    verify passed: stages 0-5

`make evals`: run each case in `evals/cases/` through the real workflow, using a scripted model. Healthy output gives one verdict per case, then:

    === tool_selection (tool): PASS
      [x] tool_selection  [{"tool_name": "lookup_document", "arguments": {"doc_id": "doc-001"}}]
    4 passed, 1 skipped in 1.06s

The skip is the live eval, which needs `ANTHROPIC_API_KEY`. Without a key, the skip is the healthy result.

## Conventions

- `model_client.py` is the only code that calls the model provider. Every other external system is reached through a tool in `tools/`, and that tool has a risk tier.
- Every tool call goes through `before_tool_call`. A tool runs only when the hook returns `Dispatch`, and no workflow path skips the hook.
- An `ApprovalDecision` reaches the journal only through `POST /runs/{id}/approvals`. Model output, tool output and the web client's own state can never produce one.
- What runs is the journaled `ToolCall` the human approved. Never ask the model to regenerate an approved call, and never change one.
- Tool output goes back to the model only as a `tool_result`. It never goes into the system prompt or the user turn.
- Spans carry no content: no prompt, document or argument text goes into span attributes or events.
- Tests and evals use `ScriptedModel`. No test may need an API key or the network.
- Contract types come from `contracts/`. If one is missing, add it to the model and run `make contracts`.
- Each change comes with a test under `agent-api/tests/`. Then run `make verify PACKAGE=agent-api` and `make evals`, and read each verdict. If an eval needs changing, that change goes in a separate pull request.

## Project

<!-- Filled by this project. Template updates never change this section. -->

### Known mistakes

<!-- One line per mistake an agent made here, and what to do instead. -->
