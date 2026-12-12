"""What `make verify` covers (review 2026-12-10: A-7, A-12).

- A-7: the hooks under .claude/hooks are linted, and a change to them
  selects every package (their fixtures run in preflight; test_hook_suite.py).
- A-12: evals/ and .github/*.py are formatted, linted and type-checked like
  scripts/, and a change to them selects every package in verify-fast.
- ADR 0010: CI verifies every package. A local run of some packages skips
  scripts/tests only when every changed file is inside a package.

Known gaps carry a strict xfail mark with their finding.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[2]


def load_verify() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "verify_under_test", ROOT / "scripts" / "verify.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


verify = load_verify()
ALL = list(verify.PACKAGES)
PY_ONLY = [verify.BY_PATH["agent-api"]]
GITHUB_PY = sorted(
    p.relative_to(ROOT).as_posix() for p in (ROOT / ".github").glob("*.py")
)


def stage(pkgs: list[object], label: str) -> list[list[str]]:
    for name, commands in verify.stages(pkgs):
        if name == label:
            return [[str(arg) for arg in cmd] for cmd in commands]
    raise AssertionError(f"verify has no stage {label!r}")


def mentions(commands: list[list[str]], tool: str, target: str) -> bool:
    return any(tool in cmd and target in cmd for cmd in commands)


# --- A-7: the hooks --------------------------------------------------------------


def test_a_hook_change_selects_every_package() -> None:
    assert ".claude/hooks/" in verify.GLOBAL_DIRS
    assert verify.select([".claude/hooks/lib.mjs"]) == ALL


@pytest.mark.parametrize("pkgs", [ALL, PY_ONLY], ids=["all", "python-only"])
def test_verify_lints_the_hooks(pkgs: list[object]) -> None:
    assert mentions(stage(pkgs, "lint"), "biome", ".claude/hooks")


def test_biome_includes_the_hooks() -> None:
    config = json.loads((ROOT / "biome.json").read_text(encoding="utf-8"))
    assert ".claude/hooks/**" in config["files"]["includes"]


# --- A-12: evals/ and .github/*.py --------------------------------------------------


@pytest.mark.parametrize(
    ("label", "tool"),
    [("format check", "ruff"), ("lint", "ruff"), ("type check", "mypy")],
)
@pytest.mark.parametrize("target", ["evals", *GITHUB_PY])
def test_python_stages_cover(label: str, tool: str, target: str) -> None:
    assert mentions(stage(ALL, label), tool, target)


@pytest.mark.parametrize(
    "path", ["evals/reference/test_reference_evals.py", ".github/template_check.py"]
)
def test_a_change_selects_every_package(path: str) -> None:
    assert verify.select([path]) == ALL


# --- ADR 0010: local scope ---------------------------------------------------------


def runs_repo_tests(commands: list[list[str]]) -> bool:
    return any(cmd[:3] == ["pytest", "-q", "scripts/tests"] for cmd in commands)


def test_every_package_runs_the_repo_tests() -> None:
    assert runs_repo_tests(stage(ALL, "preflight"))


def test_some_packages_skip_the_repo_tests_only_when_told() -> None:
    web = [verify.BY_PATH["web"]]
    assert runs_repo_tests(stage(web, "preflight"))
    assert not runs_repo_tests(
        [[str(a) for a in c] for c in dict(verify.stages(web, False))["preflight"]]
    )


@pytest.mark.parametrize(
    ("files", "outside"),
    [
        (["web/src/reference/main.ts"], False),
        (["web/src/reference/main.ts", "tools/src/shipyard_tools/x.py"], False),
        (["web/src/reference/main.ts", "CLAUDE.md"], True),
        ([".claude/settings.json"], True),
        (["scripts/verify.py"], True),
        (["docs/adr/0010-one-verify-job.md"], True),
        ([], False),
    ],
)
def test_outside_packages_changed(
    monkeypatch: pytest.MonkeyPatch, files: list[str], outside: bool
) -> None:
    monkeypatch.setattr(verify, "diff_base", lambda: "base")
    monkeypatch.setattr(verify, "changed_files", lambda base: files)
    assert verify.outside_packages_changed() is outside


def test_no_base_runs_the_repo_tests(monkeypatch: pytest.MonkeyPatch) -> None:
    def no_base() -> str:
        raise SystemExit("no base")

    monkeypatch.setattr(verify, "diff_base", no_base)
    assert verify.outside_packages_changed() is True


def test_ci_has_no_path_filters() -> None:
    assert not (ROOT / ".github" / "path-filters.json").exists()
    assert not hasattr(verify, "filters")
