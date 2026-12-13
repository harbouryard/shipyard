# .github/

- **Owner:** @harbouryard/maintainers
- **Purpose:** CI workflows and CODEOWNERS. The workflows only install tools and call Makefile targets.
- **Must never happen:** A required check in `settings/required-checks.json` (`verify`, `evals`, `secret scan`, `pr rules`) is removed, renamed or made optional, or a workflow runs a check that `make ci` does not. Every required check runs a part of `make ci` (`make ci CHECK=...`). The template repository also requires `template self-test` (`settings/template-required-checks.json`, which projects do not get); it runs all of `make ci` in a fresh render.

This file is not called README.md because GitHub shows `.github/README.md` in
place of the repository's root README.
