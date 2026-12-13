# 0017. Agents and the publishing token never share a runner

- Status: Proposed
- Date: 2026-12-13

## Context

ADR 0016 kept the bot token away from the model. The agent step had a
read-only token, and a later deterministic step in the same job pushed and
opened the pull request with `PLAYBOOK_AGENT_TOKEN`.

A step boundary is not a credential boundary. Code that the agent wrote, or
code that runs because of it, can:

- run in the publishing step directly. `playbook-build` ran
  `make ci CHECK=verify` in the step that held the token, so every
  generated test inherited it.
- run in a later step indirectly. Any earlier step can write `$GITHUB_ENV`
  (for example `BASH_ENV`), `$GITHUB_PATH`, or `.git/hooks`, and all of
  these act inside the next step. In `playbook-spec`, the agent's own
  `doc_lint` run imports from `scripts/`, which the agent can write to.

A hostile intent or spec could therefore make a generated test send the
token somewhere. The 2026-12-13 review of the loop found the first path, and
the team-adoption spec found the second.

## Decision

Each playbook run is split into jobs, and each job runs on a fresh runner.
Only files pass between jobs, as artifacts.

1. **generate**: the agent writes files and may run checks. It holds the
   read-only job token and the model key. The change leaves the job only as
   a patch (`scripts/playbook.py patch`).
2. **check**: applies the patch and runs the checks (`doc_lint` for a spec,
   `make ci CHECK=verify` for a build). It holds no secret. Its outputs are
   treated as untrusted data.
3. **publish**: checks out main and copies `scripts/playbook.py` before it
   applies the patch. It runs that copy with `python3 -I`, first to apply
   the patch and then to run `check-paths`. Then it commits, pushes and
   opens the pull requests with the bot token. It runs no `make`, `uv`,
   `pnpm`, `npm`, `node` or `pytest`, nor anything from the patch.
4. **report**: when a job fails, it comments on the pull request that
   started the run. It has the job token with `pull-requests: write` and no
   other secret.

The review workflow follows the same rule: the agent writes the review in
one job, and a second job posts it. `scripts/tests/test_playbook.py` checks
all of this statically.

## Strongest rejected alternative

**Split the steps inside one job, and keep the token out of the verify
step.** It changes a few lines. It is rejected because an earlier step on
the same runner can plant `BASH_ENV`, a `PATH` entry or a git hook, and any
of these runs in the step that holds the token.

## Consequences

Positive:

- Nothing an agent writes executes where the publishing credential exists.
  Containment no longer depends on the generated code behaving.
- A failed run says so on the pull request that started it.

Negative:

- Two more runners per run (about one to two minutes, and the `check` job
  repeats `make setup`).
- **The model key is still reachable from generated code** in `generate`,
  because the agent runs the tests itself. The exposure is model spend. Set
  a spend limit on the key's workspace.
- `check`'s outputs can be forged by the code it runs. At worst a forged
  output opens a failing build as a non-draft PR. The required `verify`
  check runs again on the PR, so the build still cannot merge.
