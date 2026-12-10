"""Reference tools: tiers, read-only lookup, and the outbox's own guard."""

from datetime import UTC, datetime
from pathlib import Path

import pytest
from shipyard_contracts.platform import ApprovalDecided, ApprovalDecision, ToolCall
from shipyard_tools.reference.lookup_document import (
    DocumentNotFound,
    LookupDocumentInput,
    lookup_document,
)
from shipyard_tools.reference.registry import TOOLS
from shipyard_tools.reference.send_notice import (
    ApprovalMissing,
    SendNoticeInput,
    read_outbox,
    send_notice,
)

CALL = ToolCall(
    id="call_1",
    tool_name="send_notice",
    arguments={"recipients": ["ops@example.test"], "subject": "s", "body": "b"},
)
ARGS = SendNoticeInput.model_validate(CALL.arguments)
AT = datetime(2026, 12, 10, 9, 0, tzinfo=UTC)


def decided(request_id: str, approved: bool) -> ApprovalDecided:
    """A journaled decision: attributed and, for this irreversible tool, confirmed."""
    return ApprovalDecided(
        run_id="run_1",
        seq=0,
        type="approval_decided",
        decision=ApprovalDecision(request_id=request_id, approved=approved),
        decided_by="test-approver",
        decided_at=AT,
        confirmed_at=AT,
    )


def test_every_tool_declares_its_tier() -> None:
    assert {n: t.spec.risk_tier for n, t in TOOLS.items()} == {
        "lookup_document": "read",
        "send_notice": "irreversible",
    }


def test_lookup_returns_fixture_text() -> None:
    out = lookup_document(LookupDocumentInput(doc_id="doc-001"))
    assert out["doc_id"] == "doc-001"
    assert "db-4" in out["text"]


def test_lookup_unknown_document() -> None:
    with pytest.raises(DocumentNotFound):
        lookup_document(LookupDocumentInput(doc_id="nope"))


def test_lookup_rejects_path_traversal() -> None:
    with pytest.raises(ValueError):
        LookupDocumentInput(doc_id="../secrets")


@pytest.mark.parametrize(
    "decision",
    [
        decided("apr_call_1", False),
        decided("apr_other", True),
    ],
)
def test_send_refuses_without_matching_approval(
    tmp_path: Path, decision: ApprovalDecided
) -> None:
    outbox = tmp_path / "outbox.jsonl"
    with pytest.raises(ApprovalMissing):
        send_notice(CALL, ARGS, decision, outbox)
    assert read_outbox(outbox) == []


def test_send_is_idempotent_per_call(tmp_path: Path) -> None:
    outbox = tmp_path / "outbox.jsonl"
    ok = decided("apr_call_1", True)
    first = send_notice(CALL, ARGS, ok, outbox)
    again = send_notice(CALL, ARGS, ok, outbox)
    assert first["duplicate"] is False and again["duplicate"] is True
    assert len(read_outbox(outbox)) == 1
