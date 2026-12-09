"""Every shared contract is registered here so its JSON Schema is exported.

A model that crosses the API, the agent tool boundary or the event stream
belongs in MODELS (ADR 0004). `make contracts` regenerates contracts/schema/.
"""

from pydantic import BaseModel

MODELS: tuple[type[BaseModel], ...] = ()
