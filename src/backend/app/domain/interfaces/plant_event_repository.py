from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Any

from app.domain.models.plant_event import EventPlan


class IPlantEventRepository(ABC):
    """The plant event index (REQ-055 §11). Its only writer is ``PlantEventRecorder`` (PS-EVT-015)."""

    @abstractmethod
    def load_sources(self, keys: Mapping[str, Sequence[str]]) -> dict[tuple[str, str], dict[str, Any]]:
        """The stored source documents, by collection and key; one that is gone is left out."""

    @abstractmethod
    def apply(self, plan: EventPlan, *, now: datetime) -> None:
        """Write ``plan`` for the plants its sources name.

        Every event takes its tenant from the plant, and a source that states another tenant reaches no plant.
        """
