# The playbook loop

You write an intent and approve each step by merging. Agents do the rest
(ADR 0016).

```
you: intent/<id>.md ──PR──▶ merge (approves the intent)
                                  │ playbook-spec
                                  ▼
agent: specs/<id>/spec.md + plan.md ──"Spec: <id>" PR──▶ you set status: approved, merge
                                                              │ playbook-build
                                                              ▼
agent: code + tests ──"Build: <id>" PR (Spec: trailer)──▶ checks + review ──▶ you merge
       eval cases   ──"Evals: <id>" PR (draft)──────────────────────────────▶ you merge after
                                                              │
every same-repo PR ◀── playbook-review: advisory comment from REVIEW.md
```

## Using it

1. **Intent.** In Claude Code, `/intent` with a sentence or two about the
   work, or copy `intent/TEMPLATE.md` by hand. Open a PR with only that file
   and merge it once it says what you mean.
2. **Spec.** `playbook-spec` opens `Spec: <id>` within minutes. Check it
   against the code and REVIEW.md, and edit it in the PR. Approve it by
   setting `status: approved` in `spec.md` and merging.
3. **Build.** `playbook-build` opens `Build: <id>`: the code and tests, with
   the `Spec: specs/<id>` trailer, and the `make verify` result. It is a
   draft if verify failed. If the build wrote eval cases, it also opens the
   draft `Evals: <id>`. Merge the code first, then the evals: they never
   land together.
4. **Review.** `playbook-review` comments on every PR that is not a draft.
   It is advisory: you approve, and the required checks decide.
5. **Lessons.** After an incident or a costly mistake, `/lesson`.

Every step also works by hand in a local Claude Code session:
`/intent`, `/spec intent/<id>.md`, `/build specs/<id>`, `/review`,
`/lesson`. That is the way to go when the workflows are off, or to redo a
step.

## What the agents may not do

The agent in each workflow:

- writes files in a checkout and runs an allowed list of commands. It has
  no `git push`, no `gh` and no web tools;
- has a read-only `GITHUB_TOKEN`, and never runs on the same runner as the
  bot token (ADR 0017). Spec and build runs are four jobs:
  - `generate`: the agent writes files; the change leaves as a patch;
  - `check`: lint or `make verify` on the patch, with no secret;
  - `publish`: applies the patch with main's own `scripts/playbook.py`,
    runs `check-paths`, then pushes and opens the PR with the bot token.
    It runs nothing from the patch;
  - `report`: comments on the PR that started the run if anything failed;
- may not change `.claude/`, `.github/`, `.githooks/`, `docs/adr/`,
  `intent/`, `specs/`, `lessons/`, any `CLAUDE.md`, `REVIEW.md` or the
  check scripts. `check-paths` in `publish` rejects the patch before
  anything is pushed.

The spec pass may change only `specs/<id>/`, and the review only its
comment file. Merging always needs a person: the bot is no code owner, and
last-push approval is on.

## Setting it up (once per repository)

1. Create the bot account and its token (`docs/agent-identity.md`). The
   token needs Contents and Pull requests read and write on this repository
   only.
2. Add two repository secrets: `ANTHROPIC_API_KEY` and
   `PLAYBOOK_AGENT_TOKEN` (the bot's token).
3. Run `gh workflow run playbook-doctor.yml`. It tests both secret values
   in Actions (one 1-token model call, and the bot token's push access) and
   names the fix for each failure, without printing a value.
4. Run `make doctor AGENT_LOGIN=<the bot's login>` until it reports CI ready
   and automation enabled. It lists every step still missing.
5. Check: merge a one-line intent and watch `playbook-spec` open a PR.

Without the secrets the workflows print a notice and do nothing; the skills
still work locally.

## Cost and limits

- The model is `claude-opus-5-5`. To change it for all three workflows, set
  the repository variable `PLAYBOOK_MODEL`, for example
  `gh variable set PLAYBOOK_MODEL --body claude-haiku-5-5` for a cheap trial
  run.
- One spec pass per new intent (at most 40 turns), and one build per
  approval (at most 120 turns). There is one review per push to a PR that is
  not a draft (at most 40 turns); keep a PR as a draft while you iterate.
- When a spec or build run fails, its `report` job comments on the PR that
  merged the intent or approved the spec, naming the jobs that failed and
  linking the run. Fix the cause, then redo the step as below.
- A re-run never overwrites an existing `playbook/spec-<id>`,
  `playbook/build-<id>` or `playbook/evals-<id>` branch. Delete the branch to
  run again.
- To redo a step by hand: Actions → `playbook-spec` or `playbook-build` →
  Run workflow on `main`, with the id. A push to main starts the same
  dispatch, because `claude-code-action` does not run on push events. Before
  the agent runs, `scripts/playbook.py ready` checks the id. A spec needs its
  intent on main and no spec yet; a build needs the spec approved on main.
- The build can be wrong. Review and the required checks catch it; the loop
  does not.
