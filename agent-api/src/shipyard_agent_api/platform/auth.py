"""Who is calling: a pluggable authenticator behind one FastAPI dependency.

Every route except /healthz depends on `require_principal` (D-2). A project
plugs in its own `Authenticator` (OIDC, a session cookie, mTLS) by passing it
to `create_app`; the reference uses `DevTokenAuthenticator`, a development
stub that maps bearer tokens from the environment to principal ids.

The authenticator answers only "who is this?". Whether that principal may
approve a given call is a separate question, not yet answered here: any
authenticated principal may decide.
"""

import hmac
import os
from dataclasses import dataclass
from typing import Protocol

from fastapi import HTTPException, Request


@dataclass(frozen=True)
class Principal:
    """An authenticated caller. `id` is what ApprovalDecided.decided_by records."""

    id: str


class Authenticator(Protocol):
    def authenticate(self, request: Request) -> Principal | None:
        """The caller's principal, or None if the request is not authenticated."""
        ...


class DevTokenAuthenticator:
    """Development stub: `Authorization: Bearer <token>` against a fixed table.

    The table comes from the SHIPYARD_REFERENCE_DEV_TOKENS environment
    variable, comma-separated `<token>=<principal>` pairs. With no table,
    every request is refused: there is no built-in token and no anonymous
    fallback.
    """

    def __init__(self, table: dict[str, str]) -> None:
        self._table = [(t.encode(), p) for t, p in table.items() if t and p]

    @classmethod
    def from_env(cls) -> DevTokenAuthenticator:
        return cls(parse_table(os.environ.get("SHIPYARD_REFERENCE_DEV_TOKENS", "")))

    def authenticate(self, request: Request) -> Principal | None:
        scheme, _, presented = request.headers.get("authorization", "").partition(" ")
        if scheme.lower() != "bearer" or not presented.strip():
            return None
        given = presented.strip().encode()
        found: str | None = None
        # Compare against every entry, each in constant time.
        for known, principal in self._table:
            if hmac.compare_digest(known, given):
                found = principal
        return Principal(found) if found else None


def parse_table(raw: str) -> dict[str, str]:
    """`<token>=<principal>,...` -> {token: principal}; malformed items are skipped."""
    pairs = (item.partition("=") for item in raw.split(",") if item.strip())
    return {t.strip(): p.strip() for t, _, p in pairs if t.strip() and p.strip()}


def require_principal(request: Request) -> Principal:
    """The dependency every non-health route carries: 401 unless authenticated."""
    authenticator: Authenticator = request.app.state.authenticator
    principal = authenticator.authenticate(request)
    if principal is None:
        raise HTTPException(
            401, "authentication required", headers={"WWW-Authenticate": "Bearer"}
        )
    return principal
