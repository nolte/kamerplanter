from abc import abstractmethod
from collections.abc import Sequence
from datetime import datetime

from app.common.types import FeedingEventKey
from app.domain.interfaces.stored_owner import IStoredOwner
from app.domain.models.feeding_event import FeedingEvent


class IFeedingRepository(IStoredOwner):
    # ── CRUD ─────────────────────────────────────────────────────────

    @abstractmethod
    def list_window(
        self,
        *,
        offset: int = 0,
        limit: int = 50,
        tenant_key: str | None = None,
        all_tenants: bool = False,
        after: str | None = None,
    ) -> list[FeedingEvent]:
        """One ``_key``-ordered page of the tenant's rows, without a count (MT-035, #2131)."""
        ...

    @abstractmethod
    def get_all(
        self,
        offset: int = 0,
        limit: int = 50,
        *,
        tenant_key: str | None = None,
    ) -> tuple[list[FeedingEvent], int]: ...

    @abstractmethod
    def get_by_key(self, key: FeedingEventKey) -> FeedingEvent | None: ...

    @abstractmethod
    def get_or_raise(self, key: FeedingEventKey) -> FeedingEvent: ...

    @abstractmethod
    def create(self, event: FeedingEvent) -> FeedingEvent: ...

    @abstractmethod
    def create_many(self, models: Sequence[FeedingEvent]) -> list[FeedingEvent]:
        """Store the events of one tenant with their edges, in one request per collection (#3493)."""

    @abstractmethod
    def update(self, key: FeedingEventKey, event: FeedingEvent) -> FeedingEvent: ...

    @abstractmethod
    def delete(self, key: FeedingEventKey) -> bool: ...

    # ── Queries ──────────────────────────────────────────────────────

    @abstractmethod
    def get_by_plant(
        self,
        plant_key: str,
        offset: int = 0,
        limit: int = 50,
        *,
        tenant_key: str,
    ) -> list[FeedingEvent]:
        """Return a plant's feeding events inside ``tenant_key`` (#927).

        ``tenant_key`` is required and keyword-only: ``plant_key`` alone selects
        across every tenant, and it arrives from the URL.
        """
        ...

    @abstractmethod
    def get_latest_by_plant(self, plant_key: str, *, tenant_key: str) -> FeedingEvent | None: ...

    @abstractmethod
    def get_recent_runoff_events(
        self, plant_key: str, limit: int = 5, *, tenant_key: str, since: datetime | None = None
    ) -> list[FeedingEvent]:
        """Return last N FeedingEvents with non-null runoff_ec, taken after ``since``, ordered by timestamp desc."""
        ...
