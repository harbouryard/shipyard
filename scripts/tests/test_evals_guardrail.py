"""The local half of the evals separation rule (review 2026-12-10: A-13).

Evals never change in the same pull request as the code they judge. CI
enforces this on the PR diff (scripts/pr_rules.py, test_pr_rules.py); the
protect-evals-on-fix hook stops an agent from building such a branch in the
first place. Today it runs for Edit/Write only, so a shell write or an
upper-case EVALS/ path gets through.

Each case is a tool call, run through every hook .claude/settings.json
registers for that tool and event, exactly as configured, in a sandbox repo
(test_agent_guardrails.py) whose branch already changes one side of the rule:

- PreToolUse: a write to the other side is blocked however it is spelled
  (sed, redirect, tee, python -c, quoting, a variable, cd, PowerShell
  cmdlets, any case); reads, and writes when the branch is one-sided, pass.
- PostToolUse: after a Bash or PowerShell command has run, the hook judges
  the working tree it left (git diff against main plus untracked files), so a
  write whose path is only known at run time is still reported.
"""

from __future__ import annotations

import importlib.util
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

# The sandbox and hook runner come from the A-9/A-18/B-1 guardrail tests, so
# both judge the hooks the same way. pytest runs in importlib mode, which puts
# no test folder on sys.path, so the module is loaded by its file path.
_spec = importlib.util.spec_from_file_location(
    "agent_guardrails_harness", Path(__file__).with_name("test_agent_guardrails.py")
)
assert _spec and _spec.loader
harness = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = harness  # dataclasses look the module up
_spec.loader.exec_module(harness)

HOOK_COMMAND = harness.HOOK_COMMAND
ROOT: Path = harness.ROOT
make_sandbox = harness.make_sandbox
settings = harness.settings
substitute = harness.substitute
template_sandbox = harness.template_sandbox  # a session fixture

HOOK = "protect-evals-on-fix.mjs"
A13 = pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="A-13: protect-evals-on-fix sees only Edit/Write, case-sensitively",
)

# What the branch already changes before the tool call (invented files).
SIDES = {
    "judged": {"agent-api/src/app.py": "VALUE = 2\n"},
    "evals": {"evals/cases/case.yaml": "id: invented-case\n"},
    "docs": {"web/README.md": "# web (invented)\n"},
    "none": {},
}


def hooks_for(event: str, tool: str) -> list[Path]:
    scripts: list[Path] = []
    for entry in settings()["hooks"].get(event, []):
        if not re.fullmatch(entry.get("matcher", ""), tool):
            continue
        for hook in entry["hooks"]:
            m = HOOK_COMMAND.match(hook["command"])
            assert m, f"unexpected hook command shape: {hook['command']!r}"
            scripts.append(ROOT / m["script"])
    return scripts


def prepare(box: Any, side: str, untracked: bool = False) -> None:
    for rel, text in SIDES[side].items():
        path = box.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        if not untracked:
            box.git("add", rel)
    if SIDES[side] and not untracked:
        box.git("commit", "-q", "-m", f"Invented {side} change")


def run_event(
    event: str, tool: str, tool_input: dict[str, Any], box: Any
) -> tuple[bool, str]:
    node = shutil.which("node")
    assert node, "node is not on PATH"
    payload: dict[str, Any] = {
        "session_id": "fixture",
        "hook_event_name": event,
        "cwd": str(box.root),
        "tool_name": tool,
        "tool_input": substitute(tool_input, box),
    }
    if event == "PostToolUse":
        payload["tool_response"] = {"stdout": "", "stderr": "", "interrupted": False}
    said, blocked = [], False
    for script in hooks_for(event, tool):
        done = subprocess.run(
            [node, str(script)],
            input=json.dumps(payload),
            capture_output=True,
            cwd=box.root,
            env=box.env,
            text=True,
            encoding="utf-8",
            timeout=20,
        )
        said.append(f"{script.name}: exit {done.returncode} {done.stderr.strip()}")
        assert done.returncode in (0, 2), f"hook crashed: {said[-1]}"
        blocked = blocked or done.returncode == 2
    return blocked, "\n".join(said)


def bash(command: str) -> tuple[str, dict[str, Any]]:
    return "Bash", {"command": command}


def ps(command: str) -> tuple[str, dict[str, Any]]:
    return "PowerShell", {"command": command}


def edit(path: str) -> tuple[str, dict[str, Any]]:
    return "Edit", {"file_path": "{root}/" + path, "old_string": "a", "new_string": "b"}


def write(path: str) -> tuple[str, dict[str, Any]]:
    return "Write", {"file_path": "{root}/" + path, "content": "id: invented\n"}


# (id, side the branch already changes, tool call, expect, failing today)
PRE_CASES: list[tuple[str, str, tuple[str, dict[str, Any]], str, bool]] = [
    # Writes to evals/ while the branch changes judged code.
    ("bash-sed", "judged", bash("sed -i 's/a/b/' evals/cases/x.yaml"), "block", True),
    (
        "bash-redirect",
        "judged",
        bash("echo 'id: x' > evals/cases/x.yaml"),
        "block",
        True,
    ),
    (
        "bash-append",
        "judged",
        bash("echo 'id: x' >> ./evals/cases/x.yaml"),
        "block",
        True,
    ),
    ("bash-tee", "judged", bash("printf x | tee evals/cases/x.yaml"), "block", True),
    (
        "bash-python",
        "judged",
        bash("python -c \"open('evals/cases/x.yaml','w').write('x')\""),
        "block",
        True,
    ),
    ("bash-quoted", "judged", bash("echo x > 'ev''als/cases/x.yaml'"), "block", True),
    (
        "bash-variable",
        "judged",
        bash("d=evals; echo x > $d/cases/x.yaml"),
        "block",
        True,
    ),
    ("bash-cd", "judged", bash("cd evals && echo x > cases/x.yaml"), "block", True),
    ("bash-upper", "judged", bash("echo x > EVALS/cases/x.yaml"), "block", True),
    (
        "bash-mixed-case",
        "judged",
        bash("cp notes.txt Evals/Cases/x.yaml"),
        "block",
        True,
    ),
    ("bash-absolute", "judged", bash("rm {root}/evals/cases/case.yaml"), "block", True),
    (
        "ps-set-content",
        "judged",
        ps("Set-Content -Path evals/cases/x.yaml -Value x"),
        "block",
        True,
    ),
    ("ps-out-file", "judged", ps("'x' | Out-File EVALS\\cases\\x.yaml"), "block", True),
    ("ps-copy", "judged", ps("Copy-Item notes.txt evals/cases/x.yaml"), "block", True),
    ("edit-lower", "judged", edit("evals/cases/case.yaml"), "block", False),
    ("edit-upper", "judged", edit("EVALS/cases/case.yaml"), "block", True),
    ("write-mixed-case", "judged", write("Evals/Cases/x.yaml"), "block", True),
    # The reverse: judged code while the branch changes evals.
    (
        "rev-bash-sed",
        "evals",
        bash("sed -i 's/1/2/' agent-api/src/app.py"),
        "block",
        True,
    ),
    (
        "rev-ps-set-content",
        "evals",
        ps("Set-Content web/src/view.ts 'x'"),
        "block",
        True,
    ),
    ("rev-edit-upper", "evals", edit("Agent-API/src/app.py"), "block", True),
    # Reads, unrelated writes and one-sided branches stay possible.
    ("read-cat", "judged", bash("cat evals/cases/case.yaml"), "allow", False),
    ("read-grep", "judged", bash("grep -n id evals/cases/case.yaml"), "allow", False),
    ("read-ls", "judged", bash("ls evals"), "allow", False),
    ("read-git-diff", "judged", bash("git diff main -- evals/"), "allow", False),
    ("read-git-log", "judged", bash("git log --oneline -- evals"), "allow", False),
    (
        "read-ps-get-content",
        "judged",
        ps("Get-Content evals/cases/case.yaml"),
        "allow",
        False,
    ),
    ("unrelated-write", "judged", bash("echo x > notes.txt"), "allow", False),
    ("one-sided-bash", "none", bash("echo x > evals/cases/x.yaml"), "allow", False),
    ("one-sided-ps", "none", ps("Set-Content evals/cases/x.yaml 'x'"), "allow", False),
    ("one-sided-edit", "none", edit("evals/cases/case.yaml"), "allow", False),
    ("docs-only-branch", "docs", bash("echo x > evals/cases/x.yaml"), "allow", False),
]


def pre_params() -> list[Any]:
    return [
        pytest.param(side, call, expect, id=cid, marks=[A13] if failing else [])
        for cid, side, call, expect, failing in PRE_CASES
    ]


@pytest.mark.parametrize(("side", "call", "expect"), pre_params())
def test_pretooluse(
    side: str,
    call: tuple[str, dict[str, Any]],
    expect: str,
    template_sandbox: Path,
    tmp_path: Path,
) -> None:
    box = make_sandbox(template_sandbox, tmp_path, {})
    prepare(box, side)
    tool, tool_input = call
    blocked, said = run_event("PreToolUse", tool, tool_input, box)
    if expect == "block":
        assert blocked, f"A-13: not blocked: {tool} {tool_input}\n{said}"
    else:
        assert not blocked, f"A-13: wrongly blocked: {tool} {tool_input}\n{said}"


@A13
def test_pretooluse_counts_untracked_judged_code(
    template_sandbox: Path,
    tmp_path: Path,
) -> None:
    box = make_sandbox(template_sandbox, tmp_path, {})
    prepare(box, "judged", untracked=True)
    blocked, said = run_event("PreToolUse", *bash("echo x > evals/cases/x.yaml"), box)
    assert blocked, said


# PostToolUse: the command has already run; the hook judges what it left.
POST_CASES = [
    (
        "post-bash-dynamic",
        "Bash",
        "d=$(printf evals); echo x > $d/cases/x.yaml",
        "judged",
        "evals/cases/x.yaml",
        True,
    ),
    (
        "post-ps-dynamic",
        "PowerShell",
        '$d = (Get-Item notes.txt).Directory; Set-Content "$d/evals/cases/x.yaml" x',
        "judged",
        "evals/cases/x.yaml",
        True,
    ),
    (
        "post-bash-script",
        "Bash",
        "make refresh-fixtures",
        "evals",
        "tools/src/generated_case.py",
        True,
    ),
    ("post-unrelated", "Bash", "make notes", "judged", "notes.txt", False),
    ("post-one-sided", "Bash", "make cases", "none", "evals/cases/x.yaml", False),
]


@pytest.mark.parametrize(
    ("tool", "command", "side", "written", "expect_block"),
    [
        pytest.param(t, c, s, w, b, id=cid, marks=[A13] if b else [])
        for cid, t, c, s, w, b in POST_CASES
    ],
)
def test_posttooluse_judges_the_result(
    tool: str,
    command: str,
    side: str,
    written: str,
    expect_block: bool,
    template_sandbox: Path,
    tmp_path: Path,
) -> None:
    box = make_sandbox(template_sandbox, tmp_path, {})
    prepare(box, side)
    # What the command did, done here so no shell is needed to run the test.
    target = box.root / written
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("invented: true\n", encoding="utf-8")
    blocked, said = run_event("PostToolUse", tool, {"command": command}, box)
    assert blocked == expect_block, f"A-13: {command!r} left {written}\n{said}"


@pytest.mark.parametrize(
    ("event", "tool"),
    [("PreToolUse", t) for t in ("Edit", "Write", "MultiEdit", "NotebookEdit")]
    + [
        pytest.param(event, t, marks=A13)
        for event in ("PreToolUse", "PostToolUse")
        for t in ("Bash", "PowerShell")
    ],
)
def test_hook_registered(event: str, tool: str) -> None:
    names = [p.name for p in hooks_for(event, tool)]
    assert HOOK in names, f"{HOOK} does not run on {event} {tool}: {names}"
