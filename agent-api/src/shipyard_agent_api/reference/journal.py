"""The durable journal: a run's AgentEvent log, in SQLite.

The event log is the workflow's state. A run is resumed after a restart by
reading it back; nothing lives only in memory. Next to the events, the journal
keeps each raw model turn exactly as the provider returned it, because the
provider needs those turns back unchanged (thinking blocks included) and an
AgentEvent does not carry them.

Approval events are written only by `request_approval` and `record_decision`;
`append` refuses them. `record_decision` stamps who decided and when from the
authenticated principal and the server clock, and holds back an approved
irreversible call until the same principal confirms it with a single-use token
(D-2).
"""

import base64
import hashlib
import hmac
import json
import os
import sqlite3
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from pydantic import JsonValue
from shipyard_contracts.platform import (
    AgentEvent,
    ApprovalDecided,
    ApprovalDecision,
    ApprovalRequest,
    ApprovalRequested,
    RunFinished,
    RunRecord,
)

from shipyard_agent_api.platform.auth import Principal

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY,
    prompt TEXT NOT NULL,
    traceparent TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
    run_id TEXT NOT NULL REFERENCES runs(id),
    seq INTEGER NOT NULL,
    body TEXT NOT NULL,
    PRIMARY KEY (run_id, seq)
);
CREATE TABLE IF NOT EXISTS model_turns (
    run_id TEXT NOT NULL REFERENCES runs(id),
    idx INTEGER NOT NULL,
    raw TEXT NOT NULL,
    call_ids TEXT NOT NULL,
    PRIMARY KEY (run_id, idx)
);
CREATE TABLE IF NOT EXISTS confirmations (
    token_hash TEXT PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES runs(id),
    request_id TEXT NOT NULL,
    principal TEXT NOT NULL,
    issued_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    used INTEGER NOT NULL DEFAULT 0
);
"""

APPROVAL_EVENTS = frozenset({"approval_requested", "approval_decided"})
CONFIRM_TTL = timedelta(minutes=5)
LEGACY_APPROVER = "legacy:unauthenticated"
"""decided_by for record_decision called without an approver. Kept only until
the eval harness passes one; before_tool_call will refuse it."""


class UnknownRun(LookupError):
    pass


class NotPending(ValueError):
    """The decision does not answer the run's open approval request."""


class ConfirmationRefused(ValueError):
    """The confirmation token is unknown, used, expired, for another principal,
    or was sent with a decision that needs no confirmation."""


class ApprovalEventRefused(ValueError):
    """Journal.append was asked to write an approval event."""


@dataclass(frozen=True)
class Decided:
    request: ApprovalRequest
    event: ApprovalDecided


@dataclass(frozen=True)
class ConfirmationIssued:
    """An approved irreversible call waits for its approver's confirmation."""

    request: ApprovalRequest
    token: str
    issued_at: datetime
    expires_at: datetime


@dataclass(frozen=True)
class Run:
    id: str
    prompt: str
    traceparent: str


class Journal:
    def __init__(
        self,
        path: Path,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        confirm_ttl: timedelta = CONFIRM_TTL,
    ) -> None:
        self._clock = clock
        self._confirm_ttl = confirm_ttl
        self._conn = sqlite3.connect(
            path, check_same_thread=False, isolation_level=None
        )
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.executescript(SCHEMA)
        self._lock = threading.Lock()

    def close(self) -> None:
        self._conn.close()

    @contextmanager
    def _tx(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                yield self._conn
            except BaseException:
                self._conn.execute("ROLLBACK")
                raise
            self._conn.execute("COMMIT")

    # runs -----------------------------------------------------------------

    def create_run(self, run_id: str, prompt: str, traceparent: str) -> None:
        with self._tx() as c:
            c.execute(
                "INSERT INTO runs VALUES (?, ?, ?)", (run_id, prompt, traceparent)
            )

    def run(self, run_id: str) -> Run:
        with self._lock:
            row = self._conn.execute(
                "SELECT id, prompt, traceparent FROM runs WHERE id = ?", (run_id,)
            ).fetchone()
        if row is None:
            raise UnknownRun(run_id)
        return Run(*row)

    def unfinished_runs(self) -> list[str]:
        with self._lock:
            rows = self._conn.execute("SELECT id FROM runs ORDER BY rowid").fetchall()
        return [r[0] for r in rows if not self.is_finished(r[0])]

    # events ---------------------------------------------------------------

    def events(self, run_id: str, after: int = -1) -> list[AgentEvent]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT body FROM events WHERE run_id = ? AND seq > ? ORDER BY seq",
                (run_id, after),
            ).fetchall()
        return [AgentEvent.model_validate_json(r[0]) for r in rows]

    def append(self, run_id: str, payload: dict[str, Any]) -> AgentEvent:
        if payload.get("type") in APPROVAL_EVENTS:
            raise ApprovalEventRefused(payload["type"])
        with self._tx() as c:
            return self._append(c, run_id, payload)

    def _append(
        self, c: sqlite3.Connection, run_id: str, payload: dict[str, Any]
    ) -> AgentEvent:
        (last,) = c.execute(
            "SELECT COALESCE(MAX(seq), -1) FROM events WHERE run_id = ?", (run_id,)
        ).fetchone()
        event = AgentEvent.model_validate(
            {"run_id": run_id, "seq": last + 1, **payload}
        )
        c.execute(
            "INSERT INTO events VALUES (?, ?, ?)",
            (run_id, last + 1, event.model_dump_json()),
        )
        return event

    def is_finished(self, run_id: str) -> bool:
        evs = self.events(run_id)
        return bool(evs) and isinstance(evs[-1].root, RunFinished)

    def record(self, run_id: str) -> RunRecord:
        evs = self.events(run_id)
        last = evs[-1].root
        assert isinstance(last, RunFinished)
        return RunRecord(id=run_id, status=last.status, events=evs)

    # model turns ----------------------------------------------------------

    def commit_model_turn(
        self, run_id: str, raw: JsonValue, payloads: list[dict[str, Any]]
    ) -> list[AgentEvent]:
        """Store a model turn and the events it produced in one transaction,
        so a crash never leaves one without the other."""
        with self._tx() as c:
            (n,) = c.execute(
                "SELECT COUNT(*) FROM model_turns WHERE run_id = ?", (run_id,)
            ).fetchone()
            call_ids = [p["tool_call"]["id"] for p in payloads if "tool_call" in p]
            c.execute(
                "INSERT INTO model_turns VALUES (?, ?, ?, ?)",
                (run_id, n, json.dumps(raw), json.dumps(call_ids)),
            )
            return [self._append(c, run_id, p) for p in payloads]

    def model_turns(self, run_id: str) -> list[tuple[JsonValue, list[str]]]:
        """Each stored turn's raw content and the ids of the calls it made."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT raw, call_ids FROM model_turns WHERE run_id = ? ORDER BY idx",
                (run_id,),
            ).fetchall()
        return [(json.loads(r[0]), json.loads(r[1])) for r in rows]

    # approvals ------------------------------------------------------------

    def pending_request(self, run_id: str) -> ApprovalRequest | None:
        return _pending(self.events(run_id))

    def decision(self, run_id: str, request_id: str) -> ApprovalDecision | None:
        for e in self.events(run_id):
            if (
                isinstance(e.root, ApprovalDecided)
                and e.root.decision.request_id == request_id
            ):
                return e.root.decision
        return None

    def request_approval(self, run_id: str, request: ApprovalRequest) -> None:
        """Append ApprovalRequested once per request id."""
        with self._tx() as c:
            evs = [
                AgentEvent.model_validate_json(r[0])
                for r in c.execute(
                    "SELECT body FROM events WHERE run_id = ? ORDER BY seq", (run_id,)
                )
            ]
            if any(
                isinstance(e.root, ApprovalRequested)
                and e.root.request.id == request.id
                for e in evs
            ):
                return
            self._append(
                c,
                run_id,
                {"type": "approval_requested", "request": request.model_dump()},
            )

    def record_decision(
        self,
        run_id: str,
        decision: ApprovalDecision,
        approver: Principal | None = None,
    ) -> Decided | ConfirmationIssued:
        """The only writer of ApprovalDecided. Check and append are one
        transaction, so of two concurrent decisions exactly one lands.

        - A rejection, or an approval of a `write` call, is final at once.
        - An approval of an `irreversible` call without a token issues one and
          appends nothing; the same principal sends it back to confirm.
        """
        now = self._clock()
        with self._tx() as c:
            if (
                c.execute("SELECT 1 FROM runs WHERE id = ?", (run_id,)).fetchone()
                is None
            ):
                raise UnknownRun(run_id)
            evs = [
                AgentEvent.model_validate_json(r[0])
                for r in c.execute(
                    "SELECT body FROM events WHERE run_id = ? ORDER BY seq", (run_id,)
                )
            ]
            pending = _pending(evs)
            if pending is None or pending.id != decision.request_id:
                raise NotPending(decision.request_id)
            token = decision.confirmation_token
            stored = decision.model_copy(update={"confirmation_token": None})

            if approver is None:  # legacy caller, removed once evals pass one
                if token is not None:
                    raise ConfirmationRefused("no confirmation for this decision")
                event = self._decided(c, run_id, stored, LEGACY_APPROVER, now)
                return Decided(pending, event)

            irreversible = pending.risk_tier == "irreversible"
            if not (decision.approved and irreversible):
                if token is not None:
                    raise ConfirmationRefused("no confirmation for this decision")
                event = self._decided(c, run_id, stored, approver.id, now)
                return Decided(pending, event)

            if token is None:
                return self._issue(c, run_id, pending, approver, now)

            issued_at = self._redeem(c, run_id, pending.id, approver, token, now)
            event = self._decided(
                c, run_id, stored, approver.id, issued_at, confirmed_at=now
            )
            return Decided(pending, event)

    def _decided(
        self,
        c: sqlite3.Connection,
        run_id: str,
        decision: ApprovalDecision,
        decided_by: str,
        decided_at: datetime,
        confirmed_at: datetime | None = None,
    ) -> ApprovalDecided:
        event = self._append(
            c,
            run_id,
            {
                "type": "approval_decided",
                "decision": decision.model_dump(),
                "decided_by": decided_by,
                "decided_at": decided_at,
                "confirmed_at": confirmed_at,
            },
        ).root
        assert isinstance(event, ApprovalDecided)
        return event

    def _issue(
        self,
        c: sqlite3.Connection,
        run_id: str,
        request: ApprovalRequest,
        approver: Principal,
        now: datetime,
    ) -> ConfirmationIssued:
        # One live token per request and principal: asking again replaces it.
        c.execute(
            "UPDATE confirmations SET used = 1 WHERE run_id = ? AND request_id = ? "
            "AND principal = ? AND used = 0",
            (run_id, request.id, approver.id),
        )
        token = base64.urlsafe_b64encode(os.urandom(32)).rstrip(b"=").decode()
        expires_at = now + self._confirm_ttl
        c.execute(
            "INSERT INTO confirmations "
            "(token_hash, run_id, request_id, principal, issued_at, expires_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                _hash(token),
                run_id,
                request.id,
                approver.id,
                now.isoformat(),
                expires_at.isoformat(),
            ),
        )
        return ConfirmationIssued(request, token, now, expires_at)

    def _redeem(
        self,
        c: sqlite3.Connection,
        run_id: str,
        request_id: str,
        approver: Principal,
        token: str,
        now: datetime,
    ) -> datetime:
        """Use up a confirmation token; return when the approval was first given."""
        given = _hash(token)
        rows = c.execute(
            "SELECT token_hash, principal, issued_at, expires_at FROM confirmations "
            "WHERE run_id = ? AND request_id = ? AND used = 0",
            (run_id, request_id),
        ).fetchall()
        for token_hash, principal, issued_at, expires_at in rows:
            if not hmac.compare_digest(token_hash, given):
                continue
            if principal != approver.id:
                raise ConfirmationRefused("token was issued to another approver")
            if now >= datetime.fromisoformat(expires_at):
                raise ConfirmationRefused("token expired")
            c.execute(
                "UPDATE confirmations SET used = 1 WHERE token_hash = ?", (token_hash,)
            )
            return datetime.fromisoformat(issued_at)
        raise ConfirmationRefused("unknown or used token")


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _pending(events: list[AgentEvent]) -> ApprovalRequest | None:
    decided = {
        e.root.decision.request_id
        for e in events
        if isinstance(e.root, ApprovalDecided)
    }
    for e in events:
        if isinstance(e.root, ApprovalRequested) and e.root.request.id not in decided:
            return e.root.request
    return None
