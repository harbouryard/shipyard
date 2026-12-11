"""agent-api reaches no external system except through the model client (B-8).

agent-api/README.md: the agent service calls no external system directly;
tools do that, and the model provider is reached only from model_client.py.
Review 2026-12-10, B-8: ruff selected only E, F, I, B and UP, so nothing
stopped `import httpx` in the workflow.

Each snippet is linted as if it lived at the given path (`ruff check
--stdin-filename`, run from the repo root), so the repo's real per-path config
decides, and nothing is written into the tree. A banned import must be reported
as TID251 in the service's code; the model client, the package's tests,
scripts and other packages are outside the rule.

agent-api/tests/reference/test_no_direct_network.py checks the result: a run
opens no outbound connection.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SRC = "agent-api/src/shipyard_agent_api"
MODEL_CLIENT = f"{SRC}/reference/model_client.py"

B8 = pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="B-8: no banned-api rule keeps network clients out of agent-api",
)

# Each snippet uses what it imports, so the only finding can be the ban.
BANNED = {
    "httpx": "import httpx\n\nhttpx.get('http://x.test')\n",
    "httpx-from": "from httpx import Client\n\nClient()\n",
    "requests": "import requests\n\nrequests.get('http://x.test')\n",
    "smtplib": "import smtplib\n\nsmtplib.SMTP('x.test')\n",
    "urllib.request": (
        "import urllib.request\n\nurllib.request.urlopen('http://x.test')\n"
    ),
    "urllib-from": "from urllib import request\n\nrequest.urlopen('http://x.test')\n",
    "http.client": "import http.client\n\nhttp.client.HTTPConnection('x.test')\n",
    "socket": "import socket\n\nsocket.create_connection(('x.test', 80))\n",
    "aiohttp": "import aiohttp\n\naiohttp.ClientSession()\n",
    "urllib3": "import urllib3\n\nurllib3.PoolManager()\n",
    "anthropic": "import anthropic\n\nanthropic.Anthropic()\n",
}
SERVICE_PATHS = [f"{SRC}/reference/workflow.py", f"{SRC}/anything.py"]
OUTSIDE_PATHS = [
    MODEL_CLIENT,
    "agent-api/tests/reference/test_x.py",
    "tools/src/shipyard_tools/x.py",
    "scripts/x.py",
]


def lint(path: str, source: str) -> tuple[int, str]:
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "ruff",
            "check",
            "--no-cache",
            "--output-format",
            "concise",
            "--stdin-filename",
            path,
            "-",
        ],
        cwd=ROOT,
        input=source,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return proc.returncode, proc.stdout + proc.stderr


@B8
@pytest.mark.parametrize("path", SERVICE_PATHS)
@pytest.mark.parametrize("name", sorted(BANNED))
def test_banned_in_service_code(path: str, name: str) -> None:
    code, out = lint(path, BANNED[name])
    assert code == 1 and "TID251" in out, f"{name} at {path}: not banned\n{out}"


@pytest.mark.parametrize("path", OUTSIDE_PATHS)
@pytest.mark.parametrize("name", sorted(BANNED))
def test_allowed_outside_service_code(path: str, name: str) -> None:
    code, out = lint(path, BANNED[name])
    assert code == 0, f"{name} at {path}: wrongly reported\n{out}"


@pytest.mark.parametrize("path", SERVICE_PATHS)
def test_parsing_helpers_stay_allowed(path: str) -> None:
    source = "from urllib.parse import urlparse\n\nurlparse('http://x.test')\n"
    code, out = lint(path, source)
    assert code == 0, out


def test_the_real_tree_is_clean() -> None:
    """The model client keeps its provider SDK; nothing else needs a noqa."""
    proc = subprocess.run(
        [sys.executable, "-m", "ruff", "check", "--no-cache", "agent-api"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    noqa = [
        f"{p.relative_to(ROOT)}:{n}"
        for p in (ROOT / SRC).rglob("*.py")
        for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1)
        if "TID251" in line and "noqa" in line
    ]
    assert noqa == [], f"suppressed network bans: {noqa}"
