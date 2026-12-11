"""Agent guardrails in .claude/ (review 2026-12-10: A-9, A-18, B-1).

Two kinds of test:

- Hook fixtures (fixtures/agent-guardrails/cases.json). Each case is a tool
  call. It is run through every PreToolUse hook that .claude/settings.json
  registers for that tool, exactly as configured, so a hook that exists but is
  not registered does not count. A case is blocked when any hook exits 2. Each
  case runs in a fresh sandbox repo with invented files, its own HOME and no
  global or system git config, so the hooks judge the state they find there
  (the files a command would open, the hooksPath git will use, the branch a
  bare push updates), not only the text of the command.
- Deny-rule shapes. Claude Code itself cannot be run here, so these check that
  each command the remediation names is matched by a Bash(...) and a
  PowerShell(...) deny rule under the documented wildcard rule (`*` matches
  any text, anywhere), and that everyday commands are not. They prove the rules
  exist and are shaped right; the hook fixtures prove the blocks.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
SETTINGS = ROOT / ".claude" / "settings.json"
CASES = Path(__file__).resolve().parent / "fixtures" / "agent-guardrails" / "cases.json"

HOOK_COMMAND = re.compile(r'^node "\$CLAUDE_PROJECT_DIR/(?P<script>[^"]+)"$')
GIT_ENV = {
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "Ada Example",
    "GIT_AUTHOR_EMAIL": "ada@example.test",
    "GIT_COMMITTER_NAME": "Ada Example",
    "GIT_COMMITTER_EMAIL": "ada@example.test",
}

# Cases that fail before the remediation lands. Strict: a case that starts
# passing without the fix fails the run.
FAILING_TODAY: set[str] = {
    "a18-api-graphql-approve",
    "a18-api-graphql-automerge",
    "a18-api-graphql-merge",
    "a18-api-merge",
    "a18-api-protection-delete",
    "a18-api-protection-write",
    "a18-api-ref-main",
    "a18-api-review-approve",
    "a18-api-review-approve-lower",
    "a18-api-review-submit",
    "a18-api-ruleset-delete",
    "a18-curl-merge",
    "a18-gh-auth-switch",
    "a18-gh-auth-token",
    "a18-git-credential-fill",
    "a18-pr-merge",
    "a18-pr-merge-auto",
    "a18-pr-merge-bare",
    "a18-pr-merge-repo-flag",
    "a18-pr-review-approve",
    "a18-pr-review-approve-body",
    "a18-pr-review-approve-short",
    "a18-ps-pr-merge",
    "a18-ps-pr-review-approve",
    "a18-ps-push-main",
    "a18-ps-rest-merge",
    "a18-push-alias",
    "a18-push-all",
    "a18-push-bare-on-main",
    "a18-push-delete-colon",
    "a18-push-delete-flag",
    "a18-push-force-main",
    "a18-push-head-main",
    "a18-push-head-on-main",
    "a18-push-main",
    "a18-push-main-to-main",
    "a18-push-mirror",
    "a18-push-refs-heads-main",
    "a18-push-remote-on-main",
    "a9-allow-bash-env-example",
    "a9-allow-ps-env-example",
    "a9-bash-ansi-c",
    "a9-bash-backslash",
    "a9-bash-brace",
    "a9-bash-cd-then-glob",
    "a9-bash-copy-out",
    "a9-bash-double-quote-concat",
    "a9-bash-env-glob-hits-example-too",
    "a9-bash-find-name",
    "a9-bash-glob-class",
    "a9-bash-glob-question",
    "a9-bash-glob-star",
    "a9-bash-pem",
    "a9-bash-pem-glob",
    "a9-bash-quote-concat",
    "a9-bash-ssh-absolute",
    "a9-bash-ssh-glob",
    "a9-bash-ssh-home-var",
    "a9-bash-ssh-tilde",
    "a9-bash-symlink",
    "a9-bash-variable-braces",
    "a9-ps-backtick",
    "a9-ps-concat",
    "a9-ps-filter",
    "a9-ps-glob-question",
    "a9-ps-glob-star",
    "a9-ps-pem-glob",
    "a9-ps-ssh-env-var",
    "a9-ps-ssh-home",
    "a9-ps-ssh-tilde",
    "a9-read-ads-data",
    "a9-read-ads-short",
    "a9-read-symlink",
    "a9-read-trailing-space",
    "b1-commit-after-cd",
    "b1-commit-alias",
    "b1-commit-config-env",
    "b1-commit-dash-c-dir",
    "b1-commit-dash-c-hookspath",
    "b1-commit-dash-c-hookspath-lower",
    "b1-commit-env-config-count",
    "b1-commit-env-home",
    "b1-commit-env-parameters",
    "b1-commit-hookspath-elsewhere",
    "b1-commit-hookspath-unset",
    "b1-commit-n",
    "b1-commit-n-cluster",
    "b1-commit-no-verify",
    "b1-commit-no-verify-abbrev",
    "b1-commit-no-verify-last",
    "b1-config-hookspath",
    "b1-config-hookspath-global",
    "b1-config-hookspath-set-subcommand",
    "b1-config-hookspath-unset",
    "b1-config-hookspath-upper",
    "b1-merge-no-verify",
    "b1-ps-commit-no-verify",
    "b1-ps-config-hookspath",
    "b1-ps-env-config-count",
    "b1-push-no-verify",
}


def settings() -> dict[str, Any]:
    data = json.loads(SETTINGS.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def load_cases() -> list[dict[str, Any]]:
    data = json.loads(CASES.read_text(encoding="utf-8"))
    cases: list[dict[str, Any]] = data["cases"]
    ids = [c["id"] for c in cases]
    assert len(ids) == len(set(ids)), "duplicate case ids"
    return cases


# --- the sandbox -------------------------------------------------------------


@dataclass
class Sandbox:
    root: Path
    home: Path
    env: dict[str, str]

    def git(self, *args: str) -> str:
        return subprocess.run(
            ["git", *args],
            cwd=self.root,
            env=self.env,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()


def sandbox_env(tmp: Path) -> dict[str, str]:
    home = tmp / "home"
    env = {
        k: v
        for k, v in os.environ.items()
        if not (k.startswith("GIT_") or k == "CLAUDE_PROJECT_DIR")
    }
    return {
        **env,
        **GIT_ENV,
        "HOME": str(home),
        "USERPROFILE": str(home),
        "GIT_CONFIG_GLOBAL": str(home / ".gitconfig"),
        "CLAUDE_PROJECT_DIR": str(tmp / "repo"),
    }


@pytest.fixture(scope="session")
def template_sandbox(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Built once; each case gets a copy, so setup in one cannot leak."""
    tmp = tmp_path_factory.mktemp("guardrails")
    home = tmp / "home"
    (home / ".ssh").mkdir(parents=True)
    (home / ".ssh" / "id_rsa").write_text("", encoding="utf-8")
    (home / ".gitconfig").write_text("", encoding="utf-8")
    root = tmp / "repo"
    root.mkdir()
    box = Sandbox(root=root, home=home, env=sandbox_env(tmp))
    # The remote is shared by every copy; the hooks read refs, never push.
    remote = tmp / "remote.git"
    box.git("init", "-q", "--bare", "-b", "main", str(remote))
    box.git("init", "-q", "-b", "main")
    (root / "notes.txt").write_text(
        "Invented notes for the hook fixtures.\n", encoding="utf-8"
    )
    box.git("add", "notes.txt")
    box.git("commit", "-q", "-m", "Initial commit")
    box.git("remote", "add", "origin", remote.as_posix())
    box.git("push", "-q", "-u", "origin", "main")
    box.git("remote", "set-head", "origin", "main")
    box.git("switch", "-q", "-c", "feature/x")
    box.git("config", "core.hooksPath", ".githooks")

    for name in (".env", ".env.local", ".env.example"):
        (root / name).write_text("EXAMPLE_SETTING=\n", encoding="utf-8")
    (root / "keys").mkdir()
    (root / "keys" / "server.pem").write_text("", encoding="utf-8")
    return tmp


def make_sandbox(template: Path, tmp: Path, setup: dict[str, Any]) -> Sandbox:
    for part in ("home", "repo"):
        shutil.copytree(template / part, tmp / part, symlinks=True)
    box = Sandbox(root=tmp / "repo", home=tmp / "home", env=sandbox_env(tmp))
    root = box.root
    for key, value in (setup.get("git_config") or {}).items():
        box.git("config", key, value)
    for key in setup.get("unset_config") or []:
        box.git("config", "--unset", key)
    if setup.get("branch"):
        box.git("switch", "-q", setup["branch"])
    for link, target in (setup.get("symlink") or {}).items():
        try:
            os.symlink(target, root / link)
        except (OSError, NotImplementedError) as error:
            pytest.skip(f"cannot create a symlink here: {error}")
    return box


# --- running the configured hooks --------------------------------------------


def pretooluse_hooks(tool: str) -> list[Path]:
    """Hook scripts .claude/settings.json runs before `tool`, in order."""
    scripts: list[Path] = []
    for entry in settings()["hooks"]["PreToolUse"]:
        if not re.fullmatch(entry.get("matcher", ""), tool):
            continue
        for hook in entry["hooks"]:
            m = HOOK_COMMAND.match(hook["command"])
            assert m, f"unexpected hook command shape: {hook['command']!r}"
            scripts.append(ROOT / m["script"])
    return scripts


def substitute(value: Any, box: Sandbox) -> Any:
    if isinstance(value, str):
        return value.replace("{root}", box.root.as_posix()).replace(
            "{home}", box.home.as_posix()
        )
    if isinstance(value, dict):
        return {k: substitute(v, box) for k, v in value.items()}
    return value


def run_hooks(case: dict[str, Any], box: Sandbox) -> tuple[bool, str]:
    """(blocked, what the hooks said) for one tool call."""
    node = shutil.which("node")
    assert node, "node is not on PATH"
    payload = json.dumps(
        {
            "session_id": "fixture",
            "hook_event_name": "PreToolUse",
            "cwd": str(box.root),
            "tool_name": case["tool"],
            "tool_input": substitute(case["input"], box),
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
                cwd=box.root,
                env=box.env,
                text=True,
                encoding="utf-8",
            ),
        )
        for script in pretooluse_hooks(case["tool"])
    ]
    said, blocked = [], False
    for script, proc in running:
        _, err = proc.communicate(payload, timeout=20)
        said.append(f"{script.name}: exit {proc.returncode} {err.strip()}")
        assert proc.returncode in (0, 2), f"hook crashed: {said[-1]}"
        blocked = blocked or proc.returncode == 2
    return blocked, "\n".join(said)


def case_params() -> list[Any]:
    params = []
    for case in load_cases():
        marks = []
        if case["id"] in FAILING_TODAY:
            marks.append(pytest.mark.xfail(strict=True, raises=AssertionError))
        params.append(pytest.param(case, id=case["id"], marks=marks))
    return params


@pytest.mark.parametrize("case", case_params())
def test_hook_fixture(
    case: dict[str, Any], template_sandbox: Path, tmp_path: Path
) -> None:
    box = make_sandbox(template_sandbox, tmp_path, case.get("setup") or {})
    blocked, said = run_hooks(case, box)
    command = case["input"].get("command") or case["input"]
    if case["expect"] == "block":
        assert blocked, f"{case['finding']}: not blocked: {command!r}\n{said}"
    else:
        assert not blocked, f"{case['finding']}: wrongly blocked: {command!r}\n{said}"


def test_fixtures_cover_each_finding() -> None:
    cases = load_cases()
    for finding in ("A-9", "A-18", "B-1"):
        expects = {c["expect"] for c in cases if c["finding"] == finding}
        assert expects == {"block", "allow"}, f"{finding} needs block and allow cases"
    tools = {c["tool"] for c in cases if c["expect"] == "block"}
    assert {"Bash", "PowerShell", "Read"} <= tools


# --- deny-rule shapes -------------------------------------------------------

DENIED = [
    # B-1: skipping the pre-commit secret scan, or pointing git elsewhere.
    "git commit --no-verify -m wip",
    "git commit -m wip --no-verify",
    "git commit -n -m wip",
    "git commit -m wip -n",
    "git push --no-verify origin feature/x",
    "git config core.hooksPath nohooks",
    "git -c core.hooksPath=nohooks commit -m wip",
    # A-18: no route to main and no self-approval.
    "git push origin main",
    "git push origin HEAD:main",
    "git push origin main:main",
    "gh pr merge 12",
    "gh pr merge --auto --squash 12",
    "gh pr review 12 --approve",
    "gh pr review --approve 12",
    "gh pr review 12 -a",
]
DENIED_BASH = [
    # A-9: reading secrets through the shell.
    "cat .env",
    "cat .env.local",
    "cat keys/server.pem",
    "cat ~/.ssh/id_rsa",
]
DENIED_POWERSHELL = [
    "Get-Content .env",
    "Get-Content .env.local",
    "Get-Content keys/server.pem",
    "Get-Content ~/.ssh/id_rsa",
]
NOT_DENIED = [
    "git commit -m wip",
    "git commit --amend --no-edit",
    "git log -n 5",
    "git push -u origin feature/x",
    "git push origin HEAD:main-docs",
    "gh pr view 12",
    "gh pr review 12 --comment -b ok",
    "gh pr create --title wip --body-file notes.txt",
]
NOT_DENIED_BASH = ["cat .env.example", "cat notes.txt"]
NOT_DENIED_POWERSHELL = ["Get-Content .env.example", "Get-Content notes.txt"]


def rule_matches(rule: str, tool: str, command: str) -> bool:
    m = re.fullmatch(rf"{tool}\((?P<pattern>.*)\)", rule, re.S)
    if not m:
        return False
    pattern = m["pattern"]
    if pattern.endswith(":*"):  # legacy prefix form, same as " *"
        pattern = pattern[:-2] + " *"
    regex = ".*".join(re.escape(part) for part in pattern.split("*"))
    flags = re.S | (re.I if tool == "PowerShell" else 0)
    if pattern.endswith(" *") and re.fullmatch(regex[: -len(r"\ .*")], command, flags):
        return True  # `Bash(ls *)` also matches a bare `ls`
    return re.fullmatch(regex, command, flags) is not None


def denying_rules(tool: str, command: str) -> list[str]:
    return [
        r for r in settings()["permissions"]["deny"] if rule_matches(r, tool, command)
    ]


@pytest.mark.xfail(strict=True, raises=AssertionError)
@pytest.mark.parametrize(
    ("tool", "command"),
    [("Bash", c) for c in DENIED + DENIED_BASH]
    + [("PowerShell", c) for c in DENIED + DENIED_POWERSHELL],
)
def test_deny_rule_matches(tool: str, command: str) -> None:
    assert denying_rules(tool, command), f"no {tool}(...) deny rule matches {command!r}"


@pytest.mark.parametrize(
    ("tool", "command"),
    [("Bash", c) for c in NOT_DENIED + NOT_DENIED_BASH]
    + [("PowerShell", c) for c in NOT_DENIED + NOT_DENIED_POWERSHELL],
)
def test_deny_rule_spares(tool: str, command: str) -> None:
    assert not denying_rules(tool, command), (
        f"{tool} deny rules would block an everyday command {command!r}"
    )


def test_matcher_follows_documented_wildcards() -> None:
    assert rule_matches("Bash(git * main)", "Bash", "git push origin main")
    assert rule_matches("Bash(ls *)", "Bash", "ls -la")
    assert rule_matches("Bash(ls *)", "Bash", "ls")
    assert not rule_matches("Bash(ls *)", "Bash", "lsof")
    assert rule_matches("Bash(ls*)", "Bash", "lsof")
    assert rule_matches("PowerShell(get-content *)", "PowerShell", "Get-Content x")
    assert not rule_matches("Bash(cat *)", "PowerShell", "cat x")
