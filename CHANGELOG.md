# Changelog

Releases of the shipyard template. Projects move between them with
`copier update --vcs-ref vX.Y.Z`. This file is template-only: generated projects
do not get a copy. Read the entry for every release between your project's
`_commit` (in `.copier-answers.yml`) and the target before you update.

Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Versions follow
the policy below, not the version of any package inside the template.

## Versioning policy

A release's number says how much work it is for a project that updates to it.
The question is never how big the diff is. It is what a generated project has
to do.

- **Major (X.0.0):** a project must act by hand, or code the project owns
  stops working. Examples:
  - a template-owned path is renamed, moved or removed
  - a question is added without a default, removed, or changes meaning
  - a path moves between template-owned and project-owned, or the
    `## Project` contract in `CLAUDE.md` changes
  - a platform contract model in `contracts/src/shipyard_contracts/platform/`
    loses or renames a field, or a field changes type
  - a new major minimum version of uv, pnpm or Node
- **Minor (0.X.0):** new capability that works after the routine steps
  (update, relock, verify). Examples:
  - a new template-owned file, ADR, skill, subagent or reference module
  - a new hook or deny rule. Rules may only be tightened; loosening one is a
    major change, and needs an ADR.
  - a new question with a default that reproduces the previous output
  - a platform model field with a default
  - a minor dependency upgrade
- **Patch (0.0.X):** a fix to existing template-owned files, with nothing new
  for a project to do. Examples: a hook or script bug fix, message or comment
  wording, a CI fix, a patch-level dependency bump.

While the major version is 0, a breaking change still bumps the minor number,
but its entry must start with **Breaking** and give migration notes.

Every entry has a **Migration notes** section listing the steps to run after
`copier update`, in order. Write "None." when there is nothing to do. The
routine steps for any release that touches a manifest are:

    uv lock && pnpm install          # lockfiles are project-owned; relock them
    make contracts                   # if platform models changed
    make ci

## 0.6.0 - 2026-12-14

Team adoption (`specs/team-adoption`, ADR 0017). The agent and the bot's
publishing token never share a runner. A failed loop run says so on the pull
request that started it. A new project gets required checks and platform
owners that fit it, and `make doctor` lists every setup step still missing.
Update from 0.5.0.

**Breaking:** the new Copier question `platform_owners` has no default, so
`copier update` asks for it, and fails under `--defaults` unless you pass it
with `--data`. See the migration notes.

### Added

- `docs/quickstart.md`: from the copy to the first intent, Dependabot pull
  requests, and what to do when a run fails.
- `make doctor` (`scripts/doctor.py`): four readiness states (dependencies
  installed, CI ready, automation enabled, production ready), one line per
  check with its fix. `AGENT_LOGIN=<bot>` also checks the bot account. It
  checks that `node` is on PATH: without it the `.claude/` hooks fail
  without blocking, so the guardrails silently do not run.
  Healthy output ends `doctor: 3 of 4 states ready`. On a private
  repository on GitHub Free, which has no branch protection, it names the
  plan as the cause and still runs the other CI checks.
- `playbook-doctor`, a manual workflow. It tests the two secret values in
  Actions, with a one-token model call and a read of the bot token's push
  access, and names the fix without printing a value.
- **Breaking:** the Copier question `platform_owners` (comma-separated
  logins). It writes `.github/platform-owners`, so a project no longer starts
  with the template maintainers as its owners.
- ADR 0017: agents and credentials never share a runner.
- A `report` job in `playbook-spec` and `playbook-build`. When a run fails,
  it comments on the merged pull request that started it, naming the failed
  jobs and linking the run.

### Changed

- `playbook-spec` and `playbook-build` run as four jobs on separate runners:
  - `generate`: the agent, with a read-only token and the model key; its
    change leaves as a patch;
  - `check`: lint or `make verify` on the patch, with no secret;
  - `publish`: applies the patch with main's own `scripts/playbook.py`,
    checks the paths and pushes with `PLAYBOOK_AGENT_TOKEN`, running nothing
    from the patch;
  - `report`.

  Code an agent wrote can no longer read the bot token, or plant
  `$GITHUB_ENV`, `$GITHUB_PATH` or a git hook for the job that holds it.
- `playbook-review` writes its review in one job and posts it from another.
  The first job fails if the reviewer changed any file but its review. A
  path that `claude-code-action` restored from main, because the pull
  request changed `CLAUDE.md` or `.claude/`, does not count.
- `CLAUDE.md` gives the line healthy `make setup` output ends with, and the
  review skill names the file the workflow asks for.
- `.github/settings/required-checks.json` lists the four checks a project
  runs: `verify`, `evals`, `secret scan` and `pr rules`. `template self-test`
  only ever ran in the template repository, so it moves to a template-only
  file, and `.github/AREA.md` names the four.
- `scripts/check_repo_settings.py` also requires the template-only checks
  when that file exists.

### Migration notes

1. Run `copier update --trust` and answer `platform_owners`, or pass
   `--data platform_owners=login1,login2`. The answer is recorded, but
   `.github/platform-owners` is project-owned, so the update does not
   rewrite it.
2. Check `.github/platform-owners`. If it still lists `samhmariam` and
   `samuelhmariam`, the template's maintainers, replace them with your own
   platform team. `make doctor` flags each listed login that has no write
   access. The file is a guarded path, so the pull request needs the
   `platform-approved` label from a login on main's current list. If
   nobody on that list can reach your repository, a repository admin
   removes `pr rules` from the required checks, merges only this change,
   and adds the check back at once.
3. If branch protection on main requires `template self-test`, remove it.
   That check never runs in a project, so each pull request waits on it for
   ever.
4. Set a monthly spend limit on the model key's workspace in the Anthropic
   Console. The agent still runs with that key in its environment
   (`docs/threat-model.md`).
5. Run `make verify`, then `make doctor AGENT_LOGIN=<the bot's login>`, and
   follow each fix it prints. If the loop is on, also run
   `gh workflow run playbook-doctor.yml`.

### Proof

On a throwaway project, updated with `copier update` from 0.4.0 to this
release:

- a merged intent opened a spec pull request, and the approved spec opened
  a code pull request carrying the `Spec:` trailer that passed every
  required check. In both runs `generate`, `check` and `publish` passed on
  separate runners, and `report` was skipped;
- a spec merged while still `status: draft` started no build;
- a refused run (a spec dispatched for an intent that already had one)
  failed in `generate`, pushed nothing, and `report` commented on the
  intent's pull request with the failed jobs and the run link;
- `playbook-doctor` passed with good secrets, and with a model name that
  does not exist it failed naming `PLAYBOOK_MODEL`, without printing a
  value;
- `make doctor` reported the project's real gaps, including a platform
  owner with no access to the repository.

The same runs found three faults, fixed before this release: the review
job failed on every pull request that changed `CLAUDE.md`, `.github/AREA.md`
still required `template self-test`, and `make doctor` stopped at the
GitHub Free 403.

Dry run, by an engineer who did not build the template, following only
`docs/quickstart.md` and `make doctor`: TODO before merge.

## 0.5.0 - 2026-12-12

The `v0.5.0` tag is on a3e7e76, which was pushed before this entry was dated.
Only this file differs, and generated projects do not get a copy of it, so
`copier update --vcs-ref v0.5.0` gives the release described here.

The playbook loop (ADR 0016). An engineer writes an intent and approves each
step by merging. Skills and three workflows write the spec and plan, the
code, tests and evals, and an advisory review. Off until two secrets are set.
Update from 0.4.0.

### Added

- Skills `intent`, `spec`, `build`, `review` and `lesson` in
  `.claude/skills/`. They work in a local Claude Code session and headless.
- `playbook-spec`: an intent merged on main gets a spec PR.
- `playbook-build`: a spec merged with `status: approved` gets a code PR
  carrying `Spec: specs/<id>`, plus a separate draft evals PR.
- `playbook-review`: an advisory review comment on each same-repository PR
  that is not a draft.
- `scripts/playbook.py`: works out which intents and specs to act on, and
  rejects agent changes to guarded paths.
- `docs/playbook.md`: how to use and set up the loop.
- The `PLAYBOOK_MODEL` repository variable chooses the model for all three
  workflows; the default is `claude-opus-5-5`.

How it runs: `claude-code-action` does not run on push events. A push to
main therefore finds the work and dispatches the workflow once per id, as
the `github-actions` bot, which is the only bot allowed. A person can redo
a step from the Actions tab. `playbook.py ready` checks the dispatched id
first.

### Changed

- `ops/README.md` no longer promises files the template does not ship.
- `CLAUDE.md`, `README.md`, the threat model and the source-of-truth register
  describe the loop.

### Migration notes

1. Run `copier update --trust`, then `make verify`.
2. To turn the loop on, follow `docs/playbook.md`: create the bot
   (`docs/agent-identity.md`), then add the `ANTHROPIC_API_KEY` and
   `PLAYBOOK_AGENT_TOKEN` repository secrets. Without them the workflows
   print a notice and do nothing.
3. The bot's fine-grained token must list this repository, and if the org
   requires it, an org owner must approve it first. Until then the
   workflows stop with `PLAYBOOK_AGENT_TOKEN cannot push to ORG/REPO`
   (`docs/agent-identity.md`, step 6).
4. Optional: set the `PLAYBOOK_MODEL` repository variable to use another
   model. The default is `claude-opus-5-5`.

Proven end to end on a throwaway project generated from this release. Each
of these ran with no manual dispatch:
- a merged intent opened a spec PR;
- the approved spec opened a code PR, carrying the `Spec:` trailer, that
  passed `make ci`;
- a separate draft evals PR;
- advisory reviews.

## 0.4.0 - 2026-12-12

(Tagged before this date was written: the `v0.4.0` tag's copy of this file
says "Unreleased".)

Simplicity review of 2026-12-11, wave 3 (ADR 0015). The work loop gets its
formats and checks: intent, spec and plan templates linted by `make verify`;
code that must cite a spec approved on main; and a review checklist, a lesson
template, a threat model and a source-of-truth register. Update from 0.3.0.

**Breaking:** a pull request that changes judged code (`agent-api/`,
`tools/`, `contracts/`, `web/`) now fails `pr rules` unless one of its
commits carries the trailer `Spec: specs/<id>`, naming a spec that is
approved, with a plan, on main. See the migration notes.

### Added

- `intent/TEMPLATE.md`, `specs/TEMPLATE.md` (nine design-decision headings
  plus Concerns) and `specs/PLAN_TEMPLATE.md` (Files, Order, Risks, Proof).
- `scripts/doc_lint.py`, run in verify preflight. It fails on an intent with
  a missing or empty key, and on a spec folder with a missing or empty
  section, a missing `plan.md` or a bad `status`.
- **Breaking:** the `pr rules` rule `spec-not-approved` (ADR 0015). Healthy
  output now ends `pr rules passed: 5 rule(s), ...`. No label passes it.
  `make verify` prints a notice instead of failing.
- `REVIEW.md`: a four-pass review checklist with two severities.
- `lessons/TEMPLATE.md`, and the incident → lesson → regression-check loop in
  `lessons/README.md`.
- `docs/threat-model.md`, and a source-of-truth register in `docs/README.md`.

### Changed

- `specs/reference/` uses the new format, with `status: approved`.
- `CLAUDE.md` says to land an approved spec before code, to read the
  `lessons/` entries for an area, and to review with `REVIEW.md`.

### Migration notes

1. Run `copier update --trust`. The templates and `lessons/TEMPLATE.md` are
   template-owned; your own `intent/`, `specs/` and `lessons/` files are not
   touched.
2. Run `make verify`. If `doc lint` fails on a spec folder you already have,
   add the missing sections and a `status` (copy `specs/TEMPLATE.md`).
3. **Before** your next code pull request, merge an approved spec for it. For
   dependency bumps, write and approve one small maintenance spec, for
   example `specs/maintenance/`, that says what counts as maintenance. The
   template repository's own maintenance spec is not copied: your project
   approves its own.
4. Add the trailer to a commit on each code branch:
   `git commit --allow-empty --trailer 'Spec: specs/<id>'`. For a Dependabot
   pull request, a reviewer pushes that commit.
5. Run `make ci`. It ends `pr rules passed: 5 rule(s), ...`.

## 0.3.0 - 2026-12-12

Simplicity review of 2026-12-11, P1 to P5 (ADRs 0010 to 0014): one CI verify
job, two fewer hooks, one tool skill, no wrapper subagents, and one owner
team plus docs reviewers.
No result control is removed: each removed hook or CI job duplicated a
required check or a test, and the skill and subagent text moved into
`CLAUDE.md` files. Update from 0.2.0, and read its migration notes first if
you come from 0.1.0.

**Breaking:**

- `.github/path-filters.json` and `make filters` are removed.
- The `tool-risk-tier` hook is removed.
- Four skills become one, and the `verifier` and `eval-runner` subagents are
  removed.
- The `protect-evals-on-fix` hook is removed. Make `pr rules` live first.

See the migration notes.

### Changed

- **Breaking:** CI runs one `verify` job on every pull request and push,
  covering every package (ADR 0010). The `changes` job, the per-package
  `verify (<package>)` jobs, the `dorny/paths-filter` action,
  `.github/path-filters.json`, `make filters` and `scripts/verify.py
  --write-filters` / `--check-filters` are removed. The required check names
  do not change.
- `make verify PACKAGE=<pkg>` and `make verify-fast` skip `scripts/tests` when
  every changed file is inside a package. Any other change runs them, and CI
  always does.
- CODEOWNERS and every folder README's Owner line name one team,
  `maintainers`, with `docs-owners` for `/docs/` except ADRs (ADR 0013). The
  root `CLAUDE.md` keeps every command and invariant with shorter examples;
  examples use forward slashes.

### Removed

- **Breaking:** the `tool-risk-tier` Claude Code hook, its PreToolUse and
  PostToolUse registrations and its fixtures (ADR 0011). Tool tiers are
  checked on the `ToolSpec` objects by `tools/tests/test_tool_tiers.py`,
  which now also tests a tier changed with `object.__setattr__`. Removing a
  hook loosens `.claude/settings.json`, so this went through the platform
  approval process.
- **Breaking:** the `python-agent-service`, `react-agent-ui`, `secure-tool`
  and `tool-contract` skills (ADR 0012). Their area rules are in
  `agent-api/CLAUDE.md` and `web/CLAUDE.md`. The tool rules are in one new
  `tool-change` skill, which keeps every step and all 9 security checklist
  items.
- **Breaking:** the `verifier` and `eval-runner` subagents (ADR 0012). Their
  reporting rules are in the root `CLAUDE.md`. `contract-checker` stays.
- **Breaking:** the `protect-evals-on-fix` Claude Code hook, its registrations,
  fixtures and `scripts/tests/test_evals_guardrail.py` (ADR 0014). The
  required `pr rules` check enforces evals separation on the pull request
  diff, and `make verify` runs the same rule on committed changes. `make evals`
  now runs on any branch. Removing a hook loosens `.claude/settings.json`, so
  this went through the platform approval process.

### Migration notes

1. Run `copier update --trust`. It removes `.github/path-filters.json`. If
   your project edited `.github/workflows/ci.yml`, keep your changes in the
   single `verify` job.
2. If branch protection or a ruleset requires a per-package job such as
   `verify (web)`, remove it: only `verify` remains.
3. `copier update` removes `.claude/hooks/tool-risk-tier.mjs` and its
   registrations. If your project changed `.claude/settings.json`, resolve the
   conflict by deleting both `tool-risk-tier` entries. A tier mistake now shows
   up in `make verify` rather than when the file is written.
4. `copier update` removes the four old skills and the two subagents, and adds
   `.claude/skills/tool-change/`. If your project's `## Project` sections or
   prompts name an old skill or subagent, point them at `tool-change` or the
   commands in `CLAUDE.md`.
5. `.github/CODEOWNERS` is project-owned, so `copier update` does not change
   it. Folder READMEs now name `maintainers` (or `docs-owners`); if your
   project uses other teams, keep your Owner lines when you resolve the
   conflict, and make sure they match your CODEOWNERS.
6. **Before** you take this update, make `pr rules` live in your repository
   (ADR 0014): allow `pull_request_target` in the Actions policy, require the
   `pr rules` check on main, and list your platform owners in
   `.github/platform-owners`. Check it on a throwaway pull request that
   changes `evals/` and code together: it must fail. Until then the
   `protect-evals-on-fix` hook is your only separation control, so do not
   update past it.

## 0.2.0 - 2026-12-12

**Security:** in `v0.1.0`, anyone who could reach the agent API could approve
a tool call, because the approval endpoint did not authenticate the caller.
Every project made from `v0.1.0` should update to this release (ADR 0009).

**Breaking:**

- The agent API now requires authentication.
- Approving an irreversible call now takes a second, confirming request.
- The `## Project` contract in every `CLAUDE.md` changes: Known mistakes moves
  into it.
- Evals reference cases become project-owned.
- `copier copy` and `copier update` need `--trust`.

See the migration notes.

### Security

- **Breaking:** every agent API route except `/healthz` requires an
  authenticated caller (`platform/auth.py`, `require_principal`). Without
  credentials a request gets 401. A project plugs in its own `Authenticator`
  through `create_app`. The reference uses `DevTokenAuthenticator`, which
  reads `<token>=<principal>` pairs from `SHIPYARD_REFERENCE_DEV_TOKENS` and
  refuses everyone when that variable is unset.
- The server stamps `ApprovalDecided.decided_by` and `decided_at` from the
  authenticated caller and its own clock. The client never sends them.
- `ApprovalDecision.approved` accepts only a JSON boolean: `"yes"` or `1` gets
  a 422.
- **Breaking:** approving an irreversible call takes two requests. The first
  returns `ApprovalAccepted.confirmation_token` and `expires_at`, and nothing
  runs yet. The call runs only after the same approver sends the decision
  again with that token (`ApprovalDecided.confirmed_at`).
- The tool hook and `send_notice` check the journaled decision, not the
  route. A decision without an approver, or an irreversible one without a
  confirmation, is never dispatched. `test_approval_auth.py` runs with no
  `xfail`.
- `pr rules` and the `protect-evals-on-fix` hook treat Markdown under a
  `fixtures/` folder as judged code. A pull request can no longer change an
  injection fixture and the eval that judges it together.
- `scripts/check_repo_settings.py` no longer judges secret scanning validity
  checks, which need a GitHub Secret Protection licence (ADR 0009).
  `.github/settings/validity-checks.json` is removed.
- ADR 0009: the security prerequisites that must hold before any guardrail is
  simplified.

### Added

- `make ci`: every check CI requires, in order: `verify`, `evals`, `secrets`,
  `pr-rules`. `CHECK=<one>` runs one part. Every workflow now starts its
  checks through it (`make ci CHECK=verify PACKAGE=web`, `CHECK=evals`,
  `CHECK=secrets RANGE=...`, `CHECK=pr-rules ...`), so a green `make ci` means
  a green CI. The docs no longer call `make verify` the only gate.
- A Copier task that runs `git init --initial-branch=main` on the first copy,
  so `make setup` and `make ci` pass in a fresh project with no other step.
- A `pr rules` check (`scripts/pr_rules.py`, `.github/workflows/pr-rules.yml`)
  that compares each pull request with main. It fails when the PR changes:

  - `evals/` together with the code the evals judge
  - `.claude/settings.json` so that its deny, ask or hooks entries are no
    longer a superset of main's
  - a hook under `.claude/hooks/` or `.githooks/`
  - an accepted ADR beyond its status line

  A platform owner's `platform-approved` label, added after the last push,
  lets the settings and hook rules pass. `make verify` runs the same rules
  without labels, and `make pr-rules` runs them on their own.
- `.github/platform-owners`, a new **project-owned** file: the GitHub logins
  whose label counts. `copier copy` writes the template's logins and
  `copier update` never touches the file.
- `node --test` fixtures for every hook in `.claude/hooks/tests/`: the review's
  bypass payloads must be blocked and an allowed call must pass, in a sandbox
  repo, with the hook registered in `.claude/settings.json`. `make verify`
  runs them in preflight and lints the hooks with biome, so a broken hook
  fails the gate.

### Changed

- The `tool-risk-tier` hook also covers shell commands. It blocks a Bash or
  PowerShell command that writes a `.py` file under `tools/src/` (redirect,
  `tee`, `cp`, `mv`, `sed -i`, `Set-Content` and the like), so tool files go
  through Edit or Write where their tier is checked first. After every shell
  command it re-checks changed tool files and reports any without a valid tier.
- The `protect-evals-on-fix` hook also covers Bash and PowerShell, compares
  paths in lower case, and after each shell command reports a branch that now
  changes both `evals/` and judged code.
- `.claude/settings.local.json` is gitignored.
- The `protect-generated` hook reads shell commands the way the shell runs
  them (interpreters such as `python -c`, PowerShell aliases such as `sc`,
  globs, braces, variables, `cd`) and compares paths in any case, following
  symlinks. After each shell command it runs the contracts drift check when
  the branch changes `generated/`, so a hand edit is reported however it was
  made. `tool-risk-tier` and `protect-evals-on-fix` share the same reading of
  shell commands. An interpreter's code that merely mentions a `generated/`
  path (in a string, say) now counts as a write: use the Edit tool for such
  text.
- `make verify` also formats, lints and type-checks `evals/` and
  `.github/*.py`, and a change there selects every package.
- Hook matchers no longer name `MultiEdit`, which matches no tool.
- **Breaking:** `## Known mistakes` moves from above `## Project` to
  `### Known mistakes` inside it, in `CLAUDE.md`, `agent-api/CLAUDE.md` and
  `web/CLAUDE.md`. The section is the project's now, so template updates no
  longer conflict with its entries. The template check protects `## Project`
  in every tracked `CLAUDE.md`, not only the root one.
- **Breaking:** `evals/cases/reference/**` is project-owned after the first
  copy: `copier update` never adds, changes or deletes an eval case. A future
  change to a reference case comes as a migration note to apply in its own PR.
- **Breaking:** the template uses a Copier task, so `copier copy` and
  `copier update` need `--trust`. Without it Copier stops before writing.
- `make setup` outside a git repository skips the git hooks and says how to
  get them, instead of failing. The default `make secrets` passes with no
  commits yet, and with no `main` scans every commit on HEAD instead of
  stopping.
- `make pr-rules` runs with `uv run --no-project` (the script is standard
  library only) and takes `PR_HEAD`, `LABEL_EVENTS` and `PUSHED_AT` for the CI
  form. The `pr rules` job installs uv for it, without a cache.

### Migration notes

1. Run `copier update`. Agents that wrote tool modules through the shell now
   get a hook message telling them to use Edit or Write instead.
2. Create `.github/platform-owners` with your platform team's logins, one per
   line. `copier update` does not write project-owned files, so it is missing
   until you add it. Until then no label can approve a hook or settings change.
3. In branch protection for main, add `pr rules` to the required checks.
4. On a branch that changes `contracts/generated/`, the first Bash or
   PowerShell call after each change to `contracts/` waits a few seconds for
   the drift check. Run `make setup` first so the check finds the project's
   Python; without it the hook reports that it could not check.
5. Run this update as `copier update --trust`. Expect one conflict in each
   `CLAUDE.md` where your project wrote Known mistakes entries: keep the new
   `### Known mistakes` heading under `## Project`, move your entries below it,
   and delete the old `## Known mistakes` heading. Later updates do not touch
   the section.
6. Nothing to do for eval cases: the ones you have stay as they are. From now
   on, read each release's migration notes for reference case changes.
7. Run `make ci` locally; CI now runs the same target.
8. Approval authentication:
   - Run `make contracts` and commit `contracts/generated/` together with any
     platform model you changed.
   - Every client of the agent API sends `Authorization: Bearer <token>`. For
     the reference stack, set `SHIPYARD_REFERENCE_DEV_TOKENS` for the agent
     API, as `<token>=<principal>` pairs separated by commas. Set
     `SHIPYARD_DEV_TOKEN` (one of those tokens) for the web dev server.
     Keep real values in the secret manager (ADR 0008).
   - A client that approves irreversible calls must send the decision a
     second time with the returned `confirmation_token` before `expires_at`.
     The reference web UI already does this.
   - Before production, replace `DevTokenAuthenticator` with your own
     `Authenticator`.
9. In the repository's GitHub settings, an admin does the following
   (ADR 0009):
   - Allow `pull_request_target` in the Actions policy, so `pr rules` can
     start.
   - Give agents their own non-owner identity (`docs/agent-identity.md`).
   - Run `scripts/check_repo_settings.py --required-checks --agent-login <bot>`
     until it reports nothing off.

## 0.1.0 - 2026-12-10

### Added

- The template can be used with Copier. It asks two questions:

  - `project_name`: the name of the root `package.json`
  - `github_org`: the organisation in `.github/CODEOWNERS` and in each area
    README's Owner line. It has no default, so every project names its own.
- Path ownership is set in `copier.yml`. Updates never write these
  project-owned paths:

  - `contracts/src/shipyard_contracts/domain/`
  - `.github/CODEOWNERS`
  - `.env.example`
  - `uv.lock` and `pnpm-lock.yaml`
  - everything under `intent/`, `specs/`, `lessons/`, `ops/` and
    `evals/cases/` except their `README.md` and `reference/`

  Updates never change the `## Project` section of `CLAUDE.md` either.
- A template self-test in CI. It renders a project with the default answers
  (and `github_org=harbouryard`), checks that the result is byte-identical to the template repository, and
  runs the project's `make verify`.

### Migration notes

None. This is the first release; create projects with `copier copy`.
