"""End to end: the real server process, real HTTP and SSE, a hard kill and a
restart while a run waits for approval, then approve or reject.

Run with -s to see the event stream and the trace tree.
"""

import json
import os
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest
from shipyard_agent_api.reference.telemetry import trace_tree
from shipyard_contracts.platform import AgentEvent, ApprovalRequested
from shipyard_tools.reference.send_notice import read_outbox

SCRIPT = Path(__file__).parent / "scripts_notice.json"
PROMPT = "Read doc-002 and tell ops@example.test about the north entrance change."


class Server:
    def __init__(self, tmp: Path) -> None:
        self.tmp = tmp
        self.outbox = tmp / "outbox.jsonl"
        self.traces = tmp / "trace.jsonl"
        self.proc: subprocess.Popen[bytes] | None = None
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.base = f"http://127.0.0.1:{self.port}"
        # A fresh approver token per test, kept across restarts (D-2).
        self.token = os.urandom(24).hex()
        self.headers = {"Authorization": f"Bearer {self.token}"}

    def start(self) -> None:
        env = {
            **os.environ,
            "SHIPYARD_REFERENCE_DB": str(self.tmp / "journal.db"),
            "SHIPYARD_REFERENCE_OUTBOX": str(self.outbox),
            "SHIPYARD_REFERENCE_TRACE_FILE": str(self.traces),
            "SHIPYARD_REFERENCE_MODEL": f"scripted:{SCRIPT}",
            "SHIPYARD_REFERENCE_PORT": str(self.port),
            "SHIPYARD_REFERENCE_DEV_TOKENS": f"{self.token}=e2e-approver",
        }
        self.proc = subprocess.Popen(
            [sys.executable, "-m", "shipyard_agent_api.reference"], env=env
        )
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            try:
                if httpx.get(f"{self.base}/healthz").status_code == 200:
                    return
            except httpx.TransportError:
                time.sleep(0.1)
        raise RuntimeError("server did not start")

    def kill(self) -> None:
        """A crash, not a shutdown: no lifespan cleanup runs."""
        assert self.proc is not None
        self.proc.kill()
        self.proc.wait()
        self.proc = None

    def events_until(
        self, run_id: str, type_: str, after: int = -1
    ) -> list[AgentEvent]:
        """Read the SSE stream, as the web's useRunEvents does, until `type_`."""
        seen: list[AgentEvent] = []
        with httpx.stream(
            "GET",
            f"{self.base}/runs/{run_id}/events",
            params={"after": after},
            headers=self.headers,
            timeout=20,
        ) as r:
            for line in r.iter_lines():
                if line.startswith("data: "):
                    event = AgentEvent.model_validate_json(line[6:])
                    seen.append(event)
                    print(f"  sse  {event.root.seq:>2} {event.root.type}")
                    if event.root.type == type_:
                        return seen
        raise AssertionError(f"stream ended before {type_}")


@pytest.fixture
def server(tmp_path: Path) -> Iterator[Server]:
    s = Server(tmp_path)
    s.start()
    yield s
    if s.proc is not None:
        s.kill()


def start_run(server: Server) -> tuple[str, str, int]:
    r = httpx.post(
        f"{server.base}/runs", json={"prompt": PROMPT}, headers=server.headers
    )
    assert r.status_code == 201
    run_id = r.json()["run_id"]
    print(f"\nrun {run_id}")
    events = server.events_until(run_id, "approval_requested")
    card = events[-1].root
    assert isinstance(card, ApprovalRequested)
    assert card.request.risk_tier == "irreversible"
    assert card.request.tool_call.arguments["recipients"] == ["ops@example.test"]
    assert read_outbox(server.outbox) == []
    return run_id, card.request.id, card.seq


def decide(
    server: Server, run_id: str, request_id: str, approved: bool
) -> httpx.Response:
    """Post a decision; an irreversible approval is confirmed with the token
    the first answer returns (D-2)."""
    url = f"{server.base}/runs/{run_id}/approvals"
    body = {"request_id": request_id, "approved": approved}
    r = httpx.post(url, json=body, headers=server.headers)
    token = r.json().get("confirmation_token") if r.status_code == 202 else None
    if token:
        r = httpx.post(
            url, json={**body, "confirmation_token": token}, headers=server.headers
        )
    return r


def show_trace(server: Server) -> None:
    time.sleep(0.2)  # the last spans are exported as the request finishes
    print("\n" + trace_tree(server.traces))


def test_approve_after_restart(server: Server) -> None:
    run_id, request_id, _ = start_run(server)

    print("  -- kill the server process while the approval is pending, restart --")
    print("  -- (replay from seq 0 on the new process) --")
    server.kill()
    server.start()

    # The replayed stream still ends on the open approval card.
    replay = server.events_until(run_id, "approval_requested")
    assert replay[-1].root.type == "approval_requested"
    assert (
        httpx.post(
            f"{server.base}/runs/{run_id}/approvals",
            json={"request_id": "apr_forged", "approved": True},
            headers=server.headers,
        ).status_code
        == 409
    )

    assert decide(server, run_id, request_id, True).status_code == 202
    print(f"  POST approvals {request_id} approved=true -> 202")
    tail = server.events_until(run_id, "run_finished", after=replay[-1].root.seq)
    assert tail[-1].root.status == "succeeded"  # type: ignore[union-attr]
    assert decide(server, run_id, request_id, False).status_code == 409

    sent = read_outbox(server.outbox)
    print(f"  outbox: {json.dumps(sent)}")
    assert len(sent) == 1 and sent[0]["recipients"] == ["ops@example.test"]
    record = httpx.get(f"{server.base}/runs/{run_id}", headers=server.headers).json()
    assert record["status"] == "succeeded"
    show_trace(server)

    names = server.traces.read_text()
    for expected in (
        "chat scripted-notice",
        "execute_tool lookup_document",
        "approval send_notice",
        "execute_tool send_notice",
    ):
        assert expected in names
    assert len({json.loads(s)["trace_id"] for s in names.splitlines()}) == 1


def test_reject(server: Server) -> None:
    run_id, request_id, seq = start_run(server)
    assert decide(server, run_id, request_id, False).status_code == 202
    print(f"  POST approvals {request_id} approved=false -> 202")
    tail = server.events_until(run_id, "run_finished", after=seq)
    result = next(
        e.root for e in tail if e.root.type == "tool_result" and e.root.is_error
    )
    assert isinstance(result.output, dict)
    assert result.output["error"] == "approval_rejected"
    assert tail[-1].root.status == "succeeded"  # type: ignore[union-attr]
    print(f"  outbox: {read_outbox(server.outbox)}")
    assert read_outbox(server.outbox) == []
    show_trace(server)
