# Security policy

## Reporting a vulnerability

Report privately through GitHub:
[Report a vulnerability](https://github.com/harbouryard/shipyard/security/advisories/new)
(the repository's **Security** tab, then **Report a vulnerability**).

Do not open a public issue, discussion or pull request for a vulnerability,
and do not include real credentials or real customer data in a report: use
invented values, as the repository does (ADR 0005).

Please include what you found, how to reproduce it, the affected version or
commit, and the impact you expect.

## Scope

In scope: this template and everything it renders, including the agent
service's approval gate, the tools, the Claude Code hooks and settings under
`.claude/`, the CI workflows and the secret scanning setup.

Out of scope: projects generated from the template (report to their owners),
and vulnerabilities in third-party dependencies that are already public
(report them upstream).

## Supported versions

Only the latest release tag (`v*`) receives fixes.

## Response times

- Acknowledgement: within 3 business days.
- Triage and a severity assessment: within 10 business days.
- A fix, or a plan with a date: within 90 days of the report.

We will tell you when the fix is released and credit you in the advisory,
unless you ask us not to.
