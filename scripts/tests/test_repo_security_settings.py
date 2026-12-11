"""Repository security settings (review 2026-12-10: B-1, A-21, F-3).

Two kinds of test:

- SECURITY.md and LICENSE are judged as committed files.
- The GitHub settings (secret scanning, push protection, validity checks, the
  v* tag ruleset, private vulnerability reporting) live on the server, so CI
  cannot read them: GITHUB_TOKEN has no admin scope. They are judged by
  scripts/check_repo_settings.py, which a reviewer runs with an admin token.
  These tests judge that script against invented API responses
  (fixtures/repo-settings, ADR 0005), including the shapes that look enabled
  but do not protect anything.

The script's interface, fixed here:

- ``check(repo, run=run, pins=pins) -> list[str]``: one ``"<control>: why"``
  string per control that is off; ``[]`` when all are on.
- ``main(argv, run=run) -> int``: 0 all on, 1 a control is off, 2 a setting
  could not be read.
- ``run(path)`` returns the parsed JSON for ``gh api <path>``, ``None`` for
  HTTP 404, and raises on any other failure.
"""

from __future__ import annotations

import copy
import importlib.util
import json
import re
import sys
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "check_repo_settings.py"
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "repo-settings"

REPO = "example-org/example-repo"
API = f"repos/{REPO}"
TAG_SHA = "1" * 40
PINS = {"v0.1.0": TAG_SHA}

CONTROLS = {
    "secret_scanning",
    "push_protection",
    "validity_checks",
    "tag_ruleset",
    "private_vulnerability_reporting",
    "license",
    "security_policy",
}

Responses = dict[str, Any]
Run = Callable[[str], Any]


def load_script() -> ModuleType:
    assert SCRIPT.is_file(), "scripts/check_repo_settings.py does not exist"
    spec = importlib.util.spec_from_file_location("check_repo_settings", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def responses(name: str) -> Responses:
    data = json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    data.pop("_comment", None)
    return data


def runner(data: Responses) -> Run:
    """gh api stand-in: unknown paths are 404, like a resource that is absent."""

    def run(path: str) -> Any:
        value = data.get(path.split("?", 1)[0])
        if isinstance(value, Exception):
            raise value
        return copy.deepcopy(value)

    return run


def failed_controls(failures: list[str]) -> set[str]:
    for failure in failures:
        assert re.match(r"^[a-z_]+: \S", failure), f"bad failure line: {failure!r}"
    return {failure.split(":", 1)[0] for failure in failures}


def check(data: Responses, pins: dict[str, str] | None = None) -> set[str]:
    failures = load_script().check(REPO, run=runner(data), pins=pins or {})
    assert isinstance(failures, list)
    return failed_controls(failures)


# --- mutations of the hardened state --------------------------------------


def ruleset(data: Responses) -> dict[str, Any]:
    found = data[f"{API}/rulesets/101"]
    assert isinstance(found, dict)
    return found


def set_ruleset(**fields: Any) -> Callable[[Responses], None]:
    def mutate(data: Responses) -> None:
        ruleset(data).update(fields)
        summary = data[f"{API}/rulesets"][0]
        for key in ("target", "enforcement"):
            if key in fields:
                summary[key] = fields[key]

    return mutate


def set_ref_name(include: list[str], exclude: list[str]) -> Callable[[Responses], None]:
    return set_ruleset(
        conditions={"ref_name": {"include": include, "exclude": exclude}}
    )


def drop_bypass_actors(data: Responses) -> None:
    del ruleset(data)["bypass_actors"]


def drop_ruleset_detail(data: Responses) -> None:
    data[f"{API}/rulesets/101"] = None


def set_security(feature: str, status: str) -> Callable[[Responses], None]:
    def mutate(data: Responses) -> None:
        data[API]["security_and_analysis"][feature]["status"] = status

    return mutate


def drop_security_and_analysis(data: Responses) -> None:
    del data[API]["security_and_analysis"]


def set_license(value: Any) -> Callable[[Responses], None]:
    def mutate(data: Responses) -> None:
        data[API]["license"] = value

    return mutate


def set_path(path: str, value: Any) -> Callable[[Responses], None]:
    def mutate(data: Responses) -> None:
        data[f"{API}/{path}"] = value

    return mutate


BYPASS_SHAPES: list[tuple[str, Callable[[Responses], None], set[str]]] = [
    ("ruleset-evaluate-mode", set_ruleset(enforcement="evaluate"), {"tag_ruleset"}),
    ("ruleset-disabled", set_ruleset(enforcement="disabled"), {"tag_ruleset"}),
    ("ruleset-targets-branches", set_ruleset(target="branch"), {"tag_ruleset"}),
    (
        "include-misses-v-tags",
        set_ref_name(["refs/tags/release-*"], []),
        {"tag_ruleset"},
    ),
    (
        "include-only-v0.1.0",
        set_ref_name(["refs/tags/v0.1.0"], []),
        {"tag_ruleset"},
    ),
    (
        "exclude-covers-release",
        set_ref_name(["refs/tags/v*"], ["refs/tags/v0.*"]),
        {"tag_ruleset"},
    ),
    ("deletion-only", set_ruleset(rules=[{"type": "deletion"}]), {"tag_ruleset"}),
    ("update-only", set_ruleset(rules=[{"type": "update"}]), {"tag_ruleset"}),
    (
        "admin-bypass",
        set_ruleset(
            bypass_actors=[
                {"actor_id": 5, "actor_type": "RepositoryRole", "bypass_mode": "always"}
            ]
        ),
        {"tag_ruleset"},
    ),
    ("bypass-actors-unreadable", drop_bypass_actors, {"tag_ruleset"}),
    ("ruleset-detail-404", drop_ruleset_detail, {"tag_ruleset"}),
    (
        "token-not-admin",
        drop_security_and_analysis,
        {"secret_scanning", "push_protection", "validity_checks"},
    ),
    (
        "scanning-off-push-protection-on",
        set_security("secret_scanning", "disabled"),
        {"secret_scanning"},
    ),
    (
        "push-protection-off",
        set_security("secret_scanning_push_protection", "disabled"),
        {"push_protection"},
    ),
    (
        "validity-checks-off",
        set_security("secret_scanning_validity_checks", "disabled"),
        {"validity_checks"},
    ),
    ("license-undetected", set_license(None), {"license"}),
    (
        "license-noassertion",
        set_license({"key": "other", "name": "Other", "spdx_id": "NOASSERTION"}),
        {"license"},
    ),
    (
        "pvr-off",
        set_path("private-vulnerability-reporting", {"enabled": False}),
        {"private_vulnerability_reporting"},
    ),
    (
        "pvr-unreadable",
        set_path("private-vulnerability-reporting", None),
        {"private_vulnerability_reporting"},
    ),
    ("no-security-policy", set_path("contents/SECURITY.md", None), {"security_policy"}),
    (
        "release-tag-moved",
        set_path(
            "git/ref/tags/v0.1.0",
            {"ref": "refs/tags/v0.1.0", "object": {"type": "commit", "sha": "2" * 40}},
        ),
        {"pinned_tag"},
    ),
    ("release-tag-deleted", set_path("git/ref/tags/v0.1.0", None), {"pinned_tag"}),
]


def org_ruleset(data: Responses) -> None:
    for item in (data[f"{API}/rulesets"][0], ruleset(data)):
        item["source_type"] = "Organization"
        item["source"] = "example-org"


def split_rulesets(data: Responses) -> None:
    second = copy.deepcopy(ruleset(data))
    second.update(id=102, name="release tags: no delete", rules=[{"type": "deletion"}])
    ruleset(data)["rules"] = [{"type": "update"}]
    data[f"{API}/rulesets"].append(
        {k: second[k] for k in ("id", "name", "target", "source_type", "source")}
        | {"enforcement": "active"}
    )
    data[f"{API}/rulesets/102"] = second


def unrelated_branch_ruleset_with_bypass(data: Responses) -> None:
    branch = copy.deepcopy(ruleset(data))
    branch.update(
        id=103,
        name="main",
        target="branch",
        conditions={"ref_name": {"include": ["~DEFAULT_BRANCH"], "exclude": []}},
        bypass_actors=[
            {"actor_id": 5, "actor_type": "RepositoryRole", "bypass_mode": "always"}
        ],
        rules=[{"type": "non_fast_forward"}],
    )
    data[f"{API}/rulesets"].append(
        {k: branch[k] for k in ("id", "name", "target", "source_type", "source")}
        | {"enforcement": "active"}
    )
    data[f"{API}/rulesets/103"] = branch


def annotated_tag(data: Responses) -> None:
    tag_object = "3" * 40
    data[f"{API}/git/ref/tags/v0.1.0"] = {
        "ref": "refs/tags/v0.1.0",
        "object": {"type": "tag", "sha": tag_object},
    }
    data[f"{API}/git/tags/{tag_object}"] = {
        "sha": tag_object,
        "tag": "v0.1.0",
        "object": {"type": "commit", "sha": TAG_SHA},
    }


def policy_in_dot_github(data: Responses) -> None:
    data[f"{API}/contents/SECURITY.md"] = None
    data[f"{API}/contents/.github/SECURITY.md"] = {
        "type": "file",
        "name": "SECURITY.md",
        "path": ".github/SECURITY.md",
    }


MATCHING_VARIANTS: list[tuple[str, Callable[[Responses], None]]] = [
    ("include-all", set_ref_name(["~ALL"], [])),
    ("exclude-unrelated", set_ref_name(["refs/tags/v*"], ["refs/tags/nightly-*"])),
    ("org-ruleset", org_ruleset),
    ("update-and-deletion-split", split_rulesets),
    ("unrelated-branch-bypass", unrelated_branch_ruleset_with_bypass),
    ("annotated-release-tag", annotated_tag),
    ("policy-in-dot-github", policy_in_dot_github),
]


# --- F-3: committed files --------------------------------------------------


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="F-3: no SECURITY.md")
def test_security_policy_present() -> None:
    policy = ROOT / "SECURITY.md"
    assert policy.is_file(), "no SECURITY.md at the repository root"
    text = policy.read_text(encoding="utf-8")
    assert "/security/advisories/new" in text, (
        "SECURITY.md does not point reporters at private vulnerability reporting"
    )
    section = re.search(
        r"^#+\s*Response times?\s*$(.*?)(?=^#|\Z)", text, re.M | re.S | re.I
    )
    assert section, "SECURITY.md has no 'Response times' section"
    assert re.search(r"\b\d+\s+(business\s+)?(days?|hours?)\b", section.group(1)), (
        "the 'Response times' section names no time in days or hours"
    )


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="F-3: no LICENSE")
def test_license_is_apache_2() -> None:
    license_file = ROOT / "LICENSE"
    assert license_file.is_file(), "no LICENSE at the repository root"
    text = license_file.read_text(encoding="utf-8")
    assert "Apache License" in text
    assert "Version 2.0, January 2004" in text
    assert "TERMS AND CONDITIONS FOR USE, REPRODUCTION, AND DISTRIBUTION" in text


# --- B-1, A-21, F-3: the settings check -------------------------------------


@pytest.mark.xfail(
    strict=True, raises=AssertionError, reason="B-1, A-21, F-3: no settings check"
)
def test_today_state_fails() -> None:
    assert check(responses("today"), PINS) == CONTROLS


@pytest.mark.xfail(
    strict=True, raises=AssertionError, reason="B-1, A-21, F-3: no settings check"
)
def test_hardened_state_passes() -> None:
    assert check(responses("hardened"), PINS) == set()


@pytest.mark.xfail(
    strict=True, raises=AssertionError, reason="B-1, A-21: no settings check"
)
@pytest.mark.parametrize(
    ("mutate", "expected"),
    [(m, e) for _, m, e in BYPASS_SHAPES],
    ids=[name for name, _, _ in BYPASS_SHAPES],
)
def test_bypass_shapes_fail(
    mutate: Callable[[Responses], None], expected: set[str]
) -> None:
    data = responses("hardened")
    mutate(data)
    assert check(data, PINS) == expected


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="A-21: no settings check")
@pytest.mark.parametrize(
    "mutate", [m for _, m in MATCHING_VARIANTS], ids=[n for n, _ in MATCHING_VARIANTS]
)
def test_matching_variants_pass(mutate: Callable[[Responses], None]) -> None:
    data = responses("hardened")
    mutate(data)
    assert check(data, PINS) == set()


@pytest.mark.xfail(
    strict=True, raises=AssertionError, reason="B-1, A-21, F-3: no settings check"
)
def test_cli_exit_codes() -> None:
    main = load_script().main
    pin = ["--pin-tag", f"v0.1.0={TAG_SHA}"]
    assert main(["--repo", REPO, *pin], run=runner(responses("hardened"))) == 0
    assert main(["--repo", REPO, *pin], run=runner(responses("today"))) == 1


@pytest.mark.xfail(
    strict=True, raises=AssertionError, reason="B-1, A-21, F-3: no settings check"
)
def test_cli_fails_closed() -> None:
    main = load_script().main

    def unreachable(path: str) -> Any:
        raise RuntimeError(f"gh: HTTP 403 for {path}")

    assert main(["--repo", REPO], run=unreachable) == 2

    partly = responses("hardened")
    partly[f"{API}/rulesets"] = RuntimeError("gh: HTTP 500")
    assert main(["--repo", REPO], run=runner(partly)) == 2
