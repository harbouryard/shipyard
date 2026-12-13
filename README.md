# Agent service template

A monorepo template for an agent service: a Python agent API, its tools, shared
contracts and a React UI, with one command for every check CI requires.

    uvx copier copy --trust --vcs-ref vX.Y.Z gh:harbouryard/shipyard my-project
    cd my-project
    make setup    # install locked dependencies and the git hooks
    make ci       # verify, evals, secrets and pr rules: what CI runs

Then write an intent (`/intent` in Claude Code) and approve each step by
merging: agents write the spec, the code and the reviews (`docs/playbook.md`).
`docs/quickstart.md` goes from the copy to the first intent, and `make doctor`
lists every setup step still missing.

Start with `CLAUDE.md` for commands and conventions, `docs/adr/` for the
decisions behind the layout, and each top-level folder's README for its owner
and what must never happen there. Template releases and upgrade steps are in
the template repository's `CHANGELOG.md`.
