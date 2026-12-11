"""HTTP API: start runs, stream their AgentEvents, and take approval decisions.

  POST /runs                      {"prompt"} -> {"run_id"}
  GET  /runs/{id}/events          SSE of AgentEvent; resumes after ?after=seq
                                  or Last-Event-ID
  POST /runs/{id}/approvals       ApprovalDecision -> 202 ApprovalAccepted,
                                  404, 409 or 422
  GET  /runs/{id}                 RunRecord, once the run has finished
  GET  /healthz                   liveness; the only anonymous route

Every route but /healthz needs an authenticated principal (platform.auth);
without one it answers 401. The generated API docs are off, since they would
be anonymous routes too.

POST /approvals is the only way an ApprovalDecision enters the journal. The
server stamps who decided and when. Approving an irreversible call takes two
requests from the same approver: the first returns a confirmation token and
runs nothing; the second sends the token back.
"""

import asyncio
import os
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException
from fastapi.responses import StreamingResponse
from opentelemetry.trace import Status, StatusCode
from pydantic import BaseModel, ConfigDict
from shipyard_contracts.platform import (
    ApprovalAccepted,
    ApprovalDecision,
    RunFinished,
)

from shipyard_agent_api.platform.auth import (
    Authenticator,
    DevTokenAuthenticator,
    Principal,
    require_principal,
)
from shipyard_agent_api.reference.journal import (
    CONFIRM_TTL,
    ConfirmationIssued,
    ConfirmationRefused,
    Journal,
    NotPending,
    Run,
    UnknownRun,
)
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
    confirm_ttl: timedelta = CONFIRM_TTL

    @classmethod
    def from_env(cls) -> Config:
        trace = os.environ.get("SHIPYARD_REFERENCE_TRACE_FILE")
        ttl = os.environ.get("SHIPYARD_REFERENCE_CONFIRM_TTL_SECONDS")
        return cls(
            db=Path(os.environ["SHIPYARD_REFERENCE_DB"]),
            outbox=Path(os.environ["SHIPYARD_REFERENCE_OUTBOX"]),
            trace_file=Path(trace) if trace else None,
            model=os.environ.get("SHIPYARD_REFERENCE_MODEL", "anthropic"),
            confirm_ttl=timedelta(seconds=float(ttl)) if ttl else CONFIRM_TTL,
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


def create_app(config: Config, authenticator: Authenticator | None = None) -> FastAPI:
    """`authenticator` defaults to the development stub, which reads its
    tokens from SHIPYARD_REFERENCE_DEV_TOKENS and refuses everyone if unset."""
    provider = setup_tracing(config.trace_file)
    tracer = provider.get_tracer("shipyard_agent_api.reference")
    journal = Journal(config.db, confirm_ttl=config.confirm_ttl)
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

    app = FastAPI(
        title="shipyard reference agent",
        lifespan=lifespan,
        openapi_url=None,
        docs_url=None,
        redoc_url=None,
    )
    app.state.authenticator = authenticator or DevTokenAuthenticator.from_env()
    # Every route on this router needs a principal; only /healthz is outside it.
    api = APIRouter(dependencies=[Depends(require_principal)])

    @app.get("/healthz")
    async def healthz() -> dict[str, bool]:
        return {"ok": True}

    @api.post("/runs", status_code=201)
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

    @api.get("/runs/{run_id}")
    async def get_run(run_id: str) -> dict[str, object]:
        _known(journal, run_id)
        if not journal.is_finished(run_id):
            raise HTTPException(409, "run has not finished")
        return journal.record(run_id).model_dump(mode="json")

    @api.get("/runs/{run_id}/events")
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

    @api.post("/runs/{run_id}/approvals", status_code=202)
    async def decide(
        run_id: str,
        decision: ApprovalDecision,
        principal: Annotated[Principal, Depends(require_principal)],
    ) -> ApprovalAccepted:
        run = _known(journal, run_id)
        # A refused attempt (forged, stale, repeated or a bad confirmation) is
        # traced too, as "approval not_pending" or "approval
        # confirmation_refused", so the trace shows every decision offered.
        # The confirmation token itself never goes into a span.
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
                "shipyard.approval.decided_by": principal.id,
            },
        ) as span:
            try:
                result = journal.record_decision(run_id, decision, principal)
            except NotPending as e:
                span.set_attribute("error.type", "not_pending")
                span.set_status(Status(StatusCode.ERROR, "not_pending"))
                raise HTTPException(
                    409, f"{e} is not this run's pending request"
                ) from e
            except ConfirmationRefused as e:
                span.update_name("approval confirmation_refused")
                span.set_attribute("error.type", "confirmation_refused")
                span.set_status(Status(StatusCode.ERROR, "confirmation_refused"))
                raise HTTPException(409, f"confirmation refused: {e}") from e
            span.update_name(f"approval {result.request.tool_call.tool_name}")
            span.set_attributes(
                {
                    "gen_ai.tool.name": result.request.tool_call.tool_name,
                    "gen_ai.tool.call.id": result.request.tool_call.id,
                    "shipyard.tool.risk_tier": result.request.risk_tier,
                }
            )
            if isinstance(result, ConfirmationIssued):
                span.set_attributes(
                    {
                        "shipyard.approval.stage": "confirmation_issued",
                        "shipyard.approval.decided_at": result.issued_at.isoformat(),
                        "shipyard.approval.expires_at": result.expires_at.isoformat(),
                    }
                )
                return ApprovalAccepted(
                    accepted=True,
                    confirmation_token=result.token,
                    expires_at=result.expires_at,
                )
            event = result.event
            span.set_attribute(
                "shipyard.approval.stage",
                "confirmed" if event.confirmed_at else "decided",
            )
            if event.decided_at is not None:
                span.set_attribute(
                    "shipyard.approval.decided_at", event.decided_at.isoformat()
                )
            if event.confirmed_at is not None:
                span.set_attribute(
                    "shipyard.approval.confirmed_at", event.confirmed_at.isoformat()
                )
        advance_later(run_id)
        return ApprovalAccepted(accepted=True, confirmation_token=None, expires_at=None)

    app.include_router(api)
    return app


def _known(journal: Journal, run_id: str) -> Run:
    try:
        return journal.run(run_id)
    except UnknownRun as e:
        raise HTTPException(404, "unknown run") from e
