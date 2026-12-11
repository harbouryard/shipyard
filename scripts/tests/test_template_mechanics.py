"""Template mechanics (review 2026-12-10: A-6, E-2, E-3, E-4). Template only.

- A-6: .github/template_check.py protected `## Project` in the root CLAUDE.md
  only; every tracked CLAUDE.md makes the same promise.
- E-2: `## Known mistakes` sat above `## Project`, so it was template-owned and
  a project's entry conflicted with any template change there on `copier
  update`.
- E-3: updates wrote into evals/cases/reference/, so a project's edit to a
  reference case conflicted, and one update could change cases and the code
  they judge together.
- E-4: `copier copy` made no git repository, so `make setup` failed in
  scripts/secrets.py, and the default secret scan stopped with "cannot find
  main" in a repository without main.

Each test judges a result: the real check script run on a tampered copy of this
repo, a real `copier copy` and `copier update` between two commits of a copy of
this template, the real secrets script in a scratch repository, and the
template self-test job that runs the first-run proof in CI. Known gaps carry a
strict xfail mark.

Tests marked `template_render` need Copier (`uvx copier@<version pinned in
.github/workflows/template.yml>`), so `make verify` deselects them and the
template self-test runs them:

    uv run --locked pytest -m template_render scripts/tests/test_template_mechanics.py
"""

from __future__ import annotations

import importlib.util
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
if not (ROOT / "copier.yml").exists():
    pytest.skip("template-only: no copier.yml here", allow_module_level=True)

TEMPLATE_WORKFLOW = ROOT / ".github" / "workflows" / "template.yml"
THIS = "scripts/tests/test_template_mechanics.py"
PROJECT_LINE = "- PROJECT: never run the importer twice."
TEMPLATE_LINE = "- TEMPLATE: a rule the template added."
CASE = "evals/cases/reference/run_outcome.json"
NEW_CASE = "evals/cases/reference/new_case.json"
PROMPT = '"prompt": "Summarise doc-001 in one sentence."'

GIT_ENV = {
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "Ada Example",
    "GIT_AUTHOR_EMAIL": "ada@example.test",
    "GIT_COMMITTER_NAME": "Ada Example",
    "GIT_COMMITTER_EMAIL": "ada@example.test",
}


def xfail(reason: str) -> pytest.MarkDecorator:
    return pytest.mark.xfail(strict=True, raises=AssertionError, reason=reason)


def environ(tmp: Path) -> dict[str, str]:
    """A git environment that sees no user config and no enclosing repo."""
    home = tmp / "home"
    home.mkdir(exist_ok=True)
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
        "GIT_CEILING_DIRECTORIES": str(tmp),
    }


def run(
    args: list[str], cwd: Path, env: dict[str, str], check: bool = True
) -> subprocess.CompletedProcess[str]:
    done = subprocess.run(
        args, cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8"
    )
    if check and done.returncode != 0:
        raise RuntimeError(
            f"{args} exited {done.returncode}:\n{done.stdout}{done.stderr}"
        )
    return done


def tracked() -> list[str]:
    out = subprocess.run(
        ["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True
    ).stdout.decode()
    return [p for p in out.split("\0") if p and (ROOT / p).is_file()]


def copy_tracked(dest: Path) -> None:
    """This repo's tracked files as they are in the working tree."""
    for path in tracked():
        target = dest / path
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / path, target)


def commit_all(repo: Path, env: dict[str, str], message: str) -> None:
    run(["git", "add", "-A"], repo, env)
    run(["git", "commit", "-q", "--no-verify", "-m", message], repo, env)


def claude_files(repo: Path) -> list[Path]:
    return sorted(
        p
        for p in repo.rglob("CLAUDE.md")
        if not {".git", "node_modules", ".venv"} & set(p.relative_to(repo).parts)
    )


# --- A-6: every ## Project is protected -------------------------------------------


@pytest.fixture(scope="module")
def pristine(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, dict[str, str]]:
    tmp = tmp_path_factory.mktemp("a6")
    repo = tmp / "repo"
    copy_tracked(repo)
    env = environ(tmp)
    run(["git", "init", "-q", "-b", "main"], repo, env)
    run(["git", "add", "-A"], repo, env)
    return repo, env


def sandbox(pristine: tuple[Path, dict[str, str]], tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    shutil.copytree(pristine[0], repo)
    return repo


def template_check(repo: Path, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return run(
        [sys.executable, str(repo / ".github" / "template_check.py")], repo, env, False
    )


def add_after_project_heading(path: Path, line: str) -> None:
    text = path.read_bytes().decode()
    assert "## Project\n" in text, f"{path}: no `## Project` heading"
    path.write_bytes(
        text.replace("## Project\n", f"## Project\n\n{line}\n", 1).encode()
    )


def test_template_check_passes_untouched(
    pristine: tuple[Path, dict[str, str]], tmp_path: Path
) -> None:
    repo = sandbox(pristine, tmp_path)
    done = template_check(repo, pristine[1])
    assert done.returncode == 0, done.stdout + done.stderr


A6 = "A-6: template_check.py reads only the root CLAUDE.md"


@pytest.mark.parametrize(
    "claude",
    [
        "CLAUDE.md",
        pytest.param("agent-api/CLAUDE.md", marks=xfail(A6)),
        pytest.param("web/CLAUDE.md", marks=xfail(A6)),
    ],
)
def test_template_check_protects_project_section(
    claude: str, pristine: tuple[Path, dict[str, str]], tmp_path: Path
) -> None:
    repo = sandbox(pristine, tmp_path)
    assert claude in [p.relative_to(repo).as_posix() for p in claude_files(repo)]
    add_after_project_heading(repo / claude, TEMPLATE_LINE)
    done = template_check(repo, pristine[1])
    assert done.returncode == 1, f"{claude}: a changed ## Project passed the check"
    assert claude in done.stderr, done.stderr


@xfail(A6)
def test_template_check_finds_a_new_claude_md(
    pristine: tuple[Path, dict[str, str]], tmp_path: Path
) -> None:
    repo = sandbox(pristine, tmp_path)
    new = repo / "tools" / "CLAUDE.md"
    new.write_bytes(
        b"# tools/CLAUDE.md\n\n## Project\n\n"
        b"<!-- Filled by this project."
        b" Template updates never change this section. -->\n"
        b"\n- TEMPLATE: written into a new package's project section.\n"
    )
    run(["git", "add", "tools/CLAUDE.md"], repo, pristine[1])
    done = template_check(repo, pristine[1])
    assert done.returncode == 1, "a tracked CLAUDE.md outside the list went unchecked"
    assert "tools/CLAUDE.md" in done.stderr, done.stderr


# --- E-4: the secrets script outside a repo and without main -----------------------


def load_secrets() -> Any:
    spec = importlib.util.spec_from_file_location(
        "shipyard_secrets_e4", ROOT / "scripts" / "secrets.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def gitleaks_cache() -> Path:
    module = load_secrets()
    module.ensure()
    cache: Path = module.CACHE
    return cache


def secrets_sandbox(tmp_path: Path, cache: Path) -> tuple[Path, dict[str, str]]:
    """scripts/secrets.py, .gitleaks.toml and the pinned gitleaks, nothing else."""
    root = tmp_path / "project"
    (root / "scripts").mkdir(parents=True)
    shutil.copyfile(ROOT / "scripts" / "secrets.py", root / "scripts" / "secrets.py")
    shutil.copyfile(ROOT / ".gitleaks.toml", root / ".gitleaks.toml")
    shutil.copytree(cache, root / cache.relative_to(ROOT))
    (root / ".gitignore").write_text(".cache/\n", encoding="utf-8")
    return root, environ(tmp_path)


def secrets(
    root: Path, env: dict[str, str], *args: str
) -> subprocess.CompletedProcess[str]:
    return run([sys.executable, "scripts/secrets.py", *args], root, env, False)


E4 = "E-4: a fresh copy has no git repo; secrets.py needs one with main"


@xfail(E4)
def test_install_hook_outside_a_repo_gives_a_hint(
    tmp_path: Path, gitleaks_cache: Path
) -> None:
    root, env = secrets_sandbox(tmp_path, gitleaks_cache)
    done = secrets(root, env, "--install-hook")
    out = done.stdout + done.stderr
    assert done.returncode == 0, out
    assert "git init" in out, out
    assert not (root / ".git").exists(), "--install-hook created a repository"


@xfail(E4)
def test_secret_scan_with_no_commits_yet(tmp_path: Path, gitleaks_cache: Path) -> None:
    root, env = secrets_sandbox(tmp_path, gitleaks_cache)
    run(["git", "init", "-q", "-b", "main"], root, env)
    done = secrets(root, env)
    assert done.returncode == 0, done.stdout + done.stderr


def planted_email() -> str:
    # An address outside the reserved test domains, built at run time so this
    # file holds none: the non-test-email-in-data rule must flag it.
    return "ada.lovelace" + "@" + "realmail" + ".io"


@xfail(E4)
def test_secret_scan_without_main_still_scans(
    tmp_path: Path, gitleaks_cache: Path
) -> None:
    root, env = secrets_sandbox(tmp_path, gitleaks_cache)
    run(["git", "init", "-q", "-b", "trunk"], root, env)
    (root / "evals").mkdir()
    (root / "evals" / "notes.txt").write_text(planted_email() + "\n", encoding="utf-8")
    commit_all(root, env, "plant a finding")
    done = secrets(root, env)
    assert done.returncode == 1, done.stdout + done.stderr
    assert "secret scan FAILED" in done.stderr, done.stdout + done.stderr


# --- E-4: the template self-test runs the first run unaided -------------------------


def self_test_steps() -> list[dict[str, Any]]:
    data = yaml.safe_load(TEMPLATE_WORKFLOW.read_text(encoding="utf-8"))
    steps: list[dict[str, Any]] = data["jobs"]["self-test"]["steps"]
    return steps


def step_lines(step: dict[str, Any]) -> list[str]:
    return [
        line.strip()
        for line in str(step.get("run") or "").splitlines()
        if line.strip() and not line.strip().startswith(("#", "echo ", "cat "))
    ]


def test_self_test_runs_the_template_render_tests() -> None:
    commands = [line for s in self_test_steps() for line in step_lines(s)]
    assert any(
        line.startswith("uv run --locked pytest -m template_render") and THIS in line
        for line in commands
    ), commands


@xfail(E4)
def test_self_test_runs_first_run_unaided() -> None:
    steps = self_test_steps()
    lines = [(i, line) for i, s in enumerate(steps) for line in step_lines(s)]
    assert not [line for _, line in lines if re.search(r"\bgit\b.*\binit\b", line)], (
        "the self-test runs git init itself"
    )
    copies = [i for i, line in lines if re.search(r"\bcopier@\S+ copy\b", line)]
    assert len(copies) == 1, lines
    copy_line = next(line for i, line in lines if i == copies[0])
    assert "--defaults" in copy_line and "--trust" in copy_line, copy_line
    render = [
        i
        for i, s in enumerate(steps)
        if "selftest" in str(s.get("working-directory") or "")
    ]
    setup = [i for i in render if step_lines(steps[i]) == ["make setup"]]
    ci = [
        i
        for i in render
        if any(re.fullmatch(r"make ci\b[^=]*", line) for line in step_lines(steps[i]))
    ]
    assert setup and ci and copies[0] < setup[0] < ci[0], (copies, setup, ci)
    allowed = (
        re.compile(r"^uv run --no-project python \.github/template_check\.py\b"),
        re.compile(r"^uv run --locked pytest -m template_render\b"),
        re.compile(r"^set -o pipefail$"),
    )
    between = [
        line
        for i, line in lines
        if copies[0] < i < ci[0]
        and i not in (setup[0],)
        and not any(a.search(line) for a in allowed)
    ]
    assert not between, f"steps between copy and make ci: {between}"


# --- Copier: the first copy and the update test from Pass E ---------------------------


def copier() -> list[str]:
    version = yaml.safe_load(TEMPLATE_WORKFLOW.read_text(encoding="utf-8"))["env"][
        "COPIER_VERSION"
    ]
    uvx = shutil.which("uvx")
    assert uvx, "uvx is not on PATH; Copier cannot run"
    return [uvx, f"copier@{version}"]


COPY_ARGS = ["--defaults", "--trust", "--data", "github_org=example-org"]


@pytest.fixture(scope="module")
def template(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, dict[str, str]]:
    """A copy of this template, committed and tagged v1."""
    tmp = tmp_path_factory.mktemp("template")
    repo = tmp / "template"
    copy_tracked(repo)
    env = environ(tmp)
    run(["git", "init", "-q", "-b", "main"], repo, env)
    commit_all(repo, env, "template v1")
    run(["git", "tag", "v1"], repo, env)
    return repo, env


def copy_project(template: Path, dest: Path, env: dict[str, str]) -> None:
    run(
        [*copier(), "copy", *COPY_ARGS, "--vcs-ref", "v1", str(template), str(dest)],
        dest.parent,
        env,
    )


@pytest.mark.template_render
@xfail(E4)
def test_copy_is_a_git_repo_on_main(
    template: tuple[Path, dict[str, str]], tmp_path: Path
) -> None:
    repo, env = template
    dest = tmp_path / "project"
    copy_project(repo, dest, {**env, "GIT_CEILING_DIRECTORIES": str(tmp_path)})
    env = {**env, "GIT_CEILING_DIRECTORIES": str(tmp_path)}
    top = run(["git", "rev-parse", "--show-toplevel"], dest, env, False)
    assert top.returncode == 0, "the copy is not a git repository"
    assert Path(top.stdout.strip()).resolve() == dest.resolve(), top.stdout
    head = run(["git", "symbolic-ref", "HEAD"], dest, env, False)
    assert head.stdout.strip() == "refs/heads/main", head.stdout + head.stderr


def append_to_known_mistakes(path: Path, line: str) -> None:
    """Add an entry at the end of the Known mistakes section, wherever it is."""
    lines = path.read_bytes().decode().splitlines(keepends=True)
    heading = next(
        (i for i, s in enumerate(lines) if re.fullmatch(r"#+ Known mistakes\s*", s)),
        None,
    )
    assert heading is not None, f"{path}: no Known mistakes heading"
    level = len(lines[heading]) - len(lines[heading].lstrip("#"))
    end = next(
        (
            i
            for i in range(heading + 1, len(lines))
            if re.match(rf"#{{1,{level}}} ", lines[i])
        ),
        len(lines),
    )
    while end > heading + 1 and not lines[end - 1].strip():
        end -= 1
    lines[end:end] = ["\n", f"{line}\n"] if end == heading + 1 else [f"{line}\n"]
    path.write_bytes("".join(lines).encode())


def add_before_project_heading(path: Path, line: str) -> None:
    """The widest change the template check allows: the last line before
    `## Project`."""
    text = path.read_bytes().decode()
    assert "\n## Project\n" in text, f"{path}: no `## Project` heading"
    path.write_bytes(
        text.replace("\n## Project\n", f"\n{line}\n\n## Project\n", 1).encode()
    )


def replace_once(path: Path, old: str, new: str) -> None:
    text = path.read_bytes().decode()
    assert old in text, f"{path}: {old!r} not found"
    path.write_bytes(text.replace(old, new, 1).encode())


@pytest.fixture(scope="module")
def updated(
    template: tuple[Path, dict[str, str]], tmp_path_factory: pytest.TempPathFactory
) -> Iterator[dict[str, Any]]:
    """Pass E's update test: a project and the template both change, then the
    project runs `copier update`."""
    repo, env = template
    tmp = tmp_path_factory.mktemp("update")
    env = {**env, "GIT_CEILING_DIRECTORIES": str(tmp)}
    project = tmp / "project"
    copy_project(repo, project, env)
    if run(["git", "rev-parse", "--git-dir"], project, env, False).returncode != 0:
        run(["git", "init", "-q", "-b", "main"], project, env)
    commit_all(project, env, "copy v1")

    # The project's own changes.
    claude = [p.relative_to(project).as_posix() for p in claude_files(project)]
    for rel in claude:
        append_to_known_mistakes(project / rel, PROJECT_LINE)
    replace_once(
        project / CASE, PROMPT, '"prompt": "Summarise doc-001 in one short sentence."'
    )
    commit_all(project, env, "project edits")
    project_case = (project / CASE).read_bytes()

    # The template's next release.
    for rel in claude:
        add_before_project_heading(repo / rel, TEMPLATE_LINE)
    replace_once(
        repo / CASE, PROMPT, '"prompt": "Summarise doc-001 in a single sentence."'
    )
    (repo / NEW_CASE).write_bytes((repo / CASE).read_bytes())
    commit_all(repo, env, "template v2")
    run(["git", "tag", "v2"], repo, env)

    done = run(
        [*copier(), "update", "--defaults", "--trust", "--vcs-ref", "v2"],
        project,
        env,
        False,
    )
    status = run(["git", "status", "--porcelain", "-uall"], project, env).stdout
    yield {
        "project": project,
        "claude": claude,
        "done": done,
        "status": status,
        "project_case": project_case,
    }


CONFLICT = re.compile(r"^(<{7}|>{7})( |$)", re.M)


@pytest.mark.template_render
@xfail("E-2: Known mistakes is template-owned, so a project's entry conflicts")
def test_update_keeps_project_known_mistakes(updated: dict[str, Any]) -> None:
    done, project = updated["done"], updated["project"]
    assert done.returncode == 0, done.stdout + done.stderr
    assert len(updated["claude"]) >= 3, updated["claude"]
    rejects = [p.relative_to(project).as_posix() for p in project.rglob("*.rej")]
    assert not rejects, rejects
    for rel in updated["claude"]:
        text = (project / rel).read_text(encoding="utf-8")
        assert not CONFLICT.search(text), f"{rel}: conflict markers after update"
        assert PROJECT_LINE in text, f"{rel}: the project's entry was lost"
        assert TEMPLATE_LINE in text, f"{rel}: the template's change did not arrive"


@pytest.mark.template_render
@xfail("E-3: template updates write into evals/cases/reference/")
def test_update_leaves_eval_cases(updated: dict[str, Any]) -> None:
    done, project = updated["done"], updated["project"]
    assert done.returncode == 0, done.stdout + done.stderr
    touched = [
        line[3:]
        for line in updated["status"].splitlines()
        if line[3:].startswith("evals/cases/") and line[3:] != "evals/cases/README.md"
    ]
    assert not touched, f"the update changed eval cases: {touched}"
    assert (project / CASE).read_bytes() == updated["project_case"], (
        f"{CASE} is not the project's version"
    )
    assert not (project / NEW_CASE).exists(), f"the update added {NEW_CASE}"
