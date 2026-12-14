# Quickstart

From an empty folder to a running loop: you write an intent, and agents
write the spec, the code and the reviews, while you approve each step by
merging (`docs/playbook.md`). Allow 30 minutes. `make doctor` tells you
what is left at each point, so you can skip anything it already reports
as `ok`.

You need: `uv`, `pnpm`, `node` on PATH (the `.claude/` hooks run with
it), `git`, `gh` logged in as a repo admin, and a GitHub org where you can
create teams. A private repository needs the org on GitHub Team or above:
GitHub Free has no branch protection for private repositories.

## 1. Copy the template

Copier asks three questions, in this order:

- `project_name`: the project's slug, offered as `shipyard`. Type your own,
  in lowercase letters, digits and hyphens; it names the root
  `package.json`. Use the same name as the folder and the repository;
- `platform_owners`: the GitHub logins, comma-separated, of the people who
  may add the `platform-approved` label. A pull request that changes a
  hook, the pr rules or this owners list cannot merge without it, and
  neither can one that loosens `.claude/settings.json`. List at least two
  people;
- `github_org`: the org that will own the repository. It names the
  CODEOWNERS teams `@ORG/maintainers` and `@ORG/docs-owners`.

To answer them on the command line instead, add `--data project_name=...
--data platform_owners=login1,login2 --data github_org=ORG` to the
`copier copy` command.

```sh
uvx copier copy --trust --vcs-ref vX.Y.Z gh:harbouryard/shipyard my-project
cd my-project
make setup    # ends: secret scan: git hooks installed (core.hooksPath=.githooks)
make ci       # ends: pr rules skipped: no main to compare with; ...
```

The first `make ci` takes a few minutes; later runs are faster. Until the
first commit there is no `main` to compare with, so `pr rules` skips. That
is expected.

## 2. Put it on GitHub

```sh
git add -A && git commit -m "Copy shipyard vX.Y.Z"
gh repo create ORG/my-project --private --source . --push
make doctor
```

`make doctor` prints one line per check, in four states:

    doctor: <state>: <check>: ok|missing|failed|skipped: <what to do>
    doctor: <n> of 4 states ready

*Dependencies installed* should already be ready. Work down the rest:

## 3. CI ready

1. **Teams.** Create `maintainers` and `docs-owners` in the org, with
   write access to the repository and two people each, so that one person
   can approve another's pull request.
2. **Bot account.** Follow `docs/agent-identity.md` steps 1 and 2: a
   machine user with a fine-grained token for this repository, given write
   access through an `agents` team that is not in CODEOWNERS. If your org
   already has a bot, ask its owner to add this repository to the bot's
   token and to the `agents` team (step 6); only they can.
3. **Branch protection on main**, with the four required checks:

   ```sh
   gh api -X PUT repos/ORG/my-project/branches/main/protection --input - <<'EOF'
   {
     "required_status_checks": {
       "strict": false,
       "contexts": ["verify", "evals", "secret scan", "pr rules"]
     },
     "enforce_admins": true,
     "required_pull_request_reviews": {
       "dismiss_stale_reviews": true,
       "require_code_owner_reviews": true,
       "required_approving_review_count": 1,
       "require_last_push_approval": true
     },
     "restrictions": null
   }
   EOF
   ```

Then run `make doctor AGENT_LOGIN=<the bot's login>` until *CI ready* is
`ok`. It flags a platform owner without write access, a CODEOWNERS team
that does not exist, and a bot that is a code owner or has more than
write access.

## 4. Automation enabled

```sh
gh secret set ANTHROPIC_API_KEY      # the model key
gh secret set PLAYBOOK_AGENT_TOKEN   # the bot's token from step 3
gh workflow run playbook-doctor.yml
```

`playbook-doctor` makes one model call of one token and reads the bot
token's push access, then names the fix for whatever fails: a wrong key,
no credit, a bad `PLAYBOOK_MODEL`, or a token that does not list this
repository or awaits approval by an org owner. It never prints a value.

Set a monthly spend limit on the model key's workspace in the Anthropic
Console. The agent runs with that key in its environment
(`docs/threat-model.md`).

For a cheap first run, use a smaller model, and delete the variable
afterwards to go back to the default:

```sh
gh variable set PLAYBOOK_MODEL --body claude-haiku-5-5
```

Run `make doctor AGENT_LOGIN=<bot>` again. It should end
`doctor: 3 of 4 states ready`. *Production ready* stays "not yet" until
the project adds a deployment path (`ops/README.md`).

## 5. The first intent

```sh
git switch -c intent/hello
```

In Claude Code, run `/intent` with a sentence about something small, or
copy `intent/TEMPLATE.md` to `intent/<id>.md` and fill it in. Run
`make verify`, push, open a pull request with only that file, and merge
it.

What appears next:

1. **Within minutes:** `Spec: <id>`, opened by the bot with
   `specs/<id>/spec.md` and `plan.md`. Read it, edit it in the pull
   request, set `status: approved` in `spec.md` and merge. Merged as
   `status: draft`, it approves nothing and no build starts; approve it
   later with a one-line pull request that changes only the status.
2. **Then:** `Build: <id>`, with the code and tests, the
   `Spec: specs/<id>` trailer and the `make verify` result. It is a draft
   if verify failed. If the build wrote eval cases, a draft
   `Evals: <id>` follows; merge it after the code.
3. **On every pull request that is not a draft:** an advisory
   `playbook-review` comment. You approve, and the required checks decide.

## Dependabot pull requests

Dependabot's first pull requests change `pyproject.toml` files in judged
packages, so they fail `pr rules` (`spec-not-approved`) until the project
approves a maintenance spec (ADR 0015). Do this once: write
`specs/maintenance/spec.md` and `plan.md` saying what counts as maintenance
(dependency and lockfile bumps), set `status: approved`, and merge it.
Then, for each Dependabot pull request:

```sh
gh pr checkout <number>
git commit --allow-empty -m "Maintenance" --trailer "Spec: specs/maintenance"
git push
```

## When a run fails

- **A comment on your merged pull request** says which job failed, with
  the run link. That comment comes from the `report` job. Open the run:
  - `generate`: the agent stopped or ran out of turns. Check the model key
    and its credit with `playbook-doctor`;
  - `check`: the spec failed lint, or the build failed `make verify`;
  - `publish`: the agent changed a path it may not change, or the bot
    token cannot push. Run `playbook-doctor`.
- **Nothing at all:** run `make doctor`. A missing secret makes the
  workflows print a notice and stop, and a disabled workflow does not run.
- **To redo a step:** delete the `playbook/spec-<id>` or
  `playbook/build-<id>` branch if one exists, then
  `gh workflow run playbook-spec.yml -f id=<id>` (or `playbook-build.yml`).
- **Without the loop:** every step works by hand in Claude Code:
  `/spec intent/<id>.md`, `/build specs/<id>`, `/review`.

Next: `CLAUDE.md` for commands and conventions, `docs/playbook.md` for
what the agents may and may not do, and `REVIEW.md` before your first
review.
