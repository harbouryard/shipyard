"""Tool declarations and the calls the agent makes to them."""

from typing import Annotated, Literal

from pydantic import Field, JsonValue

from shipyard_contracts.platform._base import Contract

type RiskTier = Literal["read", "write", "irreversible"]
"""Read by the before_tool_call hook (gates write and irreversible), the
ApprovalCard (double-confirm on irreversible) and the approval_policy eval."""

ToolName = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]*$")]


class ToolSpec(Contract):
    """A tool the agent may call, with its declared risk tier."""

    name: ToolName
    """before_tool_call looks the spec up by it; tool_selection eval matches it."""
    description: str
    """The model step sends it to the provider as the tool description."""
    risk_tier: RiskTier
    """before_tool_call gates on it; approval_policy eval checks every gated call."""
    input_schema: dict[str, JsonValue]
    """The model step sends it as the input schema; before_tool_call validates
    ToolCall.arguments against it."""


class ToolCall(Contract):
    """One call the agent asked to make."""

    id: str
    """Links ApprovalRequest to call; useRunEvents pairs started with result;
    ToolCallCard key."""
    tool_name: ToolName
    """before_tool_call spec lookup; ToolCallCard label; tool_selection eval."""
    arguments: dict[str, JsonValue]
    """before_tool_call validation; ApprovalCard shows it; tool_selection eval."""
