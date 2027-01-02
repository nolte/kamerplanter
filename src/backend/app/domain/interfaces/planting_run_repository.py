from abc import abstractmethod
from collections.abc import Collection, Sequence
from typing import Any

from app.common.types import PlantID, PlantingRunEntryKey, PlantingRunKey
from app.domain.interfaces.stored_owner import IStoredOwner
from app.domain.models.phase import PhaseHistory
from app.domain.models.planting_run import PlantDraft, PlantingRun, PlantingRunEntry, RunMembership, RunPhaseCounts


class IPlantingRunRepository(IStoredOwner):
    def stored_entry_run(self, key: str) -> str | None:
        """The ``run_key`` stored on a run entry, also of one that no longer satisfies its model."""
        return None

    # ── Run CRUD ──────────────────────────────────────────────────────

    @abstractmethod
    def get_all(
        self,
        offset: int = 0,
        limit: int = 50,
        filters: dict | None = None,
        *,
        tenant_key: str | None = None,
    ) -> tuple[list[PlantingRun], int]: ...

    @abstractmethod
    def get_runs_window(
        self,
        offset: int = 0,
        limit: int = 50,
        filters: dict[str, Any] | None = None,
        *,
        tenant_key: str,
    ) -> list[PlantingRun]:
        """The page of :meth:`get_all` without its count query (MT-035, #2131); one tenant only."""
        ...

    @abstractmethod
    def get_by_key(self, key: PlantingRunKey) -> PlantingRun | None: ...

    @abstractmethod
    def get_or_raise(self, key: PlantingRunKey) -> PlantingRun: ...

    @abstractmethod
    def create(self, run: PlantingRun) -> PlantingRun: ...

    @abstractmethod
    def write_fields(self, key: PlantingRunKey, run: PlantingRun, fields: Collection[str]) -> PlantingRun:
        """Store the named fields of ``run`` and return the stored run.

        There is no write of the whole model: it would take back what somebody else wrote since the run was read
        (REQ-013 §4.3c). The status and the phase are refused here, they need :meth:`write_at_revision`.
        """

    @abstractmethod
    def revision(self, key: PlantingRunKey) -> str:
        """The stored revision of the run, for a checked write; ``NotFoundError`` when there is none."""

    @abstractmethod
    def write_at_revision(
        self,
        key: PlantingRunKey,
        run: PlantingRun,
        fields: Collection[str],
        *,
        revision: str,
        closed: Sequence[PhaseHistory] = (),
        opened: PhaseHistory | None = None,
    ) -> None:
        """Store the named fields of ``run`` together with its history: all of it or nothing.

        ``closed`` are the run's entries that end, ``opened`` the one that begins. Refused with 409 when the run was
        written since ``revision``, with 404 when it is gone.
        """

    @abstractmethod
    def enter_phase(
        self,
        key: PlantingRunKey,
        run: PlantingRun,
        *,
        revision: str,
        closed: Sequence[PhaseHistory] = (),
        opened: PhaseHistory | None = None,
    ) -> None:
        """:meth:`write_at_revision` for the phase of ``run`` and its start alone."""

    @abstractmethod
    def start_with_plants(
        self,
        key: PlantingRunKey,
        run: PlantingRun,
        fields: Collection[str],
        *,
        revision: str,
        plants: Sequence[PlantDraft],
        opened: PhaseHistory | None = None,
    ) -> list[PlantID]:
        """:meth:`write_at_revision` together with the plants the run starts with: all of it or nothing.

        Stores the plants with their history entries, attaches them to the run and marks their slots occupied.
        Refused with 409 when the run was written since ``revision`` or an ``instance_id`` is taken. The keys of the
        plants, in the order of ``plants``.
        """

    @abstractmethod
    def delete(self, key: PlantingRunKey) -> bool: ...

    # ── Entry CRUD ────────────────────────────────────────────────────

    @abstractmethod
    def verify_entry_references(self, entry: PlantingRunEntry) -> None: ...

    @abstractmethod
    def create_entry(self, entry: PlantingRunEntry) -> PlantingRunEntry: ...

    @abstractmethod
    def get_entries(self, run_key: PlantingRunKey) -> list[PlantingRunEntry]: ...

    @abstractmethod
    def get_entry_by_key(self, entry_key: PlantingRunEntryKey) -> PlantingRunEntry | None: ...

    @abstractmethod
    def get_entry_or_raise(self, entry_key: PlantingRunEntryKey) -> PlantingRunEntry: ...

    @abstractmethod
    def update_entry(self, entry_key: PlantingRunEntryKey, entry: PlantingRunEntry) -> PlantingRunEntry: ...

    @abstractmethod
    def delete_entry(self, entry_key: PlantingRunEntryKey) -> bool: ...

    # ── Edge operations ───────────────────────────────────────────────

    @abstractmethod
    def link_run_to_location(self, run_key: PlantingRunKey, location_key: str) -> None: ...

    @abstractmethod
    def link_run_to_substrate(self, run_key: PlantingRunKey, batch_key: str) -> None: ...

    @abstractmethod
    def link_run_to_plant(self, run_key: PlantingRunKey, plant_key: PlantID) -> bool:
        """Attach the plant to the run, again if it had been detached from it; whether the run never had it before."""

    @abstractmethod
    def link_run_to_entry(self, run_key: PlantingRunKey, entry_key: PlantingRunEntryKey) -> None: ...

    @abstractmethod
    def link_entry_to_species(self, entry_key: PlantingRunEntryKey, species_key: str) -> None: ...

    # ── Queries ───────────────────────────────────────────────────────

    @abstractmethod
    def get_membership(self, run_key: PlantingRunKey, *, tenant_key: str) -> RunMembership | None:
        """Status and attached plants of the tenant's run in one read; ``None`` when it is not the tenant's."""

    @abstractmethod
    def get_run_plants(self, run_key: PlantingRunKey, include_detached: bool = False) -> list[dict]: ...

    @abstractmethod
    def detach_plant(self, run_key: PlantingRunKey, plant_key: PlantID, reason: str) -> None: ...

    @abstractmethod
    def get_taken_instance_ids(self, prefixes: Collection[str], *, tenant_key: str) -> set[str]:
        """The ``instance_id``s of the tenant that begin with one of ``prefixes``, removed plants included.

        An id is unique per tenant (#2065), wherever the plant stands. ``generate_plant_ids`` must know all of them:
        one it reissues is refused by the unique index.
        """

    # ── Nutrient plan assignment ───────────────────────────────────────

    @abstractmethod
    def assign_nutrient_plan(self, run_key: PlantingRunKey, plan_key: str, assigned_by: str) -> dict: ...

    @abstractmethod
    def get_run_nutrient_plan_key(self, run_key: PlantingRunKey) -> str | None: ...

    @abstractmethod
    def remove_nutrient_plan(self, run_key: PlantingRunKey) -> bool: ...

    @abstractmethod
    def get_batch_phase_summaries(self, run_keys: list[str]) -> dict[str, RunPhaseCounts]:
        """By run key, the phases of the run's attached, standing plants of its own tenant, in one query."""

    @abstractmethod
    def get_runs_for_plant(self, plant_key: PlantID, *, include_detached: bool) -> list[PlantingRun]:
        """The runs of a plant, newest first; ``include_detached`` adds the ones it was detached from."""

    @abstractmethod
    def get_run_refs_for_plants(self, plant_keys: list[PlantID], *, tenant_key: str) -> dict[str, list[dict[str, str]]]:
        """``plant_key`` → the ``{key, name, status}`` of the runs that hold it, newest run first (#3015).

        One query for a whole page of plants: only attached memberships (``detached_at == null``) and only runs of
        ``tenant_key`` count. A plant without a run is absent from the mapping.
        """
        ...

    @abstractmethod
    def get_runs_at_site(self, site_key: str, *, tenant_key: str) -> list[PlantingRun]: ...

    @abstractmethod
    def get_active_runs_with_schedule(self, *, tenant_key: str | None = None) -> list[dict]:
        """Every active run whose plan has a watering schedule; of one tenant when ``tenant_key`` is given (#3450)."""

    @abstractmethod
    def get_plant_keys_with_active_schedule(self, run_keys: Sequence[str]) -> set[str]: ...
