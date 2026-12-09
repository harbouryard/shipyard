"""Every shared contract is registered here so it is exported.

A model that crosses the API, the agent tool boundary or the event stream
belongs in MODELS (ADR 0004). `make contracts` regenerates contracts/generated/.
"""

from pydantic import BaseModel

from shipyard_contracts import domain, platform

MODELS: tuple[type[BaseModel], ...] = platform.MODELS + domain.MODELS
