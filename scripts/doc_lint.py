"""Lint intent files and spec folders (review 2026-12-10: A-1, A-2, A-5).

Standard library only. `make verify` runs it in preflight, so a malformed
intent or an incomplete spec fails verify locally and in CI.

Intent (`intent/**/*.md`, except the top-level README.md and TEMPLATE.md):
a front matter block of `key: value` lines between `---` fences, with every
key in INTENT_KEYS present and non-empty, and `autonomy` one of AUTONOMY.

Spec folder (each folder directly under `specs/`): a `spec.md` whose front
matter has `status` in STATUSES and which has every heading in SPEC_HEADINGS,
and a `plan.md` with every heading in PLAN_HEADINGS. A section counts as
empty when it holds only blank lines and HTML comments, so a template copied
without filling it in fails. Other headings are allowed, in any order.

The templates in intent/ and specs/ carry exactly these headings and keys;
scripts/tests/test_doc_lint.py keeps them in step.

Exit 0 when everything passes, 1 on any finding.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

INTENT_KEYS = ("autonomy", "side_effects", "data_touched", "success_measure")
AUTONOMY = ("suggest", "act-with-approval", "autonomous")
STATUSES = ("draft", "approved")
SPEC_HEADINGS = (
    "Goal and success measure",
    "Autonomy",
    "Tools and risk tiers",
    "Approval points",
    "Data touched",
    "Untrusted input",
    "Failure and recovery",
    "Observability",
    "Evals",
    "Concerns",
)
PLAN_HEADINGS = ("Files", "Order", "Risks", "Proof")
SKIP = ("README.md", "TEMPLATE.md")

COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
FENCE = "---"


def front_matter(text: str) -> tuple[dict[str, str] | None, str]:
    """Return the front matter as a dict (None if there is none or it is
    malformed) and the body after it."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != FENCE:
        return None, text
    fields: dict[str, str] = {}
    for i, line in enumerate(lines[1:], start=1):
        if line.strip() == FENCE:
            return fields, "\n".join(lines[i + 1 :])
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        key, sep, value = line.partition(":")
        if not sep or not key.strip() or " " in key.strip():
            return None, text
        fields[key.strip()] = value.strip()
    return None, text  # no closing fence


def sections(body: str) -> dict[str, str]:
    """Map each `## Heading` to the text under it, up to the next `## `."""
    found: dict[str, str] = {}
    current: str | None = None
    for line in body.splitlines():
        if line.startswith("## "):
            current = line[3:].strip()
            found.setdefault(current, "")
        elif current is not None:
            found[current] += line + "\n"
    return found


def missing_headings(body: str, required: tuple[str, ...]) -> list[str]:
    have = sections(body)
    errors = []
    for heading in required:
        if heading not in have:
            errors.append(f'missing heading "## {heading}"')
        elif not COMMENT.sub("", have[heading]).strip():
            errors.append(f'empty section "## {heading}"')
    return errors


def lint_intent(path: Path) -> list[str]:
    fields, _ = front_matter(path.read_text(encoding="utf-8"))
    if fields is None:
        return ["no front matter: start the file with --- key: value lines ---"]
    errors = [f'missing or empty "{k}"' for k in INTENT_KEYS if not fields.get(k)]
    autonomy = fields.get("autonomy")
    if autonomy and autonomy not in AUTONOMY:
        errors.append(f'autonomy "{autonomy}" is not one of {", ".join(AUTONOMY)}')
    return errors


def lint_spec_folder(folder: Path) -> list[tuple[Path, str]]:
    errors: list[tuple[Path, str]] = []
    spec, plan = folder / "spec.md", folder / "plan.md"
    if not spec.is_file():
        errors.append((spec, "missing: every spec folder needs spec.md"))
    else:
        fields, body = front_matter(spec.read_text(encoding="utf-8"))
        status = (fields or {}).get("status")
        if fields is None:
            errors.append((spec, "no front matter: add --- status: draft ---"))
        elif status not in STATUSES:
            errors.append(
                (spec, f'status "{status or ""}" is not one of {", ".join(STATUSES)}')
            )
        errors += [(spec, e) for e in missing_headings(body, SPEC_HEADINGS)]
    if not plan.is_file():
        errors.append((plan, "missing: every spec folder needs plan.md"))
    else:
        _, body = front_matter(plan.read_text(encoding="utf-8"))
        errors += [(plan, e) for e in missing_headings(body, PLAN_HEADINGS)]
    return errors


def intent_files(root: Path) -> list[Path]:
    folder = root / "intent"
    if not folder.is_dir():
        return []
    return sorted(
        p for p in folder.rglob("*.md") if not (p.parent == folder and p.name in SKIP)
    )


def spec_folders(root: Path) -> list[Path]:
    folder = root / "specs"
    if not folder.is_dir():
        return []
    return sorted(p for p in folder.iterdir() if p.is_dir())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parents[1],
        help="repository root (default: this checkout)",
    )
    root = parser.parse_args(argv).root
    intents, specs = intent_files(root), spec_folders(root)
    findings: list[tuple[Path, str]] = []
    for path in intents:
        findings += [(path, e) for e in lint_intent(path)]
    for folder in specs:
        findings += lint_spec_folder(folder)
    for path, error in findings:
        rel = path.relative_to(root).as_posix()
        print(f"doc lint FAILED: {rel}: {error}", file=sys.stderr)
    if findings:
        print(
            "doc lint: copy intent/TEMPLATE.md, specs/TEMPLATE.md or "
            "specs/PLAN_TEMPLATE.md and fill in every section",
            file=sys.stderr,
        )
        return 1
    print(f"doc lint passed: {len(intents)} intent(s), {len(specs)} spec(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
