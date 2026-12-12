---
status: approved
---

# Playbook loop: spec

<!-- Template-only (copier.yml _exclude). Intent: intent/playbook-loop.md. -->

## Goal and success measure

An engineer writes an intent and approves each step by merging a pull
request; agents do the rest:

1. intent merged on main → an agent writes `specs/<id>/spec.md` (status
   draft) and `plan.md` and opens a spec PR;
2. the spec PR merged with `status: approved` → an agent implements the plan,
   runs `make verify`, and opens a code PR whose commit carries
   `Spec: specs/<id>`, plus a separate evals PR when it wrote evals;
3. every same-repository PR gets an advisory review comment from `REVIEW.md`.

Success: one sample intent reaches a code PR that passes `make ci`, with no
human edits between the merges.

## Autonomy

Agents write files in a checkout and nothing else. Deterministic workflow
steps do the git work: branch, commit, push, open the PR. Agents never push,
merge, approve, label, or edit `.claude/`, `.github/`, `.githooks/`,
`docs/adr/` or an approved spec; the workflow rejects a run that changed any
of them. Merging stays human.

## Tools and risk tiers

No agent tool (`ToolSpec`) is added. The new pieces are developer automation:

- Skills `intent`, `spec`, `build`, `review`, `lesson` in `.claude/skills/`.
- Workflows `playbook-spec`, `playbook-build`, `playbook-review`, running
  `anthropics/claude-code-action` pinned to a commit SHA, with an explicit
  `--allowedTools` list per workflow.
- `scripts/playbook.py` (stdlib): which intents need a spec, which specs just
  became approved, and which changed paths an agent may not touch.

## Approval points

- Merging the intent PR approves the intent and starts the spec pass.
- Merging the spec PR with `status: approved` approves the spec and starts the
  build. Code-owner review of `specs/` applies.
- Merging the code PR, after the required checks, including `pr rules`.
- The bot account is in no CODEOWNERS team and last-push approval is on
  (docs/agent-identity.md), so an agent's PR always needs a human approval.
- The review comment is advisory; it approves nothing.

## Data touched

Repository files only. Prompts carry file paths, never secrets. Generated
specs, code and evals follow ADR 0005: invented records, `example.test`.

## Untrusted input

The intent, spec and pull request text are data for the agent. They can try
to steer it. The containment does not depend on the model's judgment:

- the allowed-tools list (no `git push`, no network tools, no `gh`);
- the workflow's forbidden-path check;
- tokens: the agent step gets read-only `GITHUB_TOKEN`; only the
  deterministic push step gets the bot token;
- human review of every PR.

The review workflow runs only for same-repository PRs, never forks, and can
only post a comment.

## Failure and recovery

- No model key or bot token: the workflow prints a notice and exits 0.
- The agent fails or `doc_lint` fails: the spec job fails and opens nothing.
- `make verify` fails after a build: the code PR opens as a draft that says so.
- A forbidden path changed: the job fails and opens nothing.
- Re-running is safe: an intent whose spec folder exists is skipped, and a
  build branch that already exists is not overwritten.

## Observability

GitHub Actions logs and the PRs themselves. Each PR body names the workflow
run, the intent or spec, and the `make verify` result.

## Evals

None in this change: the loop is developer automation, not the agent
service. Deterministic parts are unit-tested in `scripts/tests/`. The
end-to-end proof is a sample intent on a throwaway repository with secrets.

## Concerns

- Model cost per run: one spec pass and one build per approved intent, and a
  review per PR push. `--max-turns` bounds each.
- The build can be wrong; review and the required checks catch it, not
  the loop.
- Needs secrets (`ANTHROPIC_API_KEY`, `PLAYBOOK_AGENT_TOKEN`) and the
  Actions setting that allows workflows to open PRs. Without them the loop
  is off and the skills still work in a local Claude Code session.
- Supersedes the simplicity review's "when needed" deferral of waves 3.1
  (spec pass) and 3.2 (automated review): automating the loop is the
  template's goal (ADR 0016).
