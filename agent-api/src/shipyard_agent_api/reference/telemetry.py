"""OpenTelemetry tracing with the GenAI semantic conventions.

Spans:
  run reference_agent            one per run, ended at creation; its context is
                                 saved in the journal so every later span, in
                                 any process, joins the same trace
  invoke_agent reference_agent   one per segment the workflow advances
  chat {model}                   one per model call
  execute_tool {tool}            one per tool call that reaches before_tool_call's
                                 verdict (dispatched or blocked)
  approval {tool}                one per human decision

Content capture is off: no prompt, document or argument text goes into spans.
"""

import json
import threading
from collections.abc import Sequence
from pathlib import Path

from opentelemetry import trace
from opentelemetry.context import Context
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import (
    SimpleSpanProcessor,
    SpanExporter,
    SpanExportResult,
)
from opentelemetry.trace import NonRecordingSpan, SpanContext, TraceFlags
from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator

AGENT_NAME = "reference_agent"
_propagator = TraceContextTextMapPropagator()


class JsonlSpanExporter(SpanExporter):
    """Appends each finished span to a JSONL file: the trace the tests read."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._lock = threading.Lock()

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        with self._lock, self._path.open("a", encoding="utf-8") as f:
            for s in spans:
                ctx = s.get_span_context()
                assert ctx is not None
                f.write(
                    json.dumps(
                        {
                            "name": s.name,
                            "trace_id": f"{ctx.trace_id:032x}",
                            "span_id": f"{ctx.span_id:016x}",
                            "parent_id": f"{s.parent.span_id:016x}"
                            if s.parent
                            else None,
                            "start": s.start_time,
                            "end": s.end_time,
                            "status": s.status.status_code.name,
                            "attributes": dict(s.attributes or {}),
                            "events": [
                                {"name": e.name, "attributes": dict(e.attributes or {})}
                                for e in s.events
                            ],
                        }
                    )
                    + "\n"
                )
        return SpanExportResult.SUCCESS


def setup_tracing(trace_file: Path | None) -> TracerProvider:
    provider = TracerProvider(
        resource=Resource.create({"service.name": "shipyard-agent-api"})
    )
    if trace_file is not None:
        provider.add_span_processor(SimpleSpanProcessor(JsonlSpanExporter(trace_file)))
    return provider


def traceparent_of(span: trace.Span) -> str:
    carrier: dict[str, str] = {}
    _propagator.inject(carrier, context=trace.set_span_in_context(span))
    return carrier["traceparent"]


def run_context(traceparent: str) -> Context:
    """The context of the run's root span, rebuilt from the journal."""
    ctx = _propagator.extract({"traceparent": traceparent})
    parent = trace.get_current_span(ctx).get_span_context()
    return trace.set_span_in_context(
        NonRecordingSpan(
            SpanContext(
                parent.trace_id, parent.span_id, True, TraceFlags(TraceFlags.SAMPLED)
            )
        )
    )


def trace_tree(path: Path, trace_id: str | None = None) -> str:
    """Render the spans in a JSONL trace file as an indented tree."""
    spans = [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line
    ]
    if trace_id is not None:
        spans = [s for s in spans if s["trace_id"] == trace_id]
    ids = {s["span_id"] for s in spans}
    children: dict[str | None, list[dict[str, object]]] = {}
    for s in sorted(spans, key=lambda s: s["start"]):
        parent = s["parent_id"] if s["parent_id"] in ids else None
        children.setdefault(parent, []).append(s)

    lines: list[str] = []

    def walk(parent: str | None, depth: int) -> None:
        for s in children.get(parent, []):
            attrs = s["attributes"]
            assert isinstance(attrs, dict)
            shown = {
                k: v
                for k, v in attrs.items()
                if k.startswith(("gen_ai.", "shipyard.", "error."))
            }
            detail = " ".join(f"{k}={v}" for k, v in shown.items())
            status = "" if s["status"] == "UNSET" else f" [{s['status']}]"
            lines.append(f"{'  ' * depth}{s['name']}{status}  {detail}".rstrip())
            events = s["events"]
            assert isinstance(events, list)
            for e in events:
                ea = " ".join(f"{k}={v}" for k, v in e["attributes"].items())
                lines.append(f"{'  ' * (depth + 1)}* event {e['name']} {ea}".rstrip())
            walk(str(s["span_id"]), depth + 1)

    for root_trace in sorted({s["trace_id"] for s in spans}):
        lines.append(f"trace {root_trace}")
        walk_roots = [s for s in children.get(None, []) if s["trace_id"] == root_trace]
        for r in walk_roots:
            children.setdefault("__root__" + root_trace, []).append(r)
        walk("__root__" + root_trace, 1)
    return "\n".join(lines)
