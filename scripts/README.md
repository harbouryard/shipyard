# scripts/

- **Owner:** @harbouryard/maintainers
- **Purpose:** Repository-wide developer tooling behind the Makefile, such as `verify.py`, `secrets.py` and `pr_rules.py`, the checks that `make ci` runs locally and, one part per job, in CI.
- **Must never happen:** CI checks something that `make ci` does not, or the reverse; a workflow only installs tools and calls `make ci`.
