# 0016. Agents run the playbook loop; people approve by merging

- Status: Proposed
- Date: 2026-12-12

## Context

The template's goal is that an engineer writes an intent and approves; the
rest of the loop runs on its own. Releases 0.1.0 to 0.4.0 built the gates:
- intent, spec and plan formats with a lint (`scripts/doc_lint.py`);
- the approved-spec rule (ADR 0015);
- evals separation (ADR 0014);
- the server approval gate;
- a bot identity that is no code owner (ADR 0009).

Nothing ran the steps, though. The 2026-12-11 simplicity review deferred the
spec pass (wave 3.1) and the automated review (3.2) as "when needed". For
this template they are the point.

## Decision

1. Each step is a skill in `.claude/skills/`: `intent`, `spec`, `build`,
   `review` and `lesson`. The same skill runs in a local session and headless.
2. Three workflows run the skills with `anthropics/claude-code-action`,
   pinned to a commit SHA:
   - `playbook-spec`: an intent merged on main gets a spec PR.
   - `playbook-build`: a spec merged as approved gets a code PR with the
     `Spec:` trailer, and a separate draft evals PR.
   - `playbook-review`: an advisory comment on each same-repository PR that
     is not a draft.
3. The agent writes files only. Its tools are an explicit list with no push,
   no `gh` and no web, and its token is read-only.
4. Deterministic steps check, commit, push and open PRs. They use the bot
   token, so the PRs run CI.
5. `scripts/playbook.py check-paths` rejects any run that changed a guarded
   path, or for the spec pass anything outside `specs/<id>/`.
6. A merge by a person is the only approval. No workflow merges, approves or
   labels, and the agent identity cannot satisfy code-owner review.
7. Off by default: the loop needs the `ANTHROPIC_API_KEY` and
   `PLAYBOOK_AGENT_TOKEN` secrets.

This supersedes the simplicity review's deferral of waves 3.1 and 3.2.

## Strongest rejected alternative

**Let the agent open PRs itself through `gh` and `git push`.** It is fewer
workflow lines. Rejected: the agent would then hold a write token while it
reads text that someone else wrote. With the push in a deterministic step,
the token never reaches the model, and the forbidden-path check runs before
anything leaves the runner.

## Consequences

Positive:

- From a merged intent to a reviewed code PR, with two merges by a person.
- The skills give the same steps to engineers working locally.

Negative:

- **Model cost** per intent, approval and PR push. It is bounded by
  `--max-turns`, and the review skips drafts.
- **The build job runs agent-written code** (`make verify`) with the model key
  in the environment. The intent and spec it follows were merged by a person,
  and the job has no write token.
- **A spec or intent written to steer the agent** can produce a bad PR. It
  cannot change guardrails, push to main or merge.
