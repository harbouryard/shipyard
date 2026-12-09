# One front door for both workspaces (ADR 0001). Recipes are plain commands so
# they run the same under sh and cmd.exe.
#
# Prerequisites: make, uv >= 0.12, and pnpm >= 9.7 on any Node that can run it.
# uv installs the Python in .python-version; pnpm switches itself to the
# version in package.json "packageManager" and downloads the Node in
# "devEngines.runtime".

.DEFAULT_GOAL := help
.PHONY: help setup verify verify-fast test

help:
	@echo "make setup        install locked Python and TypeScript dependencies"
	@echo "make verify-fast  lockfile, version, lint, format and type checks"
	@echo "make test         Python and TypeScript tests"
	@echo "make verify       verify-fast + test"

setup:
	uv sync --locked --all-packages
	pnpm install --frozen-lockfile

verify-fast:
	uv lock --check
	uv run --locked ruff check
	uv run --locked ruff format --check
	uv run --locked mypy
	pnpm run check:pnpm
	pnpm -r typecheck

test:
	uv run --locked pytest
	pnpm -r test

verify: verify-fast test
