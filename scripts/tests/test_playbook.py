"""The playbook loop (ADR 0016): helper, workflows and skills.

scripts/playbook.py decides what the workflows act on and which agent
changes they reject, and carries a change between jobs as a patch; it is
tested on scratch git repositories. The workflow tests pin the containment
the specs rely on (ADR 0016, ADR 0017): the agent runs only on main (or
same-repo PRs for review), never holds the bot token or a push tool, code
it wrote runs only in jobs without the bot token, and the job that holds
the token runs nothing from the change.
"""

from __future__ import annotations

import json
import os
import re
import shutil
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


def test_patch_round_trip(repo: Repo, tmp_path: Path) -> None:
    """What the agent's job writes is what the publishing job applies:
    edits, deletions, new nested files and binary files."""
    base = repo.commit(
        {"tools/a.py": "A = 1\n", "tools/gone.py": "x\n", "keep.txt": "k\n"}
    )
    (repo.root / "tools/a.py").write_text("A = 2\n", encoding="utf-8")
    (repo.root / "tools/gone.py").unlink()
    (repo.root / "evals/cases/deep").mkdir(parents=True)
    (repo.root / "evals/cases/deep/new.yaml").write_text("id: x\n", encoding="utf-8")
    blob = bytes(range(256)) * 4
    (repo.root / "web/logo.bin").parent.mkdir(parents=True)
    (repo.root / "web/logo.bin").write_bytes(blob)
    patch = tmp_path / "change.patch"
    done = repo.run("patch", "--base", base, "--out", str(patch))
    assert done.returncode == 0, done.stdout + done.stderr
    assert done.stdout.split() == [
        "evals/cases/deep/new.yaml",
        "tools/a.py",
        "tools/gone.py",
        "web/logo.bin",
    ]

    other = repo.root.parent / "fresh"
    repo.git("worktree", "add", "-q", "--detach", str(other), base)
    applied = subprocess.run(
        [sys.executable, "-I", str(SCRIPT), "apply", "--patch", str(patch)],
        cwd=other,
        env=repo.env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert applied.returncode == 0, applied.stdout + applied.stderr
    assert (other / "tools/a.py").read_text(encoding="utf-8") == "A = 2\n"
    assert not (other / "tools/gone.py").exists()
    assert (other / "evals/cases/deep/new.yaml").is_file()
    assert (other / "web/logo.bin").read_bytes() == blob
    assert (other / "keep.txt").read_text(encoding="utf-8") == "k\n"


def test_patch_fails_when_nothing_changed(repo: Repo, tmp_path: Path) -> None:
    base = repo.git("rev-parse", "HEAD")
    done = repo.run("patch", "--base", base, "--out", str(tmp_path / "p"))
    assert done.returncode == 1
    assert "the agent changed nothing" in done.stdout
    assert not (tmp_path / "p").exists()


def test_apply_refuses_a_path_outside_the_tree(repo: Repo, tmp_path: Path) -> None:
    patch = tmp_path / "evil.patch"
    patch.write_text(
        "diff --git a/../outside.txt b/../outside.txt\n"
        "new file mode 100644\n"
        "--- /dev/null\n"
        "+++ b/../outside.txt\n"
        "@@ -0,0 +1 @@\n"
        "+planted\n",
        encoding="utf-8",
    )
    done = repo.run("apply", "--patch", str(patch))
    assert done.returncode == 1, done.stdout
    assert "the patch does not apply" in done.stdout
    assert not (repo.root.parent / "outside.txt").exists()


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


TOKEN_VALUE = re.compile(r"secrets\.PLAYBOOK_AGENT_TOKEN\s*}}")


def agent_job(wf: dict[Any, Any]) -> str:
    (key,) = [
        str(k)
        for k, job in wf["jobs"].items()
        if any(str(s.get("uses", "")).startswith(ACTION) for s in job.get("steps", []))
    ]
    return key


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
    assert "ANTHROPIC_API_KEY" in text, name


# A job that holds the bot token runs only these programs, and never one from
# the checkout or the patch: no make, uv, pnpm, npm, node, pytest, and Python
# only as `python3 -I` on main's copy of playbook.py (ADR 0017).
RUNS_CODE = re.compile(
    r"\b(make|uvx?|pnpm|npm|npx|node|pytest|bash|sh|source)\b\s|(^|[\s;&|(])\./"
)


@pytest.mark.parametrize("name", ["playbook-spec.yml", "playbook-build.yml"])
def test_agent_code_never_shares_a_runner_with_the_bot_token(name: str) -> None:
    wf = workflow(name)
    jobs = wf["jobs"]
    agent = agent_job(wf)
    assert agent == "generate", name
    # generate reads only whether the secret is set, to switch the loop off;
    # only publish gets its value.
    holders = [k for k, job in jobs.items() if TOKEN_VALUE.search(json.dumps(job))]
    assert holders == ["publish"], name
    assert "secrets." not in json.dumps(jobs["check"]), f"{name}: check has a secret"
    assert sorted(jobs["publish"]["needs"]) == ["check", "generate"], name
    publish = jobs["publish"]
    for step in publish["steps"]:
        uses = str(step.get("uses", ""))
        if uses:
            assert uses.startswith(
                ("actions/checkout@", "actions/download-artifact@")
            ), f"{name}: publish uses {uses}"
            assert (step.get("with") or {}).get("persist-credentials") in (
                None,
                False,
            ), name
            continue
        run = step["run"]
        assert not RUNS_CODE.search(run), f"{name}: publish may run code: {run}"
        for line in run.splitlines():
            if "python" in line:
                assert 'python3 -I "$trusted" ' in line, f"{name}: {line}"
        assert run.index('cp scripts/playbook.py "$trusted"') < run.index(
            '"$trusted" apply'
        ), name
        assert run.index('"$trusted" apply') < run.index('"$trusted" check-paths'), name
        assert run.index("check-paths") < run.index("git push"), name


@pytest.mark.parametrize("name", ["playbook-spec.yml", "playbook-build.yml"])
def test_loop_runs_only_on_main(name: str) -> None:
    """claude-code-action rejects push events, so a push to main finds the
    work and dispatches the workflow; only the dispatched run, on main, runs
    the agent, after `playbook.py ready` checks the id."""
    wf = workflow(name)
    on = triggers(wf)
    assert sorted(on) == ["push", "workflow_dispatch"], name
    assert on["push"]["branches"] == ["main"], name
    jobs = wf["jobs"]
    assert sorted(jobs) == ["check", "find", "generate", "publish", "report"], name
    find = jobs["find"]
    assert find["if"] == "github.event_name == 'push'", name
    assert find["permissions"] == {"contents": "read", "actions": "write"}, name
    assert f"gh workflow run {name} " in json.dumps(find), name
    gen = jobs["generate"]
    assert "workflow_dispatch" in gen["if"] and "refs/heads/main" in gen["if"], name
    for key in ("generate", "check", "publish"):
        assert "permissions" not in jobs[key], f"{name}: {key} widens permissions"
    assert jobs["check"]["needs"] == "generate", name
    step = name.removeprefix("playbook-").removesuffix(".yml")
    assert f"playbook.py ready {step} --id" in json.dumps(gen), name
    agent = [s for s in gen["steps"] if str(s.get("uses", "")).startswith(ACTION)]
    assert "inputs.id" not in json.dumps(agent), (
        f"{name}: unchecked id reaches the agent"
    )


@pytest.mark.parametrize("name", ["playbook-spec.yml", "playbook-build.yml"])
def test_a_failed_run_is_reported(name: str) -> None:
    report = workflow(name)["jobs"]["report"]
    assert report["if"] == "failure()", name
    assert sorted(report["needs"]) == ["check", "generate", "publish"], name
    assert report["permissions"] == {"contents": "read", "pull-requests": "write"}
    text = json.dumps(report)
    assert "secrets." not in text, name
    assert "uses" not in text, f"{name}: report checks out or runs an action"
    assert "gh pr comment" in text and "GITHUB_STEP_SUMMARY" in text, name


def test_build_puts_the_spec_trailer_on_code_and_splits_evals() -> None:
    text = (WORKFLOWS / "playbook-build.yml").read_text(encoding="utf-8")
    assert '--trailer "Spec: specs/$ID"' in text
    assert "git add -A -- evals" in text
    assert re.search(r"--head \"\$evals\" --draft", text), "evals PR must be a draft"


def test_review_skips_forks_and_cannot_push() -> None:
    wf = workflow("playbook-review.yml")
    assert list(triggers(wf)) == ["pull_request"]
    jobs = wf["jobs"]
    assert sorted(jobs) == ["post", "review"]
    review = jobs["review"]
    assert "head.repo.full_name == github.repository" in review["if"]
    assert "permissions" not in review, "the review agent's job widens permissions"
    post = jobs["post"]
    assert post["needs"] == "review"
    assert post["permissions"] == {"contents": "read", "pull-requests": "write"}
    post_text = json.dumps(post)
    assert "secrets." not in post_text
    assert "actions/checkout" not in post_text, "post checks out the PR"
    text = (WORKFLOWS / "playbook-review.yml").read_text(encoding="utf-8")
    assert "PLAYBOOK_AGENT_TOKEN" not in text
    assert "git push" not in text


def find_bash() -> str | None:
    """A bash that runs in this environment, like the Actions runner's.

    On Windows that is Git for Windows' bash, found next to git. Never
    System32's bash.exe, which starts WSL: it gets neither this process's
    environment nor its paths, so the step would write to /review.
    """
    if os.name != "nt":
        return shutil.which("bash")
    done = subprocess.run(
        ["git", "--exec-path"], capture_output=True, text=True, check=False
    )
    # <git root>/mingw64/libexec/git-core
    root = Path(done.stdout.strip()).parents[2] if done.returncode == 0 else None
    for candidate in (
        [root / "bin" / "bash.exe", root / "usr" / "bin" / "bash.exe"] if root else []
    ):
        if candidate.is_file():
            return str(candidate)
    return None


def keep_only_the_review(repo: Repo) -> subprocess.CompletedProcess[str]:
    """Run the review job's "Keep only the review" step in `repo`."""
    bash = find_bash()
    if bash is None:
        pytest.skip("no bash outside WSL (Git for Windows' bash) to run the step")
    (step,) = [
        s
        for s in workflow("playbook-review.yml")["jobs"]["review"]["steps"]
        if s.get("name") == "Keep only the review"
    ]
    temp = repo.root.parent / "runner-temp"
    return subprocess.run(
        [bash, "-c", step["run"]],
        cwd=repo.root,
        env={**repo.env, "RUNNER_TEMP": str(temp)},
        capture_output=True,
        text=True,
        timeout=60,
    )


@pytest.fixture
def reviewed(repo: Repo) -> Repo:
    """A PR head that changes CLAUDE.md and adds a .claude file, checked out
    after claude-code-action restored both from origin/main (as it does for an
    untrusted head), with the review written."""
    main = repo.commit({"CLAUDE.md": "# main\n", "tools/x.py": "x = 1\n"}, "main")
    repo.git("update-ref", "refs/remotes/origin/main", main)
    repo.commit({"CLAUDE.md": "# changed by the PR\n", ".claude/new.json": "{}\n"})
    (repo.root / "CLAUDE.md").write_text("# main\n", encoding="utf-8")
    (repo.root / ".claude/new.json").unlink()
    (repo.root / ".playbook-review.md").write_text("No findings.\n", encoding="utf-8")
    return repo


def test_review_check_allows_the_actions_restore(reviewed: Repo) -> None:
    done = keep_only_the_review(reviewed)
    assert done.returncode == 0, done.stdout + done.stderr
    copy = reviewed.root.parent / "runner-temp/review/review.md"
    assert copy.read_text(encoding="utf-8") == "No findings.\n"


@pytest.mark.parametrize(
    "change",
    [
        ("tools/x.py", "x = 2\n"),
        ("CLAUDE.md", "# changed by the reviewer\n"),
        ("tools/new.py", "y = 1\n"),
    ],
)
def test_review_check_refuses_other_changes(
    reviewed: Repo, change: tuple[str, str]
) -> None:
    path, text = change
    (reviewed.root / path).write_text(text, encoding="utf-8")
    done = keep_only_the_review(reviewed)
    assert done.returncode == 1
    assert path in done.stdout


def test_review_check_needs_the_review(reviewed: Repo) -> None:
    (reviewed.root / ".playbook-review.md").unlink()
    assert keep_only_the_review(reviewed).returncode == 1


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
