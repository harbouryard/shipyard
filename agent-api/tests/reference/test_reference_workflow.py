"""Workflow, hook and journal, in-process with the scripted model."""

import json
from pathlib import Path

import pytest
from shipyard_agent_api.platform.auth import Principal
from shipyard_agent_api.reference.hook import Block, Dispatch, Suspend, before_tool_call
from shipyard_agent_api.reference.journal import (
    ConfirmationIssued,
    Decided,
    Journal,
    NotPending,
)
from shipyard_agent_api.reference.model_client import ScriptedModel
from shipyard_agent_api.reference.telemetry import (
    setup_tracing,
    trace_tree,
    traceparent_of,
)
from shipyard_agent_api.reference.workflow import ToolEnv, Workflow
from shipyard_contracts.platform import ApprovalDecided, ApprovalDecision, ToolCall
from shipyard_tools.reference.send_notice import read_outbox

SCRIPT = Path(__file__).parent / "scripts_notice.json"
APPROVER = Principal("test-approver")


class Harness:
    def __init__(self, tmp: Path) -> None:
        self.tmp = tmp
        self.outbox = tmp / "outbox.jsonl"
        self.traces = tmp / "trace.jsonl"
        self.journal = Journal(tmp / "journal.db")
        self.provider = setup_tracing(self.traces)
        self.tracer = self.provider.get_tracer("test")

    def workflow(self) -> Workflow:
        """A fresh Workflow on the same journal: what a restarted process builds."""
        return Workflow(
            self.journal,
            ScriptedModel.from_file(SCRIPT),
            ToolEnv(self.outbox),
            self.tracer,
        )

    def start(self, run_id: str = "run_t") -> str:
        with self.tracer.start_as_current_span("run reference_agent") as span:
            self.journal.create_run(
                run_id, "Tell ops about the north entrance", traceparent_of(span)
            )
        return run_id

    def decide(self, run_id: str, request_id: str, approved: bool) -> ApprovalDecided:
        """Decide as APPROVER, confirming an irreversible approval as the API does."""
        decision = ApprovalDecision(request_id=request_id, approved=approved)
        result = self.journal.record_decision(run_id, decision, APPROVER)
        if isinstance(result, ConfirmationIssued):
            confirm = decision.model_copy(update={"confirmation_token": result.token})
            result = self.journal.record_decision(run_id, confirm, APPROVER)
        assert isinstance(result, Decided)
        return result.event

    def types(self, run_id: str) -> list[str]:
        return [e.root.type for e in self.journal.events(run_id)]


@pytest.fixture
def h(tmp_path: Path) -> Harness:
    return Harness(tmp_path)


def test_read_tool_dispatches_without_approval(h: Harness) -> None:
    run = h.start()
    call = ToolCall(
        id="c1", tool_name="lookup_document", arguments={"doc_id": "doc-001"}
    )
    assert isinstance(before_tool_call(h.journal, run, call), Dispatch)
    assert h.types(run) == []


@pytest.mark.parametrize(
    ("call", "error_type"),
    [
        (ToolCall(id="c1", tool_name="delete_all", arguments={}), "unknown_tool"),
        (
            ToolCall(id="c2", tool_name="send_notice", arguments={"recipients": []}),
            "invalid_arguments",
        ),
    ],
)
def test_unknown_or_invalid_calls_are_blocked(
    h: Harness, call: ToolCall, error_type: str
) -> None:
    verdict = before_tool_call(h.journal, h.start(), call)
    assert isinstance(verdict, Block) and verdict.error_type == error_type


def test_irreversible_call_suspends_once(h: Harness) -> None:
    run = h.start()
    call = ToolCall(
        id="c1",
        tool_name="send_notice",
        arguments={"recipients": ["a@example.test"], "subject": "s", "body": "b"},
    )
    assert isinstance(before_tool_call(h.journal, run, call), Suspend)
    assert isinstance(before_tool_call(h.journal, run, call), Suspend)
    assert h.types(run) == ["approval_requested"]


def test_approve_survives_restart_and_sends_once(h: Harness) -> None:
    run = h.start()
    assert h.workflow().advance(run) == "suspended"
    request = h.journal.pending_request(run)
    assert request is not None and request.risk_tier == "irreversible"
    assert read_outbox(h.outbox) == []

    # "Restart": a new Workflow on the same journal finds the run still waiting.
    assert h.workflow().advance(run) == "suspended"
    h.decide(run, request.id, True)
    assert h.workflow().advance(run) == "finished"

    sent = read_outbox(h.outbox)
    assert [n["recipients"] for n in sent] == [["ops@example.test"]]
    record = h.journal.record(run)
    assert record.status == "succeeded"
    assert h.types(run) == [
        "tool_call_started",
        "tool_result",
        "assistant_message",
        "tool_call_started",
        "approval_requested",
        "approval_decided",
        "tool_result",
        "assistant_message",
        "run_finished",
    ]


def test_reject_never_sends(h: Harness) -> None:
    run = h.start()
    h.workflow().advance(run)
    request = h.journal.pending_request(run)
    assert request is not None
    h.decide(run, request.id, False)
    assert h.workflow().advance(run) == "finished"
    assert read_outbox(h.outbox) == []
    last_msg = [
        e.root for e in h.journal.events(run) if e.root.type == "assistant_message"
    ][-1]
    assert "not sent" in last_msg.text
    result = [e.root for e in h.journal.events(run) if e.root.type == "tool_result"][-1]
    assert result.is_error


def test_decision_must_answer_the_pending_request(h: Harness) -> None:
    run = h.start()
    h.workflow().advance(run)
    request = h.journal.pending_request(run)
    assert request is not None
    with pytest.raises(NotPending):
        h.decide(run, "apr_forged", True)
    h.decide(run, request.id, True)
    with pytest.raises(NotPending):
        h.decide(run, request.id, False)


def test_crash_after_approved_send_does_not_send_twice(h: Harness) -> None:
    """Simulate a crash between delivering the notice and journaling its result."""
    run = h.start()
    h.workflow().advance(run)
    request = h.journal.pending_request(run)
    assert request is not None
    decision = h.decide(run, request.id, True)
    from shipyard_tools.reference.send_notice import SendNoticeInput, send_notice

    call = request.tool_call
    send_notice(
        call, SendNoticeInput.model_validate(call.arguments), decision, h.outbox
    )
    assert h.workflow().advance(run) == "finished"
    assert len(read_outbox(h.outbox)) == 1


def test_trace_has_genai_spans(h: Harness) -> None:
    run = h.start()
    h.workflow().advance(run)
    request = h.journal.pending_request(run)
    assert request is not None
    h.decide(run, request.id, True)
    h.workflow().advance(run)
    h.provider.force_flush()
    spans = [json.loads(line) for line in h.traces.read_text().splitlines()]
    assert len({s["trace_id"] for s in spans}) == 1
    names = [s["name"] for s in spans]
    assert names.count("chat scripted-notice") == 3
    assert "execute_tool lookup_document" in names
    assert "execute_tool send_notice" in names
    tool = next(s for s in spans if s["name"] == "execute_tool send_notice")
    assert tool["attributes"]["gen_ai.tool.call.id"] == request.tool_call.id
    assert tool["attributes"]["shipyard.tool.risk_tier"] == "irreversible"
    assert "trace " in trace_tree(h.traces)
