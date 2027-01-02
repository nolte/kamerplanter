"""The one writer of ``plant_events`` (REQ-055 PS-EVT-015, F-25)."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from threading import Lock
from time import monotonic

import structlog

from app.common.log_privacy import loggable_error
from app.common.request_context import current_request
from app.common.source_changes import SourceChange
from app.domain.engines.plant_event_engine import PlantEventEngine, fold_changes
from app.domain.interfaces.plant_event_repository import IPlantEventRepository
from app.domain.models.plant_event import EventDraft
from app.domain.models.plant_identity import IdentityRow

#: The time of one recording, all statements together: the action is stored and its caller waits for the answer.
#: What is not written by then is left to the reconciliation.
MAX_RECORDING_SECONDS = 3.0

#: After an index that did not answer in time or at all, nothing is recorded for this long: an action that writes many
#: sources one by one, or many requests at once, must not wait for the deadline each time.
PAUSE_SECONDS = 30.0

_PHOTOS = "attachments"

logger = structlog.get_logger(__name__)


class PlantEventRecorder:
    """Records what a committed action did to its plants, best effort.

    It runs after the commit of the source (operator decision 2026-11-17), so nothing here can undo or refuse the
    action: every failure is logged and counted, and the reconciliation (F-26) records what is missing. There is one
    recorder per process (``get_connection``), so its pause holds for every request and thread of it.
    """

    def __init__(
        self,
        repository: IPlantEventRepository,
        engine: PlantEventEngine,
        *,
        on_failure: Callable[[], None],
        is_shown: Callable[[IdentityRow], bool],
    ) -> None:
        """``is_shown`` says whether somebody outside the garden sees this profile now."""
        self._repository = repository
        self._engine = engine
        self._on_failure = on_failure
        self._is_shown = is_shown
        self._lock = Lock()
        self._paused_until: float | None = None
        self._left_out = 0

    def record(self, changes: Sequence[SourceChange]) -> None:
        if self._is_paused():
            self._on_failure()
            return
        try:
            self._record(changes)
        except Exception as exc:  # noqa: BLE001 - the source is stored; no failure of the index may reach the action
            self._failed(sorted({change.collection for change in changes}), len(changes), exc)
            if isinstance(exc, OSError):  # a timeout or no connection
                self._pause()

    def _is_paused(self) -> bool:
        """Whether this recording is left out; the first one after the pause says how many were."""
        with self._lock:
            if self._paused_until is None:
                return False
            if monotonic() < self._paused_until:
                self._left_out += 1
                return True
            left_out, self._left_out, self._paused_until = self._left_out, 0, None
        logger.warning("plant_event_recording_resumed", left_out=left_out)
        return False

    def _pause(self) -> None:
        with self._lock:
            already = self._paused_until is not None
            self._paused_until = monotonic() + PAUSE_SECONDS
        if not already:  # several requests may have waited at the same time
            logger.warning("plant_event_recording_paused", seconds=PAUSE_SECONDS)

    def _failed(self, collections: list[str], changes: int, exc: Exception) -> None:
        self._on_failure()
        logger.warning(
            "plant_event_recording_failed", collections=collections, changes=changes, error=loggable_error(exc)
        )

    def _mark_own_actions(self, drafts: Sequence[EventDraft], acting: str, until: float) -> None:
        """PS-SOC-004a: a picture somebody else uploaded is theirs, also in an entry of this person."""
        named = sorted({photo for draft in drafts for photo in draft.attachment_ids})
        photos = self._repository.load_sources({_PHOTOS: named}, until=until) if named else {}
        own = {photo["_key"] for photo in photos.values() if "created_by" in photo and photo["created_by"] == acting}
        for draft in drafts:
            draft.is_own_action = set(draft.attachment_ids) <= own

    @staticmethod
    def _signed_in() -> str | None:
        request = current_request()
        return request.signed_in_user_key if request is not None else None

    def _record(self, changes: Sequence[SourceChange]) -> None:
        until = monotonic() + MAX_RECORDING_SECONDS
        folded = fold_changes(changes)
        needed = self._engine.documents_needed(folded)
        documents = self._repository.load_sources(needed, until=until) if needed else {}
        now = datetime.now(UTC)
        plan = self._engine.plan(folded, documents, now=now)
        acting = self._signed_in()
        if acting is not None:
            self._mark_own_actions([draft for draft in plan.drafts if draft.actor.user_key == acting], acting, until)
        refused = [] if plan.is_empty() else self._repository.apply(plan, now=now, until=until, is_shown=self._is_shown)
        for collection, exc in (*plan.unreadable, *refused):
            self._failed([collection], 1, exc)
