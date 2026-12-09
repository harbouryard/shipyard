"""Human approval of a gated tool call."""

from shipyard_contracts.platform._base import Contract
from shipyard_contracts.platform.tools import RiskTier, ToolCall


class ApprovalRequest(Contract):
    """The before_tool_call hook paused a call and asks a human to decide."""

    id: str
    """ApprovalCard sends it back as ApprovalDecision.request_id."""
    tool_call: ToolCall
    """ApprovalCard shows the call inline, with no lookup."""
    risk_tier: RiskTier
    """ApprovalCard badge and double-confirm, without the ToolSpec catalog."""


class ApprovalDecision(Contract):
    """A human's answer to an ApprovalRequest."""

    request_id: str
    """before_tool_call resumes the matching paused call."""
    approved: bool
    """before_tool_call dispatches or blocks; approval_policy eval."""
