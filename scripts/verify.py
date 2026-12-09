"""The single verification gate, run by `make verify` locally and in CI.

    python scripts/verify.py            # every package
    python scripts/verify.py --changed  # changed packages and their dependents

Stages run in a fixed order and stop at the first failure:

    0 preflight  1 format check  2 lint  3 type check  4 unit tests  5 contracts drift

Standard library only, so it runs before anything else is trusted and behaves
the same under sh and cmd.exe.
"""

import argparse
import os
import shlex
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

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
GLOBAL_DIRS = ("scripts/", ".github/workflows/")

Command = list[str]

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


def select(files: list[str]) -> list[Package]:
    if any(f in GLOBAL_FILES or f.startswith(GLOBAL_DIRS) for f in files):
        return list(PACKAGES)
    chosen: set[str] = set()
    pending = [pkg.path for f in files if (pkg := owner(f))]
    while pending:
        path = pending.pop()
        if path not in chosen:
            chosen.add(path)
            pending.extend(BY_PATH[path].dependents)
    return [p for p in PACKAGES if p.path in chosen]


def stages(pkgs: list[Package]) -> list[tuple[str, list[Command]]]:
    py = [p for p in pkgs if p.kind == "py"]
    ts = [p for p in pkgs if p.kind == "ts"]
    py_dirs = [f"{p.path}/{d}" for p in py for d in ("src", "tests")]
    py_dirs += ["scripts"] if py else []
    ts_dirs = [p.path for p in ts]

    def per_ts(script: str) -> list[Command]:
        return [[*PNPM, "--filter", p.name, "run", script] for p in ts]

    def when(cond: object, cmd: Command) -> list[Command]:
        return [cmd] if cond else []

    # The generator spans both packages: the models and exporter in contracts/,
    # the json2ts script and its pinned dependency in contracts/ts/.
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
            + when(pkgs, [*PNPM, "run", "--silent", "check:pnpm"]),
        ),
        (
            "format check",
            when(py, ["ruff", "format", "--check", *py_dirs])
            + when(ts, [*PNPM, "exec", "biome", "format", *ts_dirs]),
        ),
        (
            "lint",
            when(py, ["ruff", "check", *py_dirs])
            + when(ts, [*PNPM, "exec", "biome", "lint", *ts_dirs]),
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
    parser.add_argument(
        "--changed",
        action="store_true",
        help="only packages changed since the merge-base with main, plus dependents",
    )
    args = parser.parse_args(argv)

    if args.changed:
        base = diff_base()
        pkgs = select(changed_files(base))
        print(f"verify-fast: changes since {base[:12]}")
    else:
        pkgs = list(PACKAGES)
        print("verify: all packages")
    names = ", ".join(p.path for p in pkgs) or "none"
    print(f"packages: {names}", flush=True)

    plan = stages(pkgs)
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
