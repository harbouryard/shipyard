"""Template-only checks for the Copier template (ADR 0006). Never rendered.

A templated file lives twice in this repo: the real file, which this repo uses
as a working project, and its `<file>.jinja` twin, which Copier renders in its
place (Copier skips a plain file whose `.jinja` sibling exists). The twins are
derived from the real files, never edited by hand:

    uv run --no-project python .github/template_check.py --write-twins

Checks (exit 1 on any failure):

    uv run --no-project python .github/template_check.py [--rendered DIR]

1. every twin equals what --write-twins would produce from its real file;
2. in every tracked CLAUDE.md, the lines from `## Project` to the end are the
   placeholder, because `copier update` keeps a project's text there (its
   Known mistakes included) only while the template never changes those
   lines (review 2026-12-10: A-6, E-2);
3. with --rendered DIR (a project rendered with the default answers), DIR
   holds exactly this repo's tracked files, byte for byte, minus the
   template-only files, plus the answers file.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# The answers the self-test renders with (template.yml passes github_org with
# --data, since it has no default), mapped to their Jinja placeholders.
ORG = ("@harbouryard/", "@{{ github_org }}/")
NAME = ('"name": "shipyard"', '"name": "{{ project_name }}"')
OWNERS = (
    "samhmariam\nsamuelhmariam\n",
    "{% for login in platform_owners.split(',') %}{{ login | trim }}\n{% endfor %}",
)

# Real file -> substitutions that turn it into its twin.
TWINS: dict[str, tuple[tuple[str, str], ...]] = {
    "package.json": (NAME,),
    ".github/CODEOWNERS": (ORG,),
    ".github/platform-owners": (OWNERS,),
    ".github/AREA.md": (ORG,),
    ".githooks/README.md": (ORG,),
    ".claude/README.md": (ORG,),
    "agent-api/README.md": (ORG,),
    "contracts/README.md": (ORG,),
    "docs/README.md": (ORG,),
    "docs/adr/README.md": (ORG,),
    "evals/README.md": (ORG,),
    "evals/cases/README.md": (ORG,),
    "intent/README.md": (ORG,),
    "lessons/README.md": (ORG,),
    "ops/README.md": (ORG,),
    "scripts/README.md": (ORG,),
    "specs/README.md": (ORG,),
    "tools/README.md": (ORG,),
    "web/README.md": (ORG,),
}

# Tracked files that copier.yml excludes from every render.
TEMPLATE_ONLY = {
    "copier.yml",
    "CHANGELOG.md",
    "LICENSE",
    "SECURITY.md",
    "docs/reviews/2026-12-10-template-review.json",
    "docs/reviews/2026-12-10-template-review.md",
    "docs/reviews/2026-12-11-simplicity-review.json",
    "docs/reviews/2026-12-11-simplicity-review.md",
    "scripts/tests/test_repo_security_settings.py",
    "scripts/tests/fixtures/repo-settings/hardened.json",
    "scripts/tests/fixtures/repo-settings/today.json",
    ".github/workflows/template.yml",
    ".github/settings/template-required-checks.json",
    ".github/template_check.py",
    "scripts/tests/test_template_mechanics.py",
    "specs/maintenance/spec.md",
    "specs/maintenance/plan.md",
    "intent/playbook-loop.md",
    "specs/playbook-loop/spec.md",
    "specs/playbook-loop/plan.md",
    "intent/team-adoption.md",
    "specs/team-adoption/spec.md",
    "specs/team-adoption/plan.md",
    "{{ _copier_conf.answers_file }}.jinja",
}
ANSWERS = ".copier-answers.yml"

PROJECT_PLACEHOLDER = (
    "## Project\n\n"
    "<!-- Filled by this project. Template updates never change this section. -->\n"
    "\n"
    "### Known mistakes\n\n"
    "<!-- One line per mistake an agent made here, and what to do instead. -->\n"
)


def twin_text(real: str) -> str:
    text = (ROOT / real).read_bytes().decode()
    if "{{" in text or "{%" in text or "{#" in text:
        raise SystemExit(f"{real}: contains Jinja syntax; twin it by hand with raw")
    for old, new in TWINS[real]:
        if old not in text:
            raise SystemExit(f"{real}: expected {old!r}, found none")
        text = text.replace(old, new)
    return text


def write_twins() -> int:
    for real in TWINS:
        (ROOT / f"{real}.jinja").write_bytes(twin_text(real).encode())
    print(f"wrote {len(TWINS)} twin(s)")
    return 0


def check_twins() -> list[str]:
    errors = []
    for real in TWINS:
        twin = ROOT / f"{real}.jinja"
        if not twin.exists() or twin.read_bytes().decode() != twin_text(real):
            errors.append(f"{twin.relative_to(ROOT).as_posix()} is stale")
    return errors


def claude_files() -> list[str]:
    """Every tracked CLAUDE.md, at any depth."""
    out = subprocess.run(
        ["git", "ls-files", "-z", "--", "CLAUDE.md", ":(glob)**/CLAUDE.md"],
        cwd=ROOT,
        capture_output=True,
        check=True,
    ).stdout.decode()
    return sorted(p for p in out.split("\0") if p)


def check_project_section() -> list[str]:
    errors = []
    files = claude_files()
    if "CLAUDE.md" not in files:
        errors.append("CLAUDE.md: not tracked")
    for path in files:
        text = (ROOT / path).read_bytes().decode()
        _, sep, tail = text.partition("## Project\n")
        if not sep or sep + tail != PROJECT_PLACEHOLDER:
            errors.append(
                f"{path}: the template changed lines in or after `## Project`"
            )
    return errors


def check_render(rendered: Path) -> list[str]:
    tracked = subprocess.run(
        ["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True
    ).stdout.decode()
    expected = {p for p in tracked.split("\0") if p} - TEMPLATE_ONLY
    expected -= {f"{real}.jinja" for real in TWINS}
    got = {
        p.relative_to(rendered).as_posix()
        for p in rendered.rglob("*")
        if p.is_file() and ".git" not in p.relative_to(rendered).parts
    }
    errors = [f"missing from render: {p}" for p in sorted(expected - got)]
    errors += [f"unexpected in render: {p}" for p in sorted(got - expected - {ANSWERS})]
    # Compare with the index, not the working tree: Copier renders from git
    # blobs, and a working copy may differ in line endings (core.autocrlf).
    for p in sorted(expected & got):
        blob = subprocess.run(
            ["git", "show", f":{p}"], cwd=ROOT, capture_output=True, check=True
        ).stdout
        if (rendered / p).read_bytes() != blob:
            errors.append(f"differs from the repo: {p}")
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--write-twins", action="store_true")
    parser.add_argument("--rendered", type=Path)
    args = parser.parse_args(argv)
    if args.write_twins:
        return write_twins()
    errors = check_twins() + check_project_section()
    if args.rendered:
        errors += check_render(args.rendered)
    for e in errors:
        print(f"template check: {e}", file=sys.stderr)
    if errors:
        print("template check FAILED", file=sys.stderr)
        return 1
    print(f"template check passed: {len(TWINS)} twin(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
