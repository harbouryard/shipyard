"""A reference run opens no outbound connection (B-8, the result check).

agent-api/README.md: the agent service calls no external system directly.
The ruff ban (scripts/tests/test_agent_api_network.py) judges imports, which is
how the code is written. This judges what it does: with every non-loopback
connection and name lookup refused, importing every module of the service and
driving one run end to end (read a document, ask for approval, approve, send)
must not try to reach anything.

It sees only the paths the run exercises, and not subprocesses.
"""

from __future__ import annotations

import importlib
import ipaddress
import pkgutil
import socket
from pathlib import Path
from typing import Any

import pytest
import shipyard_agent_api
from shipyard_agent_api.platform.auth import Principal
from shipyard_agent_api.reference.journal import ConfirmationIssued, Decided, Journal
from shipyard_agent_api.reference.model_client import ScriptedModel
from shipyard_agent_api.reference.telemetry import setup_tracing, traceparent_of
from shipyard_agent_api.reference.workflow import ToolEnv, Workflow
from shipyard_contracts.platform import ApprovalDecision
from shipyard_tools.reference.send_notice import read_outbox

SCRIPT = Path(__file__).parent / "scripts_notice.json"


def loopback(host: object) -> bool:
    if host in ("localhost", None, ""):
        return True
    try:
        return ipaddress.ip_address(str(host).split("%")[0]).is_loopback
    except ValueError:
        return False


@pytest.fixture
def attempts(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Refuse, and record, every connection or lookup off this machine."""
    seen: list[str] = []
    real_connect = socket.socket.connect
    real_connect_ex = socket.socket.connect_ex
    real_getaddrinfo = socket.getaddrinfo

    def host_of(address: Any) -> object:
        return address[0] if isinstance(address, tuple) else address

    def refuse(what: str) -> OSError:
        seen.append(what)
        return OSError(f"outbound network refused in this test: {what}")

    def connect(self: socket.socket, address: Any) -> None:
        if self.family in (socket.AF_INET, socket.AF_INET6) and not loopback(
            host_of(address)
        ):
            raise refuse(f"connect {address!r}")
        real_connect(self, address)

    def connect_ex(self: socket.socket, address: Any) -> int:
        if self.family in (socket.AF_INET, socket.AF_INET6) and not loopback(
            host_of(address)
        ):
            raise refuse(f"connect_ex {address!r}")
        return real_connect_ex(self, address)

    def getaddrinfo(host: Any, *args: Any, **kwargs: Any) -> Any:
        if not loopback(host):
            raise refuse(f"getaddrinfo {host!r}")
        return real_getaddrinfo(host, *args, **kwargs)

    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket.socket, "connect_ex", connect_ex)
    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    return seen


def test_the_guard_refuses_outbound(attempts: list[str]) -> None:
    with pytest.raises(OSError):
        socket.create_connection(("x.example.test", 443), timeout=1)
    assert attempts == ["getaddrinfo 'x.example.test'"]


def test_reference_run_stays_on_this_machine(
    attempts: list[str], tmp_path: Path
) -> None:
    for info in pkgutil.walk_packages(
        shipyard_agent_api.__path__, prefix="shipyard_agent_api."
    ):
        importlib.import_module(info.name)

    journal = Journal(tmp_path / "journal.db")
    tracer = setup_tracing(tmp_path / "trace.jsonl").get_tracer("test")
    outbox = tmp_path / "outbox.jsonl"

    def workflow() -> Workflow:
        return Workflow(
            journal, ScriptedModel.from_file(SCRIPT), ToolEnv(outbox), tracer
        )

    with tracer.start_as_current_span("run reference_agent") as span:
        journal.create_run("run_net", "Tell ops", traceparent_of(span))
    assert workflow().advance("run_net") == "suspended"
    request = journal.pending_request("run_net")
    assert request is not None
    # Approve as a named reviewer; send_notice is irreversible, so the approval
    # is confirmed with the token the journal issues, as through the API.
    approver = Principal("test-approver")
    decision = ApprovalDecision(request_id=request.id, approved=True)
    result = journal.record_decision("run_net", decision, approver)
    if isinstance(result, ConfirmationIssued):
        confirm = decision.model_copy(update={"confirmation_token": result.token})
        result = journal.record_decision("run_net", confirm, approver)
    assert isinstance(result, Decided)
    assert workflow().advance("run_net") == "finished"

    assert [n["recipients"] for n in read_outbox(outbox)] == [["ops@example.test"]]
    assert attempts == []
