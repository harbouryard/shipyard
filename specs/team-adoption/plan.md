# Team adoption: plan

## Files

| Path | Holds |
|---|---|
| `.github/workflows/playbook-spec.yml`, `playbook-build.yml`, `playbook-review.yml` | `generate`, `verify`, `publish`, `report` jobs on separate runners |
| `.github/workflows/playbook-doctor.yml` | manual check of the two secret values |
| `scripts/playbook.py` | `patch` and `apply` helpers; the path check reads an applied tree |
| `scripts/doctor.py`, `Makefile` (`doctor`) | the four readiness states |
| `scripts/check_repo_settings.py` | adds `template-required-checks.json` when present |
| `.github/settings/required-checks.json`, new `template-required-checks.json` | project checks; the template's self-test |
| `copier.yml`, `.github/platform-owners.jinja`, `.github/template_check.py` | `platform_owners` question and twin; template-only entries |
| `scripts/tests/test_playbook.py`, `test_doctor.py`, `test_pr_rules.py`, `test_make_ci.py`, `test_template_mechanics.py` | static workflow rules, doctor states, settings split, render |
| `docs/adr/0017-agents-and-credentials-never-share-a-runner.md` | the decision |
| `docs/quickstart.md`, `docs/playbook.md`, `docs/agent-identity.md`, `docs/threat-model.md`, `README.md`, `CHANGELOG.md` | how to start; the new trust boundary; 0.6.0 |

## Order

1. This intent, spec and plan.
2. Isolation and visibility: the job split and `report` in the three
   workflows, ADR 0017, threat model, tests. Touches `.github/` and
   `scripts/playbook.py`, so it needs the `platform-approved` label.
3. Project setup: the required-checks split, `platform_owners`, `make
   doctor`, `playbook-doctor`, tests. Also needs `platform-approved`.
4. The quickstart and the 0.6.0 changelog entry (first planned as 0.5.1;
   a question without a default is breaking under the versioning policy),
   with migration notes: replace the logins in `.github/platform-owners`, and remove `template
   self-test` from branch protection if it was added.
5. Proof on harbouryard/loop-e2e, then the dry run by an engineer who did
   not build the template. Tag `v0.6.0` on the merge commit of step 4,
   only after its pull request merges.

## Risks

- **The job split breaks the working loop:** the end-to-end run on
  loop-e2e is repeated before the tag, with one normal intent and one
  hostile one.
- **Patch round-trip loses files** (binary, mode, deletions): the patch is
  `git diff --binary` of the index against the base, applied with `git
  apply --index`, and a test round-trips adds, deletes, binary files and
  mode changes.
- **`platform_owners` breaks the byte-for-byte self-test:** the self-test
  passes the template's own logins with `--data`, and the twin renders them
  in the same format.
- **`make doctor` needs `gh` logged in:** without it, the remote states
  print `skipped: run gh auth login`, and the local state still runs.
- **Existing projects keep the old owners file** (it is project-owned):
  the changelog migration note says to replace it.

## Proof

    make verify                                    # verify passed: stages 0-5
    uv run pytest scripts/tests/test_playbook.py scripts/tests/test_doctor.py -q
    make doctor                                    # doctor: <n> of 4 states ready

Static tests:

- no `generate` or `verify` job references `PLAYBOOK_AGENT_TOKEN`;
- no `verify` job references any secret;
- no `publish` job runs `make`, `uv`, `pnpm`, `npm`, `pytest` or a script
  from the patched tree.

On harbouryard/loop-e2e:

- a normal intent reaches a build PR as before;
- a hostile spec, whose test dumps the environment, writes `BASH_ENV` and
  `PATH` entries to `$GITHUB_ENV` and `$GITHUB_PATH` and adds a git hook,
  finds no token and changes nothing in `publish`;
- a run with a forbidden path gets a `report` comment on its intent PR;
- `playbook-doctor` passes with good secrets and names the fix with a
  revoked token.

On a fresh project rendered with `platform_owners`, `make doctor` lists the
missing steps, and flags wrong owners and missing branch protection.
