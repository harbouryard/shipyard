# scripts/

- **Owner:** @harbouryard/maintainers
- **Purpose:** Repository-wide developer tooling behind the Makefile, such as `verify.py`, the gate that `make verify` runs locally and in CI.
- **Must never happen:** CI checks something that `make verify` does not, or the reverse; the workflow only installs tools and calls the target.
