"""The single verification gate, run by `make verify` locally and in CI.

    python scripts/verify.py                 # every package
    python scripts/verify.py --changed       # changed packages and their dependents
    python scripts/verify.py --package web   # only these packages, no dependents

Stages run in a fixed order and stop at the first failure:

    0 preflight  1 format check  2 lint  3 type check  4 unit tests  5 contracts drift

Besides the packages, every run covers the repo-wide code that gates them all:
scripts/, evals/ and .github/*.py (format, lint, type check) and the agent
hooks in .claude/hooks (biome lint; their fixtures run with scripts/tests).

CI always runs every package (ADR 0010). PACKAGES is the dependency graph that
verify-fast walks locally. A local run of only some packages also skips the
repo-wide tests in scripts/tests when every changed file is inside a package;
CI still runs them.

Standard library only, so it runs before anything else is trusted and behaves
the same under sh and cmd.exe.
"""

import argparse
import os
import shlex
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Package:
    path: str  # repo-relative, forward slashes
    kind: str  # "py" or "ts"
    name: str  # distribution or pnpm package name
    dependents: tuple[str, ...] = ()  # paths of packages that import this one


PACKAGES = (
    Package("contracts/ts", "ts", "@shipyard/contracts", ("web",)),
    Package("web", "ts", "@shipyard/web"),
    # contracts/ts imports the TypeScript that the Python package generates.
    Package(
        "contracts", "py", "shipyard-contracts", ("contracts/ts", "tools", "agent-api")
    ),
    Package("tools", "py", "shipyard-tools", ("agent-api",)),
    Package("agent-api", "py", "shipyard-agent-api"),
)
BY_PATH = {p.path: p for p in PACKAGES}

# A change to any of these can affect every package.
GLOBAL_FILES = {
    ".github/dependabot.yml",
    ".github/zizmor.yml",
    ".python-version",
    "Makefile",
    "biome.json",
    "package.json",
    "pnpm-lock.yaml",
    "pnpm-workspace.yaml",
    "pyproject.toml",
    "tsconfig.base.json",
    "uv.lock",
}
# The agent hooks and git hooks are judged by scripts/tests, so a change to
# them runs every package's verify, like a change to scripts/. evals/ and the
# Python under .github/ are linted and type-checked with scripts/ (review
# 2026-12-10 A-12), so a change to them does the same.
GLOBAL_DIRS = (
    "scripts/",
    ".github/workflows/",
    ".claude/hooks/",
    ".githooks/",
    "evals/",
)
GLOBAL_GLOBS = (".github/*.py",)

Command = list[str]

HOOKS_DIR = ".claude/hooks"
GITHUB_PY = sorted(p.relative_to(ROOT).as_posix() for p in ROOT.glob(".github/*.py"))

# pnpm installs before `run` or `exec` when dependencies look out of date, which
# rewrites pnpm-lock.yaml and hides the drift. A gate must never change the
# tree, so make pnpm fail instead.
PNPM: Command = ["pnpm", "--config.verify-deps-before-run=error"]


def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=ROOT, check=True, capture_output=True, text=True
    ).stdout


def diff_base() -> str:
    if base := os.environ.get("VERIFY_BASE"):
        return base
    for ref in ("origin/main", "main"):
        try:
            return git("merge-base", "HEAD", ref).strip()
        except subprocess.CalledProcessError:
            continue
    sys.exit("verify-fast: cannot find a base; set VERIFY_BASE to a commit or ref")


def changed_files(base: str) -> list[str]:
    tracked = git("diff", "--name-only", base).splitlines()
    untracked = git("ls-files", "--others", "--exclude-standard").splitlines()
    return sorted(set(tracked) | set(untracked))


def owner(path: str) -> Package | None:
    # Longest prefix wins, so contracts/ts/ is not mistaken for contracts/.
    matches = [p for p in PACKAGES if path.startswith(p.path + "/")]
    return max(matches, key=lambda p: len(p.path), default=None)


def is_global(path: str) -> bool:
    return (
        path in GLOBAL_FILES
        or path.startswith(GLOBAL_DIRS)
        or any(PurePosixPath(path).full_match(g) for g in GLOBAL_GLOBS)
    )


def select(files: list[str]) -> list[Package]:
    if any(is_global(f) for f in files):
        return list(PACKAGES)
    chosen: set[str] = set()
    pending = [pkg.path for f in files if (pkg := owner(f))]
    while pending:
        path = pending.pop()
        if path not in chosen:
            chosen.add(path)
            pending.extend(BY_PATH[path].dependents)
    return [p for p in PACKAGES if p.path in chosen]


def outside_packages_changed() -> bool:
    """True when the branch changes a file outside every package, or has no base.

    Only then does a run of some packages need the repo-wide tests in
    scripts/tests: they judge the hooks, settings, workflows, docs and scripts.
    """
    try:
        base = diff_base()
    except SystemExit:
        return True
    return any(owner(f) is None for f in changed_files(base))


def stages(
    pkgs: list[Package], repo_tests: bool = True
) -> list[tuple[str, list[Command]]]:
    py = [p for p in pkgs if p.kind == "py"]
    ts = [p for p in pkgs if p.kind == "ts"]
    py_dirs = [f"{p.path}/{d}" for p in py for d in ("src", "tests")]
    # Repo-wide Python: scripts/, evals/ and .github/*.py (review A-12). The
    # .github files are found at run time, since a rendered project has none
    # of the template-only ones.
    py_dirs += ["scripts", "evals", *GITHUB_PY] if py else []
    ts_dirs = [p.path for p in ts]

    def per_ts(script: str) -> list[Command]:
        return [[*PNPM, "--filter", p.name, "run", script] for p in ts]

    def when(cond: object, cmd: Command) -> list[Command]:
        return [cmd] if cond else []

    # The generator spans both packages: the models and exporter in contracts/,
    # the json2ts script and its pinned dependency in contracts/ts/.
    # The agent hooks belong to no package and gate every one, so they are
    # linted whenever anything is verified (review A-7); their fixtures run
    # in preflight with scripts/tests (test_hook_suite.py).
    contracts_selected = any(
        BY_PATH[path] in pkgs for path in ("contracts", "contracts/ts")
    )
    return [
        (
            "preflight",
            # Both lockfiles must match their manifests, or `make setup` in CI
            # fails even though the packages already installed here pass. The
            # pnpm check reads the lockfile and writes nothing, so it runs
            # before any `pnpm run` could see the drift.
            when(pkgs, ["uv", "lock", "--check"])
            + when(pkgs, ["pnpm", "install", "--frozen-lockfile", "--lockfile-only"])
            + when(pkgs, [*PNPM, "run", "--silent", "check:pnpm"])
            # CI supply-chain settings (pinned actions, credentials, timeouts,
            # uv version, Dependabot), hooks and docs are repo-wide. A local run
            # of some packages skips them when only package files changed.
            + when(pkgs and repo_tests, ["pytest", "-q", "scripts/tests"])
            # What the branch changes at once (evals with judged code, .claude
            # settings, hooks, accepted ADRs): the `pr rules` check, without
            # labels. Skips itself when there is no main to compare with.
            + when(pkgs, [sys.executable, "scripts/pr_rules.py", "--local"])
            # Intent files and spec folders against their templates (review
            # A-1, A-2, A-5): a missing key, heading or plan fails here.
            + when(pkgs, [sys.executable, "scripts/doc_lint.py"])
            # Fails on any action not pinned to a commit SHA (review F-1) and on
            # checkouts that keep the job token on disk (F-6).
            + when(
                pkgs,
                [
                    "zizmor",
                    "--offline",
                    "--no-progress",
                    "--config",
                    ".github/zizmor.yml",
                    ".github/workflows",
                    ".github/dependabot.yml",
                ],
            ),
        ),
        (
            "format check",
            when(py, ["ruff", "format", "--check", *py_dirs])
            + when(ts, [*PNPM, "exec", "biome", "format", *ts_dirs]),
        ),
        (
            "lint",
            when(py, ["ruff", "check", *py_dirs])
            + when(ts, [*PNPM, "exec", "biome", "lint", *ts_dirs])
            + when(pkgs, [*PNPM, "exec", "biome", "lint", HOOKS_DIR]),
        ),
        ("type check", when(py, ["mypy", *py_dirs]) + per_ts("typecheck")),
        (
            "unit tests",
            when(py, ["pytest", *(f"{p.path}/tests" for p in py)]) + per_ts("test"),
        ),
        (
            "contracts drift",
            when(
                contracts_selected,
                [sys.executable, "-m", "shipyard_contracts.export", "--check"],
            ),
        ),
    ]


def run(cmd: Command) -> int:
    shown = shlex.join(["python" if c == sys.executable else c for c in cmd])
    print(f"$ {shown}", flush=True)
    # pnpm is a .cmd shim on Windows, which CreateProcess cannot start directly.
    return subprocess.run(
        cmd, cwd=ROOT, shell=os.name == "nt" and cmd[0] == "pnpm"
    ).returncode


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="verify")
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument(
        "--changed",
        action="store_true",
        help="only packages changed since the merge-base with main, plus dependents",
    )
    scope.add_argument(
        "--package",
        action="append",
        choices=list(BY_PATH),
        metavar="PATH",
        help="only this package, without dependents (repeatable)",
    )
    args = parser.parse_args(argv)

    if args.package:
        pkgs = [p for p in PACKAGES if p.path in args.package]
        print("verify: selected packages")
    elif args.changed:
        base = diff_base()
        pkgs = select(changed_files(base))
        print(f"verify-fast: changes since {base[:12]}")
    else:
        pkgs = list(PACKAGES)
        print("verify: all packages")
    names = ", ".join(p.path for p in pkgs) or "none"
    print(f"packages: {names}", flush=True)
    repo_tests = len(pkgs) == len(PACKAGES) or outside_packages_changed()
    if pkgs and not repo_tests:
        print("scripts/tests: skipped, only package files changed (CI runs them)")

    plan = stages(pkgs, repo_tests)
    last = len(plan) - 1
    for i, (label, commands) in enumerate(plan):
        print(f"\n==> [{i}/{last}] {label}", flush=True)
        if not commands:
            print("    skipped (nothing selected for this stage)")
            continue
        for cmd in commands:
            if code := run(cmd):
                print(f"\nverify FAILED at stage [{i}/{last}] {label}", file=sys.stderr)
                return code
    print(f"\nverify passed: stages 0-{last}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
