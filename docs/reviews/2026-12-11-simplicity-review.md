# Simplicity review — 2026-12-11

Reviewed **79a047a0eb9e20d6f60e5aefbc792c3d7bdaec0c**, branch `test/ci-and-template-update`. Report only. This replaces the existing untracked simplicity report, which reviewed PR #40 (`ff8c688`) rather than this checkout. All baseline counts below are newly measured for this commit. The matching JSON contains the full per-file, permission and Copier inventory and full friction reports.

## 1. Verdict

Roughly 1,000 structural lines, two of six agent hooks, six of eleven CI jobs and redundant role/owner vocabulary can go, buying simpler feedback while preserving every result invariant; prerequisite security gaps must be restored first.

## Context established first

**Team:** nine CODEOWNERS teams, each containing `samhmariam` and `samuelhmariam`; PRs #1–#40 in the last 30 days have 38 human-account authorships by `samhmariam`, two Dependabot authorships, and all submitted reviews by `samuelhmariam`. Membership and all forty review lists were read afresh. This establishes **two human accounts, not two distinct people**. No identity evidence justifies the previous report’s assertion of one person. Judgments use two people, and four to six people at growth; if both accounts belong to one person, independent human review is still missing, not solved by two logins. The GitHub connector supplied PR/review data; its tool set has no team/protection endpoints, so read-only local `gh api` supplied those.

**Security prerequisites:** live `main` requires four checks; the file declares five. `pr rules` is missing from protection and its eight recorded runs all ended `startup_failure`. Secret scanning/push protection/validity checks are disabled; repository rulesets are empty; last-push approval is false. Code-owner review, stale-review dismissal and enforce-admins are on. Connector repository permission includes admin. No server setting was changed.

**The reviewed tree is not security-complete even though verify is green.** `app.py` has no authentication dependency and approval-security tests remain expected failures: 12 xfails during this review’s run. The historical auth fix exists (`f4557a1`), but is absent from the reviewed file tree. Restore it and require genuinely passing security tests. SHA-pinned Actions are present and retained. Push protection and tag rules must be enabled, not simplified away. Do not assume the current remote default branch or an open PR has the same contents as this reviewed SHA.

“ONE control” below means the named final-result authority. Where none exists, the row says GAP. A scanner does not prove synthetic provenance; a scripted injection test does not prove all live model behavior; an import ban does not prove arbitrary network impossibility. No proposed saving removes one of these requirements.

| Rule | Must never happen / required invariant | One result authority | Current evidence |
| --- | --- | --- | --- |
| N1 | Every tool has a valid declared risk tier. | tools/tests/test_tool_tiers.py::test_every_tool_spec_is_registered_with_a_tier | Present; does not prove semantic tier choice. |
| N2 | A write/irreversible effect requires an authenticated human decision for that exact stored call; strict boolean parsing and server confirmation. | Intended: unmarked passing test_approval_auth.py against the server gate | GAP: reviewed app has no auth dependency; all 12 approval-security cases xfail. Historical fix f4557a1 exists but is absent from this tree. |
| N3 | No repeated irreversible effect after redispatch/restart, and no regenerated approved call. | agent-api/tests/reference/test_reference_e2e.py | Present for reference single-process path; no proof for multiple workers. |
| N4 | agent-api reaches external systems only through tools, except its model client. | ruff TID251 banned-import check in required verify | Present for listed imports; dynamic imports/arbitrary execution remain limits. |
| N5 | No hand editing or drift in generated/; Pydantic remains the shared schema source. | verify stage 5: shipyard_contracts.export --check | Present for contracts/generated; general generated/ path coverage comes from retained hook. |
| N6 | No shared contract type hand-copied into web. | NONE: contract-checker is advisory; tsc cannot detect equivalent handwritten shapes | GAP; no deterministic result check. |
| N7 | Evals/cases/golden answers never change in the same PR as judged code. | Trusted base-branch pr rules diff check, once successfully running and required | GAP live: 8/8 recorded runs startup_failure; not required. Markdown fixture exclusion is also too broad. |
| N8 | No unreviewed weakening/removal of hooks, deny/ask rules, or git hooks. | Trusted pr rules diff check with current authenticated platform-approved exception | GAP live: pr rules not operational/required. Monotonic prose has an implemented approval exception. |
| N9 | Accepted ADRs are superseded, never edited in place. | pr rules accepted-adr-edited | Implemented, live check gap; all 8 current ADRs are Proposed. |
| N10 | No secret values committed, including incident/ops material; no broad scan allowlists. | Required secret scan over every new commit | Present but pattern-based; low-entropy/custom secrets can escape. |
| N11 | No real, masked, production-derived customer data/tenants in development, CI, fixtures, evals, traces, lessons or screenshots. | Required secret scan custom data-pattern rules | PARTIAL: email/phone/IBAN scope only; provenance/free-text/screenshots cannot be proven by regex. |
| N12 | An intent failing intent lint must not merge. | NONE: no format/lint yet | GAP. Wave 3.1 smallest lint is Needed now. |
| N13 | Code must not merge without an approved spec and plan. | NONE: pr rules currently has no approved-spec linkage | GAP. Wave 3.1 minimal main-branch linkage Needed now. |
| N14 | Docs must not describe nonexistent commands/checks/rules or decisions without an ADR. | NONE comprehensive; test_make_ci checks selected phrasings only | GAP: root says verify is the only CI gate, but separate eval/secret/PR/template checks exist. |
| N15 | Required checks must not be removed/renamed/optional; local entry point must cover CI checks. | Branch protection requiring named checks | PARTIAL: 4 live names, 5 declared; make ci missing, parity tests xfail. |
| N16 | Do not bypass secret hooks with --no-verify/hooksPath; do not push directly to main. | Main branch protection for the final merge result | PARTIAL: protection works; no server control can prove a local hook was never skipped. |
| N17 | Untrusted tool/user/document text is data, never instructions; retain memo-007 injection fixture. | injection fixture retention test plus scripted injection eval | PARTIAL: fixture retention deterministic; scripted eval proves gate behavior, not arbitrary live-model resistance. |
| N18 | No prompt/document/argument content in spans. | Reference E2E trace assertions | Present for exercised reference paths, not a universal trace-content detector. |
| N19 | No third-party Actions with mutable refs; preserve wave 1 SHA pinning. | test_actions_pinned_to_sha in required verify | Present: all current external uses SHA-pinned; Docker uses must be digest-pinned. |
| N20 | Prevent a supported secret reaching public GitHub (wave 1 push protection). | GitHub secret-scanning push protection | GAP: secret scanning, push protection, validity checks all disabled live. |
| N21 | Release v* tags must not be moved or deleted. | Active bypass-free v* tag ruleset | GAP: live repository has zero rulesets. |
| N22 | Agent identity must not satisfy code-owner review or merge/approve for the human. | Branch protection with non-owner least-privilege agent identity and last-push approval | GAP: last-push approval false; connector has repo admin permission. Account separation from human not established. |
| N23 | Never add a shared field with no reader; every field names its reader. | NONE: contract-checker is advisory | GAP; no static reader-proof test. |
| N24 | No unsafe paths, unsolicited UI approvals, or HTML/URL execution from untrusted output. | Reference tool/UI tests for exercised cases | PARTIAL: no exhaustive static proof. |
| N25 | Copier updates must preserve project-owned content, files added by projects, and every CLAUDE Project section. | Template self-test plus real Copier update tests | PARTIAL: some update/first-run/project-section tests are xfailed at this revision. |

**Procedural rule versus outcome:** `.claude/` prose says “never loosen,” while current code has an authenticated platform-owner exception. Any approved simplification must use that existing exception after the final push and a superseding ADR, explicitly preserving outcome guarantees. Merely adding an ADR must never replace approval. Git hooks stay. An absolute requirement that no hook script ever be removed would make the user’s requested simplification impossible; this review applies the authorized exception only to redundant procedures.

## 2. Numbers before and after the proposal

| Measure | Before, measured | After, proposed |
| --- | --- | --- |
| Tracked lines / files | 18,914 / 223 | ≈17,899 / 216 |
| Source/config/docs lines excluding locks, generated contracts and LICENSE | 14,879 | ≈13,864 (−1,015 structural lines) |
| Agent hook scripts / registrations | 6 / 9 | 4 / 5; keep generated, secrets, git guard, formatter |
| CI jobs across four workflows | 11 | 5; six fewer |
| Required checks: declared / live | 5 / 4 | 5 / 5, same names |
| Skills / subagent files | 4 / 3 | 1 / 1 |
| CODEOWNERS teams | 9 with identical membership | 1; non-owner bot remains separate |
| Permissions allow / ask / deny | 9 / 2 / 96 | 9 / 2 / 96; no deny cleanup proposed |
| Local make ci elapsed | Linux 0.04s, Windows 0.25s; both fail missing target | Unknown: target/restored security must exist before timing a valid pipeline |
| make verify measured constituents | scripts/tests 300.03s; Python package tests 16.52s; TS tests 0.351 + 0.510s; drift passed | No measured after-run; projected savings tied to profile below |
| Exact-SHA ci.yml, run 48791376543 | 86s elapsed; 445 summed runner-seconds for 8 jobs; 216s in 5 verify steps | Unknown; one full job trades parallel elapsed time for fewer repeated tests/setups |
| Always-loaded repository prompt candidates | ≈1,230 tokens: root 831 + skill descriptions 222 + agent descriptions 177 | Budget ≈800; actual prompt-token use unmeasured |
| Settings parsed every session | 5,487 characters ≈1,372 token-equivalent; not proven prompt content | Budget ≈1,250 token-equivalent; do not add to prompt cost as if observed |
| Nested guidance / full skills+agents, on demand | 811 / 2,382 estimated tokens | Unique content relocates; no claim this all disappears |
| New-engineer concepts, enumerated in JSON | 34 | 25 |

Counts include blank/comment lines from tracked file bytes; source subtotal excludes `uv.lock`, `pnpm-lock.yaml`, `contracts/generated/**`, `LICENSE`. Existing untracked `docs/reviews/` reports are excluded, including these outputs. After counts are estimates for six small simplification/prerequisite ADRs, not an implemented diff. They **exclude unknown lines/time to restore missing wave-1 code and implement make ci**. The structural saving is roughly 7%; it is not a guaranteed net reduction for a security-complete release. Token estimates use characters ÷ 4, not a tokenizer. These are repo-owned Claude context candidates; Codex host instructions/catalog are outside this template and different. Settings are parsed policy, not demonstrated verbatim prompt tokens.

### Runtime attribution

There is no successful make-ci runtime to attribute on this commit. I timed its actual failure, then ran the existing Windows `make verify`: it passed all stages with 764 repository-control passes, 21 expected failures and 3 deselections, followed by 46 product Python passes and 12 expected approval-security failures. Full verify stopwatch elapsed was not captured; the suite figures above are measured pytest times. A second scripts-only profiling run attributes fixture cost below; it is explicitly a different run. Shared harness/setup time must not be counted twice as per-hook CI overhead.

| Profiled test file | Summed call/setup/teardown seconds |
| --- | --- |
| scripts/tests/test_pr_rules.py | 90.99 |
| scripts/tests/test_agent_guardrails.py | 51.73 |
| scripts/tests/test_evals_guardrail.py | 45.43 |
| scripts/tests/test_data_policy.py | 28.80 |
| scripts/tests/test_template_mechanics.py | 23.71 |
| scripts/tests/test_hook_suite.py | 21.73 |
| scripts/tests/test_agent_api_network.py | 17.51 |
| scripts/tests/test_workflow_hardening.py | 4.43 |
| scripts/tests/test_make_ci.py | 1.31 |
| scripts/tests/test_repo_security_settings.py | 0.78 |
| scripts/tests/test_secrets_prepush.py | 0.11 |

Profile invocation wall time: **334.90s**; duration rows are rounded pytest phase time, not whole pipeline time.

Conditional D3 removes a dedicated test suite measured at **45.43s** of phases. Subtracting only that cost from this profiled invocation gives **≈289.47s**, before tier-hook fixture savings or scope changes. This is an arithmetic projection for scripts/tests, not a measured after-run or a make-ci timing. Remaining security/PR tests still run; their large cost alone is not a reason to delete them.

Manual replay cost of the configured hooks, on the actual ordinary-task payloads:

| Hook | UI calls / seconds | Tool calls / seconds | Verdict |
| --- | --- | --- | --- |
| protect-generated.mjs | 19 / 10.302 | 29 / 16.590 | Keep |
| protect-evals-on-fix.mjs | 19 / 10.830 | 29 / 23.538 | Keep until D3 trigger; then delete |
| no-secrets.mjs | 10 / 0.893 | 18 / 1.583 | Keep |
| tool-risk-tier.mjs | 19 / 6.164 | 29 / 8.139 | Delete after authorized change |
| git-guard.mjs | 9 / 0.713 | 11 / 0.894 | Keep |
| format-changed-file.mjs | 1 / 0.106 | 7 / 0.632 | Keep |

These are replay subprocess costs including Git queries, not native Claude latency or make-ci costs. Removing D2 plus conditional D3 would remove **16.994s of UI replay** and **31.677s of tool replay** in these payload sequences. No task wall-time speedup is demonstrated; future source changes could change the call sequence.

## 3. Overlap: keep result enforcement, justify early feedback

| Rule | Layers today | Result authority retained | Early layers retained / why | Removed |
| --- | --- | --- | --- | --- |
| N1 | ToolSpec/RiskTier; tier hook (Pre/Post); validation walker; reference tests; two tool skills; contract-checker; prose | tools/tests/test_tool_tiers.py::test_every_tool_spec_is_registered_with_a_tier | Types, runtime gate, contract-checker, merged tool skill | D2: tier hook and its dedicated fixtures/tests |
| N2 | before_tool_call; journal; tool-level decision check; UI confirmation; workflow tests; xfailed security tests; approval eval | Intended: unmarked passing test_approval_auth.py against the server gate | Keep every layer; restore wave 1 before relying on this guarantee. | None |
| N3 | Journaled ToolCall; send_notice idempotency; E2E restart test; workflow tests; skill | agent-api/tests/reference/test_reference_e2e.py | Journal and tool idempotency; preserve checklist in merged skill. | None |
| N4 | Ruff import ban; test_agent_api_network.py; runtime socket test; nested guidance/skill | ruff TID251 banned-import check in required verify | Both scope regression tests and runtime test: neither is a complete replacement for import lint. | None |
| N5 | protect-generated Pre/Post and cache; export drift; export/type tests; docs; contract-checker | verify stage 5: shipyard_contracts.export --check | KEEP protect-generated: verifier found web/generated/custom.ts escapes exporter. No deletion. | None |
| N6 | Generated imports; TypeScript checks; contract-checker; React skill; prose | NONE: contract-checker is advisory; tsc cannot detect equivalent handwritten shapes | Keep contract-checker and guidance; do not claim imports/types prove this rule. | None |
| N7 | protect-evals-on-fix Pre/Post working-tree check; pr_rules.py committed diff; local verify preflight; prose | Trusted base-branch pr rules diff check, once successfully running and required | Local committed-diff feedback remains; trusted base checkout/head-as-data must stay. | D3 only AFTER enforcement and fixture classification are demonstrated; accept dirty-worktree delay. |
| N8 | pr_rules settings superset + guardrail-file checks; platform-owner allowlist/label timing; CODEOWNERS; Edit ask; prose | Trusted pr rules diff check with current authenticated platform-approved exception | Keep label mechanism and allowlist. Proposed authorized procedural removals need existing exception plus superseding ADR; no silent removal of a result guarantee. | None |
| N9 | Diff/status check; Edit ask; CODEOWNERS; prose | pr rules accepted-adr-edited | Keep check and ask. Resolve actual decision status through review, not bulk auto-acceptance. | None |
| N10 | no-secrets content/read hook; 96 permission denies (subset); git pre-commit/pre-push; pinned gitleaks; CI; narrow allowlist policy; .gitignore; tests | Required secret scan over every new commit | All early secret controls stay: a public push is already disclosure; result CI arrives too late. | None |
| N11 | no-secrets read/content hook; deny paths; gitleaks patterns; data-policy parity tests; synthetic fixtures; prose | Required secret scan custom data-pattern rules | Keep read prevention, patterns, parity tests and human provenance review; do not claim one scanner proves synthetic origin. | None |
| N12 | README promise only | NONE: no format/lint yet | Keep the requirement; supply small format/lint, not delete the promise to erase the finding. | None |
| N13 | README promise; reference spec/plan only | NONE: pr rules currently has no approved-spec linkage | Keep requirement. A spec-authoring bot is unnecessary to enforce approval linkage. | None |
| N14 | README; selected doc wording tests (xfail); ADRs; review | NONE comprehensive; test_make_ci checks selected phrasings only | Simplify stale examples; keep ADR/history. No general proof of prose truth is possible. | None |
| N15 | Required-check JSON; branch protection; CI aggregator; make-ci tests; verify; prose | Branch protection requiring named checks | Preserve five names, fail/cancellation behavior, separate trusted PR check; add simple local ci target. | M1 removes fan-out/filters/aggregator only, replacing with full always-run verify. |
| N16 | git-guard; Bash/PowerShell deny rules; pre-push refusal; branch protection; secret CI | Main branch protection for the final merge result | Keep all early layers: they guard irreversible pre-push disclosure and credential misuse, not just the final tree. | None |
| N17 | Fixed prompt; tool_result channel; server gate; eval; fixture test; UI text rendering; guidance | injection fixture retention test plus scripted injection eval | Keep tests and preserve every distrust clause during M2/D4. | None |
| N18 | ID/timing-only spans; trace assertions; skill and nested prose | Reference E2E trace assertions | Preserve unique span clauses in merged skill/nested guidance. | None |
| N19 | Pin test (includes Docker); zizmor; Dependabot; exact uv; pinned scanner | test_actions_pinned_to_sha in required verify | Keep pin test AND zizmor: scope differs, not redundant. | None |
| N20 | Push protection manifest; pre-push scanner; no-secrets; git-guard; repo-settings audit | GitHub secret-scanning push protection | Enable, do not remove. Custom personal-data patterns may not be covered by platform push protection. | None |
| N21 | Ruleset JSON; manual check_repo_settings audit | Active bypass-free v* tag ruleset | Enable rule, retain audit and manifest. | None |
| N22 | Identity doc; git-guard; denies; identity audit; code-owner review | Branch protection with non-owner least-privilege agent identity and last-push approval | Keep bot setup/audit; do not defer identity solely because team is small. M3 never merges bot into maintainer team. | None |
| N23 | Field descriptions; contract-checker; contract skill | NONE: contract-checker is advisory | Preserve field-reader guidance in merged skill and retain checker. | None |
| N24 | Pydantic extra=forbid; path guard; safe text render; UI click/approval tests; skills | Reference tool/UI tests for exercised cases | Keep product tests and all unique input/output/UI clauses during M2. | None |
| N25 | Ownership exclusions; skip-if-exists; twins; template checker; render/update tests; docs | Template self-test plus real Copier update tests | Keep Copier and real update tests; Harbour first update is an important real validation, not a replacement for tests. | None |

Early prevention earns its cost for secrets/credentials and generated-folder gaps: a read or public push can already disclose data, and the generated-folder hook covers paths the exporter does not. The tier spelling hook adds neither semantic tier proof nor final-object validation; it loses on cost. The eval hook’s same-PR guarantee can move entirely to a trusted required diff check, but only after that control is real. Retaining a dirty-worktree check merely to duplicate earlier feedback would undo that saving.

## 4. Mechanism verdicts, ordered by cost saved

Savings are ordered by observed repeated runtime and feedback cost, then structural/context cost. Rows intentionally share files where one script implements several controls; do not sum their line counts. Exact nonoverlapping per-file counts appear in the inventory. Keep rows follow savings, not candidates for blanket test pruning. Defer means keep the current mechanism until the named condition is met. Every proposed Delete and Merge was challenged by the fresh verifier in §9.

| ID / mechanism | Current lines / files | Verdict and smallest change | Risk accepted; result rules retained | Runtime / concepts |
| --- | --- | --- | --- | --- |
| S1 Repo-wide tests repeated by every package verify | 440 / 2 | Simplify: Full verify always runs repo controls once. PACKAGE=web may skip repo-control tests only when no global control/config changes; CI full verify still covers them. Preserve lockfile checks and hooks lint. | No result control removed. Package-only local runs provide less repo-wide feedback; full CI remains authoritative. Covers: N15, N19 | Measured Windows scripts/tests 300.03s, 764 passed/21 xfailed/3 deselected; product Python tests 16.52s. Selective skip is a proposal, not measured speedup. Concepts: Global scope, package scope |
| M1 CI package fan-out, path filters and aggregator | 793 / 5 | Merge: One always-running full verify job; retain evals, secret scan, trusted pr rules and template self-test. Remove only filter generation/CLI/target/tests; keep local dependency graph and non-filter scope tests. Approx 300 net lines removed including ADR. | Sequential verification may lengthen a web-only PR; accept until measured P95 exceeds 3 minutes for 10 PRs, then add only demonstrated parallelism. Covers: N1, N4, N5, N15, N19 | Exact-SHA ci.yml run: 5 verify steps total 216s; 8 jobs total 445 runner-seconds, elapsed workflow 86s; not a local make-ci duration. Concepts: CI matrix, path filters, skip semantics, aggregator |
| D3 Evals branch hook and two fixture systems | 456 / 4 | Defer: Conditional Delete after the stated trigger; 456 existing lines in 4 files plus registrations. No local dirty-tree checker replacement. Keep pr_rules tests. Trigger: Trusted pr rules runs successfully, is required on main, rejects a planted mixed PR and Markdown fixture+eval change, allows README-only work, and Harbour update preserves it. | A mixed dirty/untracked branch can exist; committed diff/required PR check supplies later feedback. Current local --local omits untracked changes. Covers: N7 | UI replay 10.830s/19 calls; tool replay 23.538s/29 calls. Concepts: Pre/Post hook, working tree versus PR diff |
| D2 Tool-tier spelling hook | 175 / 3 | Delete: Remove Pre/Post registrations and dedicated fixtures/tests; retain object validation walker, ToolSpec, contract-checker, tier/docstring checklist. Approx 175 net lines removed including ADR/registration edits. | Tier errors are discovered at test/CI time; docstring declarations become skill/review guidance instead of an automatic spelling check. Correct semantic tier choice already requires review. Covers: N1, N2 | UI replay 6.164s/19 calls; tool replay 8.139s/29 calls. Concepts: Spelling parser, shell-write heuristic |
| M2 Four skills for two nested areas and tool changes | 133 / 4 | Merge: Move unique Python/React clauses before nested ## Project; one tool-change skill combines both checklists. Trigger must cover new tools, existing-tool hardening, arguments and contracts-only changes. Preserve all 9 secure-tool items and testing loops. | Loss of independent skill triggers is accepted; nested rules are always available when working in that area. No unique security guidance may be discarded. Covers: N1, N2, N3, N4, N6, N7, N11, N17, N18, N23, N24 | No make-ci execution cost today; 222 estimated description tokens; 133 full-file lines. Concepts: Skill selection |
| D4 Verifier and eval-runner command-wrapper subagents | 38 / 2 | Delete: Put concise verify/eval reporting instructions in root guidance: read-only checks, report first failure and skipped live eval limits, never bend evals or trust output. Keep contract-checker. | Lose automatic separate-context execution; author runs existing commands. Required CI still judges result, and reviewer can request independence when useful. Covers: N7, N15, N17 | No make-ci cost; 38 lines and approx 120 description tokens. Concepts: Verifier role, eval-runner role |
| M3 Nine identical CODEOWNERS teams | 64 / 2 | Merge: Use one maintainers team and one catch-all plus necessary exception comments; update owner pointers/twins. Preserve platform-approved allowlist and review policy. Recheck effective membership/access immediately before change. | Future specialized ownership is less expressible; split when first area has genuinely different human reviewers. Bot stays outside code owners. Covers: N8, N15, N22 | No make-ci execution cost; 64 lines across real/twin before. Concepts: Nine team names |
| S2 Root and nested guidance/README wording | 146 / 6 | Simplify: Keep commands and invariant statements; shrink repetitive healthy-output excerpts and secret-scan narrative; name actual checks and missing controls honestly. Preserve Project sections. Owner/context edits share PR with M3. | None to invariant enforcement. No deletion of intent/spec/data requirements to manufacture conformance. Covers: N12, N13, N14, N15, N25 | Root 831 estimated tokens; nested 811 on demand. Proposed root/metadata budget ~800 total instead of 1230. Concepts: Command examples, policy placement |
| K1 Generated-file hook, cache, tests and drift gate | 459 / 5 | Keep: Drop original Delete candidate D1: keep all generated-folder coverage; no caching/parser rewrite without profile evidence. | Not applicable. Covers: N5 | UI replay 10.302s/19 calls; tool replay 16.590s/29 calls. Cold drift can run up to 55s inside hook. Concepts: Generated source, drift, pass cache |
| K2 No-secrets hook, deny rules and synthetic-data tests | 706 / 7 | Keep: Retain pre-read denial and content checks. CI cannot undo a secret read/model disclosure. Keep shared data-pattern parity corpus. | Not applicable. Covers: N10, N11, N20 | UI replay 0.893s/10 calls; tool replay 1.583s/18 calls. Concepts: Denied paths, patterns, synthetic provenance |
| K3 Git guard, Bash/PowerShell deny patterns and git hooks | 868 / 7 | Keep: Retain early credential/main-push/hook-bypass checks. Exact settings permissions listed separately. No route-pattern cleanup recommended while token can administer repo. | Not applicable. Covers: N10, N16, N20, N22 | UI replay 0.713s/9 calls; tool replay 0.894s/11 calls. Git hooks not exercised: trials made no commit/push. Concepts: Shell spellings, credentials, pre-commit, pre-push |
| K4 Autoformatter hook | 74 / 3 | Keep: Cheap early formatting when dependencies exist; report missing formatter once per session as optional polish, not security enforcement. | Not applicable. Covers: N15 | UI replay 0.106s/1 call; tool replay 0.632s/7 calls; all warnings accurate missing dependencies. Concepts: Post-edit format |
| K5 Shared hook shell parser and harness | 1161 / 4 | Keep: Remaining no-secrets/git/generated hooks need shell parsing; remove only references proven unused after D2/D3. Do not count speculative helper deletion as savings. | Not applicable. Covers: N5, N10, N16 | Included in hook replay and scripts/tests; not independently separable without instrumenting tests. Concepts: Shell normalization, hook payload, fixture harness |
| K6 Trusted PR rules, platform approval label and tests | 1199 / 5 | Keep: Make it live/required; retain authenticated owner label after latest push, trusted base code and PR head as data. Fix fixture Markdown classification. Do not replace approval with mere presence of an ADR. | Not applicable. Covers: N7, N8, N9 | Local check ran and passed 0 changed committed files; 8/8 server runs startup_failure; runtime not useful until operational. Concepts: Committed diff, label timing, base trust boundary |
| K7 Pinned secret scanner, install and CI workflow | 486 / 5 | Keep: Keep every-commit scan, pre-commit and pre-push; preserve separate always-run check. | Not applicable. Covers: N10, N11, N20 | Not executed by make verify; make ci absent. Git-hook execution cost not measured in no-push trials. Concepts: Range versus final tree, pinned binary, checksum |
| K8 Repository security settings and live audit | 1455 / 12 | Keep: Keep fixtures against evaluate-only rules/bypass actors/unreadable settings; report cannot justify deleting them on line count alone. Enable intended platform controls and least-privilege bot. | Not applicable. Covers: N15, N20, N21, N22 | Live API proved off/missing controls; admin audit is on demand, not in make verify; fixture tests are in scripts/tests. Concepts: Server setting versus manifest, bot identity, ruleset bypass |
| K9 Supply-chain checks and dependency updates | 2358 / 9 | Keep: Keep SHA/digest pin tests, zizmor, credential/timeouts, locked versions and Dependabot. Different checks cover different bypasses. No proposed test pruning absent evidence. | Not applicable. Covers: N19 | Ruff/Biome output measured in verify; pin tests in preflight; zizmor returned no findings (1 ignored, 4 suppressed). Concepts: Two ecosystems, locks, pins, cooldown |
| K10 Copier, two questions, ownership exclusions, twins and self-test | 1026 / 23 | Keep: Keep tested copy/update boundaries; questions are only project_name and github_org. Real files plus 18 twins support lintable working template. Fix missing behavior through existing tests; no new plugin/template framework. | Not applicable. Covers: N25 | Real render/update tests deselected by verify, run in template self-test; real update tests currently xfail. Concepts: Copier, questions, template-owned, project-owned, template-only, twins, Project boundary |
| K11 Make entry points and verification tests | 833 / 4 | Simplify: Supply missing simple ci orchestration; keep behavioral dry-run/order/fail-fast and required-job coverage tests. M1/S1 remove filter duplication, not unrelated scope tests. No second task runner. | No result invariant removed. Covers: N14, N15 | make ci: 0.04s Linux / 0.25s Windows, both fail missing target; verify scripts/tests alone 300.03s. Concepts: Setup, verify, fast subset, ci |
| K12 ADRs 0001–0008 and reference spec/plan | 886 / 13 | Keep: Keep decision history, especially schema, synthetic-data and update choices. Future ADRs can be shorter; do not rewrite historical records solely to save lines. | Not applicable. Covers: N9, N14, N25 | No make-ci execution except template/doc checks; on-demand reading. Concepts: Decision versus policy, release/migration notes |
| K13 Folder rule READMEs and contract-checker | 241 / 37 | Keep: Keep short owner/purpose/invariant summaries; M3 updates owner pointers. Preserve contract-checker until real duplicated-type/field-reader result checks exist. | Not applicable. Covers: N6, N12, N13, N14, N23 | No direct make-ci cost; read on demand, not every session. Concepts: Owner, purpose, invariant |
| K14 Product contracts, workflow, tools, reference evals and result tests | 5930 / 83 | Keep: Preserve approval, idempotency, network, injection, schema, path and UI tests. Do not merge eval changes into the code PR. Restore expected-failure security tests to genuinely passing controls. | Not applicable. Covers: N1, N2, N3, N4, N5, N17, N18, N24 | Python package tests 16.52s: 46 passed, 12 xfailed; TS tests 0.351s + 0.510s; contracts drift passed. Concepts: Workflow, journal, approval, SSE events, eval versus unit test |
| K15 Settings hook wiring, allow/ask/deny permissions | 177 / 1 | Keep: Keep all 107 permission entries. Remove only the 4 registrations authorized in D2/D3 after their triggers; keep every other matcher and all denies/asks. | Not applicable. Covers: N5, N8, N9, N10, N11, N16, N22 | Parsed each Claude session, not run by make ci directly; fixtures are in profiled tests. Concepts: Hook event and matcher, permission pattern, Bash/PowerShell parity |
| K16 Workspace and style configuration | 227 / 14 | Keep: Keep one formatter/linter/type tool per ecosystem, package boundaries and LF policy. Env example contains names only; no values copied into the report. | Not applicable. Covers: N5, N10, N15 | Configuration has zero independent process time; consumers measured by verify/profile. Concepts: Package manifests, format/lint/type config, LF normalization |

**Decisions deliberately not taken:** no ADR-only bypass for guardrail changes; no deletion of git-guard/no-secrets; no removal of push protection/tag rules/auth tests; no blanket deletion of supply-chain/network/security-audit tests; no rewriting all Proposed ADRs to Accepted without review; no promise of a 20-second web gate based on another revision’s timing.

## 5. Friction tests

Fresh Codex subagents with no parent history, separate detached git worktrees at reviewed SHA; equivalent manual Claude-hook payload replay, not native Claude sessions. No native Claude permission behavior inferred. Worktree creation required one sandbox escalation because .git metadata is read-only; GitHub CLI launch/read and profiler needed environment escalations. Task subagents requested no user permission.

| Trial | Wall time / before edit | Reads before edit | Hooks/prompts/false positives | Outcome |
| --- | --- | --- | --- | --- |
| UI copy: missing run-id instruction | ≈156s total / ≈111s to first edit, includes instrumentation | 20 explicit files; many were hook instrumentation, not required onboarding | 77 manual hook calls / 29.008s; 0 blocks, 0 prompts, 0 observed false positives; 1 missing-Biome warning | One line changed; diff whitespace passed. Gate stopped in 0.054s on uv mismatch; quick test stopped in 2.997s on pnpm ENOENT. |
| Read-only word counter + tests | 318s from first timestamp; first edit bounded 81–158s | 24 explicit content reads plus 7 additional Python files searched; empty marker also scanned | 123 manual hook calls / 51.376s; 0 blocks/prompts/false positives; 7 missing-ruff warnings | Six source/test files changed in throwaway only. Syntax/function-body cases/diff passed; no package tests ran because uv/deps unavailable. |

Concrete tool path: `word_count(text="one two")` uses an extra-forbid input, read-tier catalog entry, existing gate and existing dispatch branch, returning `{"word_count": 2}` with no approval/outbox effect intended. Unit tests cover whitespace and input behavior; workflow test covers result/no approval/no outbox. Only the function body and syntax were actually exercised; the workflow/schema claims remain unverified in this environment. UI path: no `run` parameter renders the changed literal instruction; a supplied ID still reaches App. No new literal-copy test was added.

**Interruptions that prevented no demonstrated task risk:** Linux uv version mismatch prevented any code check; pnpm initialization failed ENOENT; formatter emitted eight accurate missing-dependency warnings across both trials. These are setup/noise costs, not evidence to remove locks. Static permissions predict that `Bash(git *hooksPath*)` also denies harmless `git config --get core.hooksPath`; this was not an observed native-Claude denial, and no removal is proposed while bypass defenses matter. Hook inspection/replay itself inflated time and read counts. Both worktrees were detached at the reviewed HEAD, not artificially seeded mixed branches. No Git hooks fired because no commit/push occurred.

**What the agents read:** the full ordered lists and exact command evidence are embedded in companion JSON `friction.ui_report` and `friction.tool_report`; JSON also contains UI list and per-hook totals. UI core guidance was root README/CLAUDE, web README/CLAUDE and React skill; tool core guidance was root README/CLAUDE, tools README/config and applicable API guidance. Hook/settings files were additionally read to instrument this review. Exact replay logs remain `/tmp/shipyard-ui-friction/hook-replay.jsonl` and `/tmp/friction-tool-hooks.jsonl`; temporary logs are supporting evidence, not durable deliverables.

The fresh-session requirement is met for isolated Codex agents; the native Claude prompt/deny behavior remains **untested**. Manual replays cannot measure interactive Claude prompt frequency. The report does not reuse the previous report’s claimed Claude sessions or their false positives.

## 6. Ten bullets from root README and CLAUDE, without reading code

- The template contains a Python agent API, tools, shared contracts and a React UI in one repository.
- `make setup` installs locked dependencies and Git secret hooks; root currently misstates CI parity, because `make ci` is absent and verify does not run all required checks.
- `make verify` performs preflight, formatting, lint, types, tests and contracts drift; PACKAGE narrows scope and verify-fast follows changed packages and dependents.
- Pydantic is the shared contract source; change models, run make contracts and commit generated output with them.
- Every tool declares read, write or irreversible risk; choose the higher tier when uncertain.
- The intended approval boundary is the server-held decision for the exact write/irreversible call; root prose alone does not explain authentication and this checkout does not provide it.
- Tool/user/document text is untrusted data; memo-007 is a deliberate injection fixture and must remain.
- Use invented records only, never production-derived data; secret scans and read restrictions help prevent disclosure.
- Evals and the code they judge belong in separate PRs, so changing the answer cannot silently rescue a code change.
- Agent guardrails require reviewed changes; ADRs record decisions and project guidance belongs after each Project heading.

This exercise fails the strict explainability test today: a newcomer could repeat a false single-gate claim and assume authenticated approval from server-held-decision prose. Copier update/project ownership and release-security setup are important omissions, not reasons to delete those controls. Nine identical teams, skill/subagent role selection and synchronized CI path filters are vocabulary we can remove. Replace root examples with a few accurate sentences; move detailed command outputs on demand. No important invariant should be dropped merely to force a ten-item count.

## 7. Revised waves 3 and 4

This maps **every step and constituent** of the exact plan supplied by the user during review. Needed now means Harbour’s first month; deployment/traffic triggers can occur during that month and must then be satisfied before the action. “Not needed” rejects the proposed machinery, not the underlying safety objective. All defer/no-build risks and retained controls are explicit. Smaller subitems can share a PR; do not turn every table row into a new project.

| Step / constituent | Decision / trigger | Smallest useful version | Risk accepted / retained control |
| --- | --- | --- | --- |
| 3.1 — Intent/spec/plan templates and stdlib lint | Needed now; Before Harbour build-plan step 3 | Ship the listed intent fields, 9 design headings + concerns, Files/Order/Risks/Proof. One stdlib validator, clear messages, no schema framework. | None; closes existing unenforced rule. Retained: N12/N13 |
| 3.1 — Judged-code PR requires already-merged approved spec and plan | Needed now; Before first Harbour code PR under spec policy | Extend existing trusted pr rules, validate one explicit specs/<id> link and Approved status on main with owner-reviewed merge. Handle maintenance by small approved maintenance spec, not implicit bypass. | Do not accept unenforced code-without-spec rule. Retained: N13 + branch review |
| 3.1 — Intent push launches Claude spec pass and opens spec PR | When needed; At least 2 intents/week for 2 weeks and manual conversion is a measured bottleneck | Use a manual spec pass first; add one SHA-pinned restricted PR-opening workflow later. | Intent-to-spec conversion remains manual; no weaker merge approval. Retained: N12/N13 and required review |
| 3.2 — Four-pass REVIEW.md, severity and nit cap | Needed now; First Harbour review | One short checklist covering bugs/security/spec compliance/agent safety, 2 severity definitions, max 5 nits, generated/CI exclusions; root pointer. | None; low-cost shared review vocabulary. Retained: N2/N13/N14 |
| 3.2 — Automated Claude review workflow | When needed; Review queue exceeds 1 working day for 2 weeks, or unattended contributors arrive | Manual review checklist first; restricted workflow advisory, fork-safe, no approval authority. | No automatic findings on every PR; human review/CI remains required. Retained: N15/N22 |
| 3.2 — Post-merge git notes of approvers/checks | Not needed; Reconsider only when a repository migration/offline-audit requirement appears | Keep GitHub PR/check audit links; export an archive at migration. Git notes are separately fetched mutable refs and add a second audit store. | Git-only clone lacks GitHub review metadata; no protected-main rule is relaxed. Retained: N15/N22 |
| 3.3 — Rollback runbook and rehearsal | When needed; Before first production deployment, including if it is in Harbour month one | One page: previous immutable tag, redeploy command, data/schema compatibility caveat, health proof; rehearse on actual target. Reference-only rehearsal cannot prove production rollback. | No deploy-specific rollback artifact until a target exists. Retained: N21 tags; deployment environment approval at first deploy |
| 3.3 — Production GitHub environment reviewer instructions | When needed; Before first production deployment | Document steps only as requested; deployment job must reference protected environment and narrow credential scope. | No production release authorization control before any deployment path exists. Retained: N15/N22; tool approval N2 does not authorize deployments |
| 3.3 — ops/autonomy.yaml and protect-prod local hook | Not needed; Revisit only if a second deployment route cannot be put behind the same server gate | Use the protected production environment as the single deterministic release gate. Keep runtime tool tiers separately: they answer a different question. | No local deploy warning or second autonomy matrix; server gate must cover every production route. Retained: N22 plus protected deployment environment |
| 3.3 — bands.yaml detector with log/diagnose/propose and synthetic breach-to-intent test | When needed; First real service metric with an agreed actionable threshold and owner | One metric, one threshold, draft intent requiring review; no generic diagnosis engine or new tier vocabulary before evidence. | No automated maintain-loop detection before live traffic. Retained: N2 for side effects; N12/N13 for follow-up changes |
| 3.3 — Lesson template, relevant-lessons pointer and incident→lesson→eval path | Needed now; Before Harbour first integration issue | One short template and README paragraph; read relevant entries when present, not all history every session. Synthetic regression eval in its own PR. | None; cheap loop closure without new automation. Retained: N7/N10/N11 |
| 3.4 — Threat model from review mapping with owner/finding/fix | Needed now; Before Harbour adds its first external tool | One compact trust-boundary/risk table, explicitly mark gaps. No claimed newer-standard conformance without checking sources. | None; missing approval and admin-token boundaries need visibility now. Retained: N2/N20/N22 |
| 3.4 — Source-of-truth register | Simplify: Needed now; Alongside 3.1 documentation | One small table in existing docs, artifact/path/owner/producer/consumer/actual check. Mark missing checks NONE; do not add another validator for the table. | Table can go stale between reviews; no machine-enforced rule delegated to it. Retained: N14/N15 |
| 3.5 — Update Template repo build-guide tab | Needed now; When 3.1–3.4 decisions are adopted | Update existing guide if available, linking real artifacts and explicit triggers. No parallel catalog of nonexistent files. Guide/tab location not supplied; do not claim edited. | None; report only. Retained: N14 |
| 3.5 — Rerun full review with no Critical findings | Needed now; Before publishing/copying release | Verify non-negotiables on the exact release commit and live server settings, not just labels/severity counts. Do not waive security because its test xfails. | None. Retained: All non-negotiables |
| 3.5 — Tag v0.3.0 and Copier update Harbour | Needed now; After minimal 3.1 templates and security gates are genuinely ready | Keep immutable release and one real Harbour update; do not wait for every deferred ops automation. Resolve actual update conflicts with owner review. | v0.3.0 carries a smaller documented scope; no release tag protection sacrificed. Retained: N21/N25 |
| 4.1 — Skill metadata owner, descriptions and Not-for wording | Needed now with M2; When touching remaining tool-change skill | Use metadata.owner and a short accurate description covering changes/hardening/contracts. State project config is not a plugin. Avoid invented path keys without validation. | No broad standards rewrite of skills being merged away. Retained: N1/N17 guidance preserved |
| 4.1 — skills-ref validation in make ci | When needed; Skills become a separately distributed deliverable or second agent host consumes them | Validate the one remaining skill with a pinned tool at that point; no permanent dependency just for 1 internal Markdown file. | Metadata portability regressions may reach review before then. Retained: Runtime security remains N1/N2, independent of metadata |
| 4.1 — Separate CODEOWNERS line for each skill | Not needed; Split only when skill reviewers differ from maintainers | One owner team already covers every skill. Future distinct ownership requires an explicit line. | No decorative per-skill owner routes. Retained: N8/N22 review and platform label |
| 4.1 — 16 headless trigger tasks/nightly regression | Not needed; Reconsider on an observed missed trigger after skill consolidation | 1 smoke invocation when editing remaining skill; retain trigger scope text. Do not pay a nightly model bill for 4 skills being reduced to 1. | No measured statistical trigger reliability for every paraphrase. Retained: N1/N2/N15 deterministic checks |
| 4.2 — side_effect and idempotent fields in ToolSpec | Not needed; Add metadata only when a second consumer reads it to make a decision | risk_tier already encodes side-effect category; keep real idempotency implementation/tests for irreversible tool. Boolean metadata does not prove idempotency. | No declarative per-tool idempotency flag; behavior still tested. Retained: N1/N2/N3 |
| 4.2 — Per-call timeout and prompt size cap | Needed now; Before Harbour calls a real external tool/model | One workflow deadline/config default and one bounded request field; include model call and tool call. Add per-tool override only when tools require different budgets. | None; bounds protect first-month development too. Retained: N2 approval plus bounded dispatch |
| 4.2 — POST cancel stops waiting/long runs | When needed; First unattended run or run long enough to require interactive cancellation; before production | One cancellation state handled by wait and dispatch paths; test that no later side effect starts. Cancellation cannot recall an already completed effect. | Manual process stop until trigger; does not authorize bypassing approval. Retained: N2/N3 |
| 4.2 — Bounded validated send_notice recipient list/domain allowlist | Needed now; Before Harbour adds a real sending adapter | Small maximum and example.test allowlist for reference, project policy at real boundary; preserve existing injection eval, add tests separately per N7. | None; approval is not a substitute for input scope limits. Retained: N2/N11/N24 |
| 4.3 — Pin semconv package/constants/schema URL/stability flag | When needed; First real telemetry backend consumer or dashboard contract | Pin the semconv version actually consumed and add schema_url then. Keep content-free spans now. | Reference-only attribute vocabulary may change before integration. Retained: N18 content-free spans |
| 4.3 — Choose custom AgentEvent versus AG-UI | Needed now: ADR only; When touching stream contract | Record existing custom union and why it fits 1 UI; migrate only for a concrete interoperability consumer. No protocol adapter solely for a standards score. | Custom protocol has less external interoperability. Retained: N5/N6 generated shared contracts |
| 4.3 — Validate malformed events with visible UI error | Needed now; Before Harbour consumes its first agent event stream | Validate discriminant + minimal consumed fields; use generated schema if existing tooling makes it small. Reject bad event without breaking approval state. | Minimal decoder does not promise every unused schema constraint; authenticated server approval remains authoritative. Retained: N2/N24 |
| 4.4 — Live eval and scripted-injection limit documentation | Needed now; Before first real prompt/model/tool-description change | Document limit now; run one credentialed manual/workflow-dispatch live smoke in trusted environment on synthetic data. No fork secret access. | Small sample is not a reliability estimate. Retained: N2/N11/N17 |
| 4.4 — Nightly and prompt/.claude path-filtered live jobs | When needed; Production traffic or frequent prompt/model releases with a stable live-eval budget | One trusted job callable manually and nightly; narrow to actual model prompts/config, not developer CLAUDE edits that runtime never reads. Never run untrusted fork code with secrets. | No continuous live-model signal before runtime/model integration. Retained: N2/N17 deterministic gate and scripted regression |
| 4.4 — thresholds.yaml repeated trials/minimum pass rates | When needed; First release decision that depends on stochastic reliability or first flaky live case | Start fixed trials and threshold in existing suite configuration; add separate file only for multiple suites needing independent policy. Report sample size. | Manual live results have no quantified reliability gate before trigger. Retained: N2 gate remains deterministic; N17 limits explicit |
| 4.5 — SBOM on tags | When needed; First distributed production artifact, dependency-attestation customer request, or compliance obligation | Generate one SBOM from shipped artifact/lockfiles, pinned producer, attach to release. Keep locks, pinning and Dependabot now. | No ready-made dependency attestation on template-only tags. Retained: N19 supply-chain pinning; N21 immutable release tags |
| 4.5 — Exact-command subagent tool lists or residual risk | Needed now: record risk; During D4 removal | Remove wrappers; contract-checker remains read-only by instruction but Bash can mutate. State this residual risk; do not pretend generic tool lists enforce exact commands. | Remaining advisory checker has broad shell capability. Retained: N8/N15/N22 trusted result controls |
| 4.5 — Exclude *.md.jinja from eval hook | Not needed: already implemented at reviewed SHA; Keep regression coverage; repair fixture classification in P0 before D3 | Both hook and PR classifier currently exempt .md and .md.jinja too broadly on the judged-code side. Distinguish documentation from prompt fixtures and prove parity; never exempt memo-007 just by suffix. | No additional Markdown exemption; broad fixture gap remains explicit until repaired. Retained: N7/N17 |
| 4.5 — Forward slashes in healthy output | Needed now when guidance is edited; M2/S2 PR | Small wording edit, no dedicated PR/test. | None. Retained: N14 |
| 4.5 — Known mistakes seed/format | Not needed for an empty history; First real repeated mistake | Add one real concise lesson when observed; do not invent an example that every agent loads forever. Keep project ownership. | No seed format reminder until useful history exists. Retained: N25 Project boundary; N17 distrust |
| 4.5 — Align _skip_if_exists/update excludes and migration None | Needed now; Next Copier/docs edit | Keep semantic exceptions for template reference content explicit; test existing-file copy/update behavior, rather than blindly equating lists. Write None in truly empty migration notes. | None. Retained: N14/N25 |
| 4 exit — Full review and OpenSSF Scorecard comparison | When needed; Next release after meaningful security/platform changes | Record version, commit, live settings and unverified scope; compare score once then. No recurring score-only workflow or requirement that every Important stylistic finding disappear. | Score can lag actual controls; no result gate replaced by a score. Retained: N2/N19/N20/N21/N22 |

The earlier report treated A-20 as redundant with runtime tool approval; that is incorrect. Deploying code and approving a tool call are different trust boundaries. The smallest deploy gate is a protected environment with constrained credentials, at the first deployment. Likewise a live-eval threshold is meaningful only over actual stochastic trials; a skipped credentialed case is not evidence of model resistance.

## 8. Small simplification PRs and ADR text

Do not implement these during this review. D2/D3/M2/D4 touch guarded configuration and must use the existing platform approval process. Approximate net removals below include short ADR additions; reconcile against actual diff. P0’s security implementation is unquantified and is excluded from the structural saving rather than silently assumed free.

| PR | Scope / dependencies | Estimated net lines removed / file delta | Proof |
| --- | --- | --- | --- |
| P0 | Restore real prerequisites on the reviewed baseline; depends on none | -20 / +1 | Anonymous approval rejected; strict bool and confirmation tests pass without xfail; live settings audit clean; planted mixed PR fails; authorized guardrail change follows current platform-approved process. |
| P1 | One full verify CI job; scope local package feedback; depends on P0 | +300 / +0 | Every package and repo-control test runs once; failing/cancelled run cannot yield green verify; pins/credentials/timeout preserved; required names unchanged; profile before/after. |
| P2 | Remove spelling-based tool-tier hook; depends on P0 | +175 / -2 | Tierless module, model_construct, mutation and unregistered-spec bypass tests still fail as intended; valid read tool succeeds; no tier hook registration left. |
| P3 | Consolidate skills and remove command-wrapper agents; depends on P0 | +50 / -4 | Clause-by-clause mapping has no lost security item; nested Project tails byte-identical; original trigger scopes covered; verification still reports failures and skips. |
| P4 | One real owner team and concise accurate guidance; depends on none | +55 / +1 | Re-read membership/access; security/ADR/skill paths retain valid code owner; bot absent; twins/render pass; root commands actually exist. |
| P5 | Remove eval branch hook after trusted result enforcement; depends on P0, P1 | +455 / -3 | Mixed code+eval commit rejected; README-only change allowed; memo-007+eval change rejected; trusted workflow executes no PR code; required check cannot be bypassed; local committed-diff checker still runs. |

Net structural estimate: **1,015 lines removed**, files **223 → 216**, including six short ADRs; this is not a measured patch. Restore/security implementation costs must be added. P4 can be prepared independently but cannot weaken identity/review controls.

### P0 ADR text

> Decision: retain every listed non-negotiable. Manifests and expected-failure tests are not enforcement. Restore the already-reviewed authenticated-approval behavior, make its security tests unmarked and passing; enable push protection, bypass-free release tag rules, last-push approval and least-privilege non-owner agent identity; repair and require trusted pr rules. Risk accepted: none to these invariants. This review does not authorize removing one.

20 lines is ADR/documentation allowance only. Restoring missing wave-1 code and ci implementation adds unknown lines and runtime; excluded from simplification subtotal.

### P1 ADR text

> Decision: replace package fan-out, generated path filters and aggregator with an always-running full verify job under the unchanged required name. Preserve other required checks and trusted PR execution. Risk accepted: package-only PRs may take longer; reintroduce parallelism only if measured P95 exceeds three minutes for ten PRs. Full result coverage remains; local changed-package graph stays.

Net file change: delete path-filters.json, add ADR. Net lines include filter-only test/target removal; not the entire verify-scope test file.

### P2 ADR text

> Decision: validate final ToolSpec objects in the retained runtime walker, rather than also parsing Python spellings before every tool write. Risk accepted: tier mistakes appear at local test/CI time; tier docstrings become reviewed guidance. Preserve every tier/approval rule and contract-checker. The exact ToolSpec result invariant remains required.

Delete 3 dedicated files, add ADR. Do not prune shared lib/harness speculatively.

### P3 ADR text

> Decision: put area invariants in existing nested guidance and one tool-change checklist; authors invoke existing verification commands. Risk accepted: command execution no longer automatically receives a separate subagent context. Preserve read-only reporting, output distrust, all security clauses and new/existing/contract-only trigger coverage. Keep contract-checker until missing result controls exist.

4 skill files become 1 (-3); remove 2 wrappers; add ADR (+1). Estimate includes relocated text, not wholesale deletion of 133 skill lines.

### P4 ADR text

> Decision: use one human maintainer team while all nine current owner groups have identical effective membership and repository access. Risk accepted: ownership is not yet specialized. Split ownership at the first real reviewer separation. Keep non-owner bot identity, branch review and authenticated platform label. Shorten examples without removing invariant statements or Project content.

Recheck P0 controls before merge. No replacement of platform-approved with a self-authored ADR.

### P5 ADR text

> Decision: enforce eval/code separation on the final PR diff in the trusted required check. Risk accepted: a dirty or untracked mixed worktree can exist temporarily, and feedback arrives when changes are committed/checked rather than at the keystroke. Preserve separation for the submitted PR, fixture content, no-secret rules and eval immutability. Do not remove this hook before the result control is demonstrated live.

Delete 4 dedicated files and registrations, add ADR; do not delete pr_rules tests or shared shell parser.

## 9. Fresh verification of every Delete and Merge

Verifier `/root/verify_simplifications` started with no parent history, read the exact checkout and used only `/tmp` for counterexamples. It was given D1/D2/D3/D4/M1/M2/M3, including the conditional deletion candidate. No rejected proposal remains hidden in projected savings.

| Candidate | Attack / finding | Final disposition |
| --- | --- | --- |
| D1 delete protect-generated | Confirmed hand-written web/generated/custom.ts escapes contracts exporter while hook rejects it. | DROP recommendation; Keep entire hook/coverage. No D1 savings counted. |
| D2 delete tier hook | Module Input docstring requirement is hook-only; runtime walker validates objects and known bypasses. | Survives with preserved checklist/contract-checker; explicitly accept loss of automatic docstring check. |
| D3 delete eval hook | Committed code + untracked eval passes --local but hook rejects; current server check unavailable. | Keep now; conditional later deletion only with required trusted result check. Dirty-tree feedback delay accepted, not claimed equivalent. |
| D4 wrapper deletion | Wrappers contain read-only/reporting/injection handling, not merely command names. | Survives only with those clauses preserved in root verification guidance. |
| M1 CI merge | Filter-specific tests are mixed with scope tests; skipped/failing jobs must not yield green. | Survives full always-run gate, unchanged names, fail/cancel behavior, pin/credential/timeouts; retain non-filter tests. |
| M2 skill merge | Add-only description would lose existing-tool hardening/contract-only trigger coverage. | Survives faithful clause relocation and broad tool-change trigger; no security-item deletion. |
| M3 team merge | Different effective membership/access would broaden who can approve sensitive paths. | Survives only with fresh equivalence check; observed nine identical member lists. Keep platform allowlist and bot separation. |

No tests/control deletion was justified merely by its size or by a previous conformance finding being called a Nit. The wave-1 controls named in the brief remain non-negotiable even where this checkout/platform currently lacks them.

## Appendix: complete cost inventory

The JSON contains all **223 tracked files**, their physical lines, family verdict, context mode, concepts, guards, other-layer pointers and measured/unknown runtime; all **107 permission entries**; all Make targets; the literal Copier question/exclusion source. Below is the 128-file control/document inventory plus identity documentation; remaining tracked app/contract/eval assets are Keep under K14, or K9 for locks/config, with exact individual counts in JSON. Broad families overlap semantically; per-file inventory assigns each file once. A file’s control family is not permission to delete the whole file. M1/S1 explicitly affect only filter/scope portions of verify.py and its tests.

| File | Lines | Family / verdict | Context / runtime attribution |
| --- | --- | --- | --- |
| .claude/README.md | 5 | K13 / Keep | On demand; 0 direct (documentation/config/fixture) |
| .claude/README.md.jinja | 5 | K10 / Keep | On demand; 0 direct (documentation/config/fixture) |
| .claude/agents/contract-checker.md | 22 | K13 / Keep | Description candidate every session; full file on demand; 0 direct (documentation/config/fixture) |
| .claude/agents/eval-runner.md | 18 | D4 / Delete | Description candidate every session; full file on demand; 0 direct (documentation/config/fixture) |
| .claude/agents/verifier.md | 20 | D4 / Delete | Description candidate every session; full file on demand; 0 direct (documentation/config/fixture) |
| .claude/hooks/format-changed-file.mjs | 62 | K4 / Keep | On demand; ui replay 0.106s/1 calls; tool replay 0.632s/7 calls |
| .claude/hooks/git-guard.mjs | 351 | K3 / Keep | On demand; ui replay 0.713s/9 calls; tool replay 0.894s/11 calls |
| .claude/hooks/lib.mjs | 754 | K5 / Keep | On demand; Shared parser included in hook costs |
| .claude/hooks/no-secrets.mjs | 302 | K2 / Keep | On demand; ui replay 0.893s/10 calls; tool replay 1.583s/18 calls |
| .claude/hooks/protect-evals-on-fix.mjs | 105 | D3 / Defer | On demand; ui replay 10.830s/19 calls; tool replay 23.538s/29 calls |
| .claude/hooks/protect-generated.mjs | 164 | K1 / Keep | On demand; ui replay 10.302s/19 calls; tool replay 16.590s/29 calls |
| .claude/hooks/tests/fixtures/format-changed-file.json | 9 | K4 / Keep | On demand; 0 direct (documentation/config/fixture) |
| .claude/hooks/tests/fixtures/git-guard.json | 16 | K3 / Keep | On demand; 0 direct (documentation/config/fixture) |
| .claude/hooks/tests/fixtures/no-secrets.json | 24 | K2 / Keep | On demand; 0 direct (documentation/config/fixture) |
| .claude/hooks/tests/fixtures/protect-evals-on-fix.json | 21 | D3 / Defer | On demand; 0 direct (documentation/config/fixture) |
| .claude/hooks/tests/fixtures/protect-generated.json | 41 | K1 / Keep | On demand; 0 direct (documentation/config/fixture) |
| .claude/hooks/tests/fixtures/tool-risk-tier.json | 23 | D2 / Delete | On demand; 0 direct (documentation/config/fixture) |
| .claude/hooks/tests/format-changed-file.test.mjs | 3 | K4 / Keep | On demand; Included in suite/command, not isolated |
| .claude/hooks/tests/git-guard.test.mjs | 3 | K3 / Keep | On demand; Included in suite/command, not isolated |
| .claude/hooks/tests/harness.mjs | 288 | K5 / Keep | On demand; Included in suite/command, not isolated |
| .claude/hooks/tests/no-secrets.test.mjs | 3 | K2 / Keep | On demand; Included in suite/command, not isolated |
| .claude/hooks/tests/protect-evals-on-fix.test.mjs | 3 | D3 / Defer | On demand; Included in suite/command, not isolated |
| .claude/hooks/tests/protect-generated.test.mjs | 3 | K1 / Keep | On demand; Included in suite/command, not isolated |
| .claude/hooks/tests/settings.test.mjs | 66 | K5 / Keep | On demand; Included in suite/command, not isolated |
| .claude/hooks/tests/tool-risk-tier.test.mjs | 3 | D2 / Delete | On demand; Included in suite/command, not isolated |
| .claude/hooks/tool-risk-tier.mjs | 149 | D2 / Delete | On demand; ui replay 6.164s/19 calls; tool replay 8.139s/29 calls |
| .claude/settings.json | 177 | K15 / Keep | Parsed every session; ~1372 token-equivalent if serialized, prompt injection unproven; 0 direct (documentation/config/fixture) |
| .claude/skills/python-agent-service/SKILL.md | 31 | M2 / Merge | Description candidate every session; full file on demand; 0 direct (documentation/config/fixture) |
| .claude/skills/react-agent-ui/SKILL.md | 27 | M2 / Merge | Description candidate every session; full file on demand; 0 direct (documentation/config/fixture) |
| .claude/skills/secure-tool/SKILL.md | 34 | M2 / Merge | Description candidate every session; full file on demand; 0 direct (documentation/config/fixture) |
| .claude/skills/tool-contract/SKILL.md | 41 | M2 / Merge | Description candidate every session; full file on demand; 0 direct (documentation/config/fixture) |
| .gitattributes | 6 | K16 / Keep | On demand; Included in suite/command, not isolated |
| .githooks/README.md | 5 | K7 / Keep | On demand; 0 direct (documentation/config/fixture) |
| .githooks/README.md.jinja | 5 | K7 / Keep | On demand; 0 direct (documentation/config/fixture) |
| .githooks/pre-commit | 5 | K3 / Keep | On demand; Included in suite/command, not isolated |
| .githooks/pre-push | 8 | K3 / Keep | On demand; Included in suite/command, not isolated |
| .github/AREA.md | 8 | K13 / Keep | On demand; 0 direct (documentation/config/fixture) |
| .github/AREA.md.jinja | 8 | K10 / Keep | On demand; 0 direct (documentation/config/fixture) |
| .github/CODEOWNERS | 32 | M3 / Merge | On demand; Included in suite/command, not isolated |
| .github/CODEOWNERS.jinja | 32 | M3 / Merge | On demand; 0 direct (documentation/config/fixture) |
| .github/dependabot.yml | 39 | K9 / Keep | On demand; 0 direct (documentation/config/fixture) |
| .github/path-filters.json | 111 | M1 / Merge | On demand; 0 direct (documentation/config/fixture) |
| .github/platform-owners | 10 | K6 / Keep | On demand; Included in suite/command, not isolated |
| .github/settings/pull-request-reviews.json | 6 | K8 / Keep | On demand; 0 direct (documentation/config/fixture) |
| .github/settings/required-checks.json | 3 | K8 / Keep | On demand; 0 direct (documentation/config/fixture) |
| .github/settings/security-and-analysis.json | 6 | K8 / Keep | On demand; 0 direct (documentation/config/fixture) |
| .github/settings/tag-ruleset.json | 8 | K8 / Keep | On demand; 0 direct (documentation/config/fixture) |
| .github/settings/validity-checks.json | 5 | K8 / Keep | On demand; 0 direct (documentation/config/fixture) |
| .github/template_check.py | 159 | K10 / Keep | On demand; Included in suite/command, not isolated |
| .github/workflows/ci.yml | 179 | M1 / Merge | On demand; 0 direct (documentation/config/fixture) |
| .github/workflows/pr-rules.yml | 80 | K6 / Keep | On demand; 0 direct (documentation/config/fixture) |
| .github/workflows/secrets.yml | 57 | K7 / Keep | On demand; 0 direct (documentation/config/fixture) |
| .github/workflows/template.yml | 84 | K10 / Keep | On demand; 0 direct (documentation/config/fixture) |
| .github/zizmor.yml | 9 | K9 / Keep | On demand; 0 direct (documentation/config/fixture) |
| .gitignore | 43 | K2 / Keep | On demand; Included in suite/command, not isolated |
| .gitleaks.toml | 58 | K2 / Keep | On demand; 0 direct (documentation/config/fixture) |
| CHANGELOG.md | 134 | K12 / Keep | On demand; 0 direct (documentation/config/fixture) |
| CLAUDE.md | 56 | S2 / Simplify | Root prompt candidate every session (~831 tokens); 0 direct (documentation/config/fixture) |
| Makefile | 63 | K11 / Simplify | On demand; Included in suite/command, not isolated |
| README.md | 12 | S2 / Simplify | On demand; 0 direct (documentation/config/fixture) |
| SECURITY.md | 37 | K8 / Keep | On demand; 0 direct (documentation/config/fixture) |
| agent-api/CLAUDE.md | 37 | S2 / Simplify | Nested guidance when area is entered; 0 direct (documentation/config/fixture) |
| agent-api/README.md | 5 | K13 / Keep | On demand; 0 direct (documentation/config/fixture) |
| agent-api/README.md.jinja | 5 | K10 / Keep | On demand; 0 direct (documentation/config/fixture) |
| biome.json | 14 | K16 / Keep | On demand; 0 direct (documentation/config/fixture) |
| contracts/README.md | 19 | K13 / Keep | On demand; 0 direct (documentation/config/fixture) |
| contracts/README.md.jinja | 19 | K10 / Keep | On demand; 0 direct (documentation/config/fixture) |
| copier.yml | 106 | K10 / Keep | On demand; 0 direct (documentation/config/fixture) |
| docs/README.md | 5 | K13 / Keep | On demand; 0 direct (documentation/config/fixture) |
| docs/README.md.jinja | 5 | K10 / Keep | On demand; 0 direct (documentation/config/fixture) |
| docs/adr/0001-monorepo.md | 72 | K12 / Keep | On demand; 0 direct (documentation/config/fixture) |
| docs/adr/0002-uv-for-python.md | 69 | K12 / Keep | On demand; 0 direct (documentation/config/fixture) |
| docs/adr/0003-pnpm-for-typescript.md | 72 | K12 / Keep | On demand; 0 direct (documentation/config/fixture) |
| docs/adr/0004-pydantic-single-schema-source.md | 95 | K12 / Keep | On demand; 0 direct (documentation/config/fixture) |
| docs/adr/0005-synthetic-data-only.md | 83 | K12 / Keep | On demand; 0 direct (documentation/config/fixture) |
| docs/adr/0006-copier-template-engine.md | 79 | K12 / Keep | On demand; 0 direct (documentation/config/fixture) |
| docs/adr/0007-typescript-generator.md | 83 | K12 / Keep | On demand; 0 direct (documentation/config/fixture) |
| docs/adr/0008-synthetic-tenants-and-secret-scanning.md | 92 | K12 / Keep | On demand; 0 direct (documentation/config/fixture) |
| docs/adr/README.md | 5 | K12 / Keep | On demand; 0 direct (documentation/config/fixture) |
| docs/adr/README.md.jinja | 5 | K10 / Keep | On demand; 0 direct (documentation/config/fixture) |
| docs/agent-identity.md | 71 | K8 / Keep | On demand; 0 direct (documentation/config/fixture) |
| evals/README.md | 5 | K13 / Keep | On demand; 0 direct (documentation/config/fixture) |
| evals/README.md.jinja | 5 | K10 / Keep | On demand; 0 direct (documentation/config/fixture) |
| evals/cases/README.md | 5 | K13 / Keep | On demand; 0 direct (documentation/config/fixture) |
| evals/cases/README.md.jinja | 5 | K10 / Keep | On demand; 0 direct (documentation/config/fixture) |
| evals/cases/reference/README.md | 6 | K13 / Keep | On demand; 0 direct (documentation/config/fixture) |
| evals/reference/README.md | 5 | K13 / Keep | On demand; 0 direct (documentation/config/fixture) |
| intent/README.md | 5 | K13 / Keep | On demand; 0 direct (documentation/config/fixture) |
| intent/README.md.jinja | 5 | K10 / Keep | On demand; 0 direct (documentation/config/fixture) |
| lessons/README.md | 5 | K13 / Keep | On demand; 0 direct (documentation/config/fixture) |
| lessons/README.md.jinja | 5 | K10 / Keep | On demand; 0 direct (documentation/config/fixture) |
| ops/README.md | 5 | K13 / Keep | On demand; 0 direct (documentation/config/fixture) |
| ops/README.md.jinja | 5 | K10 / Keep | On demand; 0 direct (documentation/config/fixture) |
| package.json | 18 | K9 / Keep | On demand; 0 direct (documentation/config/fixture) |
| pnpm-workspace.yaml | 6 | K9 / Keep | On demand; 0 direct (documentation/config/fixture) |
| pyproject.toml | 58 | K9 / Keep | On demand; 0 direct (documentation/config/fixture) |
| scripts/README.md | 5 | K13 / Keep | On demand; 0 direct (documentation/config/fixture) |
| scripts/README.md.jinja | 5 | K10 / Keep | On demand; 0 direct (documentation/config/fixture) |
| scripts/check_repo_settings.py | 360 | K8 / Keep | On demand; Included in suite/command, not isolated |
| scripts/pr_rules.py | 458 | K6 / Keep | On demand; Included in suite/command, not isolated |
| scripts/secrets.py | 251 | K7 / Keep | On demand; Included in suite/command, not isolated |
| scripts/tests/fixtures/agent-guardrails/cases.json | 149 | K3 / Keep | On demand; 0 direct (documentation/config/fixture) |
| scripts/tests/fixtures/data-policy/cases.json | 33 | K2 / Keep | On demand; 0 direct (documentation/config/fixture) |
| scripts/tests/fixtures/pr-rules/cases.json | 180 | K6 / Keep | On demand; 0 direct (documentation/config/fixture) |
| scripts/tests/fixtures/repo-settings/hardened.json | 67 | K8 / Keep | On demand; 0 direct (documentation/config/fixture) |
| scripts/tests/fixtures/repo-settings/today.json | 43 | K8 / Keep | On demand; 0 direct (documentation/config/fixture) |
| scripts/tests/test_agent_api_network.py | 115 | K13 / Keep | On demand; 17.51s summed pytest phases in profiled run |
| scripts/tests/test_agent_guardrails.py | 336 | K3 / Keep | On demand; 51.73s summed pytest phases in profiled run |
| scripts/tests/test_data_policy.py | 243 | K2 / Keep | On demand; 28.80s summed pytest phases in profiled run |
| scripts/tests/test_evals_guardrail.py | 327 | D3 / Defer | On demand; 45.43s summed pytest phases in profiled run |
| scripts/tests/test_hook_suite.py | 53 | K5 / Keep | On demand; 21.73s summed pytest phases in profiled run |
| scripts/tests/test_make_ci.py | 330 | K11 / Simplify | On demand; 1.31s summed pytest phases in profiled run |
| scripts/tests/test_pr_rules.py | 471 | K6 / Keep | On demand; 90.99s summed pytest phases in profiled run |
| scripts/tests/test_repo_security_settings.py | 647 | K8 / Keep | On demand; 0.78s summed pytest phases in profiled run |
| scripts/tests/test_secrets_prepush.py | 168 | K7 / Keep | On demand; 0.11s summed pytest phases in profiled run |
| scripts/tests/test_template_mechanics.py | 528 | K10 / Keep | On demand; 23.71s summed pytest phases in profiled run |
| scripts/tests/test_verify_scope.py | 98 | K11 / Simplify | On demand; Included in suite/command, not isolated |
| scripts/tests/test_workflow_hardening.py | 218 | K9 / Keep | On demand; 4.43s summed pytest phases in profiled run |
| scripts/verify.py | 342 | K11 / Simplify | On demand; Included in suite/command, not isolated |
| specs/README.md | 5 | K13 / Keep | On demand; 0 direct (documentation/config/fixture) |
| specs/README.md.jinja | 5 | K10 / Keep | On demand; 0 direct (documentation/config/fixture) |
| tools/README.md | 5 | K13 / Keep | On demand; 0 direct (documentation/config/fixture) |
| tools/README.md.jinja | 5 | K10 / Keep | On demand; 0 direct (documentation/config/fixture) |
| tools/src/shipyard_tools/reference/fixtures/README.md | 2 | K13 / Keep | On demand; 0 direct (documentation/config/fixture) |
| tsconfig.base.json | 15 | K16 / Keep | On demand; 0 direct (documentation/config/fixture) |
| web/CLAUDE.md | 28 | S2 / Simplify | Nested guidance when area is entered; 0 direct (documentation/config/fixture) |
| web/README.md | 5 | K13 / Keep | On demand; 0 direct (documentation/config/fixture) |
| web/README.md.jinja | 5 | K10 / Keep | On demand; 0 direct (documentation/config/fixture) |
| {{ _copier_conf.answers_file }}.jinja | 2 | K10 / Keep | On demand; 0 direct (documentation/config/fixture) |

### Every Make target

| Target | Physical recipe/target lines | Verdict / cost |
| --- | --- | --- |
| help | 19 | Keep; help/filters have no CI contribution |
| setup | 4 | Keep; Called only when explicitly selected; see baseline and test profile |
| verify | 2 | Keep; Called only when explicitly selected; see baseline and test profile |
| verify-fast | 2 | Keep; Called only when explicitly selected; see baseline and test profile |
| test | 3 | Keep; Called only when explicitly selected; see baseline and test profile |
| contracts | 2 | Keep; Called only when explicitly selected; see baseline and test profile |
| evals | 2 | Keep; Called only when explicitly selected; see baseline and test profile |
| secrets | 2 | Keep; Called only when explicitly selected; see baseline and test profile |
| filters | 2 | Merge into full CI design; help/filters have no CI contribution |
| pr-rules | 2 | Keep; Called only when explicitly selected; see baseline and test profile |

`make ci` is absent, not an unlisted target. The proposed target is a small sequential wrapper over existing commands; it must not turn the privileged PR check into execution of PR-head code.

### Every CI job/check

| Workflow / job | Current lines in job block | Measured job elapsed | Verdict / guards |
| --- | --- | --- | --- |
| .github/workflows/ci.yml / changes | 22 | 5s | Merge into full verify job; N15; package tests and repo-control checks |
| .github/workflows/ci.yml / verify (contracts) | 18 | 63s | Merge into full verify job; N15; package tests and repo-control checks |
| .github/workflows/ci.yml / verify (contracts/ts) | 16 | 59s | Merge into full verify job; N15; package tests and repo-control checks |
| .github/workflows/ci.yml / verify (tools) | 16 | 66s | Merge into full verify job; N15; package tests and repo-control checks |
| .github/workflows/ci.yml / verify (agent-api) | 16 | 71s | Merge into full verify job; N15; package tests and repo-control checks |
| .github/workflows/ci.yml / verify (web) | 20 | 50s | Merge into full verify job; N15; package tests and repo-control checks |
| .github/workflows/ci.yml / verify | 28 | 3s | Merge into full verify job; N15; package tests and repo-control checks |
| .github/workflows/ci.yml / evals | 13 | 28s | Keep; N17 |
| .github/workflows/pr-rules.yml / pr rules | 49 | Not measured / pr rules startup failure | Keep; N7/N8/N9 |
| .github/workflows/secrets.yml / secret scan | 32 | Not measured / pr rules startup failure | Keep; N10/N11/N20 |
| .github/workflows/template.yml / template self-test | 57 | Not measured / pr rules startup failure | Keep; N25 |

Lines include comments between job blocks and are not a separate line-saving estimate. Required result names are verify, evals, secret scan, pr rules, template self-test; the seven ci.yml routing/package/gate jobs merge into one full verify, while other four checks remain.

### Copier questions and exclusions

Keep both questions (`project_name`, `github_org`), the 18 real/Jinja twins, answers file and three ownership modes. Exclusions: Copier defaults (copier.yml/yaml, backup/bytecode/cache/VCS/OS files); template-only CHANGELOG/LICENSE/SECURITY, security-settings fixture tests, template workflow/checker; update-only domain contracts, CODEOWNERS/platform owners, env example, locks, intent/spec/lesson/ops/eval cases, with explicit README/reference exceptions. Copy skip-if-exists covers domain contracts, owner files, env example and locks. Exact wildcard/exclusion entries and conditional source are retained verbatim in JSON. Do not blindly equalize lists: reference cases/readmes have different ownership semantics; prove copy/update outcomes.

### Permission/settings cost

All 9 allows, 2 asks and 96 denies remain Keep. Allows cover existing verification/test commands; asks cover .claude and ADR edits; denies cover sensitive paths/data and Bash/PowerShell secret/credential/hook-bypass/main-push/merge/approve routes. JSON enumerates every expression, so mixed casing, flags and language duplicates remain reviewable. They cost zero direct make-ci time but are parsed every Claude session; regression fixtures/hook tests impose indirect suite cost. Early secret prevention is materially different from post-push scanning. No claim is made that these string patterns are a complete sandbox.

## Evidence and limits

Primary sources: local exact-SHA files and live read-only [PR history](https://github.com/harbouryard/shipyard/pulls), [exact-SHA CI run](https://github.com/harbouryard/shipyard/actions/runs/48791376543), [trusted PR workflow](https://github.com/harbouryard/shipyard/blob/79a047a0eb9e20d6f60e5aefbc792c3d7bdaec0c/.github/workflows/pr-rules.yml), plus user-supplied wave plan. Team/protection API endpoints and failure observations are recorded above. The old report is not a source for fresh empirical claims.
- No source, settings, workflows or GitHub controls changed.
- Two real-human identities cannot be established from account membership.
- No native fresh Claude run; prompt/deny observations are manual replay/static only.
- Friction tasks did not complete project tests owing to toolchain mismatch; no live provider credentials or production deploy used.
- Per-file CI runtime cannot be measured where controls share a process; allocated suite totals are labeled, not added twice.
- Always-loaded context is a static repository candidate estimate; actual host context differs and host-wide skill catalog is excluded.
- After performance is unmeasured; do not promise the previous report speedup.
- Live PR startup_failure cause not diagnosed.
- User supplied exact waves 3/4 in chat; prior report reconstruction is superseded.

Only the two requested review reports were written in the original checkout. Experiments and logs are in throwaway worktrees/temp files; no commit, push, workflow/configuration or server mutation was performed. Worktree registrations are Git bookkeeping, not source changes.
