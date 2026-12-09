# 0007. Generate TypeScript with json-schema-to-typescript into contracts/generated/

- Status: Proposed
- Date: 2026-12-09

## Context

ADR 0004 makes Pydantic models the single schema source. It requires a separate
decision on the JSON Schema → TypeScript generator and on where the generated
output lives, and it asks that decision to settle three things:

- optional versus nullable fields, and fields with defaults;
- unions, including discriminated unions;
- values whose accepted input differs from their serialized output.

## Decision

- **Generator:** `json-schema-to-typescript`, pinned exactly in
  `contracts/ts/package.json`. A small Node script
  (`contracts/ts/scripts/json2ts.ts`) runs it. The Python exporter
  (`python -m shipyard_contracts.export`) is its only caller.
- **Output:** everything generated lives in `contracts/generated/`, and that
  directory is written only by `make contracts`:
  - `schema/<Model>.<mode>.json`: each model's JSON Schema, one file per mode;
  - `ts/output.ts`: types for what the API sends (serialization mode);
  - `ts/input.ts`: types for what the API accepts (validation mode).

  The TypeScript is generated from one bundled schema per mode, so nested
  models are declared once. `@shipyard/contracts` re-exports `output.ts`, and
  `@shipyard/contracts/input` re-exports `input.ts`.
- **Drift:** `make verify` regenerates everything in memory and fails on any
  missing, stale or changed file. `.gitattributes` forces LF line endings in
  `generated/`, so Windows checkouts do not drift.
- **Optional and nullable:** platform contracts use neither defaults nor
  `None`. Every field is required, so there is nothing to reconcile. Models set
  `json_schema_serialization_defaults_required`, so when a default is
  introduced later, the field stays required in `output.ts`.
- **Unions:** a discriminated union is a `RootModel` over an `Annotated` union
  with `Field(discriminator=...)`. It becomes a TypeScript union of interfaces
  with literal tags, and `switch` narrows it. `contracts/ts` holds a
  type-level test that fails `tsc` if narrowing stops working.
- **Input versus output:** the split into `input.ts` and `output.ts` handles
  this. A type that serializes differently, such as a decimal, gets the right
  shape on each side.
- Per-field titles are dropped before generation, so the TypeScript inlines
  field types instead of declaring an alias for every field.

## Strongest rejected alternative

**`pydantic-to-typescript` (pydantic2ts).**

It reads the models directly, so it would need no export step. It was
rejected because:

- It still shells out to `json-schema-to-typescript`, so it adds a layer
  without replacing the Node dependency.
- It exports one mode only, which drops the input/output split that ADR 0004
  asks for.
- The JSON Schema files are useful in their own right, for model-provider tool
  schemas and for eval tooling, so we need to generate them anyway.

## Consequences

Positive:

- One command regenerates every artefact, and one check catches every kind of
  drift.
- The generator version is pinned, so the output only changes when someone
  changes it on purpose.

Negative:

- Checking for drift needs Node and the pnpm install, as well as Python.
- Two TypeScript files declare the same names. A consumer has to import from
  the entry point that matches the direction of the data.
- JSON Schema constraints such as `minimum` and `pattern` do not reach the
  TypeScript types. They are enforced only where Pydantic validates.

## Applicability

This holds for the template and for every generated project. A project that
replaces the generator records that in its own ADR, and keeps
`contracts/generated/` and the drift check.
