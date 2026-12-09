# 0003. Use pnpm for TypeScript package management

- Status: Proposed
- Date: 2026-12-09

## Context

The frontend and any shared TypeScript packages need a package manager that
installs dependencies reproducibly, supports several packages in one
repository (ADR 0001) and behaves the same for every contributor and CI job.

The main candidates are npm, pnpm, Yarn and Bun.

## Decision

Use **pnpm**:

- a committed `pnpm-lock.yaml`;
- pnpm workspaces (`pnpm-workspace.yaml`) for multiple packages, with the
  `workspace:` protocol for internal dependencies;
- the exact pnpm version recorded in the `packageManager` field of the root
  `package.json`.

The `packageManager` field records the version; it does not install it. The
template therefore provides a documented bootstrap step that installs and uses
that exact version for contributors and in CI, and CI fails if the pnpm in use
does not match the field. Corepack reads the same field, so contributors who
already use Corepack stay compatible, but the template does not depend on it:
Node.js stopped bundling Corepack from v25.

## Strongest rejected alternative

**npm workspaces.**

npm ships with Node.js, so it needs no extra install and is the most familiar
option. It was rejected because:

- Its hoisted, flat `node_modules` allows phantom dependencies: code can
  import a package it never declared, and that breaks later and far from the
  cause.
- Installs are slower and use more disk than pnpm's content-addressed store.
- Workspace ergonomics are weaker, for example filtered commands across
  packages and explicit `workspace:` references.

Bun was also considered. Its install speed is strong, but compatibility of its
runtime and tooling with the wider Node.js ecosystem is still less proven than
pnpm's.

## Consequences

Positive:

- Strict dependency isolation catches undeclared imports early.
- Fast installs and a shared on-disk store.
- First-class workspace commands (`pnpm --filter`, `pnpm -r`).

Negative:

- Contributors and CI must install pnpm through the bootstrap step. That is one
  more step than npm needs, and the bootstrap must stay in step with the
  `packageManager` field.
- A few tools assume a flat `node_modules` and may need settings in `.npmrc`
  (for example `public-hoist-pattern`) to work.

Follow-ups:

- Define the bootstrap step and the CI version check when the template is
  scaffolded.

## Applicability

This holds for every project generated from the template.
