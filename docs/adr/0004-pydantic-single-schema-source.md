# 0004. Pydantic models are the single source of schema truth

- Status: Proposed
- Date: 2026-12-09

## Context

Agentic Python + TypeScript projects define the same shapes in several places:

- API request and response bodies;
- domain objects;
- agent tool inputs and outputs, and LLM structured-output schemas;
- events streamed to the frontend;
- the TypeScript types the frontend uses for all of the above.

When these are written by hand in more than one place, they drift apart. The
drift usually shows up at runtime, often only for one agent path or one rarely
used field.

## Decision

Every shared schema is defined **once, as a Pydantic model** in the Python
codebase.

- TypeScript types (and any frontend runtime validators) are **generated** from
  the JSON Schema that the Pydantic models export. Generated files are never
  edited by hand.
- CI regenerates them and fails if the committed output differs (drift check).
- Hand-written TypeScript duplicates of a shared schema are not allowed.
- Agent tool definitions and structured-output schemas are taken from the same
  Pydantic models, not redeclared for the model provider.
- Frontend-only state that never crosses the API (UI state, form drafts) is
  out of scope and may use local TypeScript types.

This ADR settles who owns the schemas. It does not choose the TypeScript
generator. That choice is a separate ADR, which must be accepted before any
shared contract is implemented (see Follow-ups).

## Strongest rejected alternative

**Schema-first: OpenAPI or JSON Schema files as the source, with code generated
into both Python and TypeScript.**

This is language-neutral and makes the contract an explicit artefact. It was
rejected because:

- Writing raw OpenAPI or JSON Schema by hand is slower and more error-prone than
  writing typed Python models, and it gives no editor or type-checker help.
- Agent frameworks and LLM structured-output APIs in Python use Pydantic
  models directly. Generated Python models are usually clumsier than
  hand-written ones and make validators and methods awkward to add.
- In these projects the Python backend owns the contract, so putting the source
  in Python removes one translation step.

## Consequences

Positive:

- Each contract changes in one place, and drift fails CI rather than
  production.
- Generation prevents independently maintained copies of each schema. It does
  not by itself guarantee that frontend types match the backend's runtime
  validation and serialization; the generator ADR must cover that gap.
- Synthetic data generators can be derived from the same models (ADR 0005).

Negative:

- A code generation step must run locally and in CI.
- TypeScript types are only as expressive as Pydantic's JSON Schema output.
  Discriminated unions, generics and custom serializers need care to
  generate cleanly.
- Frontend developers need to change Python files, or ask for them to be
  changed, to alter a shared contract.

Follow-ups:

- An ADR choosing the JSON Schema → TypeScript generator and the location of
  the generated output. It must be accepted before shared contracts are
  implemented, and it must define checks for at least:
  - optional versus nullable fields, and fields with defaults;
  - unions, including discriminated unions;
  - values whose accepted input differs from their serialized output. For
    example, Pydantic can accept a decimal as a JSON number but serialize it
    as a string, so request and response types may need to come from the
    validation-mode and serialization-mode schemas respectively.

## Applicability

This holds for the template, and for any project whose Python backend owns its
contracts.

It does not hold for contracts the project does not own. A project that
consumes a third-party API, or a schema owned by a shared registry, should
treat that external specification as the source for those types and record
that in its own ADR. This ADR still applies to the project's own contracts.
