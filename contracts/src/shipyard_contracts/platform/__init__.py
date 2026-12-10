"""Platform contracts, owned by the template and shared by every project."""

from pydantic import BaseModel

from shipyard_contracts.platform.approvals import (
    ApprovalAccepted,
    ApprovalDecision,
    ApprovalRequest,
)
from shipyard_contracts.platform.events import (
    AgentEvent,
    ApprovalDecided,
    ApprovalRequested,
    AssistantMessage,
    RunFinished,
    RunStatus,
    ToolCallStarted,
    ToolResult,
)
from shipyard_contracts.platform.runs import RunRecord
from shipyard_contracts.platform.tools import RiskTier, ToolCall, ToolSpec

__all__ = [
    "AgentEvent",
    "ApprovalAccepted",
    "ApprovalDecided",
    "ApprovalDecision",
    "ApprovalRequest",
    "ApprovalRequested",
    "AssistantMessage",
    "MODELS",
    "RiskTier",
    "RunFinished",
    "RunRecord",
    "RunStatus",
    "ToolCall",
    "ToolCallStarted",
    "ToolResult",
    "ToolSpec",
]

# Event variants are exported through AgentEvent's schema, so they are not
# listed separately.
MODELS: tuple[type[BaseModel], ...] = (
    ToolSpec,
    ToolCall,
    ApprovalRequest,
    ApprovalDecision,
    ApprovalAccepted,
    AgentEvent,
    RunRecord,
)
