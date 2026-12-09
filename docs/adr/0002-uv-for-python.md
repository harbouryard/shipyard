# 0002. Use uv for Python dependency and environment management

- Status: Proposed
- Date: 2026-12-09

## Context

Python projects need a way to pin the interpreter version, create virtual
environments, resolve and lock dependencies, and manage several packages in
one repository (ADR 0001). Historically this has meant combining several
tools, such as pyenv, virtualenv, pip, pip-tools and Poetry. Each extra tool is
something every contributor and every CI job must install and configure in the
same way.

Agentic projects also tend to pull in large and fast-moving dependency trees
(model SDKs, agent frameworks, vector clients), so resolution speed and lock
reproducibility matter in day-to-day work and in CI.

## Decision

Use **uv** as the single tool for Python:

- interpreter installation and pinning (`.python-version`);
- virtual environment creation;
- dependency resolution and locking, with a committed `uv.lock`;
- multi-package layout through uv workspaces;
- running tools and scripts (`uv run`).

Project metadata stays in standard `pyproject.toml` (PEP 621) tables.

## Strongest rejected alternative

**Poetry.**

Poetry is mature, widely known and has a stable lockfile. It was rejected
because:

- It has no native workspace support for several packages in one repository,
  which ADR 0001 needs.
- Interpreter management is not its core concern, so projects typically add
  pyenv or similar as a second tool.
- Resolution and installation are much slower than uv's, and the difference
  grows with large dependency trees and cold CI caches.

## Consequences

Positive:

- One tool replaces pyenv, virtualenv, pip, pip-tools and Poetry.
- Fast, reproducible installs locally and in CI.
- `uv.lock` gives cross-platform locked resolution.

Negative:

- The project depends on a single vendor's tool. This is mitigated by keeping
  metadata in standard `pyproject.toml`, so moving to another PEP 621 tool stays
  cheap.
- Some contributors will be new to uv, and some third-party docs still assume
  pip or Poetry commands.

Follow-ups:

- Pin a minimum uv version in the template's contributor docs and CI.

## Applicability

This holds for every project generated from the template. A project with an
unusual constraint, such as a platform that mandates conda for native
scientific dependencies, should record the exception in its own ADR.
