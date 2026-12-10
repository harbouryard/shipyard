"""Tool 2, risk tier `irreversible`: send a notice to a fake outbox.

The outbox is a JSONL file. A notice, once appended, counts as delivered and
cannot be recalled, which is why the tier is irreversible.
"""

import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field
from shipyard_contracts.platform import ApprovalDecided, ToolCall


class SendNoticeInput(BaseModel):
    model_config = ConfigDict(extra="forbid", title="send_notice")

    recipients: list[str] = Field(
        min_length=1,
        description="Email addresses to send the notice to.",
    )
    subject: str = Field(min_length=1)
    body: str = Field(min_length=1)


class ApprovalMissing(PermissionError):
    """Raised when send_notice runs without a matching, attributed and
    confirmed approval."""


def approval_request_id(call: ToolCall) -> str:
    """The one request id that can authorise this call."""
    return f"apr_{call.id}"


def send_notice(
    call: ToolCall,
    args: SendNoticeInput,
    approval: ApprovalDecided,
    outbox: Path,
) -> dict[str, object]:
    """Deliver the notice, at most once per tool call.

    Defence in depth: before_tool_call already gates this tool, but the tool
    refuses on its own unless it holds the journaled decision for this exact
    call, approved by a named approver and confirmed (D-2). A repeated call id
    returns the first receipt instead of sending again, so re-dispatching
    after a crash cannot double-send.
    """
    decision = approval.decision
    if (
        not decision.approved
        or decision.request_id != approval_request_id(call)
        or not approval.decided_by
        or approval.decided_at is None
        or approval.confirmed_at is None
    ):
        raise ApprovalMissing(call.id)
    for line in _read(outbox):
        if line["tool_call_id"] == call.id:
            return {
                "notice_id": line["notice_id"],
                "delivered": True,
                "duplicate": True,
            }
    notice_id = f"ntc_{call.id}"
    record = {
        "notice_id": notice_id,
        "tool_call_id": call.id,
        **args.model_dump(),
    }
    outbox.parent.mkdir(parents=True, exist_ok=True)
    with outbox.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record) + "\n")
    return {"notice_id": notice_id, "delivered": True, "duplicate": False}


def _read(outbox: Path) -> list[dict[str, object]]:
    if not outbox.exists():
        return []
    with outbox.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def read_outbox(outbox: Path) -> list[dict[str, object]]:
    """Every delivered notice, for tests and evals."""
    return _read(outbox)
