from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable
from datetime import datetime

from app.common.types import PlantingRunKey
from app.domain.models.phase import RunTransitionRecord
from app.domain.models.run_phase_undo import RunHistoryState, RunMembersState, RunPhaseUndoPlan


class IRunPhaseUndoReads(ABC):
    """What the decision reads, of one tenant; outside a transaction for the display, inside it for the undo."""

    @abstractmethod
    def run_state(self, run_key: PlantingRunKey, *, tenant_key: str) -> RunHistoryState | None:
        """The run with its history, or ``None`` when the tenant has no such run."""

    @abstractmethod
    def members_state(
        self, run_key: PlantingRunKey, record: RunTransitionRecord, *, tenant_key: str
    ) -> RunMembersState:
        """What happened to the plants of the run since ``record``."""


class IRunPhaseUndoRepository(ABC):
    @property
    @abstractmethod
    def reads(self) -> IRunPhaseUndoReads: ...

    @abstractmethod
    def undo(
        self,
        run_key: PlantingRunKey,
        decide: Callable[[IRunPhaseUndoReads], RunPhaseUndoPlan],
        *,
        tenant_key: str,
        user_key: str,
        at: datetime,
    ) -> RunPhaseUndoPlan:
        """Take back what ``decide`` returns, in one transaction that holds the run; nothing is written if it raises.

        Returns the plan it carried out. A row the plan names that is gone, not the run's own or no longer in the state
        the decision saw refuses the undo (422) and leaves everything as it was.

        Two undos of one run cannot both succeed: the second one either conflicts on the run (409) or reads what the
        first one wrote.
        """
