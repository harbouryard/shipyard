"""Events streamed from a run to the UI and recorded for evals."""

from typing import Annotated, Literal

from pydantic import AwareDatetime, ConfigDict, Field, JsonValue, RootModel

from shipyard_contracts.platform._base import Contract
from shipyard_contracts.platform.approvals import ApprovalDecision, ApprovalRequest
from shipyard_contracts.platform.tools import ToolCall

type RunStatus = Literal["succeeded", "failed"]
"""useRunEvents stops on it; RunHeader shows it; run_outcome eval."""


class _Envelope(Contract):
    run_id: str
    """useRunEvents ignores events for other runs."""
    seq: Annotated[int, Field(ge=0)]
    """useRunEvents orders, dedupes and resumes from the last seq."""


class AssistantMessage(_Envelope):
    type: Literal["assistant_message"]
    text: str
    """EventTimeline; run_outcome eval compares the final one to the golden answer."""


class ToolCallStarted(_Envelope):
    type: Literal["tool_call_started"]
    tool_call: ToolCall
    """EventTimeline and ToolCallCard; tool_selection eval."""


class ToolResult(_Envelope):
    type: Literal["tool_result"]
    tool_call_id: str
    """useRunEvents pairs it with its ToolCallStarted."""
    output: JsonValue
    """ToolCallCard shows the result."""
    is_error: bool
    """ToolCallCard shows the output as an error."""


class ApprovalRequested(_Envelope):
    type: Literal["approval_requested"]
    request: ApprovalRequest
    """useRunEvents opens an ApprovalCard; approval_policy eval."""


class ApprovalDecided(_Envelope):
    """A final decision, recorded by the server. For an approved irreversible
    call it is appended only once the approver has confirmed.

    The stamps are nullable so journals written before they existed still
    load; before_tool_call refuses to dispatch on a decision without them.
    """

    type: Literal["approval_decided"]
    decision: ApprovalDecision
    """useRunEvents closes the card in every tab; approval_policy eval."""
    decided_by: str | None = None
    """before_tool_call and send_notice; EventTimeline; the audit trail. The
    authenticated approver's principal id, never sent by the client."""
    decided_at: AwareDatetime | None = None
    """EventTimeline; the audit trail. Server time of the decision."""
    confirmed_at: AwareDatetime | None = None
    """before_tool_call and send_notice dispatch an irreversible call only
    when set; the audit trail. Server time of the approver's confirmation."""


class RunFinished(_Envelope):
    type: Literal["run_finished"]
    status: RunStatus


class AgentEvent(
    RootModel[
        Annotated[
            AssistantMessage
            | ToolCallStarted
            | ToolResult
            | ApprovalRequested
            | ApprovalDecided
            | RunFinished,
            Field(discriminator="type"),
        ]
    ]
):
    """Any event in a run's stream, discriminated on `type`."""

    model_config = ConfigDict(frozen=True)
