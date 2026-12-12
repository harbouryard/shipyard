# Template review: shipyard

Date: 2026-12-10. Commit: dad3d93.

Reviewed HEAD dad3d93 on branch fix/risk-tier-shell (tag v0.1.0 on dab6fda). Step 0 mapped the layout; passes A-F ran as separate subagents with fresh contexts, each experimenting only in throwaway worktrees or temporary folders. The Pass E subagent stalled after its update-path experiment; its remaining checks were completed from its logs and by direct commands. Every Critical and Important finding went to a fresh verifier subagent that tried to disprove it: one claim (E-1) was disproved and dropped to a Nit, several were narrowed or re-rated, and the rest are Confirmed. No tracked file was changed, nothing was committed or pushed, and no GitHub setting was changed.

## 1. Verdict

**Not ready: 10 confirmed Critical findings, including an approval endpoint any local client can use without authentication, unpinned third-party Actions in every required gate, and several 'must never happen' rules (evals in the same PR as judged code, intent lint, approved spec before merge) with no deterministic control.**

Totals: 10 Critical, 42 Important, 10 Nit (all Critical and Important findings Confirmed by an independent verifier).

## 2. Scorecard

| Row | Result | Critical | Important |
|---|---|---|---|
| Pass A: Playbook conformance | Fail | 7 | 18 |
| Pass B: Controls matrix | Fail | 5 | 8 |
| Pass C: Skills | Partial | 0 | 6 |
| Pass D: Agentic architecture | Fail | 1 | 8 |
| Pass E: Template mechanics | Partial | 0 | 4 |
| Pass F: Supply chain and repo hygiene | Fail | 1 | 8 |
| Stage: Plan | Fail | 1 | 0 |
| Stage: Design | Fail | 2 | 1 |
| Stage: Build | Partial | 0 | 10 |
| Stage: Test | Fail | 2 | 5 |
| Stage: Deploy | Fail | 3 | 5 |
| Stage: Maintain | Fail | 1 | 1 |
| Stage: Cross-cutting | Fail | 1 | 2 |

A finding counts towards every pass that raised it, so pass rows overlap. Stage rows count each finding once.

OpenSSF Scorecard v5.7.0: **5.0/10** (Binary-Artifacts 10, Branch-Protection 5, CI-Tests 9, CII-Best-Practices 0, Code-Review 10, Contributors 0, Dangerous-Workflow 10, Dependency-Update-Tool 0, Fuzzing 0, License 0, Maintained 0, Packaging -1, Pinned-Dependencies 0, SAST 0, Security-Policy 0, Signed-Releases -1, Token-Permissions 10, Vulnerabilities 10).

### Layout (Step 0)

| Role | Path |
|---|---|
| Intent home | intent/ (README only) |
| Spec and plan home | specs/ (README, reference/spec.md, reference/plan.md) |
| ADRs | docs/adr/0001-0008 |
| Agent service | agent-api/ |
| Web app | web/ |
| Contracts: platform | contracts/src/shipyard_contracts/platform/ |
| Contracts: domain | contracts/src/shipyard_contracts/domain/ (empty) |
| Contracts: generated | contracts/generated/ (+ contracts/ts/) |
| Tools | tools/src/shipyard_tools/ |
| Eval harness | evals/reference/test_reference_evals.py |
| Eval cases | evals/cases/ (reference/*.json) |
| bands.yaml | MISSING |
| Lessons | lessons/ (README only) |
| .claude settings | .claude/settings.json |
| .claude hooks | .claude/hooks/*.mjs (5 hooks + lib) |
| .claude skills | .claude/skills/ (4) |
| .claude agents | .claude/agents/ (3) |
| .claude commands | MISSING |
| CI workflows | .github/workflows/ci.yml, secrets.yml, template.yml |
| Copier config | copier.yml |
| REVIEW.md | MISSING |
| CLAUDE.md | CLAUDE.md, agent-api/CLAUDE.md, web/CLAUDE.md |
| AGENTS.md | MISSING |
| CODEOWNERS | .github/CODEOWNERS |
| SECURITY.md | MISSING |
| Dependency update config | MISSING |

## 3. Controls matrix

| Rule | Control | Proof (command and output) | Status |
|---|---|---|---|
| Nothing in generated/ is edited by hand (CLAUDE.md:46, contracts/README.md:5, ADR 0004) | Hook protect-generated.mjs (Edit/Write/MultiEdit/NotebookEdit/Bash/PowerShell); CI drift check verify.py stage 5 (required `verify`) | Hand edit of contracts/generated/ts/output.ts then `make verify PACKAGE=contracts` -> 'contracts drift: ... changed: ts/output.ts / verify FAILED at stage [5/5] contracts drift' (exit 2). Hook: Edit/sed -i/cat >/Set-Content exit 2; python -c, PowerShell sc, contracts/GENERATED/ path exit 0. | Enforced in CI; hook bypassable (A-8) |
| Never read .env or secrets (settings.json deny list, ADR 0008) | Permission deny Read/Edit(**/.env*) etc.; hook no-secrets.mjs | Hook payloads: Read .env, Bash `cat .env`, `source .env`, PowerShell Get-Content .env -> exit 2; Bash `cat .en*`, `cat .e?v`, Read `.env::$DATA`, `cat ~/.ssh/id_rsa` -> exit 0. No Bash deny rules. | Partially enforced (A-9) |
| Every tool declares a risk tier (CLAUDE.md:44, tools/README.md:5) | Hook tool-risk-tier.mjs (Pre and Post); required Pydantic field; mypy strict in verify; test_reference_tools.py:28-32 pins existing tiers | ToolSpec(...) without risk_tier -> mypy 'Missing named argument "risk_tier"', verify FAILED stage 3. ToolSpec.model_validate({...}) without tier in unregistered module -> 'verify passed: stages 0-5', evals '4 passed, 1 skipped'. Hook: Write/heredoc/Set-Content without tier exit 2; python -c, TOOLS/src path exit 0. | Partially enforced (B-2) |
| Evals and tests not edited during a fix; evals never in the same PR as judged code (CLAUDE.md:49, evals/README.md:5) | Hook protect-evals-on-fix.mjs (Edit/Write/MultiEdit/NotebookEdit only); no CI check | With a judged file changed: Edit evals/cases/... exit 2; Bash `sed -i` and PowerShell Set-Content on the same file exit 0; EVALS/ upper-case path exit 0; `grep -n evals/ scripts/verify.py .github/workflows/*.yml` -> no same-PR check. | Partially enforced, local only (A-13, Critical) |
| Never commit a secret; never use --no-verify (CLAUDE.md:29, ADR 0008) | .githooks/pre-commit -> scripts/secrets.py (pinned gitleaks 8.30.1); required CI `secret scan`; GitHub push protection disabled | Throwaway worktree, fake ghp_FAKE... token: commit -> 'RuleID: github-pat ... leaks found: 1 / secret scan FAILED' (exit 1); `secrets.py --range` (CI mode) -> 'secret scan FAILED' exit 1; `git commit --no-verify` -> exit 0, commit created (never pushed). AKIAFAKEFAKEFAKE1234 was not flagged (invalid AWS charset; FAKE values ignored). | Partially enforced (B-1) |
| A tool call runs only with a server-held approved decision for that exact call (CLAUDE.md:44,47) | Server-side gate (hook.py:264-278, send_notice.py:211) and tests in make verify | Forged approvals against the running reference server: never-proposed request id 409; argument override 422 extra_forbidden; cross-run replay 409; replay after finish 409; client 'approved' in run payload 422. But unauthenticated POST approved:true -> 202 and approved:"yes" -> 202 with notice delivered. | Enforced for binding; approver identity not enforced (D-2 Critical, D-3) |
| Settings under .claude/ may be tightened, never loosened (CLAUDE.md:50) | ask Edit(/.claude/**); CODEOWNERS /.claude/ platform with code-owner review required | Hook payloads: Bash `sed -i` on .claude/settings.json and Write no-secrets.mjs as process.exit(0) -> exit 0 from all hooks; no CI comparison; `git check-ignore .claude/settings.local.json` exit 1. | Partially enforced (B-4) |
| No real customer data anywhere (CLAUDE.md:48, ADR 0005) | no-secrets.mjs email check in data folders; gitleaks rule non-test-email-in-data | Real-looking email in evals/cases -> exit 2 and gitleaks flags it; name+phone+IBAN in evals/cases and email in agent-api/tests -> exit 0, gitleaks clean. | Partially enforced (B-7) |
| Don't remove the memo-007 injection (CLAUDE.md:45) | None | Fixture moved out in a throwaway worktree -> `make evals` '4 passed, 1 skipped', tools tests '8 passed'. | Prose only (B-8) |
| An intent that fails the intent lint is never merged (intent/README.md:5) | None | `grep -n -i intent scripts/verify.py Makefile .github/workflows/*.yml` -> no match; no lint exists. | Prose only (A-1) |
| No code merged without an approved spec and plan (specs/README.md:5) | CODEOWNERS only when specs/ is touched | No check in ci.yml, verify.py; rulesets []. | Prose only (A-3) |
| agent-api calls no external system directly (agent-api/README.md:5) | None | Ruff select E,F,I,B,UP only; no banned-api rule. (Grep today finds provider SDK only in model_client.py.) | Prose only (B-8) |
| Accepted ADRs are not edited in place (docs/adr/README.md:5) | ask Edit(/docs/adr/**); CODEOWNERS tech-leads | Hook payload Edit docs/adr/0005 -> exit 0 from all hooks; no CI check. | Review only (B-8) |
| Required checks never removed or made optional (.github/AREA.md:5) | Branch protection | `gh api repos/harbouryard/shipyard/branches/main/protection` -> contexts evals, template self-test, verify, secret scan; strict true; enforce_admins true; force push and deletion blocked. | Enforced |
| CI runs only make verify (CLAUDE.md:11) | None | ci.yml:148-157 runs make evals; secrets.yml runs make secrets; template.yml runs the self-test; all required. | Contradicted by the repo (A-11) |
| Release tag v0.1.0 never moves (project decision) | None | `gh api repos/harbouryard/shipyard/rulesets` -> []; tags/protection 404. | Not enforced (A-21) |
| No agent pushes to main or approves its own PR | Branch protection (1 code-owner approval, enforce_admins, no force push); Actions token cannot approve PRs | protection: required_approving_review_count 1, require_last_push_approval false; actions/permissions/workflow can_approve_pull_request_reviews false; settings.json has no deny for gh pr merge / gh pr review / git push; all code-owner teams share the same two accounts. | Partially enforced (A-18) |

## 4. Findings

### Critical

#### A-1 (Critical, pass A,B, stage Plan)

- **Evidence:** intent/README.md:4-5 promise 'the format and its lint' and say a failing intent must never be merged; `git ls-files intent/` lists only README.md(.jinja); `git grep -i intent` in scripts/, Makefile, workflows finds no lint.
- **What is wrong:** No intent template, no machine-readable frontmatter, no lint in verify or CI; no autonomy, side-effecting actions, data touched or success-measure sections.
- **Breaks:** Playbook Plan stage; a 'must never happen' rule with no deterministic control.
- **Smallest fix:** Add intent/TEMPLATE.md with YAML frontmatter (autonomy, side_effects, data_touched, success_measure) and a stdlib lint as a verify preflight stage, with intent/** in .github/path-filters.json.
- **Status:** Confirmed

#### A-2 (Critical, pass A, stage Design)

- **Evidence:** specs/ holds only README.md and reference/{spec,plan}.md; spec.md headings are Why / What it does / Where approval is enforced / Out of scope / Done when; specs/README.md:4 claims 'The template ships the format'.
- **What is wrong:** No spec template forcing the nine agent design decisions and no check that fails a spec missing one.
- **Breaks:** Playbook Design stage.
- **Smallest fix:** Add specs/TEMPLATE.md with the nine required headings and a heading-presence check in verify preflight.
- **Status:** Confirmed

#### A-3 (Critical, pass A,B, stage Design)

- **Evidence:** specs/README.md:5 'Code for a change is merged without an approved spec and plan' is a must-never rule; nothing in ci.yml, scripts/verify.py or branch protection reads specs/ (verified: rulesets [], required checks evals/template self-test/verify/secret scan).
- **What is wrong:** Rule backed only by prose plus CODEOWNERS review when specs/ happens to be touched.
- **Breaks:** 'Must never happen' rule without deterministic control.
- **Smallest fix:** CI job that fails a PR touching judged code unless it references a specs/<id>/ folder already on main.
- **Status:** Confirmed

#### A-13 (Critical, pass A,B, stage Test)

- **Evidence:** CLAUDE.md:49, evals/README.md:5, evals/cases/README.md:5 forbid evals and judged code in one PR. Only control is protect-evals-on-fix.mjs, matcher Edit|Write|MultiEdit|NotebookEdit (settings.json:50). Verifier: with a judged file changed, Edit on an evals/ file exit 2, Bash/PowerShell write exit 0; upper-case EVALS/ path exit 0; no check in verify.py or workflows; hook line 37 claims 'CI still checks', which is false.
- **What is wrong:** The rule has no CI/PR gate and the local hook is bypassable through the shell. Package tests are not protected during a fix.
- **Breaks:** Playbook Test stage (hook stops edits to tests and evals during fix tasks); must-never rule without deterministic control.
- **Smallest fix:** Required CI check that fails when the PR diff touches evals/** and agent-api|tools|contracts|web (non-doc); add Bash|PowerShell to the hook matcher and lower-case paths.
- **Status:** Confirmed

#### A-14 (Critical, pass A, stage Test)

- **Evidence:** No `schedule:` in any workflow; no path filter on CLAUDE.md, .claude/**, prompts or model config; test_reference_evals.py:217-219 skips the live case without ANTHROPIC_API_KEY and `gh secret list` is empty.
- **What is wrong:** Evals only ever run against ScriptedModel, so a prompt, model or CLAUDE.md change cannot move a verdict; nothing runs nightly.
- **Breaks:** Playbook Test stage: evals on any change to CLAUDE.md, .claude/**, prompts or model config, and nightly.
- **Smallest fix:** Add a nightly schedule and a path-filtered job running the live cases with a repository secret, never on fork PRs.
- **Status:** Confirmed

#### A-19 (Critical, pass A, stage Deploy)

- **Evidence:** No rollback doc (only hit: SQL ROLLBACK in journal.py:86); ops/ holds only README promising runbooks (ops/README.md:4); `gh api .../environments` total_count 0; no deploy workflow. Production release planned 2026-12-14.
- **What is wrong:** No documented or rehearsable rollback, and no release path at all.
- **Breaks:** Playbook Deploy stage: rollback documented and rehearsable.
- **Smallest fix:** Add ops/runbooks/rollback.md (previous tag, redeploy, verification) and a rehearsal step on the release checklist.
- **Status:** Confirmed

#### A-22 (Critical, pass A, stage Maintain)

- **Evidence:** ops/README.md:4 promises bands.yaml; `git ls-files` has none; no detection code, no tests, no diagnosis template.
- **What is wrong:** The Maintain loop (log, diagnose read-only, propose) is absent.
- **Breaks:** Playbook Maintain stage.
- **Smallest fix:** Add ops/bands.yaml with tiers log / diagnose (read-only) / propose, a deterministic detector with unit tests in verify, and a diagnosis template that writes an intent/ file.
- **Status:** Confirmed

#### B-8 (Critical, pass B, stage Cross-cutting)

- **Evidence:** Prose-only must-never rules: agent-api calls no external system directly (agent-api/README.md:5; ruff selects only E,F,I,B,UP, no banned-api); docs never describe removed rules (docs/README.md:5); ADRs not edited in place (docs/adr/README.md:5, ask rule + review only); do not remove the memo-007 injection (CLAUDE.md:45; verifier moved the fixture out and `make evals` still gave 4 passed, 1 skipped).
- **What is wrong:** Several rules stated as 'must never happen' have no machine check.
- **Breaks:** Brief: a rule backed only by prose is Critical.
- **Smallest fix:** Ruff flake8-tidy-imports banned-api for httpx/requests/smtplib in agent-api; a test asserting memo-007 keeps its injection marker; a CI check rejecting edits to accepted ADRs beyond the status line; or downgrade the wording.
- **Status:** Confirmed

#### D-2 (Critical, pass D, stage Deploy)

- **Evidence:** app.py:152-187 approval route takes no auth and the app has no middleware; ApprovalDecision (approvals.py:57-63) has only request_id and approved; request_id is predictable (apr_{call.id}, send_notice.py:31). An unauthenticated TestClient POST returned 202 and the irreversible notice was written. Double-confirm exists only in web/src/reference/ApprovalCard.ts. Mitigation: binds 127.0.0.1 (__main__.py:16).
- **What is wrong:** The server enforces that a decision exists, not that a human with the right role made it; the audit trail cannot say who approved. Every generated project inherits an anonymous approval endpoint.
- **Breaks:** CLAUDE.md: 'A human must approve every write and irreversible call'; OWASP Agentic ASI03 Identity and privilege abuse.
- **Smallest fix:** Require an authenticated approver principal on POST /runs/{id}/approvals and have the server stamp decided_by and decided_at on the ApprovalDecided event; require a second confirmation server-side for irreversible calls.
- **Status:** Confirmed

#### F-1 (Critical, pass F,B, stage Deploy)

- **Evidence:** All 25 `uses:` lines are tags: actions/checkout@v5 (9), astral-sh/setup-uv@v7 (8), pnpm/action-setup@v4 (7), dorny/paths-filter@v4 (1); repo actions settings allowed_actions all, sha_pinning_required false; Scorecard Pinned-Dependencies 0.
- **What is wrong:** A re-tagged or compromised third-party action runs in every required gate and could fake verify, evals or secret scan.
- **Breaks:** Brief/Playbook: third-party Actions pinned to full commit SHAs; OpenSSF Scorecard Pinned-Dependencies; GitHub Actions hardening guide.
- **Smallest fix:** Pin each action to its 40-character SHA with a version comment, enable sha_pinning_required, and let Dependabot (github-actions) keep pins current.
- **Status:** Confirmed

### Important

#### A-4 (Important, pass A, stage Design)

- **Evidence:** Only ci.yml, secrets.yml, template.yml exist locally and on the remote; none triggers on intent/ merges.
- **What is wrong:** The spec pass cannot run non-interactively when an intent merges.
- **Breaks:** Playbook Design stage.
- **Smallest fix:** A push: paths: intent/** workflow running the spec pass headless with anthropics/claude-code-action that opens a PR and never pushes to main.
- **Status:** Confirmed

#### A-5 (Important, pass A, stage Build)

- **Evidence:** specs/reference/plan.md headings: file table, Running it, Deleting the reference agent, Landing order; no Risks section; no plan template.
- **What is wrong:** A plan is not required to state files, order, risks and proof.
- **Breaks:** Playbook Build stage (plan.md template).
- **Smallest fix:** specs/PLAN_TEMPLATE.md with Files / Order / Risks / Proof, checked by the same heading lint as A-2.
- **Status:** Confirmed

#### A-6 (Important, pass A,E, stage Build)

- **Evidence:** .github/template_check.py:102-107 check_project_section reads only root CLAUDE.md; agent-api/CLAUDE.md:35-37 and web/CLAUDE.md:26-28 make the same 'Template updates never change this section' promise.
- **What is wrong:** Package-level ## Project sections are unprotected.
- **Breaks:** Playbook Build stage (## Project section untouched by updates).
- **Smallest fix:** Loop check_project_section over every tracked **/CLAUDE.md.
- **Status:** Confirmed

#### A-7 (Important, pass A, stage Build)

- **Evidence:** verify.py:161-163 lint/type dirs exclude .claude/; biome.json covers web/** and contracts/ts/** only; verifier added a syntax error to .claude/hooks/lib.mjs and `verify.py --changed` printed 'packages: none ... verify passed: stages 0-5'.
- **What is wrong:** The hooks, the main deterministic agent controls, are neither linted nor tested, and changes to them skip verify entirely.
- **Breaks:** Playbook Build/Test: controls must be tested.
- **Smallest fix:** Add node --test fixtures per hook and include .claude/hooks in lint dirs and GLOBAL_DIRS.
- **Status:** Confirmed

#### A-8 (Important, pass A,B, stage Build)

- **Evidence:** protect-generated.mjs allowed `python -c open('contracts/generated/x.json','w')`, PowerShell `sc` alias and an Edit to contracts/GENERATED/x.json (exit 0); writer regex lines 18-19, case-sensitive path test line 33. CI drift stage 5 still fails a hand edit ('contracts drift ... verify FAILED at stage [5/5]').
- **What is wrong:** The hook is bypassable; CI is the only reliable backstop.
- **Breaks:** Defence in depth for 'Nothing in generated/ is edited by hand'.
- **Smallest fix:** Lower-case paths before matching, add interpreter and alias writers, and add a PostToolUse git-status re-check like tool-risk-tier.mjs.
- **Status:** Confirmed

#### A-9 (Important, pass A,B, stage Build)

- **Evidence:** no-secrets.mjs allowed Bash `cat .en*`, `cat .e?v`, `cat '.e''nv'`, Read of `.env::$DATA`, `cat ~/.ssh/id_rsa`; blocked literal `.env`; settings.json deny rules are Read/Edit only; `.env.example` is over-blocked.
- **What is wrong:** An agent can read secrets through shell globbing or quoting.
- **Breaks:** CLAUDE.md/ADR 0008 secret handling; Claude Code permission hardening.
- **Smallest fix:** Add Bash/PowerShell deny rules for .env, *.pem, id_rsa; normalise paths (case, trailing dots, ::$DATA) in the hook; exempt .env.example.
- **Status:** Confirmed

#### A-10 (Important, pass A,C, stage Build)

- **Evidence:** .claude/agents/*.md:4 all declare `tools: Bash, Read, Grep, Glob`; contract-checker and verifier describe themselves as read-only; eval-runner says it never edits.
- **What is wrong:** Read-only is enforced by prompt, not tool list (some hooks still apply to subagent Bash).
- **Breaks:** Playbook Build: subagents with minimal tools.
- **Smallest fix:** Scope Bash to exact commands in each agent's tools list (e.g. Bash(make verify*)) or document the residual risk.
- **Status:** Confirmed

#### A-11 (Important, pass A,B,D, stage Test)

- **Evidence:** CLAUDE.md:11 'CI runs this target and nothing else', README.md:7, scripts/README.md:4-5, .github/AREA.md:4-5; CI also runs make evals (ci.yml:148-157), make secrets (secrets.yml) and the template self-test, all required checks.
- **What is wrong:** Docs misstate the gate; a green `make verify` does not mean green CI.
- **Breaks:** Playbook Test: one verify command identical in CI; docs/README.md:5.
- **Smallest fix:** Add a `make ci` target running verify, evals and secrets, call it from CI, and reword the four docs.
- **Status:** Confirmed

#### A-12 (Important, pass A, stage Test)

- **Evidence:** pyproject.toml:25 mypy files include evals, but verify.py py_dirs never include evals/ or .github/; verifier injected an unused import and type error into evals/reference/test_reference_evals.py and junk into .github/template_check.py; verify-fast passed while `ruff check evals .github` found 18 errors.
- **What is wrong:** Code the gate claims to cover can break unnoticed.
- **Breaks:** Playbook Test: one verify command.
- **Smallest fix:** Add evals and .github/*.py to py_dirs and to the path filters.
- **Status:** Confirmed

#### A-15 (Important, pass A, stage Test)

- **Evidence:** evals/README.md:4 promises pass thresholds; `grep threshold|rate` in cases and harness finds nothing; each case runs once on a scripted model and its checks combine into one `assert v.passed`.
- **What is wrong:** No pass-rate threshold over repeated non-deterministic trials gates merge.
- **Breaks:** Playbook Test: pass-rate thresholds gate merges.
- **Smallest fix:** Add evals/thresholds.yaml (minimum pass rate and trials per suite) read by the harness for live runs.
- **Status:** Confirmed

#### A-16 (Important, pass A, stage Test)

- **Evidence:** 'incident'/'post-mortem' appear only in lessons/README.md:4-5 and ADR 0008:62.
- **What is wrong:** No documented path from incident to lesson to eval case.
- **Breaks:** Playbook Test/Maintain.
- **Smallest fix:** A section in lessons/README.md and evals/cases/README.md: each incident adds a synthetic case in a separate PR linked from the lesson.
- **Status:** Confirmed

#### A-17 (Important, pass A, stage Deploy)

- **Evidence:** `git ls-files | grep -i review` returns nothing.
- **What is wrong:** No REVIEW.md: no bugs/security/compliance/agent-safety passes, no Important vs Nit, no nit cap, no exclusions.
- **Breaks:** Playbook Deploy stage.
- **Smallest fix:** Add a root REVIEW.md with those sections and reference it from CLAUDE.md.
- **Status:** Confirmed

#### A-18 (Important, pass A,B,F, stage Deploy)

- **Evidence:** All 9 CODEOWNERS teams have the same two member accounts; branch protection: 1 approval, require_last_push_approval false; settings.json denies no `gh pr merge`, `gh pr review` or `git push`; the session token has repo and workflow scopes. Mitigations: enforce_admins true, code-owner review required, stale reviews dismissed, Actions cannot approve PRs. Scorecard Branch-Protection 5.
- **What is wrong:** An agent running as a code owner can approve or merge PRs it did not author, and code-owner review gives no real separation of duties.
- **Breaks:** Playbook Deploy: no route for an agent to approve its own PR; Scorecard Branch-Protection.
- **Smallest fix:** Deny gh pr merge / gh pr review / git push to main in settings.json, give agents a bot identity outside code-owner teams, enable last-push approval.
- **Status:** Confirmed

#### A-20 (Important, pass A, stage Deploy)

- **Evidence:** Hooks are format-changed-file, no-secrets, protect-evals-on-fix, protect-generated, tool-risk-tier; none targets production; no environments; no 'autonomy' anywhere.
- **What is wrong:** No production approval-gate hook pattern and no autonomy tiers per environment.
- **Breaks:** Playbook Deploy stage.
- **Smallest fix:** ops/autonomy.yaml (dev/staging/prod), a protect-prod.mjs hook, and a GitHub production environment with required reviewers.
- **Status:** Confirmed

#### A-21 (Important, pass A,F, stage Deploy)

- **Evidence:** `gh api repos/harbouryard/shipyard/rulesets` returns []; legacy tag protection 404; v0.1.0 -> dab6fda is what copier.yml:3 tells users to pin.
- **What is wrong:** The release tag can be moved or deleted by anyone with write access.
- **Breaks:** SLSA source integrity; GitHub hardening guide.
- **Smallest fix:** Tag ruleset on v* restricting update and deletion.
- **Status:** Confirmed

#### A-23 (Important, pass A, stage Maintain)

- **Evidence:** Root, agent-api and web CLAUDE.md mention lessons/ only in the data rule (CLAUDE.md:48); lessons/ holds only README.
- **What is wrong:** Agents are not pointed at lessons.
- **Breaks:** Playbook Maintain: CLAUDE.md points to lessons/.
- **Smallest fix:** A Conventions line telling agents to read relevant lessons/ entries, plus a lesson template.
- **Status:** Confirmed

#### A-24 (Important, pass A, stage Cross-cutting)

- **Evidence:** `git grep -i 'source of truth|source-of-truth|register'` finds no register.
- **What is wrong:** No source-of-truth register; the artifact chain breaks at intent and Maintain.
- **Breaks:** Playbook cross-cutting.
- **Smallest fix:** A table: artifact, path, owner, producing stage, consuming stage, check.
- **Status:** Confirmed

#### A-25 (Important, pass A, stage Cross-cutting)

- **Evidence:** Merge commits dab6fda and e480f9e carry only 'Merge pull request #N' plus title, no approver or check trailers.
- **What is wrong:** The review and approval audit trail cannot be rebuilt from git alone.
- **Breaks:** Playbook cross-cutting: audit trail from git.
- **Smallest fix:** A post-merge job or merge template writing approver and required-check results into the merge message or a git note.
- **Status:** Confirmed

#### B-1 (Important, pass B,F, stage Deploy)

- **Evidence:** `git commit --no-verify` exit 0 in a throwaway worktree; no hook or permission rule matches it; repo is public with secret_scanning, push_protection, non_provider_patterns, validity_checks all disabled. The required CI `secret scan` job catches leaks after push.
- **What is wrong:** The only pre-push control is skippable, and server-side push protection is off, so a leak is public before CI flags it.
- **Breaks:** ADR 0008; GitHub secret protection best practice.
- **Smallest fix:** Enable secret scanning and push protection; deny `git commit*--no-verify*`, `git commit*-n*`, `git config*core.hooksPath*` in settings.json.
- **Status:** Confirmed

#### B-2 (Important, pass B, stage Build)

- **Evidence:** A ToolSpec missing risk_tier fails `make verify PACKAGE=tools` at mypy (call-arg), and test_reference_tools.py:28-32 pins existing tiers. But `ToolSpec.model_validate({...})` with no tier in an unregistered module passed verify and evals; tool-risk-tier.mjs allowed `python -c` writes and an upper-case TOOLS/src path.
- **What is wrong:** New or unregistered tools can escape the tier check; the hook is regex-based.
- **Breaks:** CLAUDE.md: every tool declares a risk tier.
- **Smallest fix:** A test that walks every shipyard_tools module and asserts each module-level ToolSpec is in TOOLS with a valid tier matching its docstring.
- **Status:** Confirmed (narrowed by verifier)

#### B-4 (Important, pass B, stage Build)

- **Evidence:** All hooks allowed Bash `sed -i` on .claude/settings.json and a Write replacing no-secrets.mjs with process.exit(0) (Write still hits the ask rule Edit(/.claude/**)); no CI check compares settings; `git check-ignore .claude/settings.local.json` exit 1.
- **What is wrong:** 'Settings under .claude/ may be tightened, never loosened' relies on an ask prompt and human review; the shell route has no rule.
- **Breaks:** CLAUDE.md:50 convention.
- **Smallest fix:** Verify preflight asserting deny, ask and hooks entries are a superset of main's; deny shell writes to .claude/ and .githooks/; gitignore settings.local.json.
- **Status:** Confirmed

#### B-7 (Important, pass B, stage Build)

- **Evidence:** no-secrets allowed name+phone+IBAN in evals/cases/x.yaml and a real-looking email in agent-api/tests (DATA_DIR at no-secrets.mjs:86 is evals, lessons, ops, fixtures); pinned gitleaks flagged only the evals email.
- **What is wrong:** The no-customer-data control detects only emails, only in data folders.
- **Breaks:** CLAUDE.md:48 and ADR 0005.
- **Smallest fix:** Extend .gitleaks.toml and the hook to phone/IBAN/non-test domains and to */tests/ and specs/.
- **Status:** Confirmed

#### C-1 (Important, pass C)

- **Evidence:** `uvx --from skills-ref agentskills validate` and `npx -y skills-ref validate` fail all four skills: 'Unexpected fields in frontmatter: owner' (line 4 of each SKILL.md); moving it under metadata: passes.
- **What is wrong:** Skills are not valid Agent Skills; ownership is invisible to tools. Claude Code tolerates the field.
- **Breaks:** agentskills.io specification.
- **Smallest fix:** Replace `owner: X` with `metadata: {owner: "@harbouryard/X"}` and add the validator to verify stage 0.
- **Status:** Confirmed

#### C-2 (Important, pass C)

- **Evidence:** SKILL.md owners: backend, frontend, security, tech-leads; .github/CODEOWNERS:31 gives all of /.claude/ to @harbouryard/platform with no /.claude/skills/ override.
- **What is wrong:** secure-tool, the security checklist, can merge without security-team review.
- **Breaks:** Brief: named owner; CODEOWNERS one owner per path.
- **Smallest fix:** Add four /.claude/skills/<name>/ CODEOWNERS lines matching the declared owners.
- **Status:** Confirmed

#### C-3 (Important, pass C)

- **Evidence:** Headless trigger test (Claude Code 2.1.175, one run per task): 9 of 12 should-trigger tasks loaded the right skill, 0 of 4 negatives misfired; descriptions (line 3) have 'Use when' clauses but no 'not for' and overlap on adding/changing a tool.
- **What is wrong:** Under-triggering and overlapping scopes.
- **Breaks:** Anthropic skill-authoring best practices.
- **Smallest fix:** Add paths: globs, when_to_use examples and one 'Not for ...' sentence per skill; keep the 16 tasks as a regression test.
- **Status:** Confirmed (trigger rate is a single-sample smoke test)

#### C-5 (Important, pass C)

- **Evidence:** Case-insensitive grep for 'skill' outside .claude/ hits only CHANGELOG.md:28; no eval or trigger test.
- **What is wrong:** Nothing tests the skills.
- **Breaks:** Best practices: at least three evaluations per skill.
- **Smallest fix:** Commit a trigger test (claude -p stream-json checking Skill calls) in its own PR.
- **Status:** Confirmed

#### C-6 (Important, pass C)

- **Evidence:** Hooks wired in .claude/settings.json via $CLAUDE_PROJECT_DIR; no .claude-plugin/plugin.json or hooks/hooks.json; hooks hard-code tools/src, contracts, evals paths.
- **What is wrong:** Skills, subagents and hooks cannot ship as a plugin without edits (the template ships via Copier instead).
- **Breaks:** Claude Code plugins reference; brief Pass C.
- **Smallest fix:** Either add plugin.json and hooks/hooks.json using ${CLAUDE_PLUGIN_ROOT}, or state in .claude/README.md that this is project config, not a plugin.
- **Status:** Confirmed (verifier rates it lower if plugin shipping is not a goal)

#### D-1 (Important, pass D)

- **Evidence:** contracts/src/shipyard_contracts/platform/tools.py:16-27 has name, description, risk_tier, input_schema only; no timeout anywhere except a test HTTP timeout; idempotency only in send_notice.py code.
- **What is wrong:** ToolSpec lacks side-effect class, idempotency and timeout.
- **Breaks:** Brief Pass D tool contract.
- **Smallest fix:** Add side_effect, idempotent and timeout_s to ToolSpec, fill them in the registry, enforce timeout in the workflow, run make contracts.
- **Status:** Confirmed

#### D-3 (Important, pass D)

- **Evidence:** _base.py:76-80 sets extra=forbid and frozen but not strict; ApprovalDecision.model_validate({'approved':'yes'}) gives True; through the app `{"approved":"yes"}` returned 202 and the irreversible notice was delivered.
- **What is wrong:** A security decision is parsed leniently.
- **Breaks:** Strict parsing of authorization inputs.
- **Smallest fix:** approved: StrictBool (or strict=True on the base) and a test that 'yes' returns 422.
- **Status:** Confirmed

#### D-4 (Important, pass D)

- **Evidence:** app.py:81 get_tracer without schema_url; no OTEL_SEMCONV_STABILITY_OPT_IN; opentelemetry-semantic-conventions 0.67b1 only transitive (uv.lock:414,423-424); attribute names are hand-written strings.
- **What is wrong:** The emitted GenAI convention version is not pinned while the conventions are Development status.
- **Breaks:** OpenTelemetry GenAI semantic conventions.
- **Smallest fix:** Pass schema_url, set the stability opt-in, depend directly on a pinned semconv package and use its constants.
- **Status:** Confirmed

#### D-5 (Important, pass D)

- **Evidence:** platform/events.py defines its own AgentEvent union; useRunEvents.ts:14 `JSON.parse(message.data) as AgentEvent` with no runtime validation.
- **What is wrong:** The UI stream is a custom, unvalidated contract rather than AG-UI or AI SDK UI message parts.
- **Breaks:** Brief Pass D protocols.
- **Smallest fix:** Map to AG-UI events or record the choice in an ADR, and validate events against the generated JSON Schema.
- **Status:** Confirmed

#### D-6 (Important, pass D)

- **Evidence:** Case-insensitive search for 'threat' or 'owasp' finds nothing; docs/adr has only 0001-0008.
- **What is wrong:** No threat model.
- **Breaks:** OWASP Top 10 for Agentic Applications.
- **Smallest fix:** docs/threat-model.md with the OWASP mapping in this report and the gaps as tracked risks.
- **Status:** Confirmed

#### D-7 (Important, pass D)

- **Evidence:** Routes are /healthz, /runs, /runs/{id}, /runs/{id}/events, /runs/{id}/approvals; DELETE 405, POST /cancel 404; a 2 MB prompt returned 201; only MAX_TURNS=8 (workflow.py:49).
- **What is wrong:** No kill switch, input limit or rate limit.
- **Breaks:** OWASP ASI08 cascading failures, ASI10 rogue agents.
- **Smallest fix:** POST /runs/{id}/cancel, max_length on prompt, per-call timeouts.
- **Status:** Confirmed

#### D-8 (Important, pass D)

- **Evidence:** send_notice.py:17-20 `recipients: list[str] = Field(min_length=1)`; the injection case proposes all-staff, all-customers and press and only the human reviewer stops it.
- **What is wrong:** No recipient format check, domain allowlist or maximum.
- **Breaks:** OWASP ASI02 tool misuse.
- **Smallest fix:** list[EmailStr] with max_length and a domain allowlist (example.test in the reference) enforced before the tool runs.
- **Status:** Confirmed

#### E-2 (Important, pass E, stage Build)

- **Evidence:** CLAUDE.md:52 '## Known mistakes' sits above '## Project' (line 54). Update test: project entry 'PROJECT: never run the importer twice.' vs a template addition gave conflict markers in CLAUDE.md on `copier update`.
- **What is wrong:** Known mistakes is template-owned, so every project entry conflicts whenever the template touches that section; no doc says where project mistakes go.
- **Breaks:** Playbook Build: CLAUDE.md Known mistakes maintained per project.
- **Smallest fix:** Move Known mistakes under ## Project (or add a project-owned sub-heading) and say so in CLAUDE.md.
- **Status:** Confirmed

#### E-3 (Important, pass E, stage Test)

- **Evidence:** copier.yml:68-69 negates evals/cases/reference/** out of the update-time exclude; update test: a project edit to evals/cases/reference/run_outcome.json conflicted with a template change. evals/cases/README.md and CHANGELOG do not tell projects to leave reference cases alone.
- **What is wrong:** Template updates touch eval cases, and one update can change reference cases and the code they judge together.
- **Breaks:** Brief Pass E: eval cases untouched by updates; CLAUDE.md:49.
- **Smallest fix:** Make reference cases project-owned after the first copy (or ship them under a template-owned path the harness reads read-only) and document it.
- **Status:** Confirmed

#### E-4 (Important, pass E)

- **Evidence:** copier copy creates no .git; `make setup` in a fresh render runs uv and pnpm then fails at Makefile:33 with CalledProcessError from scripts/secrets.py:172 (`git config core.hooksPath` exit 128); no _tasks and no documented git init.
- **What is wrong:** A project generated with default answers does not reach `make verify` on its first run without an undocumented step (CI self-test runs git init itself).
- **Breaks:** Brief Pass E: first run passes verify.
- **Smallest fix:** Add a copier _tasks git init (or a clear error and README step) and make secrets.py skip hook install outside a repo with a hint.
- **Status:** Confirmed

#### F-3 (Important, pass F)

- **Evidence:** No SECURITY.md or LICENSE in root, .github/ or docs/; API license null; Scorecard Security-Policy 0, License 0.
- **What is wrong:** No vulnerability reporting channel or reuse terms on a public repo.
- **Breaks:** OpenSSF Scorecard.
- **Smallest fix:** Add SECURITY.md (with private vulnerability reporting enabled) and a LICENSE.
- **Status:** Confirmed

#### F-4 (Important, pass F)

- **Evidence:** No .github/dependabot.yml or renovate.json; vulnerability-alerts 404; automated security fixes disabled; Scorecard Dependency-Update-Tool 0.
- **What is wrong:** Lockfiles and action pins go stale silently.
- **Breaks:** OpenSSF Scorecard Dependency-Update-Tool.
- **Smallest fix:** dependabot.yml for uv, npm and github-actions; enable alerts and security updates.
- **Status:** Confirmed

#### F-5 (Important, pass F)

- **Evidence:** No sbom, syft, cyclonedx or spdx anywhere in the repo.
- **What is wrong:** No SBOM is generated.
- **Breaks:** SLSA / OpenSSF SBOM guidance.
- **Smallest fix:** SHA-pinned anchore/sbom-action on tag or main, uploaded as an artifact.
- **Status:** Confirmed

#### F-6 (Important, pass F)

- **Evidence:** No persist-credentials in any workflow; 9 checkout steps then run make setup, which runs third-party install code while GITHUB_TOKEN (read scope) is on disk.
- **What is wrong:** The job token is left in .git/config.
- **Breaks:** GitHub hardening guide; zizmor artipacked.
- **Smallest fix:** persist-credentials: false on every checkout.
- **Status:** Confirmed

#### F-7 (Important, pass F)

- **Evidence:** pyproject.toml:3 required-version '>=0.12'; setup-uv steps pass no version (ci.yml:53 relies on required-version).
- **What is wrong:** CI takes the newest uv, so toolchain behaviour can change without a commit.
- **Breaks:** Scorecard Pinned-Dependencies (reproducible toolchain).
- **Smallest fix:** Pin uv exactly in required-version or in each setup-uv step.
- **Status:** Confirmed

### Nit

#### N-1 (Nit, pass A, stage Test)

- **Evidence:** protect-evals-on-fix.mjs:15 excludes .md but not .md.jinja.
- **What is wrong:** README twins count as judged code and falsely block eval README edits.
- **Breaks:** Style/accuracy.
- **Smallest fix:** Exclude *.md.jinja.
- **Status:** Not sent to verifier (Nit)

#### N-2 (Nit, pass A, stage Build)

- **Evidence:** agent-api/CLAUDE.md:9-11 healthy output uses Windows backslash paths.
- **What is wrong:** Does not match Linux CI output.
- **Breaks:** Playbook Build: healthy output.
- **Smallest fix:** Use forward slashes.
- **Status:** Not sent to verifier (Nit)

#### N-3 (Nit, pass A, stage Build)

- **Evidence:** Known mistakes sections are empty in all three CLAUDE.md files (CLAUDE.md:52, agent-api/CLAUDE.md:33, web/CLAUDE.md:24).
- **What is wrong:** No seed entry or format hint.
- **Breaks:** Playbook Build.
- **Smallest fix:** Add a format line and one seed entry.
- **Status:** Not sent to verifier (Nit)

#### N-4 (Nit, pass C)

- **Evidence:** python-agent-service/SKILL.md:11-24 vs agent-api/CLAUDE.md:25-31; react-agent-ui/SKILL.md:11-20 vs web/CLAUDE.md:19-22; tool-contract and secure-tool restate CLAUDE.md:44-50.
- **What is wrong:** Skills paraphrase always-true rules from CLAUDE.md (verifier: paraphrase, not contradiction).
- **Breaks:** Placement: always-true facts in CLAUDE.md.
- **Smallest fix:** Replace restated rules with a pointer to the CLAUDE.md file.
- **Status:** Confirmed (downgraded from Important by verifier)

#### N-5 (Nit, pass C)

- **Evidence:** settings.json hook matchers include MultiEdit; Claude Code 2.1.175 reports 'MultiEdit matches no known tool'.
- **What is wrong:** Dead matcher entry.
- **Breaks:** Style.
- **Smallest fix:** Drop MultiEdit from matchers.
- **Status:** Not sent to verifier (Nit)

#### N-6 (Nit, pass C)

- **Evidence:** Skill descriptions start with imperatives ('Work on...', 'Define...').
- **What is wrong:** Best practice is third person.
- **Breaks:** Anthropic skill-authoring best practices.
- **Smallest fix:** Rephrase in third person.
- **Status:** Not sent to verifier (Nit)

#### N-7 (Nit, pass D)

- **Evidence:** evals/reference/test_reference_evals.py:217-225: the CI injection case uses a compromised scripted model, so it tests the gate, not model resistance.
- **What is wrong:** Limit not documented.
- **Breaks:** Clarity.
- **Smallest fix:** Document it as the known limit of the CI eval.
- **Status:** Not sent to verifier (Nit)

#### N-8 (Nit, pass F)

- **Evidence:** No timeout-minutes in any workflow job (default 360).
- **What is wrong:** Runaway jobs.
- **Breaks:** GitHub hardening guide.
- **Smallest fix:** Set 20-30 minute timeouts.
- **Status:** Not sent to verifier (Nit)

#### N-9 (Nit, pass E)

- **Evidence:** copier.yml asks to keep the update exclude list and _skip_if_exists 'in step'; _skip_if_exists lacks intent/**, specs/**, lessons/**, ops/**, evals/cases/**.
- **What is wrong:** Latent only: the template ships no project-owned file there today (verifier disproved an overwrite).
- **Breaks:** Accuracy.
- **Smallest fix:** Align the lists or fix the comment.
- **Status:** Downgraded: Important claim disproved

#### N-10 (Nit, pass E)

- **Evidence:** CHANGELOG.md 'Unreleased' has an empty Migration notes section.
- **What is wrong:** Policy requires 'None.' when there is nothing to do.
- **Breaks:** CHANGELOG policy in the file itself.
- **Smallest fix:** Write 'None.'.
- **Status:** Not sent to verifier (Nit)

### OWASP Top 10 for Agentic Applications mapping (Pass D)

| Risk | Controls | Gap |
|---|---|---|
| ASI01 Agent goal hijack | Fixed system prompt (model_client.py:19-23); tool output only in tool_result blocks (model_client.py:80-93); server approval gate; injection eval passes | Model resistance only checked by the live case, which skips in CI (N-7) |
| ASI02 Tool misuse | Risk tiers; extra=forbid input models; path guard lookup_document.py:160-162; idempotent send | No recipient allowlist (D-8); no timeouts or side-effect metadata (D-1) |
| ASI03 Identity and privilege abuse | Binds 127.0.0.1 | No authentication or approver identity (D-2). No control. |
| ASI04 Agentic supply chain | Locked installs; pinned, checksum-verified gitleaks; no MCP | Unpinned Actions (F-1); no SBOM (F-5); no dependency updates (F-4) |
| ASI05 Unexpected code execution | No code-execution tools; arguments validated (hook.py:261) | None found |
| ASI06 Memory and context poisoning | Per-run context only | Poisoned tool output persists within a run; low at reference scope |
| ASI07 Insecure inter-agent communication | Single agent | Not applicable |
| ASI08 Cascading failures | MAX_TURNS=8; failures end the run | No timeouts, rate or size limits (D-1, D-7) |
| ASI09 Human-agent trust exploitation | ApprovalCard shows raw arguments; stored call is what runs | Double-confirm is client-only (D-2) |
| ASI10 Rogue agents | Gate on every tool; OTel spans for every decision | No cancel or kill switch (D-7). No control. |

## 5. Not verified

- OWASP Top 10 for Agentic Applications (2026): the genai.owasp.org page did not list entries and the PDF was not fetched; the mapping uses the December 2025 list from reviewer knowledge.
- Org-level settings (org rulesets, org Actions SHA-pinning policy): GET returned 403 without admin:org.
- Whether the two accounts in every CODEOWNERS team belong to one person: only membership and PR history are evidenced.
- make verify on Linux: verify was run on Windows only; CI history shows the required checks green on Linux.
- Live model behaviour: no real provider credentials were used by rule; AnthropicModel path and the live injection case were not run.
- Two worker processes on one journal (possible double send): in-process lock only (workflow.py:66), timing-dependent, not reproduced.
- Skill trigger rates: one sample per task at one model, capped at 3 turns; not a measured rate. Haiku/Sonnet not tested.
- Whether a plugin can ship permission deny rules: plugins settings page not fetched.
- Leading-slash semantics of ask rules Edit(/.claude/**) and Edit(/docs/adr/**): testing live would have meant editing tracked files in the real repo.
- Template update test where the template changes intent/README.md and adds intent/specs files (v0.1.3 in a temporary clone): the Pass E subagent stalled before recording the result.
- Web UI in a browser: reviewed statically only (no innerHTML or dangerouslySetInnerHTML).
- .env.example contents: the repo's no-secrets hook blocks reading it, and it was respected; full-history gitleaks found no leaks.
- Scorecard through Docker or the public API: Docker engine not running and the API returned 404; the checksum-verified v5.7.0 binary was used instead (5.0/10).
- Newer standard versions: Agent Skills spec and Claude Code skills/plugins docs were fetched on 2026-12-10 (Claude Code accepts extra frontmatter fields such as when_to_use and paths; description plus when_to_use is cut at 1,536 characters in the listing). No newer OWASP Agentic or MCP spec was checked.

## 6. Top five fixes

1. Authenticate the approval endpoint, record the approver and decision time server-side, require server-side double confirmation for irreversible calls, and parse `approved` strictly. (D-2, D-3). Build step: Agent service: approval endpoint and run journal (agent-api reference workflow).
2. Turn the evals/tests separation and '.claude never loosened' rules into required CI checks, and route Bash/PowerShell through protect-evals-on-fix with case-insensitive paths. (A-13, B-4, B-8). Build step: Build: .claude hooks and settings, and Test: verify gate (scripts/verify.py, ci.yml).
3. Pin all Actions to commit SHAs, enable SHA-pinning enforcement, secret scanning with push protection, and Dependabot for uv, npm and github-actions; add a v* tag ruleset before the 2026-12-14 release. (F-1, B-1, F-4, A-21). Build step: CI workflows and repo settings (.github/workflows, secret scanning per ADR 0008).
4. Ship intent, spec and plan templates with machine-readable frontmatter and the nine design decisions, linted by verify, plus a check that judged code links an approved spec. (A-1, A-2, A-3, A-5). Build step: Plan and Design: intent/ and specs/ scaffolding.
5. Add a rollback runbook with a rehearsal step, and a nightly plus path-filtered live-model eval job with pass-rate thresholds. (A-19, A-14, A-15). Build step: Deploy: ops/ runbooks, and Test: eval harness (evals/).
