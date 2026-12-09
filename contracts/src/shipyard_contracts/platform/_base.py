"""The base every platform contract inherits."""

from pydantic import BaseModel, ConfigDict


class Contract(BaseModel):
    """A shape that crosses the API, the tool boundary or the event stream.

    Unknown fields are rejected so a stale producer fails loudly, and fields
    with defaults stay required in the serialization schema (ADR 0007).
    """

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        json_schema_serialization_defaults_required=True,
    )
