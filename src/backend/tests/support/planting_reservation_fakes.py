"""In-memory doubles of the slot-reservation collaborators (REQ-053 WP 3.2).

``FakeReservationRepo`` keeps the reservations and the plants of a small world and applies the write sets the
way ``ArangoPlantingReservationRepository`` does: the reservation write runs the service's ``verify`` against
itself first (the re-check inside the transaction), a layout write inserts the slots into the shared
:class:`FakePlanRepo`. It records what it was handed so a test can assert what the service decided.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime
from types import SimpleNamespace

from app.common.enums import PlantingRunStatus
from app.common.exceptions import DuplicateError, NotFoundError, WriteConflictError
from app.domain.engines.planting_run_engine import PlantingRunEngine
from app.domain.engines.slot_reservation_engine import (
    LIVE_RUN_STATUSES,
    ActivePlant,
    Reservation,
    intersects_year,
)
from app.domain.interfaces.planting_reservation_repository import IPlantingReservationRepository
from app.domain.models.planting_reservation import (
    ClearBedOutcome,
    ClearBedWrite,
    MixedRunsOutcome,
    MixedRunsWrite,
    PlantingRow,
    QuickPlantOutcome,
    QuickPlantWrite,
    ReservationReads,
    ReservationWrite,
    RunSlotsWrite,
    SlotThinningOutcome,
    SlotThinningWrite,
)
from app.domain.models.planting_run import PlantingRun, PlantingRunEntry
from app.domain.services.care_event_service import CareEventService
from app.domain.services.planting_reservation_service import PlantingReservationService
from app.domain.services.planting_run_service import PlantingRunService
from tests.support.care_event_fakes import (
    FakeAttachmentRepo,
    FakeAttachmentService,
    FakeCareEventRepo,
    FakeFertilizers,
    FakeMemberships,
)
from tests.support.garden_plan_fakes import (
    OTHER_TENANT,
    FakePlanRepo,
    FakeSites,
    make_location,
    make_site,
    rect,
)


class FakeRuns:
    """The two run reads ``PlantingReservationService`` needs; a run of any tenant, the service decides."""

    def __init__(self, *runs: PlantingRun) -> None:
        self.runs = {run.key: run for run in runs}
        self.entries: dict[str, PlantingRunEntry] = {}

    def get_or_raise(self, key):
        run = self.runs.get(key)
        if run is None:
            raise NotFoundError("PlantingRun", key)
        return run

    def get_entry_or_raise(self, key):
        entry = self.entries.get(key)
        if entry is None:
            raise NotFoundError("PlantingRunEntry", key)
        return entry


class FakeReservationRepo(IPlantingReservationRepository):
    def __init__(self, plan: FakePlanRepo, runs: FakeRuns | None = None) -> None:
        self._plan = plan
        self._runs = runs
        self.reservations: list[Reservation] = []
        self.plants: list[ActivePlant] = []
        self.rows: list[PlantingRow] = []
        self.layout_writes: list[RunSlotsWrite] = []
        self.reservation_writes: list[ReservationWrite] = []
        self.released: list[tuple[str, str]] = []
        self.dropped: list[tuple[str, bool]] = []
        self.clear_writes: list[ClearBedWrite] = []
        self.quick_writes: list[QuickPlantWrite] = []
        self.mixed_writes: list[MixedRunsWrite] = []
        self.sowings: list[tuple[str, str]] = []
        self.thinning_writes: list[SlotThinningWrite] = []
        #: Where ``create_mixed_runs`` stores the runs it was handed (the world's run double), if wired.
        self.run_sink = None
        self.clear_outcome = ClearBedOutcome(
            plants_removed=0, runs_completed=0, slots_archived=0, slots_released=0, care_event_key="ce_1"
        )
        self._next = 500

    # reads ---------------------------------------------------------------
    def reservations_for(self, slot_keys, *, tenant_key):
        return [r for r in self.reservations if r.slot_key in slot_keys and r.run_status in LIVE_RUN_STATUSES]

    def active_plants_in(self, slot_keys, *, tenant_key):
        return [p for p in self.plants if p.slot_key in slot_keys]

    def reservations_of_run(self, run_key, *, tenant_key):
        return sorted((r for r in self.reservations if r.run_key == run_key), key=lambda r: (r.entry_key, r.sequence))

    def list_plantings(self, location_key, *, tenant_key, state, year):
        rows = [r for r in self.rows if state is None or r.state == state]
        if year is not None:
            rows = [
                r
                for r in rows
                if intersects_year(r.planted_on or r.planned_from, r.removed_on or r.planned_until, year)
            ]
        return rows

    # writes --------------------------------------------------------------
    def place_run_layout(self, write: RunSlotsWrite) -> list[str]:
        self.layout_writes.append(write)
        taken = {s.slot_id for s in self._plan.slots if s.location_key == write.location_key}
        keys: list[str] = []
        for item in write.slots:
            if item.slot.slot_id in taken:
                raise DuplicateError("Slot", "slot_id", item.slot.slot_id)
            self._next += 1
            key = f"slot_{self._next}"
            keys.append(key)
            self._plan.slots.append(item.slot.model_copy(update={"key": key, "location_key": write.location_key}))
            self.reservations.append(
                Reservation(
                    slot_key=key,
                    run_key=write.run_key,
                    entry_key=item.entry_key,
                    planned_species_key=item.planned_species_key,
                    sequence=item.sequence,
                    planned_from=write.planned_from,
                    planned_until=write.planned_until,
                )
            )
        return keys

    def set_reservation(self, write: ReservationWrite, verify: Callable[[ReservationReads], None]) -> None:
        verify(self)
        self.reservation_writes.append(write)
        self.reservations = [
            r for r in self.reservations if not (r.run_key == write.run_key and r.entry_key == write.entry_key)
        ]
        for sequence, slot_key in enumerate(write.ordered_slot_keys, start=1):
            self.reservations.append(
                Reservation(
                    slot_key=slot_key,
                    run_key=write.run_key,
                    entry_key=write.entry_key,
                    planned_species_key=write.planned_species_key,
                    sequence=sequence,
                    planned_from=write.planned_from,
                    planned_until=write.planned_until,
                )
            )

    def release_reservation(self, run_key, slot_key):
        before = len(self.reservations)
        self.reservations = [r for r in self.reservations if not (r.run_key == run_key and r.slot_key == slot_key)]
        self.released.append((run_key, slot_key))
        return len(self.reservations) < before

    def drop_run_reservations(self, run_key, *, remove_layout_slots):
        self.dropped.append((run_key, remove_layout_slots))
        before = len(self.reservations)
        self.reservations = [r for r in self.reservations if r.run_key != run_key]
        return before - len(self.reservations)

    def clear_bed(self, write: ClearBedWrite) -> ClearBedOutcome:
        self.clear_writes.append(write)
        self._plan.care_events.append(write.event)
        return self.clear_outcome

    def create_mixed_runs(self, write: MixedRunsWrite) -> MixedRunsOutcome:
        self.mixed_writes.append(write)
        run_keys: list[str] = []
        slot_keys: list[str] = []
        for item in write.runs:
            self._next += 1
            run_key = f"run_{self._next}"
            run_keys.append(run_key)
            if self.run_sink is not None:
                self.run_sink.runs[run_key] = item.run.model_copy(update={"key": run_key})
                self.run_sink.entries[f"entry_{self._next}"] = item.entry.model_copy(
                    update={"key": f"entry_{self._next}", "run_key": run_key}
                )
            for reserved in item.slots:
                self._next += 1
                key = f"slot_{self._next}"
                slot_keys.append(key)
                self._plan.slots.append(
                    reserved.slot.model_copy(update={"key": key, "location_key": write.location_key})
                )
                self.reservations.append(
                    Reservation(
                        slot_key=key,
                        run_key=run_key,
                        entry_key=f"entry_{self._next}",
                        planned_species_key=item.entry.species_key,
                        sequence=reserved.sequence,
                        planned_from=item.planned_from,
                        planned_until=item.planned_until,
                    )
                )
        return MixedRunsOutcome(run_keys=run_keys, created_slot_keys=slot_keys)

    def quick_plant(self, write: QuickPlantWrite) -> QuickPlantOutcome:
        self.quick_writes.append(write)
        slot_keys = []
        for _slot in write.slots:
            self._next += 1
            slot_keys.append(f"slot_{self._next}")
        self._next += 1
        return QuickPlantOutcome(
            run_key=f"run_{self._next}",
            entry_key=f"entry_{self._next}",
            created_slot_keys=slot_keys,
            plant_keys=[f"pi_{self._next}_{i}" for i in range(len(write.plants))],
            created_at=datetime.now(UTC),
        )

    def mark_slot_sown(self, location_key, slot_key, *, sown_at, tenant_key) -> bool:
        if any(p.slot_key == slot_key for p in self.plants):
            return False
        for index, slot in enumerate(self._plan.slots):
            if slot.key == slot_key and slot.location_key == location_key and slot.archived_at is None:
                self._plan.slots[index] = slot.model_copy(update={"sown_at": sown_at})
                self.sowings.append((slot_key, sown_at.isoformat()))
                return True
        return False

    def thin_sown_slot(self, write: SlotThinningWrite) -> SlotThinningOutcome:
        """Apply the write as the Arango transaction does: the slot loses ``sown_at``, the plants stand in it."""
        if not any(
            r.slot_key == write.slot_key and r.run_key == write.run_key and r.entry_key == write.entry_key
            for r in self.reservations
        ):
            raise WriteConflictError("run_planned_at", "the reservation of the slot was released concurrently")
        self.thinning_writes.append(write)
        self._plan.care_events.append(write.event)
        started = False
        if self.run_sink is not None and write.run_key in self.run_sink.runs:
            run = self.run_sink.runs[write.run_key]
            started = run.status == "planned"
            if started:
                self.run_sink.runs[write.run_key] = run.model_copy(update={"status": PlantingRunStatus.ACTIVE})
        keys: list[str] = []
        if write.stand_quantity is not None:
            # A zone stand (#2862): ``sown_at`` stays, ``thinned_at`` is the thinning day, the slot is occupied.
            for index, slot in enumerate(self._plan.slots):
                if slot.key == write.slot_key:
                    self._plan.slots[index] = slot.model_copy(
                        update={"thinned_at": write.thinned_on, "currently_occupied": True}
                    )
            self.plants.append(
                ActivePlant(slot_key=write.slot_key, plant_key="", run_key=None, expected_end=None, stand=True)
            )
            return SlotThinningOutcome(
                plant_keys=[],
                instance_ids=[],
                care_event_key="ce_thin",
                run_started=started,
                stand_quantity=write.stand_quantity,
            )
        for index, slot in enumerate(self._plan.slots):
            if slot.key == write.slot_key:
                self._plan.slots[index] = slot.model_copy(update={"sown_at": None, "currently_occupied": True})
        for _item in write.plants:
            self._next += 1
            key = f"pi_{self._next}"
            keys.append(key)
            self.plants.append(
                ActivePlant(slot_key=write.slot_key, plant_key=key, run_key=write.run_key, expected_end=None)
            )
        return SlotThinningOutcome(
            plant_keys=keys,
            instance_ids=[item.plant.instance_id for item in write.plants],
            care_event_key="ce_thin",
            run_started=started,
        )


def with_status(reservation: Reservation, status: str) -> Reservation:
    return replace(reservation, run_status=status)


class FakeRunRepo:
    """The run repository calls the flow makes, over dicts."""

    def __init__(self) -> None:
        self.runs: dict[str, PlantingRun] = {}
        self.entries: dict[str, PlantingRunEntry] = {}
        self.plant_links: list[tuple[str, str]] = []
        #: Where ``start_with_plants`` stores its plants and what it tells of their slots.
        self.plant_sink = FakePlants()
        self.slot_sink = lambda slot_key, occupied: None
        self.deleted: list[str] = []
        #: ``{cultivar key: owning tenant}`` (``""`` = global). ``None`` leaves the owned-reference check unmodelled,
        #: as every caller had it before #3274; a catalogue makes :meth:`verify_entry_references` apply the real rule.
        self.cultivar_owners: dict[str, str] | None = None
        #: Every entry :meth:`verify_entry_references` was asked about, in call order.
        self.verified_entries: list[PlantingRunEntry] = []
        self._next = 0

    def verify_entry_references(self, entry) -> None:
        """The rule of ``BaseArangoRepository._verify_owned_references`` for the entry's ``cultivar_key``.

        Checked against the **entry's own** ``tenant_key``, a tenantless entry skipped, a missing or foreign cultivar
        refused with ``NotFoundError`` - exactly what the repository does, so a caller that forgets to stamp its
        tenant on a legacy entry is not verified here either.
        """
        self.verified_entries.append(entry)
        if self.cultivar_owners is None or not entry.cultivar_key or not entry.tenant_key:
            return
        owner = self.cultivar_owners.get(entry.cultivar_key)
        if owner is None or owner not in ("", entry.tenant_key):
            raise NotFoundError("Cultivar", entry.cultivar_key)

    def create(self, run: PlantingRun) -> PlantingRun:
        self._next += 1
        stored = run.model_copy(update={"key": f"run_{self._next}"})
        self.runs[stored.key] = stored
        return stored

    def create_entry(self, entry: PlantingRunEntry) -> PlantingRunEntry:
        self._next += 1
        stored = entry.model_copy(update={"key": f"entry_{self._next}"})
        self.entries[stored.key] = stored
        return stored

    def get_by_key(self, key):
        return self.runs.get(key)

    def get_or_raise(self, key):
        if key not in self.runs:
            raise NotFoundError("PlantingRun", key)
        return self.runs[key]

    def get_entries(self, run_key):
        return [e for e in self.entries.values() if e.run_key == run_key]

    def get_runs_window(self, offset=0, limit=50, filters=None, *, tenant_key):
        """The tenant's runs whose fields equal ``filters``, in key order (the repository's window)."""
        matching = [
            run
            for key, run in sorted(self.runs.items())
            if run.tenant_key == tenant_key
            and all(str(getattr(run, field)) == str(value) for field, value in (filters or {}).items())
        ]
        return matching[offset : offset + limit]

    def get_entry_or_raise(self, key):
        if key not in self.entries:
            raise NotFoundError("PlantingRunEntry", key)
        return self.entries[key]

    def write_fields(self, key, run, fields):
        self.runs[key] = self.runs[key].model_copy(update={name: getattr(run, name) for name in fields})
        return self.runs[key]

    def revision(self, key) -> str:
        return "1"

    def write_at_revision(self, key, run, fields, *, revision, closed=(), opened=None) -> None:
        self.write_fields(key, run, fields)

    def delete(self, key) -> bool:
        self.deleted.append(key)
        self.runs.pop(key, None)
        return True

    def get_taken_instance_ids(self, prefixes, *, tenant_key):
        return set()

    def start_with_plants(self, key, run, fields, *, revision, plants, opened=None):
        self.write_fields(key, run, fields)
        stored = [self.plant_sink.create(draft.plant) for draft in plants]
        self.plant_links += [(key, plant.key) for plant in stored]
        for slot_key in dict.fromkeys(plant.slot_key for plant in stored if plant.slot_key):
            self.slot_sink(slot_key, True)
        return [plant.key for plant in stored]

    def link_run_to_plant(self, run_key, plant_key) -> None:
        self.plant_links.append((run_key, plant_key))

    def get_run_plants(self, run_key, include_detached=False):
        """The plants ``create_plants`` linked to the run (``run_contains``), as they are stored."""
        linked = [plant_key for linked_run, plant_key in self.plant_links if linked_run == run_key]
        stored = {plant_key: self.plant_sink.get_by_key(plant_key) for plant_key in linked}
        return [
            plant.model_dump(by_alias=True, mode="json") if plant is not None else {"_key": plant_key}
            for plant_key, plant in stored.items()
        ]


class FakePlants:
    def __init__(self) -> None:
        self.created: list = []

    def create(self, plant):
        stored = plant.model_copy(update={"key": plant.instance_id})
        self.created.append(stored)
        return stored

    def get_by_key(self, key):
        return next((p for p in self.created if p.key == key), None)

    def write_fields(self, key, plant, fields):
        return plant


def build_world() -> SimpleNamespace:
    """The world of the slot-flow tests: a site with beds, the in-memory repositories and the real services."""
    sites = FakeSites(make_site(), make_site(tenant=OTHER_TENANT).model_copy(update={"key": "site_foreign"}))
    plan = FakePlanRepo(sites)
    plan.locations["bed"] = make_location("bed", name="Bed 3", geometry=rect(0, 0, 4, 2))
    plan.locations["bed_nogeo"] = make_location("bed_nogeo", name="Pot row")
    plan.locations["loc_foreign"] = make_location("loc_foreign", name="Foreign").model_copy(
        update={"site_key": "site_foreign"}
    )
    runs = FakeRunRepo()
    reservation_repo = FakeReservationRepo(plan, FakeRuns())
    reservation_repo.run_sink = runs
    care_repo = FakeCareEventRepo()
    care = CareEventService(
        care_repo, sites, FakeMemberships(), FakeFertilizers(), FakeAttachmentRepo(), FakeAttachmentService()
    )
    reservations = PlantingReservationService(reservation_repo, runs, sites, plan, care)
    plants = runs.plant_sink
    species = {
        "sp_tomato": SimpleNamespace(scientific_name="Solanum lycopersicum", green_manure_suitable=False),
        "sp_phacelia": SimpleNamespace(scientific_name="Phacelia tanacetifolia", green_manure_suitable=True),
    }

    def resolver(key, *, tenant_key):
        if key not in species:
            raise NotFoundError("Species", key)
        return species[key]

    service = PlantingRunService(
        runs,
        plants,
        PlantingRunEngine(),
        site_repo=sites,
        species_resolver=resolver,
        reservations=reservations,
        reservation_repo=reservation_repo,
    )
    # create_plants marks slots occupied through the site repository - the flag alone (#2727); keep what it was
    # told, and refuse a whole-slot write: it would revert a PATCH /slots that landed after the service's read
    updates: list = []
    sites.set_slot_occupied = lambda key, occupied: updates.append((key, occupied))
    runs.slot_sink = sites.set_slot_occupied

    def _whole_slot_write(key, slot, **_options):
        raise AssertionError(f"whole-slot write of {key!r}: an occupation writes only the flag (#2727)")

    sites.update_slot = _whole_slot_write
    return SimpleNamespace(
        service=service,
        runs=runs,
        plan=plan,
        sites=sites,
        repo=reservation_repo,
        plants=plants,
        slot_updates=updates,
        reservations=reservations,
        care_repo=care_repo,
        #: The species the resolver answers, by key (a test sets e.g. ``recommended_container_volume_l`` on one).
        species=species,
    )
