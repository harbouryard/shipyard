# .github/

- **Owner:** @harbouryard/maintainers
- **Purpose:** CI workflows, CODEOWNERS and the generated CI path filters. The workflows only install tools and call Makefile targets.
- **Must never happen:** A required check (`verify`, `evals`, `secret scan`, `template self-test`, `pr rules`) is removed, renamed or made optional, or a workflow runs a check that `make ci` does not. Every required check runs a part of `make ci` (`make ci CHECK=...`); the template-only self-test runs all of it in a fresh render.

This file is not called README.md because GitHub shows `.github/README.md` in
place of the repository's root README.
