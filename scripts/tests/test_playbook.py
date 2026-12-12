"""The playbook loop (ADR 0016): helper, workflows and skills.

scripts/playbook.py decides what the workflows act on and which agent
changes they reject; it is tested on scratch git repositories. The workflow
tests pin the containment the spec relies on: the agent step never holds the
bot token or a push tool, runs only on pushes to main (or same-repo PRs for
review), and every PR is opened by a deterministic step.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "playbook.py"
WORKFLOWS = ROOT / ".github" / "workflows"
SKILLS = ROOT / ".claude" / "skills"
ACTION = "anthropics/claude-code-action@"
LOOP = ("playbook-spec.yml", "playbook-build.yml", "playbook-review.yml")


# --- scratch repositories ------------------------------------------------------


class Repo:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.env = {
            **{k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": str(root / ".gitconfig-test"),
            "GIT_AUTHOR_NAME": "Ada Example",
            "GIT_AUTHOR_EMAIL": "ada@example.test",
            "GIT_COMMITTER_NAME": "Ada Example",
            "GIT_COMMITTER_EMAIL": "ada@example.test",
        }
        root.mkdir(parents=True, exist_ok=True)
        self.git("init", "-q", "-b", "main")
        self.git("config", "core.autocrlf", "false")
        (root / ".gitignore").write_text(".gitconfig-test\n", encoding="utf-8")

    def git(self, *args: str) -> str:
        done = subprocess.run(
            ["git", *args],
            cwd=self.root,
            env=self.env,
            check=True,
            capture_output=True,
            text=True,
        )
        return done.stdout.strip()

    def commit(self, files: Mapping[str, str | None], message: str = "x") -> str:
        for rel, text in files.items():
            path = self.root / rel
            if text is None:
                path.unlink()
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", message)
        return self.git("rev-parse", "HEAD")

    def run(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            cwd=self.root,
            env=self.env,
            capture_output=True,
            text=True,
            timeout=60,
        )

    def ids(self, *args: str) -> list[str]:
        done = self.run(*args)
        assert done.returncode == 0, done.stderr
        result: list[str] = json.loads(done.stdout)
        return result


def spec(status: str) -> str:
    return f"---\nstatus: {status}\n---\n\n# Invented spec\n"


@pytest.fixture
def repo(tmp_path: Path) -> Repo:
    r = Repo(tmp_path / "repo")
    r.commit({"intent/README.md": "# intent\n", "intent/TEMPLATE.md": "t\n"}, "base")
    return r


def test_new_intent_needs_a_spec(repo: Repo) -> None:
    before = repo.git("rev-parse", "HEAD")
    after = repo.commit({"intent/notice-limit.md": "i\n", "notes.txt": "n\n"})
    assert repo.ids("intents", "--before", before, "--after", after) == ["notice-limit"]


def test_intent_with_a_spec_and_templates_are_skipped(repo: Repo) -> None:
    repo.commit({"specs/has-spec/spec.md": spec("draft")})
    before = repo.git("rev-parse", "HEAD")
    after = repo.commit(
        {
            "intent/has-spec.md": "i\n",
            "intent/TEMPLATE.md": "changed\n",
            "intent/Bad_Id.md": "i\n",
            "intent/nested/deep.md": "i\n",
        }
    )
    assert repo.ids("intents", "--before", before, "--after", after) == []


def test_deleted_intent_is_ignored(repo: Repo) -> None:
    repo.commit({"intent/gone.md": "i\n"})
    before = repo.git("rev-parse", "HEAD")
    after = repo.commit({"intent/gone.md": None})
    assert repo.ids("intents", "--before", before, "--after", after) == []


def test_zero_before_compares_with_parent(repo: Repo) -> None:
    after = repo.commit({"intent/first.md": "i\n"})
    assert repo.ids("intents", "--before", "0" * 40, "--after", after) == ["first"]
    assert repo.ids("intents", "--before", "f" * 40, "--after", after) == ["first"]


def test_spec_that_becomes_approved_is_built(repo: Repo) -> None:
    repo.commit({"specs/a/spec.md": spec("draft"), "specs/a/plan.md": "p\n"})
    before = repo.git("rev-parse", "HEAD")
    after = repo.commit({"specs/a/spec.md": spec("approved")})
    assert repo.ids("approved", "--before", before, "--after", after) == ["a"]


def test_new_spec_merged_approved_is_built(repo: Repo) -> None:
    before = repo.git("rev-parse", "HEAD")
    after = repo.commit({"specs/b/spec.md": spec("approved"), "specs/b/plan.md": "p\n"})
    assert repo.ids("approved", "--before", before, "--after", after) == ["b"]


@pytest.mark.parametrize(
    ("before_files", "after_files"),
    [
        pytest.param(
            {"specs/c/spec.md": spec("approved"), "specs/c/plan.md": "p\n"},
            {"specs/c/spec.md": spec("approved") + "\nMore.\n"},
            id="edit-of-approved-spec",
        ),
        pytest.param(
            {},
            {"specs/c/spec.md": spec("draft"), "specs/c/plan.md": "p\n"},
            id="draft",
        ),
        pytest.param({}, {"specs/c/spec.md": spec("approved")}, id="no-plan"),
        pytest.param(
            {},
            {"specs/c/spec.md": "status: approved\n", "specs/c/plan.md": "p\n"},
            id="status-outside-front-matter",
        ),
        pytest.param(
            {},
            {"specs/C_c/spec.md": spec("approved"), "specs/C_c/plan.md": "p\n"},
            id="bad-id",
        ),
    ],
)
def test_spec_not_built(
    repo: Repo, before_files: dict[str, str], after_files: dict[str, str]
) -> None:
    if before_files:
        repo.commit(before_files)
    before = repo.git("rev-parse", "HEAD")
    after = repo.commit(after_files)
    assert repo.ids("approved", "--before", before, "--after", after) == []


@pytest.mark.parametrize(
    "path",
    [
        ".claude/settings.json",
        ".github/workflows/ci.yml",
        ".githooks/pre-push",
        "docs/adr/0099-x.md",
        "intent/x.md",
        "specs/a/spec.md",
        "lessons/x.md",
        "agent-api/CLAUDE.md",
        "CLAUDE.md",
        "scripts/pr_rules.py",
        "scripts/playbook.py",
        "REVIEW.md",
        ".gitleaks.toml",
        ".Claude/hooks/x.mjs",
    ],
)
def test_agent_may_not_change_guarded_path(repo: Repo, path: str) -> None:
    base = repo.git("rev-parse", "HEAD")
    target = repo.root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("changed by an agent\n", encoding="utf-8")
    done = repo.run("check-paths", "--base", base)
    assert done.returncode == 1, done.stdout
    assert f"playbook FAILED: {path}" in done.stdout


def test_agent_code_changes_pass(repo: Repo) -> None:
    repo.commit({"tools/src/tool.py": "VALUE = 1\n"})
    base = repo.git("rev-parse", "HEAD")
    (repo.root / "tools/src/tool.py").write_text("VALUE = 2\n", encoding="utf-8")
    (repo.root / "evals/cases").mkdir(parents=True)
    (repo.root / "evals/cases/new.yaml").write_text("id: x\n", encoding="utf-8")
    done = repo.run("check-paths", "--base", base)
    assert done.returncode == 0, done.stdout
    assert done.stdout.split() == ["evals/cases/new.yaml", "tools/src/tool.py"]


def test_only_limits_changes_to_a_prefix(repo: Repo) -> None:
    base = repo.git("rev-parse", "HEAD")
    (repo.root / "specs/a").mkdir(parents=True)
    (repo.root / "specs/a/spec.md").write_text(spec("draft"), encoding="utf-8")
    assert repo.run("check-paths", "--base", base, "--only", "specs/a/").returncode == 0
    (repo.root / "notes.txt").write_text("x\n", encoding="utf-8")
    done = repo.run("check-paths", "--base", base, "--only", "specs/a/")
    assert done.returncode == 1
    assert "playbook FAILED: notes.txt" in done.stdout


def test_ready_checks_the_dispatched_id(repo: Repo) -> None:
    repo.commit(
        {
            "intent/new.md": "i\n",
            "intent/done.md": "i\n",
            "specs/done/spec.md": spec("draft"),
            "specs/done/plan.md": "p\n",
            "specs/ok/spec.md": spec("approved"),
            "specs/ok/plan.md": "p\n",
            "specs/noplan/spec.md": spec("approved"),
        }
    )
    cases = [
        ("spec", "new", 0, "may run"),
        ("spec", "done", 1, "exists already"),
        ("spec", "missing", 1, "intent/missing.md is not on main"),
        ("spec", "../etc", 1, "an id is lower case"),
        ("spec", "x; rm -rf /", 1, "an id is lower case"),
        ("build", "ok", 0, "may run"),
        ("build", "done", 1, "is not approved"),
        ("build", "noplan", 1, "plan.md is not on main"),
        ("build", "missing", 1, "is not approved"),
    ]
    for step, ident, code, text in cases:
        done = repo.run("ready", step, "--id", ident)
        assert done.returncode == code, (step, ident, done.stdout)
        assert text in done.stdout, (step, ident, done.stdout)


# --- workflows -------------------------------------------------------------------


def workflow(name: str) -> dict[Any, Any]:
    data: dict[Any, Any] = yaml.safe_load((WORKFLOWS / name).read_text("utf-8"))
    return data


def triggers(wf: dict[Any, Any]) -> dict[str, Any]:
    on: dict[str, Any] = wf["on"] if "on" in wf else wf[True]  # PyYAML: `on` is True
    return on


def steps(wf: dict[Any, Any]) -> list[dict[str, Any]]:
    return [s for job in wf["jobs"].values() for s in job.get("steps", [])]


@pytest.mark.parametrize("name", LOOP)
def test_loop_workflow_containment(name: str) -> None:
    wf = workflow(name)
    text = (WORKFLOWS / name).read_text(encoding="utf-8")
    assert "pull_request_target" not in triggers(wf), name
    assert wf["permissions"] == {"contents": "read"}, name
    agent = [s for s in steps(wf) if str(s.get("uses", "")).startswith(ACTION)]
    assert len(agent) == 1, f"{name}: one agent step"
    inputs = agent[0]["with"]
    assert inputs["github_token"] == "${{ github.token }}", name
    # Spec and build are dispatched by their own push job as github-actions;
    # review needs no bot. Never every bot.
    want = None if name == "playbook-review.yml" else "github-actions"
    assert inputs.get("allowed_bots") == want, name
    args = inputs["claude_args"]
    assert "--allowedTools" in args and "--max-turns" in args, name
    assert "--model ${{ vars.PLAYBOOK_MODEL || 'claude-opus-5-5' }}" in args, name
    for banned in ("git push", "git commit", "gh ", "Bash(*", "Bash(make:*"):
        assert banned not in args, f"{name}: agent may run {banned!r}"
    assert "PLAYBOOK_AGENT_TOKEN" not in json.dumps(agent[0]), name
    holders = [s for s in steps(wf) if "PLAYBOOK_AGENT_TOKEN" in json.dumps(s)]
    for step in holders:
        if "ready" == step.get("id"):
            continue
        assert "uses" not in step, f"{name}: a third-party step holds the bot token"
        assert "check-paths" in step["run"], f"{name}: pushes without check-paths"
    assert "ANTHROPIC_API_KEY" in text, name


@pytest.mark.parametrize("name", ["playbook-spec.yml", "playbook-build.yml"])
def test_loop_runs_only_on_main(name: str) -> None:
    """claude-code-action rejects push events, so a push to main finds the
    work and dispatches the workflow; only the dispatched run, on main, runs
    the agent, after `playbook.py ready` checks the id."""
    wf = workflow(name)
    on = triggers(wf)
    assert sorted(on) == ["push", "workflow_dispatch"], name
    assert on["push"]["branches"] == ["main"], name
    find = wf["jobs"]["find"]
    assert find["if"] == "github.event_name == 'push'", name
    assert find["permissions"] == {"contents": "read", "actions": "write"}, name
    assert f"gh workflow run {name} " in json.dumps(find), name
    (agent_job,) = [k for k in wf["jobs"] if k != "find"]
    job = wf["jobs"][agent_job]
    assert "workflow_dispatch" in job["if"] and "refs/heads/main" in job["if"], name
    assert "permissions" not in job, f"{name}: the agent job widens permissions"
    text = json.dumps(job)
    assert f"playbook.py ready {agent_job} --id" in text, name
    agent = [s for s in job["steps"] if str(s.get("uses", "")).startswith(ACTION)]
    assert "inputs.id" not in json.dumps(agent), (
        f"{name}: unchecked id reaches the agent"
    )


def test_build_puts_the_spec_trailer_on_code_and_splits_evals() -> None:
    text = (WORKFLOWS / "playbook-build.yml").read_text(encoding="utf-8")
    assert '--trailer "Spec: specs/$ID"' in text
    assert "git add -A -- evals" in text
    assert re.search(r"--head \"\$evals\" --draft", text), "evals PR must be a draft"


def test_review_skips_forks_and_cannot_push() -> None:
    wf = workflow("playbook-review.yml")
    assert list(triggers(wf)) == ["pull_request"]
    job = wf["jobs"]["review"]
    assert "head.repo.full_name == github.repository" in job["if"]
    assert job["permissions"] == {"contents": "read", "pull-requests": "write"}
    text = (WORKFLOWS / "playbook-review.yml").read_text(encoding="utf-8")
    assert "PLAYBOOK_AGENT_TOKEN" not in text
    assert "git push" not in text


# --- skills ----------------------------------------------------------------------

LOOP_SKILLS = ("intent", "spec", "build", "review", "lesson")


@pytest.mark.parametrize("name", LOOP_SKILLS)
def test_skill_metadata(name: str) -> None:
    text = (SKILLS / name / "SKILL.md").read_text(encoding="utf-8")
    assert text.startswith("---\n")
    meta = yaml.safe_load(text.split("\n---", 1)[0][4:])
    assert meta["name"] == name
    assert "Not for" in meta["description"] or "Not " in meta["description"]
    assert meta["metadata"]["owner"]


@pytest.mark.parametrize("name", LOOP_SKILLS)
def test_skill_references_exist(name: str) -> None:
    text = (SKILLS / name / "SKILL.md").read_text(encoding="utf-8")
    for ref in re.findall(r"`((?:intent|specs|lessons)/[A-Z_]+\.md|REVIEW\.md)`", text):
        assert (ROOT / ref).is_file(), f"{name}: {ref} does not exist"
    for script in re.findall(r"scripts/[a-z_]+\.py", text):
        assert (ROOT / script).is_file(), f"{name}: {script} does not exist"


@pytest.mark.parametrize(
    "name", ["playbook-spec.yml", "playbook-build.yml", "playbook-review.yml"]
)
def test_workflow_prompts_name_existing_skills(name: str) -> None:
    text = (WORKFLOWS / name).read_text(encoding="utf-8")
    for skill in re.findall(r"Use the (\w+) skill", text):
        assert (SKILLS / skill / "SKILL.md").is_file(), f"{name}: no {skill} skill"
