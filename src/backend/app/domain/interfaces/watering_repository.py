from abc import abstractmethod
from collections.abc import Collection, Sequence
from datetime import date

from app.common.enums import ApplicationMethod
from app.common.types import LocationKey, PlantInstanceKey, WateringEventKey
from app.domain.interfaces.stored_owner import IStoredOwner
from app.domain.models.watering_event import WateringEvent


class IWateringRepository(IStoredOwner):
    """Watering-event data access.

    Every query below that is entered through a *caller-supplied* key — a plant,
    a location, a run — takes a **required, keyword-only** ``tenant_key`` (#927).
    The parameter has no default so that a tenant-blind read cannot be written by
    accident; the implementation additionally rejects the empty-string sentinel.
    """

    # ── Create & Read ──────────────────────────────────────────────────

    @abstractmethod
    def create(self, event: WateringEvent) -> WateringEvent: ...

    @abstractmethod
    def get_by_key(self, key: WateringEventKey) -> WateringEvent | None: ...

    @abstractmethod
    def get_or_raise(self, key: WateringEventKey) -> WateringEvent: ...

    @abstractmethod
    def get_all(
        self,
        offset: int = 0,
        limit: int = 50,
        *,
        tenant_key: str | None = None,
    ) -> tuple[list[WateringEvent], int]: ...

    @abstractmethod
    def list_window(
        self,
        *,
        offset: int = 0,
        limit: int = 50,
        tenant_key: str | None = None,
        all_tenants: bool = False,
        after: str | None = None,
    ) -> list[WateringEvent]:
        """One ``_key``-ordered page of the tenant's rows, without a count (MT-035, #2131)."""
        ...

    # ── Queries ────────────────────────────────────────────────────────

    @abstractmethod
    def get_by_plant(
        self,
        plant_key: PlantInstanceKey,
        offset: int = 0,
        limit: int = 50,
        *,
        tenant_key: str,
    ) -> list[WateringEvent]: ...

    @abstractmethod
    def get_by_location(
        self,
        location_key: LocationKey,
        offset: int = 0,
        limit: int = 50,
        *,
        tenant_key: str,
    ) -> list[WateringEvent]: ...

    @abstractmethod
    def get_stats_by_location(self, location_key: LocationKey, *, tenant_key: str) -> dict: ...

    @abstractmethod
    def get_last_watering_date_for_run(
        self,
        run_key: str,
        *,
        tenant_key: str,
        channel_id: str | None = None,
        methods: Sequence[ApplicationMethod] | None = None,
        since: date | None = None,
        leaving_out: Collection[str] = (),
    ) -> date | None:
        """The last day at least half of the run's plants were watered, from watering events and logs (#3450).

        A run follows most of its plants here as elsewhere: a single plant watered by hand does not postpone the
        others. With ``channel_id`` a record counts that names this channel or none; ``methods`` limits the kind of
        application; ``since`` is the first day that is read; the plants in ``leaving_out`` do not count. Without
        them every record counts, except a supplemental watering, which comes on top of the plan (REQ-014).
        """
