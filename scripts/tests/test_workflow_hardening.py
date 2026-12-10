"""CI supply-chain hardening (review 2026-12-10: F-1, F-4, F-6, F-7, N-8).

These tests read the committed workflow, Dependabot and uv settings and judge
them directly. They never ask the CI check whether the files are clean, so the
check cannot grade its own work; `test_pin_check_rejects_tag_ref` judges the
check itself, against workflows written for the test.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = sorted(
    p
    for p in (ROOT / ".github" / "workflows").glob("*")
    if p.suffix in {".yml", ".yaml"}
)
DEPENDABOT = ROOT / ".github" / "dependabot.yml"
ZIZMOR_CONFIG = ROOT / ".github" / "zizmor.yml"

SHA_REF = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(/[^@\s]+)?@[0-9a-f]{40}$")
DOCKER_REF = re.compile(r"^docker://[^@\s]+@sha256:[0-9a-f]{64}$")
VERSION_COMMENT = re.compile(r"#\s*v?\d+\.\d+\.\d+\b")
EXACT_VERSION = re.compile(r"^==\d+\.\d+\.\d+$")


def load(path: Path) -> dict[str, Any]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(data, dict), f"{path.name}: not a mapping"
    return data


def jobs(path: Path) -> dict[str, dict[str, Any]]:
    found = load(path).get("jobs") or {}
    assert isinstance(found, dict), f"{path.name}: jobs is not a mapping"
    return found


def all_jobs() -> list[tuple[str, str, dict[str, Any]]]:
    return [(p.name, name, job) for p in WORKFLOWS for name, job in jobs(p).items()]


def all_steps() -> list[tuple[str, str, int, dict[str, Any]]]:
    return [
        (wf, job_name, i, step)
        for wf, job_name, job in all_jobs()
        for i, step in enumerate(job.get("steps") or [])
    ]


def all_uses() -> list[tuple[str, str]]:
    """(location, ref) for every job-level and step-level `uses:`."""
    found = [
        (f"{wf}:{name}", job["uses"]) for wf, name, job in all_jobs() if "uses" in job
    ]
    found += [
        (f"{wf}:{name}:step{i}", step["uses"])
        for wf, name, i, step in all_steps()
        if "uses" in step
    ]
    return found


def action(step: dict[str, Any]) -> str:
    return str(step.get("uses", "")).split("@", 1)[0].lower()


USES = all_uses()
CHECKOUTS = [s for s in all_steps() if action(s[3]) == "actions/checkout"]
SETUP_UV = [s for s in all_steps() if action(s[3]) == "astral-sh/setup-uv"]
JOBS = all_jobs()


@pytest.mark.xfail(strict=True, reason="F-1: actions are referenced by tag")
@pytest.mark.parametrize(("where", "ref"), USES, ids=[u[0] for u in USES])
def test_actions_pinned_to_sha(where: str, ref: str) -> None:
    if ref.startswith("./"):
        return  # an action in this repository, pinned by the commit itself
    if ref.startswith("docker://"):
        assert DOCKER_REF.match(ref), f"{where}: {ref} is not pinned to a digest"
        return
    assert SHA_REF.match(ref), f"{where}: {ref} is not pinned to a 40-character SHA"
    wf = ROOT / ".github" / "workflows" / where.split(":", 1)[0]
    lines = [
        line
        for line in wf.read_text(encoding="utf-8").splitlines()
        if re.search(rf"uses:\s*{re.escape(ref)}(\s|$)", line)
    ]
    assert lines, f"{where}: cannot find the `uses: {ref}` line"
    for line in lines:
        assert VERSION_COMMENT.search(line), f"{where}: no `# vX.Y.Z` comment: {line}"


def zizmor() -> str:
    path = os.pathsep.join(
        [str(Path(sys.executable).parent), os.environ.get("PATH", "")]
    )
    exe = shutil.which("zizmor", path=path)
    assert exe, "zizmor is not installed: no CI check for unpinned actions"
    return exe


WORKFLOW_TEMPLATE = """\
name: pin-check
on: push
permissions: {{}}
jobs:
  build:
    runs-on: ubuntu-latest
    timeout-minutes: 5
    steps:
      - uses: actions/checkout@{ref}
        with:
          persist-credentials: false
"""


def run_check(tmp_path: Path, name: str, ref: str) -> subprocess.CompletedProcess[str]:
    wf = tmp_path / name / ".github" / "workflows" / f"{name}.yml"
    wf.parent.mkdir(parents=True)
    wf.write_text(WORKFLOW_TEMPLATE.format(ref=ref), encoding="utf-8")
    return subprocess.run(
        [
            zizmor(),
            "--offline",
            "--no-progress",
            "--config",
            str(ZIZMOR_CONFIG),
            str(wf),
        ],
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.xfail(strict=True, reason="F-1: no CI check rejects unpinned actions")
def test_pin_check_rejects_tag_ref(tmp_path: Path) -> None:
    assert ZIZMOR_CONFIG.is_file(), "no .github/zizmor.yml"
    for name, ref in [("tag", "v4"), ("branch", "main"), ("short-sha", "fbc6f39")]:
        result = run_check(tmp_path, name, ref)
        output = result.stdout + result.stderr
        assert result.returncode != 0, f"@{ref} passed the check:\n{output}"
        assert "unpinned-uses" in output, f"@{ref}: no unpinned-uses finding:\n{output}"
        assert f"{name}.yml" in output, (
            f"@{ref}: finding does not name the file:\n{output}"
        )
    pinned = run_check(
        tmp_path, "pinned", "fbc6f3992d24b796d5a048ff273f7fcc4a7b6c09 # v5.1.0"
    )
    assert pinned.returncode == 0, (
        f"a SHA-pinned workflow failed:\n{pinned.stdout}{pinned.stderr}"
    )


@pytest.mark.xfail(strict=True, reason="F-6: checkout leaves the token in .git/config")
@pytest.mark.parametrize(
    ("wf", "job", "index", "step"),
    CHECKOUTS,
    ids=[f"{s[0]}:{s[1]}:step{s[2]}" for s in CHECKOUTS],
)
def test_checkout_drops_credentials(
    wf: str, job: str, index: int, step: dict[str, Any]
) -> None:
    value = (step.get("with") or {}).get("persist-credentials")
    assert value is False or value == "false", (
        f"{wf}:{job}:step{index}: persist-credentials is {value!r}, not false"
    )


@pytest.mark.xfail(strict=True, reason="F-7: uv is not pinned to one version")
def test_uv_pinned_exactly() -> None:
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    required = pyproject.get("tool", {}).get("uv", {}).get("required-version", "")
    assert EXACT_VERSION.match(required), (
        f"required-version {required!r} is not ==X.Y.Z"
    )
    for wf, job, index, step in SETUP_UV:
        version = (step.get("with") or {}).get("version")
        assert version is None or f"=={version}" == required, (
            f"{wf}:{job}:step{index}: setup-uv version {version!r} "
            f"differs from {required!r}"
        )


@pytest.mark.xfail(strict=True, reason="N-8: jobs run up to the 360-minute default")
@pytest.mark.parametrize(
    ("wf", "name", "job"), JOBS, ids=[f"{j[0]}:{j[1]}" for j in JOBS]
)
def test_every_job_has_timeout(wf: str, name: str, job: dict[str, Any]) -> None:
    timeout = job.get("timeout-minutes")
    assert isinstance(timeout, int) and not isinstance(timeout, bool), (
        f"{wf}:{name}: timeout-minutes is {timeout!r}"
    )
    assert 1 <= timeout <= 30, f"{wf}:{name}: timeout-minutes {timeout} is outside 1-30"


@pytest.mark.xfail(strict=True, reason="F-4: no Dependabot configuration")
def test_dependabot_ecosystems() -> None:
    assert DEPENDABOT.is_file(), "no .github/dependabot.yml"
    config = load(DEPENDABOT)
    assert config.get("version") == 2
    updates = {u.get("package-ecosystem"): u for u in config.get("updates") or []}
    for ecosystem in ("uv", "npm", "github-actions"):
        entry = updates.get(ecosystem)
        assert entry, f"no {ecosystem} entry"
        assert entry.get("directory") == "/" or "/" in (
            entry.get("directories") or []
        ), f"{ecosystem}: not at the repository root"
        assert (entry.get("schedule") or {}).get("interval"), (
            f"{ecosystem}: no schedule"
        )
        assert entry.get("cooldown"), f"{ecosystem}: no cooldown"
