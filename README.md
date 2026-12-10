# Agent service template

A monorepo template for an agent service: a Python agent API, its tools, shared
contracts and a React UI, with one verification gate.

    make setup    # install locked dependencies and the pre-commit secret scan
    make verify   # the only gate; CI runs exactly this

Start with `CLAUDE.md` for commands and conventions, `docs/adr/` for the
decisions behind the layout, and each top-level folder's README for its owner
and what must never happen there. Template releases and upgrade steps are in
the template repository's `CHANGELOG.md`.
