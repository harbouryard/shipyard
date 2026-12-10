"""before_tool_call: the one gate between the workflow and every tool.

The workflow never calls a tool except through `before_tool_call`. For a
`write` or `irreversible` tool it dispatches only when the journal holds an
ApprovalDecided for this exact, journaled call that approves it, names its
approver and time, and, for `irreversible`, was confirmed. Decisions reach the
journal only through POST /runs/{id}/approvals, never from model output.

The check is on the journaled decision, not on how it got there: a decision
written any other way, or by an older version without the stamps, does not
dispatch (D-2).
"""

from dataclasses import dataclass

from pydantic import BaseModel, ValidationError
from shipyard_contracts.platform import ApprovalDecided, ApprovalRequest, ToolCall
from shipyard_tools.reference.registry import TOOLS, RegisteredTool
from shipyard_tools.reference.send_notice import approval_request_id

from shipyard_agent_api.reference.journal import Journal

GATED = {"write", "irreversible"}


@dataclass(frozen=True)
class Dispatch:
    tool: RegisteredTool
    args: BaseModel
    approval: ApprovalDecided | None


@dataclass(frozen=True)
class Suspend:
    request: ApprovalRequest


@dataclass(frozen=True)
class Block:
    error_type: str
    message: str


def before_tool_call(
    journal: Journal, run_id: str, call: ToolCall
) -> Dispatch | Suspend | Block:
    tool = TOOLS.get(call.tool_name)
    if tool is None:
        return Block("unknown_tool", f"no tool named {call.tool_name!r}")
    try:
        args = tool.input_model.model_validate(call.arguments)
    except ValidationError as e:
        return Block("invalid_arguments", e.errors(include_url=False).__repr__())
    if tool.spec.risk_tier not in GATED:
        return Dispatch(tool, args, None)

    request = ApprovalRequest(
        id=approval_request_id(call), tool_call=call, risk_tier=tool.spec.risk_tier
    )
    decision = journal.decision(run_id, request.id)
    if decision is None:
        journal.request_approval(run_id, request)
        return Suspend(request)
    if not decision.decision.approved:
        return Block(
            "approval_rejected", "the approver rejected this call; it was not run"
        )
    if not decision.decided_by or decision.decided_at is None:
        return Block(
            "approval_unattributed",
            "the approval does not name its approver; it was not run",
        )
    if request.risk_tier == "irreversible" and decision.confirmed_at is None:
        return Block(
            "approval_unconfirmed",
            "the approver did not confirm this irreversible call; it was not run",
        )
    return Dispatch(tool, args, decision)
