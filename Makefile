# One front door for both workspaces (ADR 0001). Recipes are plain commands so
# they run the same under sh and cmd.exe. CI calls `make verify`, nothing else,
# so a green local run means a green CI run.
#
# Prerequisites: make, uv at the exact [tool.uv] required-version in
# pyproject.toml (`uv self update <version>`), and pnpm >= 9.7 on any Node
# that can run it.
# uv installs the Python in .python-version; pnpm switches itself to the
# version in package.json "packageManager" and downloads the Node in
# "devEngines.runtime".

.DEFAULT_GOAL := help
.PHONY: help setup verify verify-fast test contracts evals filters secrets pr-rules

help:
	@echo "make setup        install locked Python and TypeScript dependencies, and the"
	@echo "                  pre-commit secret scan (git core.hooksPath=.githooks)"
	@echo "make verify       preflight, format check, lint, type check, unit tests,"
	@echo "                  contracts drift; stops at the first failing stage"
	@echo "                  PACKAGE=web limits it to one package (CI runs one job each)"
	@echo "make verify-fast  the same stages for packages changed since main"
	@echo "                  (plus their dependents); set VERIFY_BASE to change the base"
	@echo "make test         Python and TypeScript tests only"
	@echo "make contracts    regenerate contracts/generated/ (JSON Schema and TypeScript)"
	@echo "                  from the Pydantic models; never edit generated/ by hand"
	@echo "make evals        run the eval cases under evals/ and print each verdict"
	@echo "make secrets      scan commits since main and staged changes for secrets"
	@echo "                  (pinned gitleaks); RANGE=a..b scans that range, as CI does"
	@echo "make filters      regenerate .github/path-filters.json (CI path filters)"
	@echo "                  from the package graph in scripts/verify.py"
	@echo "make pr-rules     what this branch changes at once, against main: evals with"
	@echo "                  judged code, .claude settings, hooks, accepted ADRs"
	@echo "                  (the CI pr rules check, without labels; BASE=ref sets the base)"

setup:
	uv sync --locked --all-packages
	pnpm install --frozen-lockfile
	uv run --locked python scripts/secrets.py --install-hook

verify:
	uv run --locked python scripts/verify.py$(if $(PACKAGE), --package $(PACKAGE))

verify-fast:
	uv run --locked python scripts/verify.py --changed

test:
	uv run --locked pytest
	pnpm -r test

contracts:
	uv run --locked python -m shipyard_contracts.export --write

evals:
	uv run --locked pytest evals -s -q

secrets:
	uv run --locked python scripts/secrets.py$(if $(RANGE), --range $(RANGE))

filters:
	uv run --locked python scripts/verify.py --write-filters

pr-rules:
	uv run --locked python scripts/pr_rules.py --local$(if $(BASE), --base $(BASE))
