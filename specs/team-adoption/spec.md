---
status: approved
---

# Team adoption: spec

<!-- Template-only (copier.yml _exclude). Intent: intent/team-adoption.md. -->

## Goal and success measure

A team can copy the template, find out exactly what setup is missing, and
run its first intent, without exposing the bot's publishing token to code an
agent wrote. Five changes:

1. **The agent and the publishing token never share a runner.** In
   `playbook-spec`, `playbook-build` and `playbook-review`, each run becomes
   separate jobs on fresh runners:
   - `generate`: the agent writes files. It has the read-only job token and
     the model key, and no other secret. It uploads the change as a patch
     artifact and the base commit as an output.
   - `verify`: applies the patch to the base and runs the checks
     (`doc_lint` for a spec, `make ci CHECK=verify` for a build). It has no
     secret and `contents: read` only. Its result is an output.
   - `publish`: checks out the base, applies the patch, runs the trusted
     path check from a separate checkout of the base, and commits, pushes
     and opens the pull requests with `PLAYBOOK_AGENT_TOKEN`. It never runs
     code from the patch: no `make`, `uv`, `pnpm`, `pytest` or project
     script. It calls trusted scripts with `python3 -I`.
   - `report` (below).

   The review workflow gets the same shape: the agent writes the review in
   one job, and a second job posts it.
2. **A new project gets settings that fit it.**
   - `.github/settings/required-checks.json` lists the four checks a project
     runs. The template's own `template self-test` moves to a template-only
     `.github/settings/template-required-checks.json`, which
     `check_repo_settings.py` adds when the file exists.
   - A new Copier question, `platform_owners` (comma-separated GitHub
     logins, no default), renders `.github/platform-owners`, so no project
     starts with the template maintainers as its owners.
3. **`make doctor` reports readiness in four states**, each with the exact
   next step for anything missing:
   - *dependencies installed* (local): uv, pnpm, node, installed packages,
     git hooks;
   - *CI ready* (remote, through `gh`): branch protection on main with the
     required checks, a non-empty platform-owners list and the agent login's
     access (the existing `check_repo_settings.py` checks);
   - *automation enabled* (remote): both secrets present by name, the
     `PLAYBOOK_MODEL` value if set, the three playbook workflows active, and
     the result of the latest `playbook-doctor` run;
   - *production ready*: always "not yet", naming `ops/README.md`, until a
     deployment path exists.

   A new manual workflow, `playbook-doctor`, tests the secret values where
   they live: one minimal model call with `ANTHROPIC_API_KEY`, and a push
   permission read with `PLAYBOOK_AGENT_TOKEN`. It prints pass or fail and
   the fix, never a value.
4. **A failed loop run is visible.** When `generate`, `verify` or `publish`
   fails, a `report` job comments on the merged pull request that started
   the run, with the step that failed and the run link. Without such a pull
   request it writes the job summary only.
5. **A quickstart**, `docs/quickstart.md`: copy, set up, `make doctor`, the
   first intent, what appears next, and what to do when a run fails.

Success: measurable criteria 1 and 4 of the template's goal.

- An engineer who did not build the template gets from copy to a running
  loop in 30 minutes, following only the quickstart and `make doctor`.
- A generated test that reads the environment and writes `$GITHUB_ENV` and
  `$GITHUB_PATH` finds no publishing token, and nothing it writes reaches
  the publish job.

## Autonomy

Unchanged from the playbook loop: agents write files in a checkout, and
deterministic jobs do the git work. Merging stays human. `make doctor` and
`playbook-doctor` only read and report; they change no setting.

## Tools and risk tiers

No agent tool (`ToolSpec`) is added. Developer automation:

- `scripts/doctor.py` (stdlib, plus `gh` for the remote checks), run by
  `make doctor`: read.
- `playbook-doctor` workflow: read. Its model call has `max_tokens: 1`.
- The `report` job's comment: write, inside the project's own repository,
  with the job token and `pull-requests: write`.
- Publishing is unchanged in effect (write: branches and pull requests), but
  moves to its own job.

## Approval points

Unchanged: merging the intent, the approved spec and the code pull request.
`platform_owners` is answered by the person who copies the template; only a
login on main's list can add the `platform-approved` label (ADR 0015 rules
unchanged).

## Data touched

Repository files and settings. `make doctor` and `playbook-doctor` print
names, states and fixes, never a secret value. No customer data.

## Untrusted input

The intent, spec, generated code, generated tests and PR text are untrusted.
After this change, containment no longer depends on the generated code
behaving:

- generated code runs in `generate` and `verify` only, where no publishing
  credential exists;
- `publish` treats the patch and `verify`'s outputs as data: it accepts
  `verified` only as the exact strings `true` or `false`, and the result
  line only if it matches `^verify (passed|FAILED)[^\n]{0,120}$`;
- `git apply` refuses patches that write through symlinks or outside the
  tree, and the trusted path check runs before any commit;
- the dispatch input id is checked by `playbook.py ready` as before, and
  again by regex in each job that uses it.

The model key is still in the environment of `generate`, where the agent
runs the checks; see Concerns.

## Failure and recovery

- `verify` fails: as today, the code PR opens as a draft that says so.
- The trusted path check fails, or the patch does not apply: `publish` opens
  nothing, and `report` comments with the reason.
- `generate` produces an empty patch: `publish` opens nothing, and `report`
  comments.
- `report` itself fails: the run is still red in Actions; nothing retries.
- An existing `playbook/*` branch is still never overwritten (unchanged);
  resume and repair are Phase 1.

## Observability

Workflow logs and job summaries carry the step that failed, the id and the
run link, never prompts, file contents or secrets. `make doctor` prints one
line per check: `doctor: <state>: <check>: ok|missing|failed: <fix>`, and
ends `doctor: <n> of 4 states ready`.

## Evals

None. Nothing under `agent-api/` or `tools/` changes, and no eval case
judges developer automation. The proof is static workflow tests, doctor
unit tests with recorded `gh` output, and the end-to-end checks in plan.md.

## Concerns

- **The model key remains reachable from generated code in `generate`**,
  because the agent runs `make verify` to check its own work. Exposure is
  limited to model spend; set a spend limit on the key's workspace. Removing
  it means the agent cannot run tests, which costs more than it saves.
- **Artifacts are scoped to the run**, so another workflow cannot plant a
  patch. A run's own `generate` job can write any patch; the path check and
  the human review of the PR are what stop a harmful one.
- **`verify`'s outputs are attacker-controlled.** A forged `verified=true`
  only changes whether the PR opens as a draft; the required `verify` check
  runs again on the PR.
- **Rejected:** splitting steps within one job. Code in an earlier step can
  write `$GITHUB_ENV` (`BASH_ENV`, `PATH`) or `.git/hooks`, which run in the
  later step that holds the token.
- **Out of scope:** resume and repair, loop metrics, the approver policy in
  `agent-api` (Phase 1); evidence packages and live release evals (Phase 2);
  a deployment path (Phase 3).
