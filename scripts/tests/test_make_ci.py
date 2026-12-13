"""`make ci`: one command for everything CI requires (review 2026-12-10: A-11).

CLAUDE.md, README.md, scripts/README.md and .github/AREA.md said CI runs
`make verify` and nothing else, while the required checks also ran `make
evals`, `make secrets`, the pr rules script and the template self-test. A green
`make verify` did not mean a green CI.

The interface fixed here:

- `make ci` runs, in order, the verify, evals, secrets and pr-rules checks.
  `CHECK=<part>` runs one of them, passing the usual variables through
  (`PACKAGE`, `RANGE`; for pr-rules `BASE`, `PR_HEAD`, `LABEL_EVENTS`,
  `PUSHED_AT`). An unknown `CHECK` is an error.
- Every workflow starts its checks through `make ci`, and every required check
  is produced by jobs that run its `make ci` part. Template-only workflows may
  also run the template's own checks.
- The four docs name `make ci` as what CI runs and drop the exclusive claims.

The tests read what make would run (`make -n`) and what each workflow job runs,
never whether a `ci:` line exists. Known gaps carry a strict xfail mark.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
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
REQUIRED_CHECKS = ROOT / ".github" / "settings" / "required-checks.json"
COPIER = ROOT / "copier.yml"

# Required check -> the `make ci` part that produces it. None: the whole of
# `make ci`, run inside a freshly rendered project (template-only).
PARTS: dict[str, str | None] = {
    "verify": "verify",
    "evals": "evals",
    "secret scan": "secrets",
    "pr rules": "pr-rules",
    "template self-test": None,
}

DOCS = ("CLAUDE.md", "README.md", "scripts/README.md", ".github/AREA.md")
EXCLUSIVE_CLAIMS = (
    r"CI runs this target and nothing else",
    r"CI runs exactly this",
    r"the only gate",
    r"a check that `make verify` does not",
    r"CI checks something that `make verify` does not",
    r"CI calls `make verify`, nothing else",
)

# --- what `make ci` runs ----------------------------------------------------------

CHECK_COMMAND = re.compile(r"scripts/(verify|secrets|pr_rules)\.py|pytest\s+evals")

# Variables an outer make hands down. CI runs this file inside
# `make ci CHECK=verify PACKAGE=<pkg>`, and make passes those assignments to
# every child make through MAKEFLAGS (and exports them), so the nested
# `make -n ci` below would run only the outer job's part. Judge `make ci` as a
# contributor runs it, from a clean shell.
OUTER_MAKE_VARS = frozenset(
    {
        "MAKEFLAGS",
        "MFLAGS",
        "MAKELEVEL",
        "MAKEOVERRIDES",
        "CHECK",
        "PACKAGE",
        "RANGE",
        "BASE",
        "PR_HEAD",
        "LABEL_EVENTS",
        "PUSHED_AT",
    }
)


def dry_run(*assignments: str) -> tuple[int, list[str]]:
    """(exit status, the check commands `make -n ci` would run, in order)."""
    make = shutil.which("make")
    assert make, "make is not on PATH; `make ci` cannot be judged"
    env = {k: v for k, v in os.environ.items() if k.upper() not in OUTER_MAKE_VARS}
    done = subprocess.run(
        [make, "--no-print-directory", "-n", "ci", *assignments],
        cwd=ROOT,
        capture_output=True,
        text=True,
        env=env,
    )
    lines = [line.strip() for line in done.stdout.splitlines()]
    return done.returncode, [line for line in lines if CHECK_COMMAND.search(line)]


def kind(command: str) -> str:
    found = CHECK_COMMAND.search(command)
    assert found
    return {"verify": "verify", "secrets": "secrets", "pr_rules": "pr-rules"}.get(
        found.group(1) or "", "evals"
    )


def test_make_ci_runs_every_required_check_in_order() -> None:
    code, commands = dry_run()
    assert code == 0, "`make -n ci` failed"
    assert [kind(c) for c in commands] == ["verify", "evals", "secrets", "pr-rules"], (
        commands
    )
    verify, _, secrets, pr_rules = commands
    assert "--package" not in verify, verify
    assert "--range" not in secrets, secrets
    assert "--local" in pr_rules, pr_rules


def test_make_ci_one_verify_package() -> None:
    code, commands = dry_run("CHECK=verify", "PACKAGE=web")
    assert code == 0
    assert len(commands) == 1 and kind(commands[0]) == "verify", commands
    assert "--package web" in commands[0], commands


def test_make_ci_secrets_range() -> None:
    code, commands = dry_run("CHECK=secrets", "RANGE=a1..b2")
    assert code == 0
    assert len(commands) == 1 and kind(commands[0]) == "secrets", commands
    assert "--range a1..b2" in commands[0], commands


def test_make_ci_pr_rules_as_ci_runs_it() -> None:
    code, commands = dry_run(
        "CHECK=pr-rules",
        "BASE=b1",
        "PR_HEAD=h2",
        "LABEL_EVENTS=events.json",
        "PUSHED_AT=2026-12-01T10:00:00Z",
    )
    assert code == 0
    assert len(commands) == 1 and kind(commands[0]) == "pr-rules", commands
    command = commands[0]
    for part in (
        "--base b1",
        "--head h2",
        "--label-events events.json",
        "--pushed-at 2026-12-01T10:00:00Z",
    ):
        assert part in command, command
    assert "--local" not in command, command


def test_make_ci_rejects_an_unknown_check() -> None:
    code, _ = dry_run()
    assert code == 0, "`make -n ci` failed"
    code, commands = dry_run("CHECK=bogus")
    assert code != 0 and not commands, commands


# --- what the workflows run -------------------------------------------------------


def load(path: Path) -> dict[Any, Any]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(data, dict), f"{path.name}: not a mapping"
    return data


def template_only_workflows() -> set[str]:
    """Workflow files copier.yml never renders (none in a rendered project)."""
    if not COPIER.exists():
        return set()
    excluded = load(COPIER).get("_exclude") or []
    return {
        Path(e).name
        for e in excluded
        if isinstance(e, str) and e.startswith(".github/workflows/")
    }


def run_lines(step: dict[str, Any]) -> list[str]:
    """A step's shell lines, without comments, echoes and continuations."""
    out = []
    for raw in str(step.get("run") or "").splitlines():
        line = raw.strip().rstrip("\\").strip()
        if not line or line.startswith(("#", "echo ", "cat ", "}", "{")):
            continue
        out.append(line)
    return out


STARTS_A_CHECK = (
    re.compile(r"\bmake\s+(?!(?:setup|ci)\b)[A-Za-z]"),
    re.compile(r"\buv\s+run\b"),
    re.compile(r"\buvx\b"),
    re.compile(r"\bpytest\b"),
    re.compile(r"scripts/[\w./-]+\.py"),
    re.compile(r"\.github/[\w./-]+\.py"),
)
# What a template-only workflow may also run: the template's own checks.
TEMPLATE_ONLY_ALLOWED = (
    re.compile(r"\buvx \"?copier@[\w.${}\"]+\"? copy\b"),
    re.compile(r"^uv run --no-project python \.github/template_check\.py\b"),
    re.compile(
        r"^uv run --locked pytest -m template_render "
        r"scripts/tests/test_template_mechanics\.py\b"
    ),
)


# The playbook workflows (ADR 0016) are automation, not checks: they decide
# what to act on and reject an agent's forbidden changes with these two
# stdlib scripts, and lint what the agent wrote. Their verify goes through
# `make ci CHECK=verify` like any other.
PLAYBOOK_WORKFLOWS = ("playbook-spec.yml", "playbook-build.yml")
PLAYBOOK_ALLOWED = (
    re.compile(
        r"uv run --no-project python scripts/playbook\.py "
        r"(intents|approved|check-paths|ready (spec|build))\b"
    ),
    re.compile(r"^uv run --no-project python scripts/doc_lint\.py$"),
    re.compile(r"uv run --no-project python scripts/playbook\.py patch\b"),
    # Applying the change between jobs, and main's own copy of the helper in
    # the publishing job (ADR 0017).
    re.compile(r"^python3 -I scripts/playbook\.py apply\b"),
    re.compile(r"^cp scripts/playbook\.py \"\$trusted\"$"),
)


def all_jobs() -> list[tuple[Path, str, dict[str, Any]]]:
    out = []
    for wf in WORKFLOWS:
        for key, job in (load(wf).get("jobs") or {}).items():
            out.append((wf, key, job))
    return out


def test_workflows_start_checks_only_through_make_ci() -> None:
    template_only = template_only_workflows()
    offenders = []
    for wf, key, job in all_jobs():
        for step in job.get("steps") or []:
            for line in run_lines(step):
                if wf.name in template_only and any(
                    a.search(line) for a in TEMPLATE_ONLY_ALLOWED
                ):
                    continue
                if wf.name in PLAYBOOK_WORKFLOWS and any(
                    a.search(line) for a in PLAYBOOK_ALLOWED
                ):
                    continue
                if any(p.search(line) for p in STARTS_A_CHECK):
                    offenders.append(f"{wf.name} {key}: {line}")
    assert not offenders, "checks started outside `make ci`:\n" + "\n".join(offenders)


MAKE_CI = re.compile(r"\bmake ci\b(?P<args>[^\n;&|]*)")


def make_ci_calls(job: dict[str, Any]) -> list[tuple[dict[str, str], dict[str, Any]]]:
    """Each `make ci` a job runs: (its VAR=value assignments, the step)."""
    calls = []
    for step in job.get("steps") or []:
        for line in run_lines(step):
            for m in MAKE_CI.finditer(line):
                pairs = re.findall(r"\b([A-Z_]+)=(\"[^\"]*\"|\S+)", m.group("args"))
                calls.append(({k: v.strip('"') for k, v in pairs}, step))
    return calls


def test_every_required_check_runs_its_make_ci_part() -> None:
    contexts = json.loads(REQUIRED_CHECKS.read_text(encoding="utf-8"))["contexts"]
    template_only = REQUIRED_CHECKS.with_name("template-required-checks.json")
    if template_only.exists():
        contexts += json.loads(template_only.read_text(encoding="utf-8"))["contexts"]
    jobs = all_jobs()
    by_name: dict[str, list[tuple[Path, str, dict[str, Any]]]] = {}
    for wf, key, job in jobs:
        by_name.setdefault(job.get("name") or key, []).append((wf, key, job))
    problems = []
    for context in contexts:
        if context not in PARTS:
            problems.append(f"{context}: no `make ci` part produces it")
            continue
        found = by_name.get(context, [])
        if not found:
            if PARTS[context] is None and not COPIER.exists():
                continue  # the template self-test lives in the template only
            problems.append(f"{context}: no job has this name")
            continue
        part = PARTS[context]
        for _wf, key, job in found:
            if context == "verify":
                # One job verifies every package (ADR 0010): no PACKAGE, and no
                # upstream job whose skip could count as a pass.
                calls = make_ci_calls(job)
                ok = [a for a, _ in calls if a.get("CHECK") == "verify"]
                if not ok or any("PACKAGE" in a for a in ok):
                    problems.append(f"verify: {key} must run `make ci CHECK=verify`")
                if job.get("needs") or job.get("if"):
                    problems.append(f"verify: {key} must not depend on other jobs")
                continue
            calls = make_ci_calls(job)
            if part is None:
                whole = [
                    s
                    for a, s in calls
                    if "CHECK" not in a
                    and "selftest" in str(s.get("working-directory"))
                ]
                if not whole:
                    problems.append(f"{context}: no `make ci` in the rendered project")
            elif not any(a.get("CHECK") == part for a, _ in calls):
                problems.append(f"{context}: {key} runs no `make ci CHECK={part}`")
    assert not problems, "\n".join(problems)


# --- what the docs say ------------------------------------------------------------


def doc_paths() -> list[str]:
    out = []
    for doc in DOCS:
        out.append(doc)
        if (ROOT / f"{doc}.jinja").exists():
            out.append(f"{doc}.jinja")
    return out + ["Makefile"]


@pytest.mark.parametrize("doc", doc_paths())
def test_docs_name_make_ci_as_the_ci_gate(doc: str) -> None:
    text = (ROOT / doc).read_text(encoding="utf-8")
    assert "make ci" in text, f"{doc} never names `make ci`"
    claims = [c for c in EXCLUSIVE_CLAIMS if re.search(c, text, re.I)]
    assert not claims, f"{doc} still says: {claims}"
