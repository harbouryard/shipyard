# 0006. Use Copier as the template engine

- Status: Proposed
- Date: 2026-12-09

## Context

This repository is the starting point for every agentic Python +
React/TypeScript project. Two needs follow:

1. **Generation:** create a new project with a few parameters (name, package
   names, optional features) filled in.
2. **Evolution:** carry later template improvements (tooling upgrades, CI
   fixes, security changes, revised ADRs) into projects that already exist.

The second need is the main reason to have a shared template rather than a
one-off scaffold. Without it, each project freezes at the template version it
started from.

## Decision

The repository is a **Copier** template.

- Template questions and defaults are defined in `copier.yml`.
- Templated files use Jinja.
- Projects are created with `copier copy` and updated with `copier update`,
  which uses the answers recorded in each project's `.copier-answers.yml` and
  merges template changes against the version the project started from.
- Template releases are tagged, so projects update between known versions.
- The ADRs in this directory are shipped into generated projects as inherited
  decisions. Projects add their own ADRs alongside them.

## Strongest rejected alternative

**Cookiecutter.**

Cookiecutter is the most widely known Python templating tool and has a large
ecosystem. It was rejected because it has no built-in update path. Pulling
template changes into an existing project needs an add-on (such as cruft), and
updates are the main reason for this template to exist.

GitHub template repositories were also rejected. They copy a repository once,
with no parameters and no update path.

## Consequences

Positive:

- Template improvements reach existing projects through a reviewed update
  rather than manual copying.
- Each project records which template version it is on.

Negative:

- Template changes must be update-friendly: stable file paths, Copier
  migrations for moves and renames, and no needless churn.
- Jinja in source files makes them harder to lint and type-check directly. The
  template needs a CI job that renders a sample project and runs its full test
  suite.
- Contributors need to learn Copier's update and conflict-resolution workflow.

Follow-ups:

- Scaffold `copier.yml` and the rendered-project CI job. Done: the `template
  self-test` job in `.github/workflows/template.yml`.
- Define the questions, path ownership and release policy. Done in v0.1.0:
  `copier.yml` asks two questions and names the project-owned paths that
  updates never write. Templated files are `.jinja` twins of real files, so
  this repository stays a working project. `CHANGELOG.md` holds the
  major/minor/patch policy and the migration notes for each release.

## Applicability

This is a template-level decision by definition. Generated projects do not
make it again.

A project may choose to stop tracking template updates, for example after
diverging heavily. It should record that in its own ADR, because doing so means
it no longer receives template fixes.
