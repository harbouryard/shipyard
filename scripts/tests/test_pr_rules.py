"""The "pr rules" check (review 2026-12-10: A-3, A-13, B-4, B-8).

scripts/pr_rules.py compares a pull request's diff with main and fails when:

- ``evals-with-judged-code`` (A-13): the diff touches evals/ and code the
  evals judge (agent-api, tools, contracts, web; Markdown docs excluded).
  Paths are compared in lower case. A label never passes this rule.
- ``claude-settings-loosened`` (B-4): .claude/settings.json's deny, ask or
  hooks entries are not a superset of main's, or it turns hooks or permission
  prompts off (``disableAllHooks``, ``defaultMode``).
- ``guardrail-file-changed`` (B-4): an existing file under .claude/hooks/ or
  .githooks/, or one of the check's own files, is changed, deleted or loses
  its mode. Whether a change weakens a hook cannot be read from its text, so
  every change counts.
- ``accepted-adr-edited`` (B-8): an ADR accepted on main changes beyond its
  status line, is deleted, or leaves Accepted for anything but
  ``Superseded by NNNN`` or ``Deprecated``. A label never passes this rule.
- ``spec-not-approved`` (A-3): the diff touches judged code and no commit in
  ``base..head`` has a ``Spec: specs/<id>`` trailer naming a spec approved,
  with a plan, on main. A label never passes this rule; ``--local`` prints a
  notice instead.

The two B-4 rules pass with the ``platform-approved`` label, but only when it
was added by a login in main's .github/platform-owners, after the last push,
and not removed since.

The script's interface, fixed here:

    pr_rules.py --base REV --head REV [--label-events FILE --pushed-at ISO] [--local]

- It reads the repository in the current directory, compares
  ``base...head`` and treats head's files as data only.
- ``--label-events``: a JSON list shaped like GitHub's issue events
  (``event``, ``label.name``, ``actor.login``, ``created_at``).
- ``--local``: no labels exist, so the label rules print
  ``needs platform label in CI`` and do not fail (`make verify` preflight).
- Exit 0 and ``pr rules passed`` when every rule passes; exit 1 with, per
  failed rule, ``pr rules FAILED: <rule>`` and ``rule:``, ``files:`` and
  ``split:`` lines; exit 2 when it cannot read the repository.

Each fixture PR (fixtures/pr-rules/cases.json) is a sandbox repository built
with git plumbing, so file modes and path case are exactly what the case says
on every platform. Every name and login in it is invented (ADR 0005).
"""

from __future__ import annotations

import copy
import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "pr_rules.py"
CASES = Path(__file__).resolve().parent / "fixtures" / "pr-rules" / "cases.json"
WORKFLOW = ROOT / ".github" / "workflows" / "pr-rules.yml"
REQUIRED_CHECKS = ROOT / ".github" / "settings" / "required-checks.json"
CHECK_NAME = "pr rules"
RULES = (
    "evals-with-judged-code",
    "claude-settings-loosened",
    "guardrail-file-changed",
    "accepted-adr-edited",
    "spec-not-approved",
)

GIT_ENV = {
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "Ada Example",
    "GIT_AUTHOR_EMAIL": "ada@example.test",
    "GIT_COMMITTER_NAME": "Ada Example",
    "GIT_COMMITTER_EMAIL": "ada@example.test",
}


def load() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(CASES.read_text(encoding="utf-8"))
    ids = [c["id"] for c in data["cases"]]
    assert len(ids) == len(set(ids)), "duplicate case ids"
    return data


# --- building a fixture PR ---------------------------------------------------


class Repo:
    def __init__(self, root: Path, home: Path) -> None:
        self.root = root
        env = {
            k: v
            for k, v in os.environ.items()
            if not (k.startswith("GIT_") or k == "CLAUDE_PROJECT_DIR")
        }
        self.env = {
            **env,
            **GIT_ENV,
            "HOME": str(home),
            "USERPROFILE": str(home),
            "GIT_CONFIG_GLOBAL": str(home / ".gitconfig"),
        }

    def git(self, *args: str, data: bytes | None = None) -> str:
        done = subprocess.run(
            ["git", *args],
            cwd=self.root,
            env=self.env,
            input=data,
            check=True,
            capture_output=True,
        )
        return done.stdout.decode("utf-8").strip()

    def build(self, commits: list[tuple[str, int | None, dict[str, Any], str]]) -> None:
        """Write commits with one `git fast-import`, so a case costs one process.

        Each commit is (branch, parent's 1-based position or None, files,
        message); a file is text, {"content", "mode"} or None to delete it.
        fast-import stores
        bytes as given: no line-ending filter, and modes and path case exactly
        as written, on every platform.
        """
        out = bytearray()

        def data(raw: bytes) -> None:
            out.extend(b"data %d\n" % len(raw) + raw + b"\n")

        for mark, (branch, parent, files, message) in enumerate(commits, start=1):
            out.extend(f"commit refs/heads/{branch}\nmark :{mark}\n".encode())
            out.extend(b"committer Ada Example <ada@example.test> 1764583200 +0000\n")
            data(message.encode("utf-8"))
            if parent is not None:
                out.extend(f"from :{parent}\n".encode())
            for path, spec in files.items():
                if spec is None:
                    out.extend(f"D {path}\n".encode())
                    continue
                if isinstance(spec, str):
                    spec = {"content": spec}
                out.extend(f"M {spec.get('mode', '100644')} inline {path}\n".encode())
                data(spec["content"].encode("utf-8"))
            out.extend(b"\n")
        self.git("fast-import", "--quiet", "--done", data=bytes(out) + b"done\n")


def edit_settings(
    settings: dict[str, Any], ops: list[dict[str, Any]]
) -> dict[str, Any]:
    out = copy.deepcopy(settings)
    for op in ops:
        *parents, last = op["path"]
        node: Any = out
        for key in parents:
            node = node[key]
        if op["op"] == "set":
            node[last] = op["value"]
        elif op["op"] == "delete":
            del node[last]
        elif op["op"] == "add":
            node[last].append(op["value"])
        elif op["op"] == "remove":
            node[last].remove(op["value"])
        else:
            raise ValueError(op)
    return out


def settings_text(settings: dict[str, Any]) -> str:
    return json.dumps(settings, indent=2) + "\n"


def build(tmp: Path, data: dict[str, Any], case: dict[str, Any]) -> Repo:
    home = tmp / "home"
    home.mkdir()
    (home / ".gitconfig").write_text("", encoding="utf-8")
    root = tmp / "repo"
    root.mkdir()
    repo = Repo(root, home)
    repo.git("init", "-q", "-b", "main")
    # Windows sets core.ignorecase, which would fold EVALS/ into evals/.
    repo.git("config", "core.ignorecase", "false")
    base_files = dict(data["base_files"])
    base_files[".claude/settings.json"] = settings_text(data["base_settings"])
    head_files = dict(case.get("head") or {})
    if case.get("settings"):
        head_files[".claude/settings.json"] = settings_text(
            edit_settings(data["base_settings"], case["settings"])
        )
    commits: list[tuple[str, int | None, dict[str, Any], str]] = [
        ("main", None, base_files, "Invented base"),
        ("pr", 1, head_files, case.get("message", data["pr_message"])),
    ]
    if case.get("main_after"):
        commits.append(("main", 1, case["main_after"], "Invented later main"))
    repo.build(commits)
    return repo


def run_check(
    repo: Repo, tmp: Path, data: dict[str, Any], case: dict[str, Any]
) -> subprocess.CompletedProcess[str]:
    args = [sys.executable, str(SCRIPT), "--base", "main", "--head", "pr"]
    if case.get("labels") is not None:
        events = [
            {
                "event": e["event"],
                "label": {"name": e.get("name", data["label"])},
                "actor": {"login": e["login"]},
                "created_at": e["at"],
            }
            for e in case["labels"]
        ]
        events_file = tmp / "label-events.json"
        events_file.write_text(json.dumps(events), encoding="utf-8")
        args += ["--label-events", str(events_file), "--pushed-at", case["pushed_at"]]
    if case.get("local"):
        args.append("--local")
    return subprocess.run(
        args,
        cwd=repo.root,
        env=repo.env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )


def case_params() -> list[Any]:
    return [pytest.param(c, id=c["id"]) for c in load()["cases"]]


@pytest.mark.parametrize("case", case_params())
def test_fixture_pr(case: dict[str, Any], tmp_path: Path) -> None:
    data = load()
    repo = build(tmp_path, data, case)
    done = run_check(repo, tmp_path, data, case)
    out = done.stdout + done.stderr
    expect = case["expect"]
    assert done.returncode == expect["exit"], (
        f"exit {done.returncode}, expected {expect['exit']}\n{out}"
    )
    for rule in RULES:
        failed = f"pr rules FAILED: {rule}" in out
        assert failed == (rule in expect["rules"]), (
            f"{rule}: {'reported' if failed else 'not reported'}\n{out}"
        )
    if expect["rules"]:
        for line in ("rule:", "files:", "split:"):
            assert out.count(line) >= len(expect["rules"]), f"no {line!r} line\n{out}"
    else:
        assert "FAILED" not in out, out
    for path in expect.get("files", []):
        assert path in out, f"{path} not named\n{out}"
    for text in expect.get("contains", []):
        assert text in out, f"{text!r} not printed\n{out}"


def test_fixtures_cover_each_rule() -> None:
    cases = load()["cases"]
    for rule in RULES:
        assert any(rule in c["expect"]["rules"] for c in cases), f"no failing {rule}"
    for finding in ("A-13", "B-4", "B-8", "A-3"):
        exits = {c["expect"]["exit"] for c in cases if c["finding"] == finding}
        assert exits == {0, 1}, f"{finding} needs passing and failing PRs"


def test_unreadable_base_exits_2(tmp_path: Path) -> None:
    data = load()
    case = {"id": "x", "head": {"notes.txt": "x\n"}}
    repo = build(tmp_path, data, case)
    done = subprocess.run(
        [sys.executable, str(SCRIPT), "--base", "no-such-ref", "--head", "pr"],
        cwd=repo.root,
        env=repo.env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    out = done.stdout + done.stderr
    assert done.returncode == 2, out
    assert "no-such-ref" in out, f"the error does not name the base: {out}"


def test_owners_file_lists_logins() -> None:
    owners = ROOT / ".github" / "platform-owners"
    assert owners.is_file(), ".github/platform-owners is missing"
    logins = [
        line.strip()
        for line in owners.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]
    assert logins, "no platform owner listed"
    assert all(re.fullmatch(r"[A-Za-z0-9-]+", x) for x in logins), logins
    codeowners = (ROOT / ".github" / "CODEOWNERS").read_text(encoding="utf-8")

    def owner(pattern: str) -> str | None:
        found = re.search(rf"^{re.escape(pattern)}\s+(@\S+)\s*$", codeowners, re.M)
        return found.group(1) if found else None

    assert owner("/.github/platform-owners"), (
        "CODEOWNERS names no owner for .github/platform-owners"
    )
    assert owner("/.github/platform-owners") == owner("/.claude/"), (
        "CODEOWNERS must give .github/platform-owners to the team that owns .claude/"
    )


# --- the CI job -------------------------------------------------------------


def workflow() -> dict[Any, Any]:
    assert WORKFLOW.is_file(), f"{WORKFLOW.relative_to(ROOT)} is missing"
    data = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def test_workflow_job_is_named_pr_rules() -> None:
    names = [job.get("name") for job in workflow()["jobs"].values()]
    assert CHECK_NAME in names, names


def test_workflow_runs_mains_copy_on_every_label_and_push() -> None:
    # PyYAML reads the key `on` as True.
    on = workflow().get(True) or workflow().get("on")
    assert isinstance(on, dict) and "pull_request_target" in on, (
        "the check must come from main (pull_request_target), so a PR cannot edit"
        " its own judge"
    )
    types = set((on["pull_request_target"] or {}).get("types") or [])
    assert {"opened", "synchronize", "reopened", "labeled", "unlabeled"} <= types


def test_workflow_never_runs_pr_code() -> None:
    wf = workflow()
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "secrets." not in text, "the job that reads PR data must hold no secret"
    perms = [wf.get("permissions") or {}] + [
        job.get("permissions") or {} for job in wf["jobs"].values()
    ]
    for p in perms:
        assert isinstance(p, dict), p
        assert all(v in ("read", "none") for v in p.values()), p
    for job in wf["jobs"].values():
        for step in job.get("steps", []):
            ref = str((step.get("with") or {}).get("ref", ""))
            assert "head" not in ref, f"checks out the PR head: {step}"
            run = step.get("run", "")
            if "pr_rules.py" in run:
                assert "--head" in run and "--base" in run, run


def test_check_listed_for_branch_protection() -> None:
    assert REQUIRED_CHECKS.is_file(), ".github/settings/required-checks.json missing"
    listed = json.loads(REQUIRED_CHECKS.read_text(encoding="utf-8"))["contexts"]
    assert set(listed) == {"verify", "evals", "secret scan", CHECK_NAME}
    # The template's self-test runs only in the template repository, so a
    # project never lists it (copier.yml excludes the template-only file).
    template_only = REQUIRED_CHECKS.with_name("template-required-checks.json")
    if template_only.exists():
        extra = json.loads(template_only.read_text(encoding="utf-8"))["contexts"]
        assert extra == ["template self-test"]
    for area in (".github/AREA.md", ".github/AREA.md.jinja"):
        if area.endswith(".jinja") and not (ROOT / area).exists():
            continue  # twins exist only in the template, not in a rendered project
        text = (ROOT / area).read_text(encoding="utf-8")
        assert f"`{CHECK_NAME}`" in text, f"{area} does not list `{CHECK_NAME}`"


# --- the repo settings check knows the required checks --------------------------

REPO = "example-org/example-repo"


def load_settings_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "check_repo_settings_for_pr_rules", ROOT / "scripts" / "check_repo_settings.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def required_check_failures(protection: Any, rulesets: list[Any]) -> list[str]:
    assert REQUIRED_CHECKS.is_file(), ".github/settings/required-checks.json missing"
    api = f"repos/{REPO}"
    answers: dict[str, Any] = {
        api: {"default_branch": "main", "full_name": REPO},
        f"{api}/branches/main/protection": protection,
        f"{api}/rulesets?includes_parents=true": [{"id": r["id"]} for r in rulesets],
    }
    for r in rulesets:
        answers[f"{api}/rulesets/{r['id']}?includes_parents=true"] = r

    def run(path: str) -> Any:
        return copy.deepcopy(answers.get(path))

    module = load_settings_script()
    try:
        failures = module.check(REPO, run=run, required_checks=contexts())
    except Exception as error:  # an unread fixture setting is a test failure
        raise AssertionError(f"check() raised {error!r}") from error
    return [f for f in failures if f.startswith("required_checks:")]


def contexts() -> list[str]:
    assert REQUIRED_CHECKS.is_file(), ".github/settings/required-checks.json missing"
    listed: list[str] = json.loads(REQUIRED_CHECKS.read_text(encoding="utf-8"))[
        "contexts"
    ]
    return listed


def test_settings_check_flags_missing_required_check() -> None:
    present = [c for c in contexts() if c != CHECK_NAME]
    protection = {"required_status_checks": {"strict": True, "contexts": present}}
    failures = required_check_failures(protection, [])
    assert failures and CHECK_NAME in failures[0], failures


def test_settings_check_accepts_protection_or_ruleset() -> None:
    protection = {
        "required_status_checks": {
            "contexts": [],
            "checks": [{"context": c, "app_id": None} for c in contexts()],
        }
    }
    assert required_check_failures(protection, []) == []
    ruleset = {
        "id": 7,
        "target": "branch",
        "enforcement": "active",
        "bypass_actors": [],
        "conditions": {"ref_name": {"include": ["~DEFAULT_BRANCH"], "exclude": []}},
        "rules": [
            {
                "type": "required_status_checks",
                "parameters": {
                    "required_status_checks": [{"context": c} for c in contexts()]
                },
            }
        ],
    }
    assert required_check_failures(None, [ruleset]) == []
    evaluate = {**ruleset, "enforcement": "evaluate"}
    assert required_check_failures(None, [evaluate]), "an evaluate ruleset counted"


# --- the local half: make verify and make pr-rules ------------------------------


def test_verify_preflight_runs_pr_rules_locally() -> None:
    spec = importlib.util.spec_from_file_location(
        "verify_for_pr_rules", ROOT / "scripts" / "verify.py"
    )
    assert spec and spec.loader
    verify = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(verify)
    stages = dict(verify.stages(list(verify.PACKAGES)))
    commands = [" ".join(map(str, cmd)) for cmd in stages["preflight"]]
    assert any("scripts/pr_rules.py" in c and "--local" in c for c in commands), (
        commands
    )


def test_make_target() -> None:
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    assert re.search(r"^pr-rules:", makefile, re.M), "no `make pr-rules` target"


def test_local_settings_are_gitignored() -> None:
    done = subprocess.run(
        ["git", "check-ignore", "-q", "--no-index", ".claude/settings.local.json"],
        cwd=ROOT,
        capture_output=True,
    )
    assert done.returncode == 0, ".claude/settings.local.json is not gitignored"
