"""The pre-push secret scan (review 2026-12-10: B-1, A-18).

The pre-commit hook can be skipped (`--no-verify`, a commit made by plumbing,
cherry-pick or rebase), so the last local check runs on what is actually
pushed. `.githooks/pre-push` calls `scripts/secrets.py --pre-push REMOTE URL`,
and git writes one line per ref to its stdin:

    <local ref> <local sha> <remote ref> <remote sha>

The interface fixed here:

- A push that updates or deletes the remote's default branch
  (`git symbolic-ref --short refs/remotes/<remote>/HEAD`, else main) exits 1
  and scans nothing, whatever the local spelling was.
- A deleted ref (local sha all zeros) is not scanned.
- A new ref scans `<merge-base of local sha and the remote's default>..<local sha>`.
- An updated ref scans `<remote sha>..<local sha>`.
- Each range goes to `scan(["--log-opts=A..B"])`; the first non-zero result is
  the exit status.

`git` and `scan` are the module's own helpers, replaced here by stand-ins.
"""

from __future__ import annotations

import importlib.util
import io
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "secrets.py"
HOOK = ROOT / ".githooks" / "pre-push"

ZERO = "0" * 40
LOCAL = "a" * 40
REMOTE = "b" * 40
BASE = "c" * 40

xfail = pytest.mark.xfail(strict=True, raises=AssertionError)


def load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("shipyard_secrets", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def fake_git(default: str | None = "origin/main") -> Callable[..., str]:
    def git(*args: str) -> str:
        if args[:1] == ("symbolic-ref",):
            if default is None:
                raise subprocess.CalledProcessError(128, ["git", *args])
            return default
        if args[:1] == ("merge-base",):
            return BASE
        raise AssertionError(f"unexpected git call: {args}")

    return git


def pre_push(
    lines: list[str],
    monkeypatch: pytest.MonkeyPatch,
    scan_result: int = 0,
    default: str | None = "origin/main",
) -> tuple[int, list[list[str]]]:
    """(exit status, the scan calls made) for one push."""
    module = load_script()
    scans: list[list[str]] = []

    def scan(extra: list[str]) -> int:
        scans.append(extra)
        return scan_result

    monkeypatch.setattr(module, "git", fake_git(default))
    monkeypatch.setattr(module, "scan", scan)
    monkeypatch.setattr(
        sys, "stdin", io.StringIO("".join(f"{line}\n" for line in lines))
    )
    try:
        code = module.main(["--pre-push", "origin", "https://example.test/repo.git"])
    except SystemExit as error:  # argparse refusing an unknown flag
        raise AssertionError(f"secrets.py --pre-push exited {error.code}") from error
    return code, scans


@xfail
def test_push_to_default_branch_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    code, scans = pre_push(
        [f"refs/heads/feature/x {LOCAL} refs/heads/main {REMOTE}"], monkeypatch
    )
    assert code == 1
    assert scans == []


@xfail
def test_delete_default_branch_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    code, scans = pre_push([f"(delete) {ZERO} refs/heads/main {REMOTE}"], monkeypatch)
    assert code == 1
    assert scans == []


@xfail
def test_default_branch_among_others_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    code, scans = pre_push(
        [
            f"refs/heads/feature/x {LOCAL} refs/heads/feature/x {ZERO}",
            f"refs/heads/feature/x {LOCAL} refs/heads/main {REMOTE}",
        ],
        monkeypatch,
    )
    assert code == 1
    assert scans == []


@xfail
def test_default_branch_read_from_remote_head(monkeypatch: pytest.MonkeyPatch) -> None:
    lines = [f"refs/heads/feature/x {LOCAL} refs/heads/trunk {REMOTE}"]
    code, scans = pre_push(lines, monkeypatch, default="origin/trunk")
    assert (code, scans) == (1, [])


@xfail
def test_default_branch_falls_back_to_main(monkeypatch: pytest.MonkeyPatch) -> None:
    lines = [f"refs/heads/feature/x {LOCAL} refs/heads/main {REMOTE}"]
    code, scans = pre_push(lines, monkeypatch, default=None)
    assert (code, scans) == (1, [])


@xfail
def test_new_branch_scans_from_merge_base(monkeypatch: pytest.MonkeyPatch) -> None:
    code, scans = pre_push(
        [f"refs/heads/feature/x {LOCAL} refs/heads/feature/x {ZERO}"], monkeypatch
    )
    assert code == 0
    assert scans == [[f"--log-opts={BASE}..{LOCAL}"]]


@xfail
def test_update_scans_new_commits(monkeypatch: pytest.MonkeyPatch) -> None:
    code, scans = pre_push(
        [f"refs/heads/feature/x {LOCAL} refs/heads/feature/x {REMOTE}"], monkeypatch
    )
    assert code == 0
    assert scans == [[f"--log-opts={REMOTE}..{LOCAL}"]]


@xfail
def test_branch_deletion_not_scanned(monkeypatch: pytest.MonkeyPatch) -> None:
    code, scans = pre_push([f"(delete) {ZERO} refs/heads/old {REMOTE}"], monkeypatch)
    assert (code, scans) == (0, [])


@xfail
def test_finding_fails_push(monkeypatch: pytest.MonkeyPatch) -> None:
    code, scans = pre_push(
        [f"refs/heads/feature/x {LOCAL} refs/heads/feature/x {REMOTE}"],
        monkeypatch,
        scan_result=1,
    )
    assert code != 0
    assert len(scans) == 1


@xfail
def test_pre_push_hook_installed() -> None:
    assert HOOK.is_file(), ".githooks/pre-push does not exist"
    text = HOOK.read_text(encoding="utf-8")
    assert text.startswith("#!/bin/sh")
    assert "scripts/secrets.py --pre-push" in text
    assert '"$@"' in text, "the hook must pass git's remote name and URL"
