"""make doctor (specs/team-adoption): four readiness states, each with the
exact next step, judged on recorded GitHub answers. Invented logins and
teams only. Also the playbook-doctor workflow, which tests the secret values
in Actions and must never print one."""

from __future__ import annotations

import copy
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import check_repo_settings  # noqa: E402
import doctor  # noqa: E402

REPO = "example-org/app"
API = f"repos/{REPO}"
GOOD_PROTECTION = {
    "required_pull_request_reviews": {
        "require_last_push_approval": True,
        "require_code_owner_reviews": True,
        "required_approving_review_count": 1,
    },
    "enforce_admins": {"enabled": True},
    "required_status_checks": {
        "contexts": ["verify", "evals", "secret scan", "pr rules", "template self-test"]
    },
}
CODEOWNERS = "* @example-org/maintainers\n/docs/ @example-org/docs-owners\n"


def good_answers() -> dict[str, Any]:
    import base64

    encoded = base64.b64encode(CODEOWNERS.encode()).decode()
    return {
        API: {"default_branch": "main", "full_name": REPO},
        f"{API}/branches/main/protection": GOOD_PROTECTION,
        f"{API}/rulesets?includes_parents=true": [],
        f"{API}/collaborators/ada-example/permission": {"role_name": "admin"},
        f"{API}/collaborators/lin-example/permission": {"role_name": "write"},
        f"{API}/collaborators/bot-example/permission": {"role_name": "write"},
        f"{API}/contents/.github/CODEOWNERS": {"content": encoded},
        "orgs/example-org/teams/maintainers": {"slug": "maintainers"},
        "orgs/example-org/teams/docs-owners": {"slug": "docs-owners"},
        f"{API}/actions/secrets": {
            "secrets": [{"name": "ANTHROPIC_API_KEY"}, {"name": "PLAYBOOK_AGENT_TOKEN"}]
        },
        f"{API}/actions/variables/PLAYBOOK_MODEL": None,
        f"{API}/actions/workflows?per_page=100": {
            "workflows": [
                {"path": f".github/workflows/{name}", "state": "active"}
                for name in doctor.WORKFLOWS
            ]
        },
        f"{API}/actions/workflows/playbook-doctor.yml/runs?per_page=1": {
            "workflow_runs": [
                {"conclusion": "success", "html_url": "https://example.test/run/1"}
            ]
        },
    }


@pytest.fixture
def project(tmp_path: Path) -> Path:
    for folder in (".venv", "node_modules", ".github"):
        (tmp_path / folder).mkdir()
    (tmp_path / ".github" / "platform-owners").write_text(
        "# Platform owners\nada-example\nlin-example\n", encoding="utf-8"
    )
    return tmp_path


def diagnose(
    root: Path,
    answers: dict[str, Any],
    agent: str | None = "bot-example",
    problem: str = "",
    tools: tuple[str, ...] = ("uv", "pnpm", "git", "node"),
    hooks: str = ".githooks",
) -> list[doctor.Result]:
    def run(path: str) -> Any:
        return copy.deepcopy(answers.get(path))

    return doctor.diagnose(
        root,
        REPO,
        run,
        agent,
        problem,
        which=lambda tool: f"/usr/bin/{tool}" if tool in tools else None,
        hooks_path=lambda _root: hooks,
    )


def find(results: list[doctor.Result], check: str) -> doctor.Result:
    (hit,) = [r for r in results if r.check == check]
    return hit


def test_a_ready_project_has_three_of_four_states(project: Path) -> None:
    results = diagnose(project, good_answers())
    assert [r for r in results if r.status != "ok"] == [
        doctor.Result(
            "production ready",
            "deployment path",
            "missing",
            "not yet: the template ships none (ops/README.md)",
        )
    ]
    assert doctor.ready_states(results) == list(doctor.STATES[:3])
    assert (
        results[-1]
        .line()
        .startswith("doctor: production ready: deployment path: missing")
    )


def test_missing_local_setup_says_run_make_setup(tmp_path: Path) -> None:
    results = diagnose(tmp_path, good_answers(), tools=("git",), hooks="")
    assert find(results, "uv").status == "missing"
    assert "docs.astral.sh/uv" in find(results, "uv").detail
    for check in ("Python packages", "Node packages", "git hooks"):
        assert find(results, check).detail == "run make setup", check
    assert "dependencies installed" not in doctor.ready_states(results)


def test_template_maintainers_left_as_owners_are_flagged(project: Path) -> None:
    (project / ".github" / "platform-owners").write_text(
        "ada-example\ntemplate-maintainer\n", encoding="utf-8"
    )
    results = diagnose(project, good_answers())
    hit = find(results, "platform owner template-maintainer")
    assert hit.status == "failed"
    assert "replace the login in .github/platform-owners" in hit.detail
    assert "CI ready" not in doctor.ready_states(results)


def test_an_owner_without_access_says_no_access(project: Path) -> None:
    answers = good_answers()
    answers[f"{API}/collaborators/lin-example/permission"] = {
        "permission": "none",
        "role_name": "none",
    }
    hit = find(diagnose(project, answers), "platform owner lin-example")
    assert hit.status == "failed"
    assert hit.detail.startswith("lin-example has no access here")


def test_no_owners_listed(project: Path) -> None:
    (project / ".github" / "platform-owners").write_text(
        "# none yet\n", encoding="utf-8"
    )
    hit = find(diagnose(project, good_answers()), "platform owners")
    assert hit.status == "missing"


def test_unprotected_main_and_missing_checks(project: Path) -> None:
    answers = good_answers()
    answers[f"{API}/branches/main/protection"] = None
    results = diagnose(project, answers)
    assert find(results, "branch protection").status == "failed"
    assert "step 4" in find(results, "branch protection").detail
    checks = find(results, "required checks")
    assert checks.status == "missing" and "pr rules" in checks.detail


def test_a_plan_without_branch_protection_is_named(project: Path) -> None:
    # What GitHub answers for a private repository on GitHub Free.
    refusal = (
        f"gh api {API}/branches/main/protection: gh: Upgrade to GitHub Pro or"
        " make this repository public to enable this feature. (HTTP 403)"
    )

    def run(path: str) -> Any:
        if path.endswith("/protection"):
            raise check_repo_settings.ReadError(refusal)
        return copy.deepcopy(good_answers().get(path))

    results = doctor.diagnose(
        project,
        REPO,
        run,
        "bot-example",
        which=lambda t: t,
        hooks_path=lambda r: ".githooks",
    )
    protection = find(results, "branch protection")
    assert protection.status == "failed" and "GitHub Team" in protection.detail
    assert find(results, "required checks").status == "missing"
    # The other CI checks still run.
    assert find(results, "platform owner ada-example").status == "ok"
    assert find(results, "team @example-org/docs-owners").status == "ok"
    assert find(results, "agent identity").status == "ok"
    assert not [r for r in results if r.check == "read settings"]


def test_node_is_required_for_the_hooks(project: Path) -> None:
    results = diagnose(project, good_answers(), tools=("uv", "pnpm", "git"))
    hit = find(results, "node")
    assert hit.status == "missing" and ".claude/ hooks" in hit.detail
    assert "dependencies installed" not in doctor.ready_states(results)


def test_missing_codeowners_team(project: Path) -> None:
    answers = good_answers()
    del answers["orgs/example-org/teams/docs-owners"]
    hit = find(diagnose(project, answers), "team @example-org/docs-owners")
    assert hit.status == "failed"


def test_bot_that_is_a_code_owner_fails(project: Path) -> None:
    answers = good_answers()
    answers["orgs/example-org/teams/maintainers/memberships/bot-example"] = {
        "state": "active"
    }
    hit = find(diagnose(project, answers), "agent identity")
    assert hit.status == "failed" and "maintainers" in hit.detail


def test_agent_check_skipped_without_a_login(project: Path) -> None:
    results = diagnose(project, good_answers(), agent=None)
    assert find(results, "agent identity").status == "skipped"
    assert "CI ready" not in doctor.ready_states(results)


def test_automation_gaps_name_the_fix(project: Path) -> None:
    answers = good_answers()
    answers[f"{API}/actions/secrets"] = {"secrets": [{"name": "ANTHROPIC_API_KEY"}]}
    answers[f"{API}/actions/variables/PLAYBOOK_MODEL"] = {"value": "claude-haiku-5-5"}
    answers[f"{API}/actions/workflows?per_page=100"]["workflows"][1]["state"] = (
        "disabled_manually"
    )
    answers[f"{API}/actions/workflows/playbook-doctor.yml/runs?per_page=1"] = {
        "workflow_runs": [
            {"conclusion": "failure", "html_url": "https://example.test/run/2"}
        ]
    }
    results = diagnose(project, answers)
    token = find(results, "secret PLAYBOOK_AGENT_TOKEN")
    assert (
        token.status == "missing"
        and "gh secret set PLAYBOOK_AGENT_TOKEN" in token.detail
    )
    assert find(results, "model").detail == "claude-haiku-5-5"
    build = find(results, "workflow playbook-build.yml")
    assert build.status == "failed" and "gh workflow enable" in build.detail
    values = find(results, "secret values")
    assert values.status == "failed" and "example.test/run/2" in values.detail


def test_never_run_doctor_workflow(project: Path) -> None:
    answers = good_answers()
    answers[f"{API}/actions/workflows/playbook-doctor.yml/runs?per_page=1"] = {
        "workflow_runs": []
    }
    hit = find(diagnose(project, answers), "secret values")
    assert (
        hit.status == "missing" and "gh workflow run playbook-doctor.yml" in hit.detail
    )


def test_without_gh_the_remote_states_are_skipped(project: Path) -> None:
    results = diagnose(project, good_answers(), problem="run gh auth login")
    skipped = [r for r in results if r.status == "skipped"]
    assert [r.state for r in skipped] == ["CI ready", "automation enabled"]
    assert doctor.ready_states(results) == ["dependencies installed"]


def test_an_unreadable_setting_fails(project: Path) -> None:
    def run(path: str) -> Any:
        if path.endswith("/actions/secrets"):
            raise check_repo_settings.ReadError("gh api: HTTP 403")
        return copy.deepcopy(good_answers().get(path))

    results = doctor.diagnose(
        project,
        REPO,
        run,
        "bot-example",
        which=lambda t: t,
        hooks_path=lambda r: ".githooks",
    )
    hit = find(results, "read settings")
    assert hit.state == "automation enabled" and hit.status == "failed"
    assert "403" in hit.detail


# --- playbook-doctor workflow -----------------------------------------------------


def test_doctor_workflow_runs_no_repository_code_and_prints_no_value() -> None:
    path = ROOT / ".github" / "workflows" / "playbook-doctor.yml"
    wf = yaml.safe_load(path.read_text(encoding="utf-8"))
    on = wf["on"] if "on" in wf else wf[True]
    assert list(on) == ["workflow_dispatch"]
    assert wf["permissions"] == {"contents": "read"}
    steps = [s for job in wf["jobs"].values() for s in job["steps"]]
    assert all("uses" not in s for s in steps), "checks out or runs an action"
    for step in steps:
        run = step["run"]
        for name in ("KEY", "TOKEN"):
            assert f'echo "${name}"' not in run and f"echo ${name}" not in run
        assert "set -x" not in run
    text = path.read_text(encoding="utf-8")
    assert "max_tokens: 1" in text
