"""After-commit notice of a write to a collection the plant event index is derived from (REQ-055 PS-EVT-015, F-25).

The data access layer reports every create, edit and delete of a source collection here; the listener bound to the
database handle (:class:`~app.domain.services.plant_event_recorder.PlantEventRecorder`) turns them into plant events.
The report comes from the shared write methods (``BaseArangoRepository``, ``TransactionCollection``), so a repository
cannot forget it; a write past them (AQL, a raw driver call) reports itself, which
``tests/unit/guards/test_plant_event_sources_are_recorded.py`` checks.

A handle without a listener reports nothing and costs one dictionary lookup.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from enum import StrEnum
from typing import Any
from weakref import WeakKeyDictionary

import structlog

from app.common.log_privacy import loggable_error

logger = structlog.get_logger(__name__)

#: The collections an event can come from (REQ-055 §11.2).
SOURCE_COLLECTIONS: frozenset[str] = frozenset(
    {
        "attachments",
        "care_confirmations",
        "care_events",
        "feeding_events",
        "harvest_batches",
        "inspections",
        "pest_detections",
        "phase_histories",
        "plant_diagnosis_requests",
        "plant_diary_entries",
        "plant_instances",
        "propagation_events",
        "treatment_applications",
        "watering_events",
        "watering_logs",
    }
)


class SourceAction(StrEnum):
    CREATED = "created"
    EDITED = "edited"
    DELETED = "deleted"


@dataclass(frozen=True)
class SourceChange:
    """One committed write. ``document`` is the stored form after it, ``previous`` the one before, where at hand."""

    collection: str
    key: str
    action: SourceAction
    document: Mapping[str, Any] | None = None
    previous: Mapping[str, Any] | None = None


type SourceListener = Callable[[Sequence[SourceChange]], None]

_listeners: WeakKeyDictionary[Any, SourceListener] = WeakKeyDictionary()


@dataclass
class _Batch:
    listener: SourceListener | None
    changes: list[SourceChange]


_batch: ContextVar[_Batch | None] = ContextVar("source_change_batch", default=None)
_suspended: ContextVar[bool] = ContextVar("source_changes_suspended", default=False)


def bind_source_listener(db: Any, listener: SourceListener) -> None:
    """Report the writes made through ``db`` to ``listener``."""
    _listeners[db] = listener


def is_reported(db: Any, collection: str) -> bool:
    """Whether a write to ``collection`` through ``db`` reaches a listener."""
    if collection not in SOURCE_COLLECTIONS or _suspended.get():
        return False
    try:
        return db in _listeners
    except TypeError:  # a handle that cannot be weakly referenced has no listener
        return False


def _deliver(listener: SourceListener, changes: Sequence[SourceChange]) -> None:
    """The writes are committed: whatever the listener raises must not reach the code that made them."""
    try:
        listener(changes)
    except Exception as exc:  # noqa: BLE001 - see the docstring
        logger.warning("source_change_listener_failed", changes=len(changes), error=loggable_error(exc))


def publish(db: Any, changes: Sequence[SourceChange]) -> None:
    """Hand committed ``changes`` to the listener of ``db``, or keep them for the end of the open batch."""
    reported = [change for change in changes if is_reported(db, change.collection)]
    if not reported:
        return
    listener = _listeners[db]
    batch = _batch.get()
    if batch is None:
        _deliver(listener, reported)
        return
    batch.listener = listener
    batch.changes.extend(reported)


@contextmanager
def source_change_batch() -> Iterator[None]:
    """Report the writes of one business action together, once, when it ends.

    For an action that writes one document per plant, and for one whose documents explain each other (the
    confirmation of a watering names the watering log). The writes are committed one by one, so they are reported
    even when a later step fails.
    """
    if _batch.get() is not None:
        yield
        return
    batch = _Batch(listener=None, changes=[])
    token = _batch.set(batch)
    try:
        yield
    finally:
        _batch.reset(token)
        if batch.listener is not None:
            _deliver(batch.listener, batch.changes)


@contextmanager
def source_changes_suspended() -> Iterator[None]:
    """Report nothing: a migration rewrites the form of a source, nothing happens to a plant."""
    token = _suspended.set(True)
    try:
        yield
    finally:
        _suspended.reset(token)
