"""The hook fixtures in .claude/hooks/tests run in verify (review 2026-12-10: A-7).

The hooks are the agent's deterministic controls, so they are tested like
code: `node --test` feeds each hook the review's bypass payloads and an
allowed call, in a sandbox repo, and checks its exit status. This runs it from
the preflight stage (`pytest scripts/tests`), so a broken hook, a syntax error
in lib.mjs included, fails `make verify` in every package job.

Known bypasses carry a strict xfail mark in their fixture file: they pass the
suite while they still fail, and fail it once fixed until the mark goes.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HOOKS = ROOT / ".claude" / "hooks"


def run_suite(hooks: Path, *files: str) -> subprocess.CompletedProcess[str]:
    node = shutil.which("node")
    assert node, "node is not on PATH"
    tests = sorted((hooks / "tests").glob("*.test.mjs"))
    assert tests, f"no *.test.mjs under {hooks / 'tests'}"
    chosen = [t for t in tests if t.name in files] if files else tests
    return subprocess.run(
        [node, "--test", "--test-reporter=spec", *map(str, chosen)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=600,
    )


def test_hook_fixtures_pass() -> None:
    result = run_suite(HOOKS)
    assert result.returncode == 0, result.stdout + result.stderr


def test_a_syntax_error_in_a_hook_fails_the_suite(tmp_path: Path) -> None:
    """The result, not the route: break a copy of lib.mjs and the suite fails."""
    copy = tmp_path / ".claude"
    shutil.copytree(HOOKS, copy / "hooks")
    shutil.copy2(HOOKS.parent / "settings.json", copy / "settings.json")
    lib = copy / "hooks" / "lib.mjs"
    lib.write_text(lib.read_text(encoding="utf-8") + "\nexport const = ;\n", "utf-8")
    result = run_suite(copy / "hooks", "settings.test.mjs")
    assert result.returncode != 0, result.stdout
    assert "lib.mjs does not parse" in result.stdout + result.stderr
