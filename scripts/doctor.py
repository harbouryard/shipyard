"""Is this project ready for its team? (specs/team-adoption)

    python scripts/doctor.py [--repo OWNER/NAME] [--agent-login LOGIN]

Four states, each a list of checks, one line per check:

    doctor: <state>: <check>: ok|missing|failed|skipped: <what to do>

and a last line `doctor: <n> of 4 states ready`.

- dependencies installed (this machine): uv, pnpm, git, the installed
  Python and Node packages, and the git hooks `make setup` installs.
- CI ready (GitHub, through `gh`): main is protected with last-push
  approval and requires the checks in .github/settings/required-checks.json;
  every login in .github/platform-owners has write access; every CODEOWNERS
  team exists; with --agent-login, the bot is no code owner and has write or
  lower.
- automation enabled (GitHub): both playbook secrets exist (by name), the
  model (PLAYBOOK_MODEL or the default), the playbook workflows are active,
  and the latest `playbook-doctor` run passed. That workflow tests the
  secret values in Actions, the only place they can be read.
- production ready: not yet. The template ships no deployment path
  (ops/README.md).

Reads, never writes, and never prints a secret value. The remote states need
`gh auth login` with access to the repository's settings (an admin can read
all of them). Exit status: 0 when the first three states are ready, 1
otherwise; production ready is reported, never required.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import check_repo_settings as settings

ROOT = Path(__file__).resolve().parents[1]
STATES = (
    "dependencies installed",
    "CI ready",
    "automation enabled",
    "production ready",
)
SECRETS = ("ANTHROPIC_API_KEY", "PLAYBOOK_AGENT_TOKEN")
DEFAULT_MODEL = "claude-opus-5-5"
WORKFLOWS = (
    "playbook-spec.yml",
    "playbook-build.yml",
    "playbook-review.yml",
    "playbook-doctor.yml",
)
WRITE_ROLES = ("admin", "maintain", "write")
# GitHub answers 403 with this text when the plan has no branch protection
# for the repository (a private repository on GitHub Free).
PLAN_LIMIT = "Upgrade to GitHub Pro"
PLAN_FIX = (
    "GitHub's plan offers no branch protection for this private repository:"
    " move it to an org on GitHub Team, or make it public"
)
TOOLS = (
    ("uv", "install uv at the version in pyproject.toml (https://docs.astral.sh/uv/)"),
    ("pnpm", "install pnpm 9.7 or later (https://pnpm.io/installation)"),
    ("git", "install git"),
    # The .claude/ hooks run as `node ...`. Without node on PATH they fail
    # without blocking, so the guardrails silently do not run.
    ("node", "install Node.js on PATH: the .claude/ hooks run with node"),
)

Run = Callable[[str], Any]


@dataclass(frozen=True)
class Result:
    state: str
    check: str
    status: str  # ok, missing, failed, skipped
    detail: str = ""

    def line(self) -> str:
        tail = f": {self.detail}" if self.detail else ""
        return f"doctor: {self.state}: {self.check}: {self.status}{tail}"


def git_hooks_path(root: Path) -> str:
    done = subprocess.run(
        ["git", "config", "--get", "core.hooksPath"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    return done.stdout.strip()


def local_checks(
    root: Path,
    which: Callable[[str], str | None] = shutil.which,
    hooks_path: Callable[[Path], str] = git_hooks_path,
) -> list[Result]:
    state = STATES[0]
    out = []
    for tool, fix in TOOLS:
        found = which(tool)
        out.append(
            Result(state, tool, "ok" if found else "missing", "" if found else fix)
        )
    for folder, what in (
        (".venv", "Python packages"),
        ("node_modules", "Node packages"),
    ):
        ok = (root / folder).is_dir()
        out.append(
            Result(
                state, what, "ok" if ok else "missing", "" if ok else "run make setup"
            )
        )
    hooks = hooks_path(root) == ".githooks"
    out.append(
        Result(
            state,
            "git hooks",
            "ok" if hooks else "missing",
            "" if hooks else "run make setup",
        )
    )
    return out


def platform_owners(root: Path) -> list[str]:
    path = root / ".github" / "platform-owners"
    if not path.is_file():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    return [s for line in lines if (s := line.split("#", 1)[0].strip())]


def protection_checks(state: str, api: str, branch: str, run: Run) -> list[Result]:
    """Branch protection and required checks on the default branch."""
    out: list[Result] = []
    try:
        protection = run(f"{api}/branches/{branch}/protection")
        rulesets = []
        for summary in run(f"{api}/rulesets?includes_parents=true") or []:
            detail = run(f"{api}/rulesets/{summary.get('id')}?includes_parents=true")
            if isinstance(detail, dict):
                rulesets.append(detail)
    except settings.ReadError as error:
        if PLAN_LIMIT not in str(error):
            raise
        return [
            Result(state, "branch protection", "failed", PLAN_FIX),
            Result(state, "required checks", "missing", PLAN_FIX),
        ]

    gap = settings.protection_gap(protection)
    if gap and not any(
        settings.ruleset_requires_last_push(r, branch) for r in rulesets
    ):
        out.append(
            Result(
                state,
                "branch protection",
                "failed",
                f"{branch}: {gap} (docs/agent-identity.md step 4)",
            )
        )
    else:
        out.append(Result(state, "branch protection", "ok"))

    required = settings.required_contexts(protection, rulesets, branch)
    missing = [c for c in settings.required_check_names() if c not in required]
    if missing:
        out.append(
            Result(
                state,
                "required checks",
                "missing",
                f"require {', '.join(missing)} on {branch}"
                " (.github/settings/required-checks.json)",
            )
        )
    else:
        out.append(Result(state, "required checks", "ok"))
    return out


def ci_checks(repo: str, run: Run, root: Path, agent_login: str | None) -> list[Result]:
    state = STATES[1]
    out = []
    api = f"repos/{repo}"
    info = run(api)
    if not isinstance(info, dict):
        return [
            Result(state, "repository", "failed", f"{repo} not found: check --repo")
        ]
    branch = info.get("default_branch") or "main"
    out.extend(protection_checks(state, api, branch, run))

    owners = platform_owners(root)
    if not owners:
        out.append(
            Result(
                state,
                "platform owners",
                "missing",
                "add your platform team's logins to .github/platform-owners",
            )
        )
    for login in owners:
        permission = run(f"{api}/collaborators/{login}/permission")
        role = (permission or {}).get("role_name") or (permission or {}).get(
            "permission"
        )
        if role in WRITE_ROLES:
            out.append(Result(state, f"platform owner {login}", "ok"))
        else:
            access = role if role and role != "none" else "no"
            out.append(
                Result(
                    state,
                    f"platform owner {login}",
                    "failed",
                    f"{login} has {access} access here:"
                    " replace the login in .github/platform-owners",
                )
            )

    codeowners = settings.codeowners_owners(api, run)
    if codeowners is None:
        out.append(
            Result(
                state,
                "CODEOWNERS",
                "missing",
                "add .github/CODEOWNERS on the default branch",
            )
        )
    for team in sorted(o for o in codeowners or set() if "/" in o):
        org, slug = team[1:].split("/", 1)
        if run(f"orgs/{org}/teams/{slug}") is None:
            out.append(
                Result(
                    state,
                    f"team {team}",
                    "failed",
                    "create the team, or name an existing one in .github/CODEOWNERS",
                )
            )
        else:
            out.append(Result(state, f"team {team}", "ok"))

    if agent_login:
        gaps = settings.agent_gaps(api, agent_login, run)
        for why in gaps:
            out.append(
                Result(
                    state, "agent identity", "failed", f"{why} (docs/agent-identity.md)"
                )
            )
        if not gaps:
            out.append(Result(state, "agent identity", "ok"))
    else:
        out.append(
            Result(
                state,
                "agent identity",
                "skipped",
                "pass AGENT_LOGIN=<the bot's login> to check it",
            )
        )
    return out


def automation_checks(repo: str, run: Run) -> list[Result]:
    state = STATES[2]
    out = []
    api = f"repos/{repo}"
    listed = run(f"{api}/actions/secrets") or {}
    names = {s.get("name") for s in listed.get("secrets") or []}
    for name in SECRETS:
        if name in names:
            out.append(Result(state, f"secret {name}", "ok"))
        else:
            out.append(
                Result(
                    state,
                    f"secret {name}",
                    "missing",
                    f"gh secret set {name} (docs/agent-identity.md step 6)",
                )
            )

    variable = run(f"{api}/actions/variables/PLAYBOOK_MODEL")
    model = (variable or {}).get("value")
    out.append(Result(state, "model", "ok", model or f"{DEFAULT_MODEL} (default)"))

    found = run(f"{api}/actions/workflows?per_page=100") or {}
    states = {
        str(w.get("path", "")).rsplit("/", 1)[-1]: w.get("state")
        for w in found.get("workflows") or []
    }
    for name in WORKFLOWS:
        status = states.get(name)
        if status == "active":
            out.append(Result(state, f"workflow {name}", "ok"))
        elif status is None:
            out.append(
                Result(
                    state,
                    f"workflow {name}",
                    "missing",
                    f"push .github/workflows/{name} to the default branch",
                )
            )
        else:
            out.append(
                Result(
                    state,
                    f"workflow {name}",
                    "failed",
                    f"{status}: gh workflow enable {name}",
                )
            )

    runs = run(f"{api}/actions/workflows/playbook-doctor.yml/runs?per_page=1") or {}
    latest = (runs.get("workflow_runs") or [None])[0]
    if not latest:
        out.append(
            Result(
                state,
                "secret values",
                "missing",
                "gh workflow run playbook-doctor.yml, then make doctor again",
            )
        )
    elif latest.get("conclusion") == "success":
        out.append(
            Result(state, "secret values", "ok", "latest playbook-doctor run passed")
        )
    else:
        conclusion = latest.get("conclusion") or latest.get("status") or "unknown"
        out.append(
            Result(
                state,
                "secret values",
                "failed",
                f"playbook-doctor {conclusion}: {latest.get('html_url', '')}",
            )
        )
    return out


def production_checks() -> list[Result]:
    return [
        Result(
            STATES[3],
            "deployment path",
            "missing",
            "not yet: the template ships none (ops/README.md)",
        )
    ]


def guarded(state: str, step: Callable[[], list[Result]]) -> list[Result]:
    try:
        return step()
    except Exception as error:  # an unreadable setting fails, never passes
        return [
            Result(
                state,
                "read settings",
                "failed",
                f"{error} (gh auth status: admin access?)",
            )
        ]


def gh_ready() -> str:
    """Why `gh` cannot be used, or ""."""
    if not shutil.which("gh"):
        return "install the GitHub CLI (https://cli.github.com) and run gh auth login"
    done = subprocess.run(["gh", "auth", "status"], capture_output=True, check=False)
    return "" if done.returncode == 0 else "run gh auth login"


def current_repo() -> str:
    done = subprocess.run(
        ["gh", "repo", "view", "--json", "nameWithOwner", "--jq", ".nameWithOwner"],
        capture_output=True,
        text=True,
        check=False,
    )
    return done.stdout.strip() if done.returncode == 0 else ""


def diagnose(
    root: Path,
    repo: str,
    run: Run,
    agent_login: str | None,
    remote_problem: str = "",
    which: Callable[[str], str | None] = shutil.which,
    hooks_path: Callable[[Path], str] = git_hooks_path,
) -> list[Result]:
    results = local_checks(root, which, hooks_path)
    if remote_problem or not repo:
        why = (
            remote_problem or "no GitHub repository: push it, or pass --repo OWNER/NAME"
        )
        results += [
            Result(STATES[1], "GitHub", "skipped", why),
            Result(STATES[2], "GitHub", "skipped", why),
        ]
    else:
        results += guarded(STATES[1], lambda: ci_checks(repo, run, root, agent_login))
        results += guarded(STATES[2], lambda: automation_checks(repo, run))
    return results + production_checks()


def ready_states(results: Sequence[Result]) -> list[str]:
    return [s for s in STATES if all(r.status == "ok" for r in results if r.state == s)]


def main(argv: Sequence[str] | None = None, run: Run = settings.gh) -> int:
    parser = argparse.ArgumentParser(description="Report what setup is left.")
    parser.add_argument(
        "--repo", help="OWNER/NAME; default: this checkout's GitHub repository"
    )
    parser.add_argument("--agent-login", help="the bot account's login")
    args = parser.parse_args(argv)
    problem = gh_ready()
    repo = args.repo or ("" if problem else current_repo())
    results = diagnose(ROOT, repo, run, args.agent_login, problem)
    for result in results:
        print(result.line())
    ready = ready_states(results)
    print(f"doctor: {len(ready)} of {len(STATES)} states ready")
    return 0 if all(s in ready for s in STATES[:3]) else 1


if __name__ == "__main__":
    sys.exit(main())
