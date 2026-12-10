"""Human approval of a gated tool call."""

from pydantic import AwareDatetime, StrictBool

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
    """A human's answer to an ApprovalRequest, as the client sends it.

    Who decided and when are never part of it: the server stamps them on
    ApprovalDecided from the authenticated caller and its own clock.
    """

    request_id: str
    """before_tool_call resumes the matching paused call."""
    approved: StrictBool
    """before_tool_call dispatches or blocks; approval_policy eval. Only a JSON
    boolean is accepted: "yes" or 1 is a 422 (D-3)."""
    confirmation_token: str | None = None
    """The approval endpoint checks it: the token ApprovalAccepted returned for
    an irreversible call, sent back to confirm that approval."""


class ApprovalAccepted(Contract):
    """The approval endpoint's answer to an accepted ApprovalDecision."""

    accepted: bool
    """ApprovalCard: the decision was taken."""
    confirmation_token: str | None
    """ApprovalCard: set when an irreversible approval still needs the
    approver's confirmation; sent back as ApprovalDecision.confirmation_token.
    Nothing has run yet."""
    expires_at: AwareDatetime | None
    """ApprovalCard: when the confirmation token stops being accepted."""
