"""before_tool_call: the one gate between the workflow and every tool.

The workflow never calls a tool except through `before_tool_call`. For a
`write` or `irreversible` tool it dispatches only when the journal holds an
approved ApprovalDecision for this exact, journaled call. Decisions reach the
journal only through POST /runs/{id}/approvals, never from model output.
"""

from dataclasses import dataclass

from pydantic import BaseModel, ValidationError
from shipyard_contracts.platform import ApprovalDecision, ApprovalRequest, ToolCall
from shipyard_tools.reference.registry import TOOLS, RegisteredTool
from shipyard_tools.reference.send_notice import approval_request_id

from shipyard_agent_api.reference.journal import Journal

GATED = {"write", "irreversible"}


@dataclass(frozen=True)
class Dispatch:
    tool: RegisteredTool
    args: BaseModel
    approval: ApprovalDecision | None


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
    if not decision.approved:
        return Block(
            "approval_rejected", "the approver rejected this call; it was not run"
        )
    return Dispatch(tool, args, decision)
