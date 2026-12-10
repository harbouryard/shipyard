"""The durable workflow: model step -> before_tool_call -> tool -> events.

`advance(run_id)` moves a run forward until it finishes or suspends for
approval. It reads everything it needs from the journal, so calling it again
after a crash or a restart continues where the run stopped:

- a read call with no result is simply run again;
- an approved irreversible call with no result is dispatched again, and the
  outbox's dedupe on tool_call.id makes that safe;
- a call still waiting for a decision suspends again, appending nothing.

The approved call is always the journaled ToolCall; the model is never asked
to regenerate it, so what runs is exactly what the human saw.
"""

import threading
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from opentelemetry import trace
from opentelemetry.trace import Status, StatusCode, Tracer
from pydantic import JsonValue
from shipyard_contracts.platform import (
    AgentEvent,
    ToolCall,
    ToolCallStarted,
    ToolResult,
)
from shipyard_tools.reference.lookup_document import (
    FIXTURES,
    LookupDocumentInput,
    lookup_document,
)
from shipyard_tools.reference.registry import TOOLS
from shipyard_tools.reference.send_notice import SendNoticeInput, send_notice

from shipyard_agent_api.reference.hook import Block, Dispatch, Suspend, before_tool_call
from shipyard_agent_api.reference.journal import Journal
from shipyard_agent_api.reference.model_client import (
    HistoryTurn,
    ModelClient,
    ModelTurn,
)
from shipyard_agent_api.reference.telemetry import AGENT_NAME, run_context

Outcome = Literal["finished", "suspended"]
MAX_TURNS = 8


@dataclass(frozen=True)
class ToolEnv:
    outbox: Path
    fixtures: Path = FIXTURES


class Workflow:
    def __init__(
        self, journal: Journal, model: ModelClient, env: ToolEnv, tracer: Tracer
    ) -> None:
        self.journal = journal
        self.model = model
        self.env = env
        self.tracer = tracer
        self._locks: defaultdict[str, threading.Lock] = defaultdict(threading.Lock)

    def advance(self, run_id: str) -> Outcome:
        with self._locks[run_id]:
            if self.journal.is_finished(run_id):
                return "finished"
            run = self.journal.run(run_id)
            with self.tracer.start_as_current_span(
                f"invoke_agent {AGENT_NAME}",
                context=run_context(run.traceparent),
                attributes={
                    "gen_ai.operation.name": "invoke_agent",
                    "gen_ai.agent.name": AGENT_NAME,
                    "gen_ai.conversation.id": run_id,
                    "gen_ai.provider.name": self.model.provider,
                    "gen_ai.request.model": self.model.model,
                },
            ) as span:
                try:
                    outcome = self._loop(run_id, run.prompt)
                except Exception as e:
                    span.record_exception(e)
                    span.set_status(Status(StatusCode.ERROR))
                    self.journal.append(
                        run_id, {"type": "run_finished", "status": "failed"}
                    )
                    return "finished"
                span.set_attribute("shipyard.run.outcome", outcome)
                return outcome

    def _loop(self, run_id: str, prompt: str) -> Outcome:
        while True:
            events = self.journal.events(run_id)
            open_calls = _open_calls(events)
            if open_calls:
                for call in open_calls:
                    if self._call_tool(run_id, call) == "suspended":
                        return "suspended"
                continue
            history = _history(self.journal.model_turns(run_id), events)
            if len(history) >= MAX_TURNS:
                raise RuntimeError(f"run exceeded {MAX_TURNS} model turns")
            turn = self._chat(run_id, prompt, history)
            payloads: list[dict[str, Any]] = []
            if turn.text:
                payloads.append({"type": "assistant_message", "text": turn.text})
            payloads += [
                {"type": "tool_call_started", "tool_call": c.model_dump()}
                for c in turn.tool_calls
            ]
            if not turn.tool_calls:
                payloads.append({"type": "run_finished", "status": "succeeded"})
            self.journal.commit_model_turn(run_id, turn.raw, payloads)
            if not turn.tool_calls:
                return "finished"

    def _chat(self, run_id: str, prompt: str, history: list[HistoryTurn]) -> ModelTurn:
        with self.tracer.start_as_current_span(
            f"chat {self.model.model}",
            attributes={
                "gen_ai.operation.name": "chat",
                "gen_ai.provider.name": self.model.provider,
                "gen_ai.request.model": self.model.model,
                "gen_ai.conversation.id": run_id,
            },
        ) as span:
            turn = self.model.complete(
                run_id, prompt, history, [t.spec for t in TOOLS.values()]
            )
            span.set_attributes(
                {
                    "gen_ai.response.model": turn.response_model,
                    "gen_ai.response.finish_reasons": [turn.finish_reason],
                    "gen_ai.usage.input_tokens": turn.input_tokens,
                    "gen_ai.usage.output_tokens": turn.output_tokens,
                }
            )
            return turn

    def _call_tool(self, run_id: str, call: ToolCall) -> Outcome | None:
        verdict = before_tool_call(self.journal, run_id, call)
        if isinstance(verdict, Suspend):
            trace.get_current_span().add_event(
                "shipyard.approval.requested",
                {
                    "shipyard.approval.request_id": verdict.request.id,
                    "gen_ai.tool.name": call.tool_name,
                    "gen_ai.tool.call.id": call.id,
                    "shipyard.tool.risk_tier": verdict.request.risk_tier,
                },
            )
            return "suspended"
        tool = TOOLS.get(call.tool_name)
        with self.tracer.start_as_current_span(
            f"execute_tool {call.tool_name}",
            attributes={
                "gen_ai.operation.name": "execute_tool",
                "gen_ai.tool.name": call.tool_name,
                "gen_ai.tool.call.id": call.id,
                "gen_ai.tool.type": "function",
                "shipyard.tool.risk_tier": tool.spec.risk_tier if tool else "unknown",
            },
        ) as span:
            output: JsonValue
            if isinstance(verdict, Block):
                output, is_error = (
                    {"error": verdict.error_type, "message": verdict.message},
                    True,
                )
                span.set_attribute("error.type", verdict.error_type)
                span.set_status(Status(StatusCode.ERROR, verdict.error_type))
            else:
                try:
                    output, is_error = self._run(call, verdict), False
                except Exception as e:
                    output, is_error = (
                        {"error": type(e).__name__, "message": str(e)},
                        True,
                    )
                    span.set_attribute("error.type", type(e).__name__)
                    span.set_status(Status(StatusCode.ERROR))
            self.journal.append(
                run_id,
                {
                    "type": "tool_result",
                    "tool_call_id": call.id,
                    "output": output,
                    "is_error": is_error,
                },
            )
        return None

    def _run(self, call: ToolCall, d: Dispatch) -> JsonValue:
        if isinstance(d.args, LookupDocumentInput):
            return dict(lookup_document(d.args, self.env.fixtures))
        if isinstance(d.args, SendNoticeInput):
            assert d.approval is not None  # before_tool_call only dispatches approved
            return send_notice(call, d.args, d.approval, self.env.outbox)  # type: ignore[return-value]
        raise LookupError(f"no executor for {call.tool_name}")


def _open_calls(events: list[AgentEvent]) -> list[ToolCall]:
    done = {e.root.tool_call_id for e in events if isinstance(e.root, ToolResult)}
    return [
        e.root.tool_call
        for e in events
        if isinstance(e.root, ToolCallStarted) and e.root.tool_call.id not in done
    ]


def _history(
    turns: list[tuple[JsonValue, list[str]]], events: list[AgentEvent]
) -> list[HistoryTurn]:
    """Pair each stored model turn with the results of the calls it made."""
    results = {
        e.root.tool_call_id: e.root for e in events if isinstance(e.root, ToolResult)
    }
    return [
        HistoryTurn(raw, [results[c] for c in ids if c in results])
        for raw, ids in turns
    ]
