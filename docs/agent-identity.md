# Agent identity and last-push approval

Review 2026-12-10, A-18. An org admin does these steps once per repository. A repo admin does steps 4 and 5. Replace ORG, REPO and BOT with your org, repository and bot login.

The agent hooks in `.claude/` block an agent from merging, approving or pushing to `main` (`.claude/hooks/git-guard.mjs`). Hooks only see commands they can parse, so GitHub has to enforce the same rule. GitHub can do that only if two things are true:

- **The agent is not a code owner.** Its approval then never satisfies "Require review from Code Owners", whatever route it uses: `gh`, the API or the web UI.
- **The last pusher cannot approve.** With last-push approval on, an agent that pushes to a pull request after a person approved it needs a fresh approval from someone else.

Until both are done, the agent runs as a person who is a code owner, and the hooks are the only control.

## 1. Create a bot account

Create a GitHub machine user for agents, for example `ORG-agent`, owned by the org's security contact. GitHub allows one free machine account per person. Turn on two-factor authentication for it.

Then create a fine-grained personal access token for it:

- **Resource owner:** the org. **Repositories:** this repository only.
- **Permissions:** Contents read and write, Pull requests read and write, Issues read and write, Metadata read. Grant nothing else: no Administration, Workflows, Secrets or Members.
- **Expiry:** 90 days at most. Store the token in the secret manager, never in the repo (ADR 0008).

## 2. Give it write access through a team outside CODEOWNERS

```sh
gh api -X PUT orgs/ORG/teams/agents/repos/ORG/REPO -f permission=push
gh api -X PUT orgs/ORG/teams/agents/memberships/BOT -f role=member
```

The `agents` team must never appear in `.github/CODEOWNERS`. Check that the bot belongs to no code-owner team. The loop prints nothing when it is in none:

```sh
grep -o '@ORG/[a-z0-9-]*' .github/CODEOWNERS | sort -u | while read -r team; do
  gh api "orgs/ORG/teams/${team#@ORG/}/memberships/BOT" --silent 2>&1 | grep -q 'HTTP 404' \
    || echo "BOT is in $team"
done
```

Each code-owner team still needs two people, so that a person's pull request can be approved by another person (comment at the top of CODEOWNERS).

## 3. Run agent sessions as the bot

The agent should not be able to reach your own GitHub credentials.

- Start agent sessions with the bot's token and a separate gh config: `GH_TOKEN=<bot token>` and `GH_CONFIG_DIR=<a folder only the session uses>`.
- Set the session's git identity to the bot's noreply address, and point git at a credential helper that serves only the bot's token.
- Best: run agents as a separate OS user or in a dev container, where your `gh` login and git credential manager do not exist. On your own account, a process can still read them; the hooks block `gh auth token` and `git credential`, but not every way in.

## 4. Turn on last-push approval

Run this as a repo admin. It keeps the current review rules and adds last-push approval:

```sh
gh api -X PATCH repos/ORG/REPO/branches/main/protection/required_pull_request_reviews \
  --input .github/settings/pull-request-reviews.json
```

## 5. Check the result

Run this with an admin token:

```sh
python scripts/check_repo_settings.py --repo ORG/REPO --agent-login BOT --pin-tag v0.1.0=<sha>
```

It must not list `last_push_approval` or `agent_identity`. It reads what GitHub enforces, so it also catches the same rule set through a branch ruleset, and the shapes that look on but protect nothing:

- a ruleset in evaluate mode;
- bypass actors;
- admins not enforced;
- a pending team invitation;
- an admin or maintain role.

## 6. Let the playbook workflows use the bot

The playbook loop (`docs/playbook.md`, ADR 0016) pushes branches and opens pull requests as the bot, so that CI runs on them and a person must approve them. Store the bot's token from step 1 as a repository secret:

```sh
gh secret set PLAYBOOK_AGENT_TOKEN --repo ORG/REPO   # paste the bot's token
gh secret set ANTHROPIC_API_KEY --repo ORG/REPO      # the model key
```

Only the workflows' `publish` job reads `PLAYBOOK_AGENT_TOKEN`; the agent never runs on that runner (ADR 0017, docs/playbook.md).

The token must list every repository that runs the loop. A fine-grained token covers only the repositories chosen when it was made, so add each new project to it: its Repository access, Contents and Pull requests read and write. If the org requires approval for fine-grained tokens, the token stays **pending** and reaches no org repository until an org owner approves it, under Org settings → Personal access tokens → Pending requests. Check it before relying on the loop:

```sh
GH_TOKEN=<the bot's token> gh api repos/ORG/REPO --jq '.permissions.push'   # must print true
```

Or run `gh workflow run playbook-doctor.yml --repo ORG/REPO`, which tests both secrets in Actions, and then `make doctor`. Otherwise the workflows stop with `PLAYBOOK_AGENT_TOKEN cannot push to ORG/REPO`.
