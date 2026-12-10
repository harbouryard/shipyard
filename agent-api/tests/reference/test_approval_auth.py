"""D-2 and D-3 (docs/reviews/2026-12-10-template-review.md): who may approve.

D-2: POST /runs/{id}/approvals takes no authentication, nothing records who
approved or when, and the irreversible double-confirm lives only in the web
client. D-3: `approved` is parsed leniently, so "yes" counts as True.

These tests are written against the fixed behaviour and are marked as expected
failures until the fix lands. Each pins `raises=AssertionError`, so a test that
breaks for another reason (an import, a typo) fails loudly instead of hiding
behind its mark. They drive the app through HTTP and read the journal and the
trace as raw JSON, so a missing field is an assertion, not an attribute error.

The server under test reads its approvers from SHIPYARD_REFERENCE_DEV_TOKENS
("<token>=<principal>" pairs, comma-separated) and the confirmation lifetime
from SHIPYARD_REFERENCE_CONFIRM_TTL_SECONDS. Tokens are generated per test;
none is written in any file.
"""

import json
import os
import sqlite3
import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from shipyard_agent_api.reference.app import Config, create_app
from shipyard_agent_api.reference.journal import Journal
from shipyard_agent_api.reference.model_client import ScriptedModel
from shipyard_agent_api.reference.telemetry import setup_tracing, traceparent_of
from shipyard_agent_api.reference.workflow import ToolEnv, Workflow
from shipyard_tools.reference.send_notice import read_outbox

SCRIPT = Path(__file__).parent / "scripts_notice.json"
PROMPT = "Read doc-002 and tell ops@example.test about the north entrance change."
APPROVER = "dev-approver"
OTHER = "other-approver"
SETTLE_SECONDS = 3.0

D2 = pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="D-2: approvals are anonymous, unattributed and single-step",
)
D3 = pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="D-3: ApprovalDecision.approved is not a StrictBool",
)


@dataclass
class Api:
    client: TestClient
    tmp: Path
    token: str
    other_token: str

    @property
    def outbox(self) -> Path:
        return self.tmp / "outbox.jsonl"

    @property
    def traces(self) -> Path:
        return self.tmp / "trace.jsonl"

    def auth(self, token: str | None = None) -> dict[str, str]:
        return {"Authorization": f"Bearer {token or self.token}"}

    def events(self, run_id: str) -> list[dict[str, Any]]:
        """The journal's events as raw JSON, read beside the server."""
        with sqlite3.connect(self.tmp / "journal.db") as c:
            rows = c.execute(
                "SELECT body FROM events WHERE run_id = ? ORDER BY seq", (run_id,)
            ).fetchall()
        return [json.loads(r[0]) for r in rows]

    def wait_for(self, run_id: str, type_: str) -> list[dict[str, Any]]:
        deadline = time.monotonic() + SETTLE_SECONDS
        while time.monotonic() < deadline:
            evs = self.events(run_id)
            if any(e["type"] == type_ for e in evs):
                return evs
            time.sleep(0.05)
        raise AssertionError(f"no {type_} within {SETTLE_SECONDS}s")

    def settle(self, run_id: str) -> list[dict[str, Any]]:
        """Give the run time to act on a decision; return what it journaled."""
        deadline = time.monotonic() + SETTLE_SECONDS
        while time.monotonic() < deadline:
            evs = self.events(run_id)
            if evs and evs[-1]["type"] == "run_finished":
                return evs
            time.sleep(0.05)
        return self.events(run_id)

    def start(self) -> tuple[str, str]:
        """Start a run and wait for its irreversible approval request."""
        r = self.client.post("/runs", json={"prompt": PROMPT}, headers=self.auth())
        assert r.status_code == 201, r.text
        run_id = r.json()["run_id"]
        card = self.wait_for(run_id, "approval_requested")[-1]
        assert card["request"]["risk_tier"] == "irreversible"
        return run_id, card["request"]["id"]

    def approve(
        self, run_id: str, body: dict[str, Any], token: str | None = None
    ) -> Any:
        return self.client.post(
            f"/runs/{run_id}/approvals", json=body, headers=self.auth(token)
        )


def _token() -> str:
    """A fresh bearer token. os.urandom rather than the stdlib secrets
    module, which mypy resolves to scripts/ in this repo."""
    return os.urandom(24).hex()


def _env(monkeypatch: pytest.MonkeyPatch, tmp: Path, tokens: str) -> None:
    monkeypatch.setenv("SHIPYARD_REFERENCE_DB", str(tmp / "journal.db"))
    monkeypatch.setenv("SHIPYARD_REFERENCE_OUTBOX", str(tmp / "outbox.jsonl"))
    monkeypatch.setenv("SHIPYARD_REFERENCE_TRACE_FILE", str(tmp / "trace.jsonl"))
    monkeypatch.setenv("SHIPYARD_REFERENCE_MODEL", f"scripted:{SCRIPT}")
    monkeypatch.setenv("SHIPYARD_REFERENCE_DEV_TOKENS", tokens)


@pytest.fixture
def api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Api]:
    token, other = _token(), _token()
    _env(monkeypatch, tmp_path, f"{token}={APPROVER},{other}={OTHER}")
    with TestClient(create_app(Config.from_env())) as client:
        yield Api(client, tmp_path, token, other)


def _decided(evs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [e for e in evs if e["type"] == "approval_decided"]


@D2
def test_d2_unauthenticated_approval_is_401(api: Api) -> None:
    run_id, request_id = api.start()
    body = {"request_id": request_id, "approved": True}

    anonymous = api.client.post(f"/runs/{run_id}/approvals", json=body)
    assert anonymous.status_code == 401
    assert anonymous.headers.get("www-authenticate", "").startswith("Bearer")
    wrong = api.approve(run_id, body, token=_token())
    assert wrong.status_code == 401

    evs = api.settle(run_id)
    assert _decided(evs) == []
    assert read_outbox(api.outbox) == []


@D2
def test_d2_every_route_but_healthz_requires_auth(api: Api) -> None:
    run_id, _ = api.start()
    app = api.client.app
    # Every API route carries the auth dependency, so a new route cannot be
    # anonymous by accident...
    for route in app.routes:  # type: ignore[attr-defined]
        if isinstance(route, APIRoute) and route.path != "/healthz":
            names = [
                getattr(d.call, "__name__", "") for d in route.dependant.dependencies
            ]
            assert "require_principal" in names, route.path
    # ...and every route the app serves, generated docs included, refuses an
    # anonymous caller. The event stream goes last: anonymous, it never ends.
    paths = sorted(
        {r.path for r in app.routes if hasattr(r, "path")},  # type: ignore[attr-defined]
        key=lambda p: p.endswith("/events"),
    )
    for path in paths:
        url = path.replace("{run_id}", run_id)
        if path == "/healthz":
            assert api.client.get(url).status_code == 200
            continue
        route = next(r for r in app.routes if getattr(r, "path", None) == path)  # type: ignore[attr-defined]
        for method in sorted(getattr(route, "methods", None) or {"GET"}):
            if method == "HEAD":
                continue
            r = api.client.request(method, url, json={})
            assert r.status_code == 401, f"{method} {path} -> {r.status_code}"


@D3
@pytest.mark.parametrize("approved", ["yes", 1, "true"])
def test_d3_approved_not_a_bool_is_422(api: Api, approved: object) -> None:
    run_id, request_id = api.start()
    r = api.approve(run_id, {"request_id": request_id, "approved": approved})
    assert r.status_code == 422, r.text
    evs = api.settle(run_id)
    assert _decided(evs) == []
    assert read_outbox(api.outbox) == []


@D2
def test_d2_irreversible_single_decision_sends_nothing(api: Api) -> None:
    run_id, request_id = api.start()
    r = api.approve(run_id, {"request_id": request_id, "approved": True})
    assert r.status_code == 202, r.text

    evs = api.settle(run_id)
    assert read_outbox(api.outbox) == []
    assert _decided(evs) == []
    assert evs[-1]["type"] == "approval_requested"


@D2
def test_d2_confirmation_round_trip(api: Api) -> None:
    run_id, request_id = api.start()
    first = api.approve(run_id, {"request_id": request_id, "approved": True})
    assert first.status_code == 202, first.text
    token = first.json().get("confirmation_token")
    assert token, first.json()
    assert first.json().get("expires_at")

    confirm = api.approve(
        run_id,
        {"request_id": request_id, "approved": True, "confirmation_token": token},
    )
    assert confirm.status_code == 202, confirm.text
    evs = api.wait_for(run_id, "run_finished")
    assert len(read_outbox(api.outbox)) == 1

    # The journal says who approved and when; the server stamped it.
    (decided,) = _decided(evs)
    assert decided["decided_by"] == APPROVER
    assert decided["decided_at"]
    assert decided["confirmed_at"]
    assert decided["decision"].get("confirmation_token") is None
    record = api.client.get(f"/runs/{run_id}", headers=api.auth()).json()
    (in_record,) = [e for e in record["events"] if e["type"] == "approval_decided"]
    assert in_record["decided_by"] == APPROVER

    # So does the trace, without the token.
    spans = [json.loads(line) for line in api.traces.read_text().splitlines()]
    approvals = [s for s in spans if s["name"].startswith("approval ")]
    assert any(
        s["attributes"].get("shipyard.approval.decided_by") == APPROVER
        and s["attributes"].get("shipyard.approval.decided_at")
        for s in approvals
    ), approvals
    assert token not in api.traces.read_text()
    assert token not in json.dumps(evs)


@D2
def test_d2_confirmation_token_is_bound_to_principal_and_value(api: Api) -> None:
    run_id, request_id = api.start()
    first = api.approve(run_id, {"request_id": request_id, "approved": True})
    token = first.json().get("confirmation_token")
    assert token, first.json()
    confirm = {"request_id": request_id, "approved": True}

    as_other = api.approve(
        run_id, {**confirm, "confirmation_token": token}, token=api.other_token
    )
    assert as_other.status_code == 409
    forged = api.approve(run_id, {**confirm, "confirmation_token": _token()})
    assert forged.status_code == 409
    assert read_outbox(api.outbox) == []

    # The refused attempts did not use the token up.
    ok = api.approve(run_id, {**confirm, "confirmation_token": token})
    assert ok.status_code == 202, ok.text
    api.wait_for(run_id, "run_finished")
    assert len(read_outbox(api.outbox)) == 1


@D2
def test_d2_expired_confirmation_token_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    token = _token()
    _env(monkeypatch, tmp_path, f"{token}={APPROVER}")
    monkeypatch.setenv("SHIPYARD_REFERENCE_CONFIRM_TTL_SECONDS", "0")
    with TestClient(create_app(Config.from_env())) as client:
        api = Api(client, tmp_path, token, token)
        run_id, request_id = api.start()
        first = api.approve(run_id, {"request_id": request_id, "approved": True})
        issued = first.json().get("confirmation_token")
        assert issued, first.json()
        late = api.approve(
            run_id,
            {"request_id": request_id, "approved": True, "confirmation_token": issued},
        )
        assert late.status_code == 409
        api.settle(run_id)
        assert read_outbox(api.outbox) == []


def test_d2_client_cannot_stamp_decided_by(api: Api) -> None:
    """Passes today (extra="forbid"); guards the server-only fields from now on."""
    run_id, request_id = api.start()
    for field, value in [
        ("decided_by", "someone-else"),
        ("decided_at", "2026-12-10T00:00:00Z"),
        ("confirmed_at", "2026-12-10T00:00:00Z"),
    ]:
        r = api.approve(
            run_id, {"request_id": request_id, "approved": False, field: value}
        )
        assert r.status_code == 422, (field, r.text)
    assert _decided(api.settle(run_id)) == []


@D2
def test_d2_unattributed_decision_in_journal_never_dispatches(tmp_path: Path) -> None:
    """Enforcement is on the journaled result, not on the route: a decision
    that reached the journal some other way, with no approver and no
    confirmation, must not send anything."""
    journal = Journal(tmp_path / "journal.db")
    provider = setup_tracing(None)
    tracer = provider.get_tracer("test")
    outbox = tmp_path / "outbox.jsonl"
    workflow = Workflow(
        journal, ScriptedModel.from_file(SCRIPT), ToolEnv(outbox), tracer
    )
    with tracer.start_as_current_span("run reference_agent") as span:
        journal.create_run("run_t", PROMPT, traceparent_of(span))
    assert workflow.advance("run_t") == "suspended"
    request = journal.pending_request("run_t")
    assert request is not None and request.risk_tier == "irreversible"

    # Written straight into the table: the route never saw it.
    with sqlite3.connect(tmp_path / "journal.db") as c:
        (last,) = c.execute(
            "SELECT MAX(seq) FROM events WHERE run_id = 'run_t'"
        ).fetchone()
        body = {
            "run_id": "run_t",
            "seq": last + 1,
            "type": "approval_decided",
            "decision": {"request_id": request.id, "approved": True},
        }
        c.execute(
            "INSERT INTO events VALUES (?, ?, ?)", ("run_t", last + 1, json.dumps(body))
        )

    workflow.advance("run_t")
    assert read_outbox(outbox) == []
    journal.close()


@pytest.mark.xfail(
    strict=True,
    raises=(AssertionError, pytest.fail.Exception),
    reason="D-2: Journal.append writes approval events for any caller",
)
@pytest.mark.parametrize("type_", ["approval_decided", "approval_requested"])
def test_d2_journal_append_refuses_approval_events(tmp_path: Path, type_: str) -> None:
    journal = Journal(tmp_path / "journal.db")
    journal.create_run("run_t", PROMPT, "00-" + "1" * 32 + "-" + "2" * 16 + "-01")
    payload: dict[str, Any] = (
        {"type": type_, "decision": {"request_id": "apr_c1", "approved": True}}
        if type_ == "approval_decided"
        else {
            "type": type_,
            "request": {
                "id": "apr_c1",
                "tool_call": {"id": "c1", "tool_name": "send_notice", "arguments": {}},
                "risk_tier": "irreversible",
            },
        }
    )
    with pytest.raises(ValueError):
        journal.append("run_t", payload)
    assert journal.events("run_t") == []
    journal.close()
