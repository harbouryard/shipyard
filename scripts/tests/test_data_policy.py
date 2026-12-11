"""No real personal data in tests, specs or data folders (review 2026-12-10, B-7).

CLAUDE.md and ADR 0005: only invented records, with `example.test` addresses.
B-7: the no-secrets hook and .gitleaks.toml caught only email addresses, and
only under evals/, lessons/, ops/ and fixtures/. A name, phone number and IBAN
in evals/cases, or a real-looking email in agent-api/tests, went through.

One table (fixtures/data-policy/cases.json) drives both layers, so they cannot
disagree about what counts:

- gitleaks, the result gate. Every value is written into every folder of a
  scratch git repo with a copy of this repo's .gitleaks.toml and committed,
  then scanned with the pinned binary in `git` mode: the same paths, config
  and binary as `make secrets` and the CI `secret scan`.
- the PreToolUse hooks .claude/settings.json registers for Write: the early
  warning before a file is written.

Each block value must be caught in every scoped folder (data folders, any
`tests/` folder, specs/) and nowhere else; each allow value (reserved test
domains, the fictional phone ranges Ofcom and NANP reserve, ids, dates,
versions, hashes) must pass everywhere.
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import subprocess
from collections.abc import Iterator
from itertools import product
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
CASES = json.loads(
    (ROOT / "scripts/tests/fixtures/data-policy/cases.json").read_text("utf-8")
)
SETTINGS = ROOT / ".claude" / "settings.json"
HOOK_COMMAND = re.compile(r'^node "\$CLAUDE_PROJECT_DIR/(?P<script>[^"]+)"$')

# What the hook and gitleaks caught before B-7: emails in these folders only.
EMAIL_SCOPE_TODAY = re.compile(r"^(?:evals|lessons|ops)/|(?:^|/)fixtures/")


def today(kind: str, path: str) -> bool:
    return kind == "email" and bool(EMAIL_SCOPE_TODAY.search(path))


B7 = pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="B-7: phone numbers, IBANs and tests/ and specs/ are not covered",
)


def value(case: dict[str, Any]) -> str:
    return str(case["text"]).replace("~", "")


def path_of(folder: str, case: dict[str, Any]) -> str:
    return f"{folder}/{case['id']}.md"


def matrix() -> Iterator[tuple[str, dict[str, Any], bool]]:
    """(path, case, should block) for every value in every folder."""
    for folder, case in product(CASES["scoped_dirs"], CASES["block"]):
        yield path_of(folder, case), case, True
    for folder, case in product(CASES["unscoped_dirs"], CASES["block"]):
        yield path_of(folder, case), case, False
    for folder, case in product(
        CASES["scoped_dirs"] + CASES["unscoped_dirs"], CASES["allow"]
    ):
        yield path_of(folder, case), case, False


def params() -> list[Any]:
    out = []
    for path, case, block in matrix():
        marks = [B7] if block and not today(case["kind"], path) else []
        out.append(
            pytest.param(
                path,
                case,
                block,
                id=f"{path}:{'block' if block else 'allow'}",
                marks=marks,
            )
        )
    return out


# --- gitleaks ----------------------------------------------------------------


def load_secrets() -> Any:
    spec = importlib.util.spec_from_file_location(
        "shipyard_secrets_b7", ROOT / "scripts" / "secrets.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def gitleaks_flagged(tmp_path_factory: pytest.TempPathFactory) -> dict[str, list[str]]:
    """{path: rule ids} from one scan of a repo holding the whole matrix."""
    tmp = tmp_path_factory.mktemp("data-policy")
    repo, home = tmp / "repo", tmp / "home"
    repo.mkdir()
    home.mkdir()
    shutil.copy(ROOT / ".gitleaks.toml", repo / ".gitleaks.toml")
    for path, case, _ in matrix():
        target = repo / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(value(case) + "\n", encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env |= {
        "HOME": str(home),
        "USERPROFILE": str(home),
        "GIT_CONFIG_GLOBAL": str(home / ".gitconfig"),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "fixture",
        "GIT_AUTHOR_EMAIL": "fixture@example.test",
        "GIT_COMMITTER_NAME": "fixture",
        "GIT_COMMITTER_EMAIL": "fixture@example.test",
    }
    for args in (["init", "-q", "-b", "main"], ["add", "-A"], ["commit", "-qm", "m"]):
        subprocess.run(["git", *args], cwd=repo, env=env, check=True)
    report = tmp / "report.json"
    proc = subprocess.run(
        [
            str(load_secrets().ensure()),
            "git",
            "--config",
            str(repo / ".gitleaks.toml"),
            "--redact",
            "--no-banner",
            "--exit-code",
            "0",
            "--report-format",
            "json",
            "--report-path",
            str(report),
            str(repo),
        ],
        env=env,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    flagged: dict[str, list[str]] = {}
    for finding in json.loads(report.read_text("utf-8") or "[]"):
        flagged.setdefault(finding["File"].replace("\\", "/"), []).append(
            finding["RuleID"]
        )
    return flagged


@pytest.mark.parametrize(("path", "case", "block"), params())
def test_gitleaks(
    gitleaks_flagged: dict[str, list[str]],
    path: str,
    case: dict[str, Any],
    block: bool,
) -> None:
    rules = gitleaks_flagged.get(path, [])
    if block:
        assert rules, f"B-7: gitleaks missed {case['kind']} in {path}"
    else:
        assert not rules, f"B-7: gitleaks wrongly flagged {path}: {rules}"


# --- the hooks ----------------------------------------------------------------


def write_hooks() -> list[Path]:
    settings = json.loads(SETTINGS.read_text(encoding="utf-8"))
    scripts = []
    for entry in settings["hooks"]["PreToolUse"]:
        if re.fullmatch(entry.get("matcher", ""), "Write"):
            for hook in entry["hooks"]:
                m = HOOK_COMMAND.match(hook["command"])
                assert m, f"unexpected hook command shape: {hook['command']!r}"
                scripts.append(ROOT / m["script"])
    return scripts


def run_write(project: Path, path: str, content: str) -> tuple[bool, str]:
    node = shutil.which("node")
    assert node, "node is not on PATH"
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env["CLAUDE_PROJECT_DIR"] = str(project)
    payload = json.dumps(
        {
            "session_id": "fixture",
            "hook_event_name": "PreToolUse",
            "cwd": str(project),
            "tool_name": "Write",
            "tool_input": {"file_path": str(project / path), "content": content},
        }
    )
    # Started together, as Claude Code does; blocked if any of them exits 2.
    running = [
        (
            script,
            subprocess.Popen(
                [node, str(script)],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                cwd=project,
                env=env,
                text=True,
                encoding="utf-8",
            ),
        )
        for script in write_hooks()
    ]
    said, blocked = [], False
    for script, proc in running:
        _, err = proc.communicate(payload, timeout=20)
        said.append(f"{script.name}: exit {proc.returncode} {err.strip()}")
        assert proc.returncode in (0, 2), f"hook crashed: {said[-1]}"
        blocked = blocked or proc.returncode == 2
    return blocked, "\n".join(said)


@pytest.mark.parametrize(("path", "case", "block"), params())
def test_write_hooks(
    tmp_path: Path, path: str, case: dict[str, Any], block: bool
) -> None:
    blocked, said = run_write(tmp_path, path, value(case) + "\n")
    if block:
        assert blocked, f"B-7: Write of {case['kind']} to {path} not blocked\n{said}"
    else:
        assert not blocked, f"B-7: Write to {path} wrongly blocked\n{said}"


# --- the table ----------------------------------------------------------------


def test_table_covers_each_kind_and_folder() -> None:
    kinds = {k for c in CASES["block"] for k in c["kind"].split("+")}
    assert {"email", "phone", "iban"} <= kinds
    assert {c["kind"] for c in CASES["allow"]} >= {"email", "phone", "none"}
    scoped = " ".join(CASES["scoped_dirs"])
    for folder in ("evals/", "lessons", "ops", "specs/", "fixtures", "/tests"):
        assert folder in scoped, f"no scoped folder for {folder}"


def test_block_values_keep_this_table_clean() -> None:
    """Each block value is broken by `~` here, so this file scans clean."""
    assert all("~" in c["text"] for c in CASES["block"])
