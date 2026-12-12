# .githooks/

- **Owner:** @harbouryard/maintainers
- **Purpose:** Git hooks that `make setup` installs (`core.hooksPath=.githooks`). The pre-commit hook scans the staged change for secrets with the same pinned gitleaks and config as CI (ADR 0008). The pre-push hook refuses a push that would update or delete the default branch, then scans every commit being pushed, so commits that skipped pre-commit are caught before they leave the machine.
- **Must never happen:** A hook is removed, weakened or skipped with `--no-verify` to get a commit or push through.
