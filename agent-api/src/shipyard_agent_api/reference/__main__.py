"""python -m shipyard_agent_api.reference: serve the reference agent.

Environment: SHIPYARD_REFERENCE_DB, SHIPYARD_REFERENCE_OUTBOX (required);
SHIPYARD_REFERENCE_TRACE_FILE, SHIPYARD_REFERENCE_MODEL, SHIPYARD_REFERENCE_PORT.
"""

import os

import uvicorn

from shipyard_agent_api.reference.app import Config, create_app

if __name__ == "__main__":
    uvicorn.run(
        create_app(Config.from_env()),
        host="127.0.0.1",
        port=int(os.environ.get("SHIPYARD_REFERENCE_PORT", "8765")),
        log_level="warning",
    )
