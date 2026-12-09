"""The stored record of one finished run."""

from typing import Self

from pydantic import model_validator

from shipyard_contracts.platform._base import Contract
from shipyard_contracts.platform.events import AgentEvent, RunFinished, RunStatus


class RunRecord(Contract):
    """A finished run: what the evals score and what the UI replays."""

    id: str
    """The eval harness ties a run to its case; RunHeader."""
    status: RunStatus
    """run_outcome eval; RunHeader before the events load."""
    events: list[AgentEvent]
    """Every eval scores from the trace; useRunEvents replays it into EventTimeline."""

    @model_validator(mode="after")
    def _status_matches_last_event(self) -> Self:
        last = self.events[-1].root if self.events else None
        if not isinstance(last, RunFinished) or last.status != self.status:
            raise ValueError("status must equal the final run_finished event's status")
        return self
