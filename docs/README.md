# docs/

- **Owner:** @harbouryard/docs-owners
- **Purpose:** Documentation for people working in the repo. Architecture decision records live in `docs/adr/`. `quickstart.md` takes a new project from the copy to its first intent. `agent-identity.md` sets up the bot account agents run as, and last-push approval (A-18).
- **Must never happen:** A doc describes a command, check or rule that the repo no longer has, or states a decision that no ADR records.

## Source-of-truth register

For each artifact of the work loop: where it lives, who owns it, the stage
that writes it, the stage that reads it, and what checks it. `NONE` means
only review stands behind it. `threat-model.md` maps the trust boundaries.

| Artifact | Path | Owner | Written at | Read at | Check |
|---|---|---|---|---|---|
| Intent | `intent/<id>.md` | maintainers | Plan | Design | `scripts/doc_lint.py` in verify |
| Spec | `specs/<id>/spec.md` | maintainers | Design | Build, Review | `doc_lint.py`; `pr rules` `spec-not-approved` needs `status: approved` on main |
| Plan | `specs/<id>/plan.md` | maintainers | Design | Build | `doc_lint.py`; `pr rules` needs it on main |
| Shared contracts | `contracts/src/`, exported by `make contracts` | maintainers | Build | agent-api, tools, web | verify stage 5 drift check |
| Tool risk tier | `ToolSpec` in `tools/` | maintainers | Build | Approval gate | `tools/tests/test_tool_tiers.py` |
| Eval cases | `evals/cases/` | maintainers | Test | `make evals` | `pr rules` `evals-with-judged-code` |
| Review checklist | `REVIEW.md` | maintainers | Any | Review | NONE |
| Loop skills | `.claude/skills/{intent,spec,build,review,lesson}/` | maintainers | — | Every stage | `scripts/tests/test_playbook.py` |
| Loop workflows | `.github/workflows/playbook-*.yml` | maintainers | — | Merge of an intent or approved spec; every PR | `test_playbook.py`, zizmor, workflow hardening tests |
| Decisions | `docs/adr/` | maintainers | Any | Everyone | `pr rules` `accepted-adr-edited` |
| Threat model | `docs/threat-model.md` | docs-owners | Design, Review | Review | NONE |
| Lessons | `lessons/` | maintainers | Maintain | Plan, Build | Secret scan only; content NONE |
