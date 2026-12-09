# contracts/

- **Owner:** @harbouryard/tech-leads
- **Purpose:** Pydantic contracts, the single schema source: platform contracts (template) and domain contracts (project), plus the generated JSON Schema and TypeScript.
- **Must never happen:** A generated file is edited by hand or drifts from its Pydantic source.

## Layout

- `src/shipyard_contracts/`: the Pydantic models (uv workspace member).
- `ts/`: the `@shipyard/contracts` TypeScript package (pnpm workspace member) that will hold the generated types. Its location is **provisional** until the generator ADR required by ADR 0004 is accepted.
