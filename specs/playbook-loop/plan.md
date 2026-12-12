# Playbook loop: plan

## Files

| Path | Holds |
|---|---|
| `.claude/skills/{intent,spec,build,review,lesson}/SKILL.md` | One skill per step, usable locally and headless |
| `scripts/playbook.py` | Stdlib helpers the workflows call |
| `.github/workflows/playbook-spec.yml` | intent merged → spec PR |
| `.github/workflows/playbook-build.yml` | spec approved → code PR (+ evals PR) |
| `.github/workflows/playbook-review.yml` | advisory review comment on same-repo PRs |
| `scripts/tests/test_playbook.py` | helper, workflow and skill tests |
| `docs/adr/0016-automated-playbook-loop.md` | the decision |
| `docs/playbook.md`, `CLAUDE.md`, `docs/threat-model.md`, `docs/agent-identity.md`, `CHANGELOG.md` | how to use and set up the loop |

## Order

1. This intent, spec and plan, merged first, before any playbook workflow
   exists, so the new build workflow cannot fire on this spec.
2. The skills, helpers, workflows, tests and docs.
3. A sample intent on a throwaway repository with the secrets set, as proof.

## Risks

- An agent edits guardrails or the approved spec: the forbidden-path check
  fails the job before any push.
- Prompt injection through an intent or PR: tool allowlists and
  read-only tokens in the agent step; human merge.
- Runaway cost: `--max-turns`, one run per merge, review on same-repo PRs
  only, concurrency groups.
- A PR opened with `GITHUB_TOKEN` would not trigger CI: PRs are opened with
  the bot token.

## Proof

    make verify                                  # verify passed: stages 0-5
    uv run pytest scripts/tests/test_playbook.py # helper, workflow, skill tests

Then, on a throwaway repository with the secrets set: merge a sample intent,
see a spec PR, merge it as approved, see a code PR with the `Spec:` trailer
pass `make ci`.
