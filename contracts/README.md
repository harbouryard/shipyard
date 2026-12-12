# contracts/

- **Owner:** @harbouryard/maintainers
- **Purpose:** Pydantic contracts, the single schema source: platform contracts (template) and domain contracts (project), plus the generated JSON Schema and TypeScript.
- **Must never happen:** A generated file is edited by hand or drifts from its Pydantic source.

## Layout

- `src/shipyard_contracts/platform/`: the template's contracts: `ToolSpec`, `ToolCall`, `ApprovalRequest`, `ApprovalDecision`, `AgentEvent`, `RunRecord`. Every field names its reader in a docstring; add none that nothing reads.
- `src/shipyard_contracts/domain/`: the project's own contracts. It's empty in the template.
- `src/shipyard_contracts/registry.py`: every exported model (platform + domain).
- `generated/`: **written only by `make contracts`** (ADR 0007). It holds `schema/` (JSON Schema per model, in validation and serialization mode) and `ts/output.ts` / `ts/input.ts` (TypeScript per mode). `make verify` fails if any of it differs from what the models generate.
- `ts/`: the `@shipyard/contracts` TypeScript package. It re-exports `generated/ts/` (`@shipyard/contracts` for what the API sends, `@shipyard/contracts/input` for what it accepts) and holds the json2ts script the exporter calls.

## Changing a contract

1. Edit the model under `src/shipyard_contracts/`.
2. Run `make contracts`.
3. Commit the model and `generated/` together.
