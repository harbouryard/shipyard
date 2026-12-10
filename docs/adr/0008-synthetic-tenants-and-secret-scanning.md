# 0008. Synthetic tenants only, secrets by name only, every commit scanned twice

- Status: Proposed
- Date: 2026-12-10

## Context

ADR 0005 keeps real data out of development and CI. Two gaps remain.

First, the agent acts on customer **tenants** through tools (`tools/`), so the
most tempting shortcut is to point a development run or a test at a real tenant,
or to pull a tenant export "just to reproduce a bug". An export is real
customer data, whatever it is called and however it is masked.

Second, nothing stopped a secret value from being committed. The Claude Code
`no-secrets` hook guards only the assistant's own tool calls; a person, an IDE
or any other tool could still commit a key, an `.env` file or an export.

## Decision

1. **Development and CI use synthetic tenants only.** Test tenants are built by
   the scripts under `evals/cases/` from invented records, with addresses on
   reserved test domains (`example.test`). Credentials for a real tenant are
   never configured in a development environment or in CI, and a tenant
   export never enters a working copy that is under git.
2. **Configuration is referenced by name, never by value.** `.env.example` lists
   every environment variable the code reads, with empty values. Real values
   live in the secret manager and reach a process as environment variables.
   `.gitignore` excludes every other env file, tenant exports, dumps and
   backups.
3. **Every commit is scanned for secrets twice**, by the same pinned gitleaks
   with the same `.gitleaks.toml`, through `scripts/secrets.py`:
   - **before it exists**: a pre-commit hook (`.githooks/pre-commit`, installed
     by `make setup`) scans the staged change and refuses the commit;
   - **after it is pushed**: the `secret scan` CI job scans every new commit on
     every branch and pull request, and is a required check on `main`.

   `.gitleaks.toml` extends the gitleaks default rules and adds a rule that
   mirrors ADR 0005: an email address outside the reserved test domains in a
   data folder is a finding. Allowlist entries are narrow, commented and
   reviewed by the owner in `.github/CODEOWNERS`.

## How the two scans cover each other

| | Pre-commit hook | CI job |
|---|---|---|
| Runs | before the commit exists, on the staged diff | after push, on every commit in the range |
| Stops a leak before it leaves the machine | yes | no: a finding means the secret is already on GitHub and must be rotated |
| Can be skipped | yes: `--no-verify`, hook not installed, a client that ignores hooks, the GitHub web editor | no: it runs on GitHub for every push and PR, and the merge needs it |
| Sees a secret added and removed in later commits | only the commit being made | yes, every commit in the range, not just the final tree |

The hook gives the cheap, early rejection that prevents most leaks from ever
being pushed; CI is the backstop that cannot be bypassed from a laptop. Both
use one binary and one config, so they never disagree about what a secret is.

## Strongest rejected alternative

**CI-only scanning.** It is simpler (no hook to install) and cannot be skipped.
It was rejected because it only reports a leak after the secret is on GitHub,
in the pull request, the Actions log context and every clone and fork made
since. At that point the only remedy is rotation. The hook turns most of those
incidents into a rejected local commit.

## Consequences

Positive:

- A committed key, private key or credential URL is rejected at commit time on
  any machine that ran `make setup`, and at push time everywhere.
- `.env.example` documents the configuration surface without any values.
- Tenant exports and dumps cannot be added by accident with `git add -A`.

Negative:

- `make setup` downloads a pinned gitleaks binary (checksum-verified) the first
  time; upgrading it means updating the version and checksums in
  `scripts/secrets.py`.
- Pattern and entropy scanning has residual gaps. A secret gets past both
  layers only if someone skips the hook **and** the value evades the rules
  (a format no rule knows, low entropy, split across lines or encoded), or an
  allowlist entry or `gitleaks:allow` comment gets through review, or a change
  is merged without the required check. Review, CODEOWNERS on `.gitleaks.toml`
  and branch protection are the controls for those.
- Any CI finding means the secret is treated as leaked and rotated, even if
  the branch is deleted.

## Applicability

Holds for every project made from this template. A project that needs real
tenant data for evaluation follows the governed-environment exception in ADR
0005; that environment is never a development checkout or CI, and this ADR's
scans still run on its code.
