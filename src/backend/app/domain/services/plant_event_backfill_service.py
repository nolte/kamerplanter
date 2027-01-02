"""Backfilling and reconciling the events of plants from their sources (REQ-055 PS-EVT-006, PS-EVT-023; F-26)."""

from __future__ import annotations

import secrets
from collections import Counter
from collections.abc import Callable, Mapping
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from time import monotonic
from typing import Protocol

import structlog

from app.common.enums import EventOrigin, PlantEventType
from app.common.exceptions import TimelineBackfillRunningError, TimelineBackfillUnavailableError
from app.common.log_privacy import loggable_error
from app.common.tenant_guard import require_owned_document
from app.domain.engines.plant_event_recall_engine import PlantEventRecallEngine
from app.domain.interfaces.plant_event_repository import IPlantEventRepository
from app.domain.interfaces.plant_event_run_lock import IPlantEventRunLock, RunLockUnavailableError
from app.domain.interfaces.plant_instance_repository import IPlantInstanceRepository
from app.domain.models.plant_event_backfill import BackfillPreview, BackfillResult, PlantHistory, Recall, RecalledEvent

logger = structlog.get_logger(__name__)

#: A complete timeline is compared this far back; what the recorder leaves out is caught up the night after.
RECONCILE_WINDOW = timedelta(days=7)

#: The time of one plant in the background, and of the count a person waits for.
MAX_PLANT_SECONDS = 120.0
MAX_PREVIEW_SECONDS = 10.0

#: One task reads plants for this long, then hands over to the next: it never keeps a worker from other bulk work.
MAX_SLICE_SECONDS = 60.0
_PLANTS_PER_READ = 100

#: A run that died gives its plant (or tenant) free after this.
PLANT_LOCK_SECONDS = 600
TENANT_LOCK_SECONDS = 3600

#: Opening a timeline asks for a backfill at most once in this time.
OPENED_COOLDOWN_SECONDS = 24 * 3600

#: Sources that change while they are read are read again this often.
_MAX_PASSES = 4


class DispatchBackfill(Protocol):
    def __call__(self, plant_key: str, tenant_key: str, token: str) -> None: ...


class DispatchReconcile(Protocol):
    def __call__(self, tenant_key: str, *, after: str | None = None, token: str | None = None) -> None: ...


class PlantEventBackfillService:
    def __init__(
        self,
        event_repo: IPlantEventRepository,
        plant_repo: IPlantInstanceRepository,
        engine: PlantEventRecallEngine,
        lock: IPlantEventRunLock,
        *,
        dispatch_plant: DispatchBackfill,
        dispatch_tenant: DispatchReconcile,
        tenant_is_active: Callable[[str], bool],
    ) -> None:
        self._events = event_repo
        self._plants = plant_repo
        self._engine = engine
        self._lock = lock
        self._dispatch_plant = dispatch_plant
        self._dispatch_tenant = dispatch_tenant
        self._tenant_is_active = tenant_is_active

    # ── Asked for by a person ─────────────────────────────────────────────

    def count_known(self, plant_key: str, *, tenant_key: str) -> Mapping[PlantEventType, int]:
        """What the garden knows of the plant, by kind: the events it has and those a run would add. Writes nothing.

        Raises like :meth:`preview`.
        """
        history = self._history(plant_key, tenant_key=tenant_key)
        if history is None:
            return {}
        known = Counter(
            PlantEventType(stored.event["event_type"])
            for stored in history.events
            if stored.source is not None and not stored.is_hidden
        )
        known.update(missing.draft.event_type for missing in self._recall(history).missing)
        return known

    def preview(self, plant_key: str, *, tenant_key: str) -> BackfillPreview:
        """What :meth:`start` would add; writes nothing.

        Raises:
            NotFoundError: the plant does not exist or belongs to another garden.
            TimelineBackfillUnavailableError: counting took too long.
        """
        history = self._history(plant_key, tenant_key=tenant_key)
        if history is None:  # deleted since
            return BackfillPreview(total=0, by_type={}, left_out=0)
        recall = self._recall(history)
        types = Counter(missing.draft.event_type for missing in recall.missing)
        return BackfillPreview(total=types.total(), by_type=dict(sorted(types.items())), left_out=recall.left_out)

    def start(self, plant_key: str, *, tenant_key: str) -> None:
        """Queue the backfill of one plant.

        Raises:
            NotFoundError: the plant does not exist or belongs to another garden.
            TimelineBackfillRunningError: a run for this plant is queued or running.
            TimelineBackfillUnavailableError: the run could not be queued.
        """
        self._require_own(plant_key, tenant_key)
        token = secrets.token_hex(16)
        try:
            free = self._lock.hold(_plant_lock(plant_key), token, seconds=PLANT_LOCK_SECONDS)
        except RunLockUnavailableError as exc:
            raise TimelineBackfillUnavailableError from exc
        if not free:
            raise TimelineBackfillRunningError
        try:
            self._dispatch_plant(plant_key, tenant_key, token)
        except Exception as exc:
            self._lock.release(_plant_lock(plant_key), token)
            logger.warning("plant_event_backfill_not_queued", error=loggable_error(exc))
            raise TimelineBackfillUnavailableError from exc

    def on_timeline_opened(self, plant_key: str, *, tenant_key: str) -> None:
        """Queue the backfill of a plant that has none yet, once a day; the timeline was read, nothing may fail here."""
        try:
            if self._events.has_complete_timeline(plant_key):
                return
            opened, token = f"opened:{plant_key}", secrets.token_hex(16)
            if not self._lock.hold(opened, token, seconds=OPENED_COOLDOWN_SECONDS):
                return
            try:
                self.start(plant_key, tenant_key=tenant_key)
            except TimelineBackfillUnavailableError:
                self._lock.release(opened, token)  # nothing was queued: the next look asks again
                raise
        except TimelineBackfillRunningError:
            return
        except Exception as exc:  # noqa: BLE001 - the nightly run catches up
            logger.warning("plant_event_backfill_not_queued", error=loggable_error(exc))

    def _history(self, plant_key: str, *, tenant_key: str) -> PlantHistory | None:
        """Everything about a plant of this garden, as fast as somebody waits for it; ``None``: deleted since."""
        self._require_own(plant_key, tenant_key)
        try:
            return self._events.load_history(
                plant_key, tenant_key=tenant_key, since=None, until=monotonic() + MAX_PREVIEW_SECONDS
            )
        except TimeoutError as exc:
            raise TimelineBackfillUnavailableError from exc

    def _recall(self, history: PlantHistory) -> Recall:
        return self._engine.recall(history, origin=EventOrigin.BACKFILL)

    def _require_own(self, plant_key: str, tenant_key: str) -> None:
        require_owned_document(self._plants.get_or_raise, self._plants, plant_key, tenant_key, "PlantInstance")

    # ── In the background ─────────────────────────────────────────────────

    def run_plant(self, plant_key: str, *, tenant_key: str, token: str) -> BackfillResult | None:
        """Bring one plant up to date from all its sources; ``None``: another run has it, or it may not be touched."""
        return self._locked_run(plant_key, tenant_key, token, since=None)

    def reconcile_tenant(self, tenant_key: str, *, after: str | None = None, token: str | None = None) -> int:
        """Bring the plants of one garden up to date, for :data:`MAX_SLICE_SECONDS`; then queue the rest.

        Returns the number of plants visited. ``token`` is that of the run this slice goes on with; a run that finds
        another one at work leaves the garden to it.
        """
        token = token or secrets.token_hex(16)
        name = f"tenant:{tenant_key}"
        if not self._hold(name, token, TENANT_LOCK_SECONDS):
            return 0
        handed_over = False
        try:
            visited, last = self._reconcile_slice(tenant_key, after, token)
            if last is not None:
                self._dispatch_tenant(tenant_key, after=last, token=token)
                handed_over = True
        finally:
            if not handed_over:
                self._lock.release(name, token)
        return visited

    def _reconcile_slice(self, tenant_key: str, after: str | None, token: str) -> tuple[int, str | None]:
        """The number of plants visited, and the last of them if there are more."""
        until = monotonic() + MAX_SLICE_SECONDS
        since = datetime.now(UTC) - RECONCILE_WINDOW
        visited, failed, done = 0, 0, BackfillResult()
        more = True
        while more and monotonic() < until and self._tenant_is_active(tenant_key):
            keys = self._events.list_plant_keys(tenant_key, after=after, limit=_PLANTS_PER_READ)
            more = len(keys) == _PLANTS_PER_READ
            for key in keys:
                if monotonic() >= until:
                    more = True
                    break
                try:
                    done = _sum(done, self._locked_run(key, tenant_key, token, since=since))
                except Exception as exc:  # noqa: BLE001 - one plant must not cost the others their events
                    failed += 1
                    logger.warning("plant_event_reconcile_plant_failed", error=loggable_error(exc))
                visited, after = visited + 1, key
        more = more and self._tenant_is_active(tenant_key)
        self._log(visited, failed, done, finished=not more)
        return visited, after if more else None

    @staticmethod
    def _log(visited: int, failed: int, done: BackfillResult, *, finished: bool) -> None:
        logger.info(
            "plant_event_reconcile_slice",
            plants=visited,
            failed=failed,
            added=done.added,
            corrected=done.corrected,
            withdrawn=done.withdrawn,
            unreadable=done.unreadable,
            finished=finished,
        )

    def _hold(self, name: str, token: str, seconds: int) -> bool:
        """Without the lock store the work goes on: a second run costs time, no second event."""
        try:
            return self._lock.hold(name, token, seconds=seconds)
        except RunLockUnavailableError:
            return True

    def _locked_run(
        self, plant_key: str, tenant_key: str, token: str, *, since: datetime | None
    ) -> BackfillResult | None:
        name = _plant_lock(plant_key)
        if not self._hold(name, token, PLANT_LOCK_SECONDS):
            return None
        try:
            return self._catch_up(plant_key, tenant_key, since) if self._tenant_is_active(tenant_key) else None
        finally:
            self._lock.release(name, token)

    def _catch_up(self, plant_key: str, tenant_key: str, since: datetime | None) -> BackfillResult | None:
        """Read, compare and write until nothing is left to do; ``planted`` comes last, it says the rest is there."""
        until = monotonic() + MAX_PLANT_SECONDS
        total = BackfillResult()
        origin: EventOrigin | None = None
        for attempt in range(_MAX_PASSES):
            history = self._events.load_history(plant_key, tenant_key=tenant_key, since=since, until=until)
            if history is None:
                return total if attempt else None
            if attempt == 0:
                origin = None if history.is_complete else EventOrigin.BACKFILL
            recall = self._open(history, origin)
            if recall.is_settled:
                if recall.unreadable:
                    collections = sorted({collection for collection, _ in recall.unreadable})
                    logger.warning("plant_event_backfill_unreadable", collections=collections)
                return replace(total, unreadable=len(recall.unreadable), completed=True)
            now = datetime.now(UTC)
            written = self._events.write_recall(recall, plant_key, tenant_key=tenant_key, now=now, until=until)
            total = _sum(total, written)
        return total

    def _open(self, history: PlantHistory, origin: EventOrigin | None) -> Recall:
        recall = self._engine.recall(history, origin=origin)
        others = [m for m in recall.missing if not _is_planted(m)]
        if others:
            recall.missing = others
        return recall


def _plant_lock(plant_key: str) -> str:
    return f"plant:{plant_key}"


def _is_planted(missing: RecalledEvent) -> bool:
    return missing.draft.event_type is PlantEventType.PLANTED


def _sum(total: BackfillResult, one: BackfillResult | None) -> BackfillResult:
    if one is None:
        return total
    return BackfillResult(
        added=total.added + one.added,
        corrected=total.corrected + one.corrected,
        withdrawn=total.withdrawn + one.withdrawn,
        unreadable=total.unreadable + one.unreadable,
    )
