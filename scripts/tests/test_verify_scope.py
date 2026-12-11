"""What `make verify` covers (review 2026-12-10: A-7, A-12).

- A-7: the hooks under .claude/hooks are linted, and a change to them
  selects every package (their fixtures run in preflight; test_hook_suite.py).
- A-12: evals/ and .github/*.py are formatted, linted and type-checked like
  scripts/, and a change to them selects every package, in verify-fast and in
  CI's path filters alike.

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


def test_path_filters_include_the_hooks() -> None:
    for job, globs in verify.filters().items():
        assert ".claude/hooks/**" in globs, job


@pytest.mark.xfail(strict=True, reason="A-7: verify does not lint .claude/hooks")
@pytest.mark.parametrize("pkgs", [ALL, PY_ONLY], ids=["all", "python-only"])
def test_verify_lints_the_hooks(pkgs: list[object]) -> None:
    assert mentions(stage(pkgs, "lint"), "biome", ".claude/hooks")


@pytest.mark.xfail(strict=True, reason="A-7: biome.json does not include the hooks")
def test_biome_includes_the_hooks() -> None:
    config = json.loads((ROOT / "biome.json").read_text(encoding="utf-8"))
    assert ".claude/hooks/**" in config["files"]["includes"]


# --- A-12: evals/ and .github/*.py --------------------------------------------------


@pytest.mark.xfail(strict=True, reason="A-12: verify skips evals/ and .github/*.py")
@pytest.mark.parametrize(
    ("label", "tool"),
    [("format check", "ruff"), ("lint", "ruff"), ("type check", "mypy")],
)
@pytest.mark.parametrize("target", ["evals", *GITHUB_PY])
def test_python_stages_cover(label: str, tool: str, target: str) -> None:
    assert mentions(stage(ALL, label), tool, target)


@pytest.mark.xfail(strict=True, reason="A-12: a change there selects no package")
@pytest.mark.parametrize(
    "path", ["evals/reference/test_reference_evals.py", ".github/template_check.py"]
)
def test_a_change_selects_every_package(path: str) -> None:
    assert verify.select([path]) == ALL


@pytest.mark.xfail(strict=True, reason="A-12: CI path filters miss them")
@pytest.mark.parametrize("glob", ["evals/**", ".github/*.py"])
def test_path_filters_include(glob: str) -> None:
    for job, globs in verify.filters().items():
        assert glob in globs, job
