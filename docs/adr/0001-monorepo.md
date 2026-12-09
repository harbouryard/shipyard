# 0001. Use a single monorepo for backend and frontend

- Status: Proposed
- Date: 2026-12-09

## Context

Every project generated from this template has a Python backend (including the
agent runtime) and a React/TypeScript frontend. The two share contracts: API
payloads, agent tool inputs and outputs, and streamed events. A change to a
contract almost always touches both sides at once.

We need to decide whether the backend and frontend live in one repository or
in separate repositories.

## Decision

Backend, frontend and generated shared types live in one repository.

- Python packages are organised with **uv workspaces** (see ADR 0002).
- TypeScript packages are organised with **pnpm workspaces** (see ADR 0003).
- No meta-build tool (Nx, Turborepo, Bazel, Pants) is adopted by the template.
  The native workspace features of each ecosystem are enough at template scale.

## Strongest rejected alternative

**Polyrepo: separate repositories for backend and frontend.**

This allows independent release cadences, separate access control and smaller
checkouts. It was rejected because:

- Contract changes span repositories, so they cannot land in one atomic,
  reviewable pull request. Versioning and publishing a shared types package
  adds process to every schema change.
- The single-schema-source decision (ADR 0004) is much simpler when the
  generator and its consumers sit in the same tree, and drift is caught in the
  same CI run.
- The template would become two templates that drift apart over time.

## Consequences

Positive:

- Cross-stack changes are atomic: one branch, one review, one CI run.
- One place for shared tooling: pre-commit hooks, CI, editor settings and
  these ADRs.
- New contributors clone one repository and run one bootstrap.

Negative:

- CI must handle two ecosystems and should use path filtering so a
  frontend-only change does not run the full backend suite, and the reverse.
- Repository-level tooling (linting, formatting, pre-commit) must be configured
  for both Python and TypeScript.
- Access control is per repository, so it cannot be split by stack.

Follow-ups:

- Define the top-level directory layout and CI path filters when the template
  is scaffolded.

## Applicability

This holds for the template, because the template's purpose is a paired Python
and TypeScript stack that changes together.

It may not hold for every project. Some projects may need to split, for
example when a separate team owns and releases the frontend on its own
schedule, when several independent frontends consume one backend, or when
access to part of the code must be restricted. Such a project should record
the split in its own ADR, together with how it will keep contracts in sync
without breaking ADR 0004.
