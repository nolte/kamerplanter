from abc import abstractmethod
from collections.abc import Collection
from typing import Any

from app.common.types import PlantID, SlotKey
from app.domain.interfaces.stored_owner import IStoredOwner
from app.domain.models.plant_instance import PlantInstance


class IPlantInstanceRepository(IStoredOwner):
    @abstractmethod
    def list_window(
        self,
        *,
        offset: int = 0,
        limit: int = 50,
        tenant_key: str | None = None,
        all_tenants: bool = False,
        after: str | None = None,
    ) -> list[PlantInstance]:
        """One ``_key``-ordered page of the tenant's rows, without a count (MT-035, #2131)."""
        ...

    @abstractmethod
    def list_window_at_location(
        self,
        *,
        tenant_key: str,
        location_key: str,
        offset: int = 0,
        limit: int = 50,
        after: str | None = None,
    ) -> list[PlantInstance]:
        """:meth:`list_window` narrowed to the plants whose ``location_key`` is ``location_key`` (#3015)."""
        ...

    @abstractmethod
    def get_all(
        self, offset: int = 0, limit: int = 50, *, tenant_key: str | None = None
    ) -> tuple[list[PlantInstance], int]: ...

    @abstractmethod
    def get_by_key(self, key: PlantID) -> PlantInstance | None: ...

    @abstractmethod
    def get_or_raise(self, key: PlantID) -> PlantInstance: ...

    @abstractmethod
    def get_by_instance_id(self, instance_id: str, *, tenant_key: str) -> PlantInstance | None: ...

    @abstractmethod
    def create(self, plant: PlantInstance) -> PlantInstance: ...

    @abstractmethod
    def verify_references(self, plant: PlantInstance) -> None:
        """Run the owned-reference check :meth:`create` runs, without writing (dry run, #2719)."""
        ...

    @abstractmethod
    def write_fields(self, key: PlantID, plant: PlantInstance, fields: Collection[str]) -> PlantInstance:
        """Store the named fields of ``plant`` and nothing else; what it is as stored.

        A caller that read the plant earlier cannot take back what another request wrote since then. The phase fields
        are refused (``ValueError``): they belong to :meth:`write_phase`.
        """
        ...

    @abstractmethod
    def write_phase(self, key: PlantID, plant: PlantInstance) -> PlantInstance:
        """Store the phase of ``plant``, its start and the count of reversions: the write of a phase change."""
        ...

    @abstractmethod
    def increment_chill_days(self, key: PlantID) -> int | None:
        """Add one vernalisation chill day to a live plant, atomically (#1970).

        Returns the new ``chill_days_accumulated``, or ``None`` when the plant is
        gone or removed. A single server-side increment, so it commutes with any
        concurrent write of another field and with a concurrent run of itself;
        the beat task must not write a whole-plant snapshot back instead.
        """
        ...

    @abstractmethod
    def delete(self, key: PlantID) -> bool: ...

    @abstractmethod
    def get_active_by_slot(self, slot_key: SlotKey, *, tenant_key: str) -> list[PlantInstance]:
        """Return the plants occupying a slot inside ``tenant_key`` (#927)."""
        ...

    @abstractmethod
    def get_history_by_slot(self, slot_key: SlotKey, years: int = 3, *, tenant_key: str) -> list[PlantInstance]:
        """Return a slot's planting history inside ``tenant_key`` (#927)."""
        ...

    @abstractmethod
    def create_descended_from_edge(self, child_key: PlantID, mother_key: PlantID) -> None:
        """Create the REQ-017 lineage edge child (descendant) → mother (ancestor)."""
        ...

    @abstractmethod
    def has_clonal_pup(self, mother_key: PlantID) -> bool:
        """Whether the clonal-pup spawn (REQ-003 D10) already gave ``mother_key`` a linked pup.

        Backs its idempotency guard. Descendants recorded by hand do not count.
        """
        ...

    @abstractmethod
    def resolve_phase_name(self, phase_key: str) -> str:
        """Resolve a GrowthPhase key to its name. Returns empty string if not found."""
        ...

    @abstractmethod
    def list_active_in_phase_definition(self, tenant_key: str, phase_definition_key: str) -> list[dict[str, Any]]:
        """List the tenant's active instances currently in a phase definition (FIX-01 R1/R8).

        Returns enriched dicts (key, instance_id, plant_name, denormalised species /
        location / slot labels, current_phase_key, current_phase_started_at). MUST be
        tenant-scoped (SEC-001): only ``removed_on == null`` instances of ``tenant_key``,
        and no cross-tenant document may be read. Resolving ``current_phase_key`` to the
        definition follows the PhaseSequenceEntry path plus a best-effort legacy
        GrowthPhase name match (A1).
        """
        ...

    @abstractmethod
    def get_survival_stats(self, tenant_key: str) -> dict[str, Any]:
        """Aggregate the tenant's plant instances for survival analytics (REQ-003 G1).

        Returns a raw aggregation dict with ``total``, ``terminated``, ``died``
        counts and ``by_type`` / ``by_cause`` / ``by_phase`` breakdown lists of
        ``{"value": ..., "count": int}``. Phase names are resolved by the service
        layer. MUST be tenant-scoped — no cross-tenant document may be counted.
        """
        ...
