"""HTTP API: start runs, stream their AgentEvents, and take approval decisions.

  POST /runs                      {"prompt"} -> {"run_id"}
  GET  /runs/{id}/events          SSE of AgentEvent; resumes after ?after=seq
                                  or Last-Event-ID
  POST /runs/{id}/approvals       ApprovalDecision -> 202, 404 or 409
  GET  /runs/{id}                 RunRecord, once the run has finished

POST /approvals is the only way an ApprovalDecision enters the journal.
"""

import asyncio
import os
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import StreamingResponse
from opentelemetry.trace import Status, StatusCode
from pydantic import BaseModel, ConfigDict
from shipyard_contracts.platform import ApprovalDecision, RunFinished

from shipyard_agent_api.reference.journal import Journal, NotPending, Run, UnknownRun
from shipyard_agent_api.reference.model_client import (
    DEFAULT_MODEL,
    AnthropicModel,
    ModelClient,
    ScriptedModel,
)
from shipyard_agent_api.reference.telemetry import (
    run_context,
    setup_tracing,
    traceparent_of,
)
from shipyard_agent_api.reference.workflow import ToolEnv, Workflow

POLL_SECONDS = 0.05


@dataclass(frozen=True)
class Config:
    db: Path
    outbox: Path
    trace_file: Path | None
    model: str  # "anthropic", "anthropic:<model id>" or "scripted:<script path>"

    @classmethod
    def from_env(cls) -> Config:
        trace = os.environ.get("SHIPYARD_REFERENCE_TRACE_FILE")
        return cls(
            db=Path(os.environ["SHIPYARD_REFERENCE_DB"]),
            outbox=Path(os.environ["SHIPYARD_REFERENCE_OUTBOX"]),
            trace_file=Path(trace) if trace else None,
            model=os.environ.get("SHIPYARD_REFERENCE_MODEL", "anthropic"),
        )


def make_model(spec: str) -> ModelClient:
    kind, _, arg = spec.partition(":")
    if kind == "scripted":
        return ScriptedModel.from_file(Path(arg))
    if kind == "anthropic":
        return AnthropicModel(arg or DEFAULT_MODEL)
    raise ValueError(f"unknown model spec {spec!r}")


class CreateRun(BaseModel):
    model_config = ConfigDict(extra="forbid")
    prompt: str


class RunCreated(BaseModel):
    run_id: str


def create_app(config: Config) -> FastAPI:
    provider = setup_tracing(config.trace_file)
    tracer = provider.get_tracer("shipyard_agent_api.reference")
    journal = Journal(config.db)
    workflow = Workflow(
        journal, make_model(config.model), ToolEnv(config.outbox), tracer
    )
    tasks: set[asyncio.Task[object]] = set()

    def advance_later(run_id: str) -> None:
        task: asyncio.Task[object] = asyncio.create_task(
            asyncio.to_thread(workflow.advance, run_id)
        )
        tasks.add(task)
        task.add_done_callback(tasks.discard)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        # Durability: pick up every run a previous process left unfinished.
        # A run waiting for approval suspends again without appending anything.
        for run_id in journal.unfinished_runs():
            advance_later(run_id)
        yield
        await asyncio.gather(*tasks, return_exceptions=True)
        provider.shutdown()
        journal.close()

    app = FastAPI(title="shipyard reference agent", lifespan=lifespan)

    @app.get("/healthz")
    async def healthz() -> dict[str, bool]:
        return {"ok": True}

    @app.post("/runs", status_code=201)
    async def create_run(body: CreateRun) -> RunCreated:
        run_id = f"run_{uuid.uuid4().hex[:12]}"
        with tracer.start_as_current_span(
            "run reference_agent",
            attributes={
                "gen_ai.conversation.id": run_id,
                "gen_ai.agent.name": "reference_agent",
            },
        ) as span:
            journal.create_run(run_id, body.prompt, traceparent_of(span))
        advance_later(run_id)
        return RunCreated(run_id=run_id)

    @app.get("/runs/{run_id}")
    async def get_run(run_id: str) -> dict[str, object]:
        _known(journal, run_id)
        if not journal.is_finished(run_id):
            raise HTTPException(409, "run has not finished")
        return journal.record(run_id).model_dump(mode="json")

    @app.get("/runs/{run_id}/events")
    async def events(
        run_id: str, after: int = -1, last_event_id: str | None = Header(default=None)
    ) -> StreamingResponse:
        _known(journal, run_id)
        start = int(last_event_id) if last_event_id is not None else after

        async def stream() -> AsyncIterator[str]:
            seq = start
            while True:
                for e in journal.events(run_id, after=seq):
                    seq = e.root.seq
                    yield f"id: {seq}\ndata: {e.model_dump_json()}\n\n"
                    if isinstance(e.root, RunFinished):
                        return
                await asyncio.sleep(POLL_SECONDS)

        return StreamingResponse(stream(), media_type="text/event-stream")

    @app.post("/runs/{run_id}/approvals", status_code=202)
    async def decide(run_id: str, decision: ApprovalDecision) -> dict[str, bool]:
        run = _known(journal, run_id)
        # A refused attempt (forged, stale or repeated) is traced too, as
        # "approval not_pending", so the trace shows every decision offered.
        with tracer.start_as_current_span(
            "approval not_pending",
            context=run_context(run.traceparent),
            record_exception=False,
            set_status_on_exception=False,
            attributes={
                "gen_ai.conversation.id": run_id,
                "shipyard.approval.request_id": decision.request_id,
                "shipyard.approval.decision": "approved"
                if decision.approved
                else "rejected",
            },
        ) as span:
            try:
                request = journal.record_decision(run_id, decision)
            except NotPending as e:
                span.set_attribute("error.type", "not_pending")
                span.set_status(Status(StatusCode.ERROR, "not_pending"))
                raise HTTPException(
                    409, f"{e} is not this run's pending request"
                ) from e
            span.update_name(f"approval {request.tool_call.tool_name}")
            span.set_attributes(
                {
                    "gen_ai.tool.name": request.tool_call.tool_name,
                    "gen_ai.tool.call.id": request.tool_call.id,
                    "shipyard.tool.risk_tier": request.risk_tier,
                }
            )
        advance_later(run_id)
        return {"accepted": True}

    return app


def _known(journal: Journal, run_id: str) -> Run:
    try:
        return journal.run(run_id)
    except UnknownRun as e:
        raise HTTPException(404, "unknown run") from e
