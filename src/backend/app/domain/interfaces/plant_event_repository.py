from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Any

from app.domain.models.plant_event import EventPlan
from app.domain.models.plant_event_backfill import BackfillResult, PlantHistory, Recall
from app.domain.models.plant_timeline import TimelineCursor, TimelineFilter, TimelineRow


class IPlantEventRepository(ABC):
    """The plant event index (REQ-055 §11). Written by ``PlantEventRecorder`` (PS-EVT-015) and by the backfill (F-26).

    An index that does not answer in time or at all raises an :class:`OSError` (``TimeoutError``, ``ConnectionError``).
    """

    @abstractmethod
    def load_sources(self, keys: Mapping[str, Sequence[str]], *, until: float) -> dict[tuple[str, str], dict[str, Any]]:
        """The stored source documents, by collection and key; one that is gone is left out.

        ``until`` (``time.monotonic``) ends the read, as in :meth:`apply`: no statement starts or runs past it.
        """

    @abstractmethod
    def apply(self, plan: EventPlan, *, now: datetime, until: float) -> list[tuple[str, Exception]]:
        """Write ``plan`` for the plants its sources name; returns the collection and error of every refused draft.

        Every event takes its tenant from the plant, and a source that states another tenant reaches no plant.
        """

    @abstractmethod
    def list_timeline(
        self,
        plant_key: str,
        criteria: TimelineFilter,
        *,
        tenant_key: str,
        limit: int,
        after: TimelineCursor | None,
    ) -> list[TimelineRow]:
        """At most ``limit`` events of the plant after ``after``: newest first, one instant by key descending.

        Events whose source was deleted are left out.
        """

    # ── Backfill and reconciliation (PS-EVT-006, PS-EVT-023) ──────────────

    @abstractmethod
    def has_complete_timeline(self, plant_key: str) -> bool:
        """Whether the plant has its ``planted`` event, which a backfill writes last."""

    @abstractmethod
    def load_history(
        self, plant_key: str, *, tenant_key: str, since: datetime | None, until: float
    ) -> PlantHistory | None:
        """Everything stored about the plant that an event can come from; ``None`` without such a plant in the tenant.

        ``since`` leaves out sources neither created nor changed after it. It counts only for a plant whose timeline is
        complete; the others are read whole.
        """

    @abstractmethod
    def write_recall(
        self, recall: Recall, plant_key: str, *, tenant_key: str, now: datetime, until: float
    ) -> BackfillResult:
        """Add what is missing, correct and withdraw; nothing for a source or plant that changed since it was read.

        An event that exists, also a hidden one, is never replaced. A deleted account is not named again.
        """

    @abstractmethod
    def list_plant_keys(self, tenant_key: str, *, after: str | None, limit: int) -> list[str]:
        """The keys of the tenant's plants after ``after``, ascending."""
