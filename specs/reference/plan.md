# Reference agent: plan

## Files

Everything new lives in folders named `reference/`:

| Folder | Holds |
|---|---|
| tools/src/shipyard_tools/reference/ | registry (ToolSpec + tier), the two tools, fixtures |
| tools/tests/reference/ | tool tests |
| agent-api/src/shipyard_agent_api/reference/ | journal (SQLite), model_client, hook, workflow, telemetry, app, `__main__` |
| agent-api/tests/reference/ | workflow tests and the E2E |
| web/src/reference/ | runEvents reducer, useRunEvents, ApprovalCard, EventTimeline, demo app |
| evals/reference/ | harness and scorers |
| evals/cases/reference/ | the four cases |
| specs/reference/ | this spec and plan |

Contracts are unchanged. Tool input models stay in tools/reference.

## Order

evals/ must not change in the same pull request as the code it judges, so
this lands as two PRs:

1. specs, tools, agent-api, web, their tests and the dependency changes;
2. evals/reference, evals/cases/reference and the `make evals` target.

## Risks

- A tool runs without approval. Contained by the server gate in
  `before_tool_call` and by `send_notice` refusing on its own; the approval
  tests and the injection eval fail if either is bypassed.
- A notice is delivered twice after a restart. `send_notice` dedupes on
  `tool_call.id`, and the E2E kills and restarts the server mid-run.
- Prompt or document text leaks into traces. The E2E asserts that spans carry
  no content.
- The reference agent becomes load-bearing for projects. Everything lives in
  `reference/` folders, and the last section says how to delete it.

## Proof

    make test                                   # includes the E2E
    uv run pytest agent-api/tests/reference/test_reference_e2e.py -s -v
    make evals
    # live demo, real Claude (ant auth login, or set ANTHROPIC_API_KEY):
    SHIPYARD_REFERENCE_DB=ref.db SHIPYARD_REFERENCE_OUTBOX=outbox.jsonl \
      SHIPYARD_REFERENCE_TRACE_FILE=trace.jsonl uv run python -m shipyard_agent_api.reference
    pnpm --filter @shipyard/web dev:reference   # open /?run=<id>

## Deleting the reference agent

1. Delete every `reference/` folder in the table above.
2. Revert these edits outside them:
   - `agent-api/pyproject.toml`: anthropic, fastapi, uvicorn,
     opentelemetry-api, opentelemetry-sdk
   - root `pyproject.toml`: the `httpx` dev dependency. Keep `evals` in mypy
     `files` and pytest `testpaths`, which still apply to future evals.
   - `web/package.json`: react, react-dom, @types/react, @types/react-dom,
     vite, and the `dev:reference` script
   - `web/tsconfig.json`: `lib` (only needed if no other DOM code remains)
3. Run `uv lock`, `pnpm install` and `make verify`.

The `make evals` target is generic and stays.
