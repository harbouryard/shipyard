"""Domain contracts, owned by each project generated from the template.

Define the project's own shared models here (one module per concern) and add
them to MODELS so `make contracts` exports them. Never import from here in
shipyard_contracts.platform: the platform does not know any project's domain.
"""

from pydantic import BaseModel

MODELS: tuple[type[BaseModel], ...] = ()
