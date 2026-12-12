"""The intent and spec lint (review 2026-12-10: A-1, A-2, A-5; N12).

scripts/doc_lint.py is the only control behind "an intent file that fails
the intent lint is merged" and the spec format. These tests run it on
scratch trees, check that the shipped templates carry exactly its required
keys and headings, and that verify runs it in preflight.
"""

from __future__ import annotations

import importlib.util
import re
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "doc_lint.py"


def load(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


lint = load("doc_lint_under_test", SCRIPT)

GOOD_INTENT = """---
autonomy: act-with-approval
side_effects: none
data_touched: invented fixture documents
success_measure: the E2E passes
---

# Intent: example
"""


def section_text(headings: tuple[str, ...]) -> str:
    return "".join(f"## {h}\n\nFilled in.\n\n" for h in headings)


GOOD_SPEC = "---\nstatus: approved\n---\n\n# Example\n\n" + section_text(
    lint.SPEC_HEADINGS
)
GOOD_PLAN = "# Example: plan\n\n" + section_text(lint.PLAN_HEADINGS)


def run(root: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--root", str(root)],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


def write(root: Path, files: dict[str, str]) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


GOOD = {
    "intent/example.md": GOOD_INTENT,
    "specs/example/spec.md": GOOD_SPEC,
    "specs/example/plan.md": GOOD_PLAN,
}


def test_good_tree_passes(tmp_path: Path) -> None:
    result = run(write(tmp_path, GOOD))
    assert result.returncode == 0, result.stderr
    assert "doc lint passed: 1 intent(s), 1 spec(s)" in result.stdout


def test_empty_tree_passes(tmp_path: Path) -> None:
    result = run(tmp_path)
    assert result.returncode == 0, result.stderr
    assert "0 intent(s), 0 spec(s)" in result.stdout


@pytest.mark.parametrize(
    ("files", "expected"),
    [
        pytest.param(
            {
                "intent/example.md": GOOD_INTENT.replace(
                    "success_measure: the E2E passes\n", ""
                )
            },
            'intent/example.md: missing or empty "success_measure"',
            id="intent-missing-key",
        ),
        pytest.param(
            {
                "intent/example.md": GOOD_INTENT.replace(
                    "side_effects: none", "side_effects:"
                )
            },
            'intent/example.md: missing or empty "side_effects"',
            id="intent-empty-key",
        ),
        pytest.param(
            {"intent/example.md": GOOD_INTENT.replace("act-with-approval", "yolo")},
            'intent/example.md: autonomy "yolo" is not one of',
            id="intent-bad-autonomy",
        ),
        pytest.param(
            {"intent/example.md": "# Intent: no front matter\n"},
            "intent/example.md: no front matter",
            id="intent-no-front-matter",
        ),
        pytest.param(
            {"intent/example.md": GOOD_INTENT.replace("---\n\n# Intent", "\n# Intent")},
            "intent/example.md: no front matter",
            id="intent-unclosed-front-matter",
        ),
        pytest.param(
            {"intent/nested/deep.md": "no front matter\n"},
            "intent/nested/deep.md: no front matter",
            id="intent-nested",
        ),
        pytest.param(
            {
                "specs/example/spec.md": GOOD_SPEC.replace(
                    "## Approval points", "## Approvals"
                )
            },
            'specs/example/spec.md: missing heading "## Approval points"',
            id="spec-missing-heading",
        ),
        pytest.param(
            {
                "specs/example/spec.md": GOOD_SPEC.replace(
                    "## Evals\n\nFilled in.", "## Evals\n\n<!-- todo -->"
                )
            },
            'specs/example/spec.md: empty section "## Evals"',
            id="spec-comment-only-section",
        ),
        pytest.param(
            {"specs/example/spec.md": GOOD_SPEC.replace("approved", "done")},
            'specs/example/spec.md: status "done" is not one of',
            id="spec-bad-status",
        ),
        pytest.param(
            {"specs/example/spec.md": GOOD_SPEC.split("---\n", 2)[2]},
            "specs/example/spec.md: no front matter",
            id="spec-no-front-matter",
        ),
        pytest.param(
            {
                "specs/example/plan.md": GOOD_PLAN.replace(
                    "## Risks\n\nFilled in.\n\n", ""
                )
            },
            'specs/example/plan.md: missing heading "## Risks"',
            id="plan-missing-heading",
        ),
        pytest.param(
            {"specs/other/spec.md": GOOD_SPEC},
            "specs/other/plan.md: missing",
            id="plan-missing",
        ),
        pytest.param(
            {"specs/other/plan.md": GOOD_PLAN},
            "specs/other/spec.md: missing",
            id="spec-missing",
        ),
    ],
)
def test_finding(tmp_path: Path, files: dict[str, str], expected: str) -> None:
    result = run(write(tmp_path, {**GOOD, **files}))
    assert result.returncode == 1, result.stdout
    assert f"doc lint FAILED: {expected}" in result.stderr, result.stderr


def test_templates_and_readmes_are_not_linted(tmp_path: Path) -> None:
    for rel in (
        "intent/TEMPLATE.md",
        "intent/README.md",
        "specs/TEMPLATE.md",
        "specs/PLAN_TEMPLATE.md",
        "specs/README.md",
    ):
        write(tmp_path, {rel: (ROOT / rel).read_text(encoding="utf-8")})
    result = run(tmp_path)
    assert result.returncode == 0, result.stderr


def test_this_repo_passes() -> None:
    result = run(ROOT)
    assert result.returncode == 0, result.stderr


def headings(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8")
    return re.findall(r"^## (.+?)\s*$", text, re.M)


def test_spec_template_has_exactly_the_required_headings() -> None:
    assert headings(ROOT / "specs" / "TEMPLATE.md") == list(lint.SPEC_HEADINGS)


def test_plan_template_has_exactly_the_required_headings() -> None:
    assert headings(ROOT / "specs" / "PLAN_TEMPLATE.md") == list(lint.PLAN_HEADINGS)


def test_intent_template_has_exactly_the_required_keys() -> None:
    text = (ROOT / "intent" / "TEMPLATE.md").read_text(encoding="utf-8")
    fields, _ = lint.front_matter(text)
    assert fields is not None, "intent/TEMPLATE.md has no front matter"
    assert tuple(fields) == lint.INTENT_KEYS


def test_filled_templates_pass(tmp_path: Path) -> None:
    """A template with every section filled in passes: the lint and the
    templates agree."""
    spec = (ROOT / "specs" / "TEMPLATE.md").read_text(encoding="utf-8")
    plan = (ROOT / "specs" / "PLAN_TEMPLATE.md").read_text(encoding="utf-8")
    intent = (ROOT / "intent" / "TEMPLATE.md").read_text(encoding="utf-8")
    fill = re.compile(r"^(## .+)$", re.M)
    write(
        tmp_path,
        {
            "specs/x/spec.md": fill.sub(r"\1\n\nFilled in.", spec),
            "specs/x/plan.md": fill.sub(r"\1\n\nFilled in.", plan),
            "intent/x.md": re.sub(r"^(\w+):$", r"\1: suggest", intent, flags=re.M),
        },
    )
    result = run(tmp_path)
    assert result.returncode == 0, result.stderr


def test_unfilled_templates_fail(tmp_path: Path) -> None:
    write(
        tmp_path,
        {
            "specs/x/spec.md": (ROOT / "specs" / "TEMPLATE.md").read_text(
                encoding="utf-8"
            ),
            "specs/x/plan.md": (ROOT / "specs" / "PLAN_TEMPLATE.md").read_text(
                encoding="utf-8"
            ),
            "intent/x.md": (ROOT / "intent" / "TEMPLATE.md").read_text(
                encoding="utf-8"
            ),
        },
    )
    result = run(tmp_path)
    assert result.returncode == 1
    for heading in (*lint.SPEC_HEADINGS, *lint.PLAN_HEADINGS):
        assert f'empty section "## {heading}"' in result.stderr
    for key in lint.INTENT_KEYS:
        assert f'missing or empty "{key}"' in result.stderr


def test_verify_preflight_runs_doc_lint() -> None:
    verify = load("verify_for_doc_lint", ROOT / "scripts" / "verify.py")
    stages = dict(verify.stages(list(verify.PACKAGES)))
    commands = [" ".join(map(str, cmd)) for cmd in stages["preflight"]]
    assert any("scripts/doc_lint.py" in c for c in commands), commands
