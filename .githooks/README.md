# .githooks/

- **Owner:** @harbouryard/security
- **Purpose:** Git hooks that `make setup` installs (`core.hooksPath=.githooks`). The pre-commit hook scans the staged change for secrets with the same pinned gitleaks and config as CI (ADR 0008).
- **Must never happen:** A hook is removed, weakened or skipped with `--no-verify` to get a commit through.
