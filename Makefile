# One front door for both workspaces (ADR 0001). Recipes are plain commands so
# they run the same under sh and cmd.exe. `make ci` runs every check CI
# requires, and every CI workflow starts its checks through it (each job runs
# one part with CHECK=), so a green `make ci` here means a green CI.
#
# Prerequisites: make, uv at the exact [tool.uv] required-version in
# pyproject.toml (`uv self update <version>`), and pnpm >= 9.7 on any Node
# that can run it.
# uv installs the Python in .python-version; pnpm switches itself to the
# version in package.json "packageManager" and downloads the Node in
# "devEngines.runtime".

.DEFAULT_GOAL := help
.PHONY: help setup doctor ci verify verify-fast test contracts evals secrets pr-rules

help:
	@echo "make setup        install locked Python and TypeScript dependencies, and the"
	@echo "                  pre-commit secret scan (git core.hooksPath=.githooks)"
	@echo "make doctor       what setup is left, in four states: dependencies, CI,"
	@echo "                  automation, production; AGENT_LOGIN=<bot> also checks the bot"
	@echo "make ci           every check CI requires, in order: verify, evals,"
	@echo "                  secrets, pr-rules; stops at the first failure."
	@echo "                  CHECK=<one of them> runs one, as each CI job does"
	@echo "make verify       preflight, format check, lint, type check, unit tests,"
	@echo "                  contracts drift; stops at the first failing stage"
	@echo "                  PACKAGE=web limits it to one package; scripts/tests then"
	@echo "                  run only if files outside the packages changed (CI runs all)"
	@echo "make verify-fast  the same stages for packages changed since main"
	@echo "                  (plus their dependents); set VERIFY_BASE to change the base"
	@echo "make test         Python and TypeScript tests only"
	@echo "make contracts    regenerate contracts/generated/ (JSON Schema and TypeScript)"
	@echo "                  from the Pydantic models; never edit generated/ by hand"
	@echo "make evals        run the eval cases under evals/ and print each verdict"
	@echo "make secrets      scan commits since main and staged changes for secrets"
	@echo "                  (pinned gitleaks); RANGE=a..b scans that range, as CI does"
	@echo "make pr-rules     what this branch changes at once, against main: evals with"
	@echo "                  judged code, .claude settings, hooks, accepted ADRs"
	@echo "                  (the CI pr rules check, without labels; BASE=ref sets the base;"
	@echo "                  CI adds PR_HEAD, LABEL_EVENTS and PUSHED_AT)"

# The checks CI requires, in the order `make ci` runs them. Prerequisites run
# in order and make stops at the first that fails.
CI_CHECKS := verify evals secrets pr-rules
ifneq ($(CHECK),)
ifneq ($(filter-out $(CI_CHECKS),$(CHECK)),)
$(error CHECK=$(CHECK): use one of $(CI_CHECKS))
endif
endif

ci: $(or $(CHECK),$(CI_CHECKS))

setup:
	uv sync --locked --all-packages
	pnpm install --frozen-lockfile
	uv run --locked python scripts/secrets.py --install-hook

# Standard library and gh only, so --no-project: it runs before make setup.
doctor:
	uv run --no-project python scripts/doctor.py$(if $(AGENT_LOGIN), --agent-login $(AGENT_LOGIN))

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

# Standard library only, so --no-project: the CI job (pull_request_target)
# installs nothing. With LABEL_EVENTS it judges a PR as CI does; without, the
# local half that make verify also runs.
pr-rules:
	uv run --no-project python scripts/pr_rules.py$(if $(LABEL_EVENTS), --label-events $(LABEL_EVENTS) --pushed-at $(PUSHED_AT), --local)$(if $(BASE), --base $(BASE))$(if $(PR_HEAD), --head $(PR_HEAD))
