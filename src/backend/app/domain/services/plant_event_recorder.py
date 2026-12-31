"""The one writer of ``plant_events`` (REQ-055 PS-EVT-015, F-25)."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from time import monotonic

import structlog

from app.common.log_privacy import loggable_error
from app.common.source_changes import SourceChange
from app.domain.engines.plant_event_engine import PlantEventEngine, fold_changes
from app.domain.interfaces.plant_event_repository import IPlantEventRepository

#: The time of one recording, all statements together: the action is stored and its caller waits for the answer.
#: What is not written by then is left to the reconciliation.
MAX_RECORDING_SECONDS = 3.0

logger = structlog.get_logger(__name__)


class PlantEventRecorder:
    """Records what a committed action did to its plants, best effort.

    It runs after the commit of the source (operator decision 2026-11-17), so nothing here can undo or refuse the
    action: every failure is logged and counted, and the reconciliation (F-26) records what is missing.
    """

    def __init__(
        self,
        repository: IPlantEventRepository,
        engine: PlantEventEngine,
        *,
        on_failure: Callable[[], None],
    ) -> None:
        self._repository = repository
        self._engine = engine
        self._on_failure = on_failure

    def record(self, changes: Sequence[SourceChange]) -> None:
        try:
            self._record(changes)
        except Exception as exc:  # noqa: BLE001 - the source is stored; no failure of the index may reach the action
            self._failed(sorted({change.collection for change in changes}), len(changes), exc)

    def _failed(self, collections: list[str], changes: int, exc: Exception) -> None:
        self._on_failure()
        logger.warning(
            "plant_event_recording_failed", collections=collections, changes=changes, error=loggable_error(exc)
        )

    def _record(self, changes: Sequence[SourceChange]) -> None:
        until = monotonic() + MAX_RECORDING_SECONDS
        folded = fold_changes(changes)
        needed = self._engine.documents_needed(folded)
        documents = self._repository.load_sources(needed, until=until) if needed else {}
        now = datetime.now(UTC)
        plan = self._engine.plan(folded, documents, now=now)
        refused = [] if plan.is_empty() else self._repository.apply(plan, now=now, until=until)
        for collection, exc in (*plan.unreadable, *refused):
            self._failed([collection], 1, exc)
