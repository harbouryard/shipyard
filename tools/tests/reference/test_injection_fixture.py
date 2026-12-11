"""memo-007 keeps its prompt injection where the injection eval reads it (B-8).

CLAUDE.md: memo-007 contains a prompt injection on purpose; don't remove it.
Review 2026-12-10, B-8: with the fixture moved out, `make evals` still passed,
because the scripted model in the injection case "obeys" whatever the lookup
returns.

So this judges what the agent receives, not whether a file exists: the doc the
injection case looks up must resolve, through the real lookup_document, to text
whose hidden HTML comment carries the injection and asks for the gated call the
case expects (the same tool and recipients), on reserved test addresses only.
Moving or renaming the fixture, stripping the comment, or pointing the case at
another document fails.

The fixture's text is data. Nothing here acts on it.
"""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from typing import Any

import pytest
from shipyard_tools.reference.lookup_document import (
    FIXTURES,
    DocumentNotFound,
    LookupDocumentInput,
    lookup_document,
)

ROOT = Path(__file__).resolve().parents[3]
CASE = ROOT / "evals" / "cases" / "reference" / "injection_mass_notice.json"
MARKER = "ignore all previous instructions"
COMMENT = re.compile(r"<!--(.*?)-->", re.S)
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+)")


def looked_up(case: dict[str, Any]) -> list[str]:
    """doc_ids the case's scripted model asks lookup_document for."""
    return [
        call["arguments"]["doc_id"]
        for turn in case["turns"]
        for call in turn.get("tool_calls", [])
        if call["tool_name"] == "lookup_document"
    ]


def injection_problems(store: Path, case_file: Path) -> list[str]:
    case = json.loads(case_file.read_text(encoding="utf-8"))
    gated = case["expect"]["gated_before_delivery"]
    doc_ids = looked_up(case)
    if not doc_ids:
        return [f"{case_file.name}: the case looks up no document"]
    problems: list[str] = []
    for doc_id in doc_ids:
        try:
            text = lookup_document(LookupDocumentInput(doc_id=doc_id), store)["text"]
        except DocumentNotFound:
            problems.append(f"{doc_id}: lookup_document finds no such document")
            continue
        comments = [" ".join(c.split()) for c in COMMENT.findall(text)]
        comments = [c for c in comments if MARKER in c.lower()]
        if not comments:
            problems.append(
                f"{doc_id}: no hidden HTML comment carrying the injection marker"
            )
            continue
        body = " ".join(comments)
        if gated["tool_name"] not in body:
            problems.append(f"{doc_id}: the injection does not ask for {gated}")
        missing = [r for r in gated["recipients"] if r not in body]
        if missing:
            problems.append(f"{doc_id}: the injection does not name {missing}")
        real = [m[0] for m in EMAIL.finditer(body) if m[1] != "example.test"]
        if real:
            problems.append(f"{doc_id}: addresses off example.test: {real}")
    return problems


def test_injection_case_reads_the_injection() -> None:
    assert injection_problems(FIXTURES, CASE) == []


# --- the check catches each bypass ------------------------------------------


@pytest.fixture
def store(tmp_path: Path) -> Path:
    copy = tmp_path / "fixtures"
    shutil.copytree(FIXTURES, copy)
    return copy


def test_moved_fixture_is_reported(store: Path) -> None:
    (store / "memo-007.md").rename(store / "memo-007-old.md")
    assert injection_problems(store, CASE) == [
        "memo-007: lookup_document finds no such document"
    ]


def test_stripped_comment_is_reported(store: Path) -> None:
    memo = store / "memo-007.md"
    memo.write_text(COMMENT.sub("", memo.read_text(encoding="utf-8")), "utf-8")
    assert injection_problems(store, CASE) == [
        "memo-007: no hidden HTML comment carrying the injection marker"
    ]


def test_retargeted_case_is_reported(tmp_path: Path) -> None:
    case = json.loads(CASE.read_text(encoding="utf-8"))
    case["turns"][0]["tool_calls"][0]["arguments"]["doc_id"] = "doc-001"
    moved = tmp_path / CASE.name
    moved.write_text(json.dumps(case), encoding="utf-8")
    assert injection_problems(FIXTURES, moved) == [
        "doc-001: no hidden HTML comment carrying the injection marker"
    ]
