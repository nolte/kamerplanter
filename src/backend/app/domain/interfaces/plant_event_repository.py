from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable, Collection, Mapping, Sequence
from datetime import datetime
from typing import Any

from app.common.enums import EventVisibility, PlantEventType
from app.domain.models.plant_event import EventPlan
from app.domain.models.plant_event_backfill import BackfillResult, PlantHistory, Recall
from app.domain.models.plant_identity import IdentityRow
from app.domain.models.plant_timeline import EventRelease, ProfileEvents, TimelineCursor, TimelineFilter, TimelineRow
from app.domain.models.public_projection import YearMoments


class IPlantEventRepository(ABC):
    """The plant event index (REQ-055 §11). Written by ``PlantEventRecorder`` (PS-EVT-015) and by the backfill (F-26);
    a person only chooses who may see an event (:meth:`set_level`).

    An index that does not answer in time or at all raises an :class:`OSError` (``TimeoutError``, ``ConnectionError``).
    """

    @abstractmethod
    def load_sources(self, keys: Mapping[str, Sequence[str]], *, until: float) -> dict[tuple[str, str], dict[str, Any]]:
        """The stored source documents, by collection and key; one that is gone is left out.

        ``until`` (``time.monotonic``) ends the read, as in :meth:`apply`: no statement starts or runs past it.
        """

    @abstractmethod
    def apply(
        self, plan: EventPlan, *, now: datetime, until: float, is_shown: Callable[[IdentityRow], bool]
    ) -> list[tuple[str, Exception]]:
        """Write ``plan`` for the plants its sources name; returns the collection and error of every refused draft.

        ``is_shown`` says whether a profile is seen outside its garden now: only then an own action is meant for it.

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

    # ── What the profile shows (F-44) ─────────────────────────────────────

    @abstractmethod
    def get_event(self, event_key: str, *, plant_key: str, tenant_key: str) -> TimelineRow | None:
        """The event of this plant of this garden; ``None`` also when another plant or garden has it, or its source
        was deleted."""

    @abstractmethod
    def set_level(
        self,
        event_key: str,
        visibility: EventVisibility | None,
        *,
        release: EventRelease | None,
        plant_key: str,
        tenant_key: str,
        now: datetime,
    ) -> bool:
        """Store the level somebody chose, or with ``None`` leave the event to the rules again; no other field of the
        event can be written here (PS-EVT-010). ``False`` as :meth:`get_event` answers ``None``.

        A level above ``internal`` needs a ``release``.

        Raises:
            WriteConflictError: what ``release`` names is no longer so.
        """

    @abstractmethod
    def list_for_profile(
        self,
        plant_key: str,
        *,
        tenant_key: str,
        told_types: Collection[PlantEventType],
        tells_own_actions: bool,
        limit: int,
        attachment_id: str | None = None,
    ) -> ProfileEvents:
        """The latest events a profile might show: released by hand, or recorded as they happened and either of one of
        ``told_types`` or, with ``tells_own_actions``, released by whoever recorded them.

        Whether one is shown is decided by the engines. ``attachment_id``: only events with this photo.
        """

    @abstractmethod
    def get_event_of_photo(self, attachment_id: str, *, plant_key: str, tenant_key: str) -> TimelineRow | None:
        """The event of a photo in the gallery of the plant; ``None`` as :meth:`get_event`, and while it has none."""

    @abstractmethod
    def timezone_of_plant(self, plant_key: str, *, tenant_key: str) -> str:
        """The time zone of the garden the plant stands in, else UTC."""

    @abstractmethod
    def moments_around(
        self, year: int, plant_key: str, *, tenant_key: str, event_types: Collection[PlantEventType]
    ) -> YearMoments:
        """When something of ``event_types`` happened to the plant in ``year`` and a day on either side, hidden events
        left out. Whether a moment is in the year is decided in the time zone of the garden, by the caller."""

    @abstractmethod
    def titles_of_entries(self, keys: Collection[str], *, plant_key: str, tenant_key: str) -> dict[str, str]:
        """The titles of these diary entries of the plant, read there so that a redaction holds here (PS-EVT-014)."""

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
