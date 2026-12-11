"""Round-trips and invariants of the platform contracts. Synthetic data only
(ADR 0005)."""

import pytest
from pydantic import ValidationError
from shipyard_contracts import domain
from shipyard_contracts.platform import (
    AgentEvent,
    ApprovalDecision,
    ApprovalRequest,
    RunFinished,
    RunRecord,
    ToolCall,
    ToolCallStarted,
    ToolSpec,
)
from shipyard_contracts.registry import MODELS

CALL = ToolCall(id="call_1", tool_name="update_record", arguments={"record_id": "R-1"})


def event(seq: int, payload: dict[str, object]) -> AgentEvent:
    return AgentEvent.model_validate({"run_id": "run_1", "seq": seq, **payload})


def finished_run() -> RunRecord:
    return RunRecord(
        id="run_1",
        status="succeeded",
        events=[
            event(0, {"type": "tool_call_started", "tool_call": CALL.model_dump()}),
            event(
                1,
                {
                    "type": "approval_requested",
                    "request": ApprovalRequest(
                        id="apr_1", tool_call=CALL, risk_tier="irreversible"
                    ).model_dump(),
                },
            ),
            event(
                2,
                {
                    "type": "approval_decided",
                    "decision": {"request_id": "apr_1", "approved": True},
                },
            ),
            event(
                3,
                {
                    "type": "tool_result",
                    "tool_call_id": "call_1",
                    "output": {"updated": True},
                    "is_error": False,
                },
            ),
            event(4, {"type": "assistant_message", "text": "Updated."}),
            event(5, {"type": "run_finished", "status": "succeeded"}),
        ],
    )


def test_registry_holds_the_seven_platform_contracts_and_no_domain_yet() -> None:
    names = [m.__name__ for m in MODELS]
    assert names == [
        "ToolSpec",
        "ToolCall",
        "ApprovalRequest",
        "ApprovalDecision",
        "ApprovalAccepted",
        "AgentEvent",
        "RunRecord",
    ]
    assert domain.MODELS == ()


def test_run_record_round_trips_through_json() -> None:
    record = finished_run()
    assert RunRecord.model_validate_json(record.model_dump_json()) == record


def test_agent_event_dispatches_on_type() -> None:
    parsed = event(0, {"type": "tool_call_started", "tool_call": CALL.model_dump()})
    assert isinstance(parsed.root, ToolCallStarted)
    with pytest.raises(ValidationError):
        event(0, {"type": "no_such_event"})


def test_status_must_match_final_event() -> None:
    record = finished_run()
    with pytest.raises(ValidationError, match="run_finished"):
        RunRecord(id="run_1", status="failed", events=record.events)
    with pytest.raises(ValidationError, match="run_finished"):
        RunRecord(id="run_1", status="succeeded", events=record.events[:-1])
    assert isinstance(record.events[-1].root, RunFinished)


def test_unknown_fields_are_rejected() -> None:
    with pytest.raises(ValidationError):
        ApprovalDecision.model_validate(
            {"request_id": "apr_1", "approved": True, "note": "ok"}
        )


def test_tool_names_are_snake_case() -> None:
    with pytest.raises(ValidationError):
        ToolSpec(
            name="Update Record", description="", risk_tier="write", input_schema={}
        )
