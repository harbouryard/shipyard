---
name: tool-contract
description: Define or change the contract of an agent tool, meaning its input model, its ToolSpec entry and its risk tier, and regenerate the shared schema. Use when adding a tool, changing a tool's arguments, or touching a model under contracts/src/.
owner: tech-leads
---

# Tool contract

A tool's contract is its input model, its `ToolSpec` and its risk tier. The
Pydantic models are the only schema source. JSON Schema and TypeScript are
generated from them.

## Steps

1. Write the input model in the tool's module under `tools/src/`. Use
   `model_config = ConfigDict(extra="forbid", title="<tool_name>")`, and give
   every field a constraint or a description the model can act on.
2. Open the module with a docstring that declares the tier:
   ``"""Tool N, risk tier `read`: what it does."""``
3. Register it in the package's `registry.py` as a `ToolSpec` with `name`,
   `description`, `risk_tier` and `input_schema=<Input>.model_json_schema()`.
   Add a comment above `risk_tier` that says why this tier applies.
4. If you changed a model under `contracts/src/`, run `make contracts`. Then
   commit the model and `generated/` together. Never edit `generated/` by hand.
5. Run `make verify PACKAGE=tools` (and `PACKAGE=contracts` if a contract
   changed).

## Choosing the tier

- `read`: the tool has no side effects.
- `write`: the tool makes a change we can undo.
- `irreversible`: the tool reaches people or systems outside ours, and the
  change cannot be recalled.
- If you are unsure, pick the higher tier. A human approves every `write` and
  every `irreversible` call, and the server enforces that.

## Never

- Never add a field that nothing reads. Each contract field names its reader
  in a docstring.
- Never change an eval in the same pull request as the tool it judges.
