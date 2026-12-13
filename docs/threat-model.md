# Threat model

Trust boundaries in the template, what can go wrong at each, the control that
decides, and the gaps that remain. Sources: the 2026-12-10 template review
and the 2026-12-11 simplicity review in the template repository, and ADRs
0005, 0008, 0009 and 0015. Review this file when a boundary changes: a new
external tool, a deployment, or a new way to approve.

## Boundaries

| Boundary | Risk | Control that decides | Finding | Remaining gap |
|---|---|---|---|---|
| Model or tool output → tool dispatch | A prompt injection makes the agent run a side effect | `before_tool_call` dispatches `write` and `irreversible` calls only with an approved, journaled decision for that exact call; the injection eval (memo-007) | D-2 | The scripted eval proves that the gate holds, not that a live model resists injection |
| Client → approval endpoint | Anyone approves a call, or an approval is forged | Every route but `/healthz` needs an authenticated principal; the server stamps who decided; irreversible calls need a confirmed second approval (ADR 0009) | D-2, D-3 | Approver authentication is the reference implementation; a project must wire its real identity provider |
| Restart or retry → irreversible tool | One approved notice is delivered twice | `send_notice` dedupes on `tool_call.id`; the E2E restarts mid-run | N3 | Proven for one process only, not several workers |
| agent-api → outside systems | Code reaches the network without a tool and its tier | ruff TID251 bans network imports in agent-api, except the model client | N4 | Dynamic imports and arbitrary execution are not caught |
| Untrusted output → web UI | Output renders as HTML, opens a URL or shows an unrequested approval | Reference tool and UI tests for the exercised cases | N24 | No exhaustive static proof; malformed events are not yet rejected with a visible error (wave 4.3) |
| Pull request → main | Evals bent to pass code; a hook loosened; an ADR rewritten; code with no approved spec | `pr rules`, run from main under `pull_request_target`, required (ADRs 0009, 0014, 0015); code-owner review | A-3, A-13, B-4, B-8 | `pr rules` checks that an approved spec exists, not that the code matches it (REVIEW.md) |
| Commit → GitHub | A secret or real customer data is published | Pre-commit and pre-push gitleaks, the required `secret scan`, and push protection (ADR 0008) | N10, N11, N20 | Pattern-based: low-entropy secrets and free-text personal data can escape. No validity checks (no licence) |
| Agent identity → review | The agent approves or merges its own work | A machine user outside CODEOWNERS and platform-owners; last-push approval (docs/agent-identity.md) | A-18, N22 | Depends on live settings: check them with `check_repo_settings.py` before each release |
| Release tag → projects | A published tag is moved under projects | A bypass-free `v*` tag ruleset | N21 | Live setting, checked before each release |
| Shared contracts → web | A contract type is copied by hand and drifts | `make contracts` drift check in verify | N5, N6 | A handwritten equivalent type in web is not detected (contract-checker is advisory) |
| Intent, spec or PR text → playbook agents | Text steers an agent into changing guardrails, leaking the model key or opening a harmful PR | The agent writes files only, with an explicit tool list and a read-only token; agent-written code runs only in jobs without the bot token, and the publishing job runs nothing from the change (ADR 0017); `check-paths` rejects guarded paths; a person merges every PR (ADR 0016) | — | Agent-written code runs in `generate` with the model key in the environment: exposure is model spend; set a workspace spend limit |
| Playbook bot → main | The automation approves or merges its own work | The bot is in no CODEOWNERS team; last-push approval; no workflow merges, approves or labels | A-18, N22 | Depends on live settings |
| Template update → project | `copier update` overwrites project-owned files or the `## Project` section | Update excludes in copier.yml; template self-test | N25 | Covered by tests for known paths only |

## Not yet a boundary

There is no deployment target, so there is no production environment, no
rollback runbook and no deploy approval. A deploy and a tool call are
different trust boundaries: before the first deployment, add a protected
GitHub environment with narrow credentials and a rollback runbook (simplicity
review, wave 3.3).
