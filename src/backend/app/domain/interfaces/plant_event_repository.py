from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Any

from app.domain.models.plant_event import EventPlan
from app.domain.models.plant_timeline import TimelineCursor, TimelineFilter, TimelineRow


class IPlantEventRepository(ABC):
    """The plant event index (REQ-055 §11). Its only writer is ``PlantEventRecorder`` (PS-EVT-015).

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
