"""#3433 on a real ArangoDB: the readers that knew only ``growth_phases`` find a plant driven by a phase sequence.

One full seed run gives the species, their old growth phases, their sequences and the species' own durations. Every
plant below stands on a phase-sequence entry, as the application creates it, so ``growth_phases/<current_phase_key>``
does not exist.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from app.common import dependencies
from app.common.datetimes import today_utc
from app.common.enums import CalendarEventCategory
from app.data_access.arango import collections as col
from app.data_access.arango.calendar_source_repository import ArangoCalendarSourceRepository
from app.data_access.arango.feeding_repository import ArangoFeedingRepository
from app.data_access.arango.phase_sequence_repository import ArangoPhaseSequenceRepository
from app.data_access.arango.plant_instance_repository import ArangoPlantInstanceRepository
from app.data_access.arango.task_repository import ArangoTaskRepository
from app.domain.engines.calendar_aggregation_engine import CalendarAggregationEngine
from app.domain.models.calendar import CalendarEventsQuery
from app.domain.models.nutrient_plan import NutrientPlanPhaseEntry
from app.domain.models.planting_run import PlantingRun
from app.domain.models.tank import Tank
from app.domain.models.tenant import Tenant
from app.domain.services.calendar_service import CalendarService
from app.migrations.seeds.registry import run_seeds
from app.tasks.tank_maintenance_tasks import check_runoff_trends
from tests.support.arango_integration import run_database_name
from tests.support.seed_boot import bind_database, create_database

pytestmark = [
    pytest.mark.usefixtures("arango_db"),
    pytest.mark.allow_db_connection("the phases are joined in AQL on a real server"),
]

TENANT, OTHER = "ten_a", "ten_b"

#: Days from planting to harvest: what the detail page added up from the old growth phases, and what the sequence says.
#: ``None``: the old phases gave no date at all. The numbers of #3433.
BEFORE_AND_AFTER = {
    "Eruca vesicaria": (126, 28),
    "Brassica oleracea var. gongylodes": (126, 49),
    "Brassica oleracea var. capitata": (126, 105),
    "Raphanus sativus": (33, 28),
    "Spinacia oleracea": (107, 35),
    "Allium cepa": (271, 120),
    "Coriandrum sativum": (None, 51),
    "Foeniculum vulgare": (None, 84),
}
_WRITTEN = (
    col.PLANT_INSTANCES,
    col.PHASE_HISTORIES,
    col.CARE_PROFILES,
    col.FEEDING_EVENTS,
    col.TASKS,
    col.TANKS,
    col.PLANTING_RUNS,
)


@pytest.fixture(scope="module")
def _database() -> Iterator[Any]:
    name = run_database_name("sequence_phase_readers")
    system, database = create_database(name)
    patch = pytest.MonkeyPatch()
    try:
        bind_database(patch, database)
        run_seeds(database)
        yield database
    finally:
        patch.undo()
        system.delete_database(name)


@pytest.fixture
def db(_database: Any, monkeypatch: pytest.MonkeyPatch) -> Any:
    bind_database(monkeypatch, _database)
    for name in _WRITTEN:
        _database.collection(name).truncate()
    for tenant in (TENANT, OTHER):
        # Built from the model, so the stored document is one the repository can read back.
        document = Tenant(_key=tenant, name=tenant, slug=tenant, owner_user_key="owner")
        _database.collection(col.TENANTS).insert(
            document.model_dump(mode="json", by_alias=True, exclude_none=True), overwrite=True
        )
    return _database


def _species_key(db: Any, name: str) -> str:
    query = "FOR s IN species FILTER s.scientific_name == @n RETURN s._key"
    return next(iter(db.aql.execute(query, bind_vars={"n": name})))


def _entry_key(db: Any, species_key: str, phase: str) -> str:
    repo = ArangoPhaseSequenceRepository(db)
    sequence = repo.get_sequence_by_species(species_key)
    definition = repo.get_definition_by_name(phase)
    assert sequence is not None and definition is not None
    entries = repo.get_entries_for_sequence(sequence.key or "")
    return next(e.key or "" for e in entries if e.phase_definition_key == definition.key)


def _stand(db: Any, plant: str, species: str, phase: str, *, days: int = 0, tenant: str = TENANT) -> str:
    """A plant that entered ``phase`` ``days`` days ago, with its open history entry and a care profile."""
    species_key = _species_key(db, species)
    entry = _entry_key(db, species_key, phase)
    assert not db.collection(col.GROWTH_PHASES).has(entry)
    since = datetime.now(UTC) - timedelta(days=days)
    db.collection(col.PLANT_INSTANCES).insert(
        {
            "_key": plant,
            "tenant_key": tenant,
            "instance_id": plant,
            "species_key": species_key,
            "planted_on": since.date().isoformat(),
            "removed_on": None,
            "current_phase_key": entry,
            "current_phase_started_at": since.isoformat(),
        }
    )
    db.collection(col.PHASE_HISTORIES).insert(
        {
            "plant_instance_key": plant,
            "phase_key": entry,
            "phase_name": phase,
            "entered_at": since.isoformat(),
            "exited_at": None,
        }
    )
    db.collection(col.CARE_PROFILES).insert(
        {"plant_key": plant, "watering_interval_days": 11, "winter_watering_multiplier": 1.0}
    )
    return entry


def _sum_of_the_old_phases(db: Any, species: str) -> int | None:
    phases = list(
        db.aql.execute(
            """
            FOR s IN species FILTER s.scientific_name == @n
              FOR lifecycle IN 1..1 OUTBOUND s has_lifecycle
                FOR phase IN 1..1 OUTBOUND lifecycle consists_of
                  RETURN {days: phase.typical_duration_days, harvest: phase.allows_harvest}
            """,
            bind_vars={"n": species},
        )
    )
    return sum(p["days"] for p in phases) if any(p["harvest"] for p in phases) else None


@pytest.mark.parametrize(("species", "numbers"), BEFORE_AND_AFTER.items(), ids=list(BEFORE_AND_AFTER))
def test_the_expected_harvest_of_the_seeded_species(db: Any, species: str, numbers: tuple[int | None, int]) -> None:
    before, after = numbers
    assert _sum_of_the_old_phases(db, species) == before
    _stand(db, "p1", species, "germination")
    current = dependencies.get_phase_service().get_current_phase("p1")
    assert (current["expected_harvest_date"], current["is_harvest_open"]) == (
        today_utc() + timedelta(days=after),
        False,
    )


def test_the_calendar_shows_the_sequences_phases_with_the_species_own_days(db: Any) -> None:
    _stand(db, "p1", "Eruca vesicaria", "vegetative", days=4)
    _stand(db, "p2", "Raphanus sativus", "vegetative", tenant=OTHER)
    today = today_utc()
    events = CalendarService(None, CalendarAggregationEngine(), ArangoCalendarSourceRepository(db)).get_events(  # type: ignore[arg-type]
        CalendarEventsQuery(start_date=today, end_date=today + timedelta(days=20), tenant_key=TENANT)
    )
    bars = {
        e.metadata["phase_name"]: (e.metadata["status"], (e.start.date() - today).days, (e.end.date() - today).days)
        for e in events
        if e.category == CalendarEventCategory.PHASE_TRANSITION and e.start and e.end
    }
    assert bars == {"vegetative": ("current", -4, 10), "ripening": ("projected", 10, 40)}
    assert {e.plant_key for e in events} == {"p1"}


def test_the_watering_preview_carries_the_sequences_intervals(db: Any) -> None:
    _stand(db, "p1", "Eruca vesicaria", "vegetative")
    (row,) = ArangoCalendarSourceRepository(db).list_watering_forecast_rows(tenant_key=TENANT)
    definition = ArangoPhaseSequenceRepository(db).get_definition_by_name("vegetative")
    assert definition is not None
    vegetative = next(p for p in row["growth_phases"] if p["name"] == "vegetative")
    assert row["current_phase"] == "vegetative"
    assert (vegetative["typical_duration_days"], vegetative["watering_interval_days"]) == (
        14,
        definition.watering_interval_days,
    )


def test_the_watering_preview_carries_what_the_species_own_phases_say(db: Any) -> None:
    """#3465 — the fact sheet's 17 days, not the 5 of the shared phase, on every previewed day."""
    _stand(db, "p1", "Zamioculcas zamiifolia", "active_growth")
    repo = ArangoCalendarSourceRepository(db)
    (row,) = repo.list_watering_forecast_rows(tenant_key=TENANT)
    active_growth = next(p for p in row["growth_phases"] if p["name"] == "active_growth")
    assert (active_growth["watering_interval_days"], active_growth["is_species_phase"]) == (5, False)
    assert {p["name"]: p["watering_interval_days"] for p in row["species_phases"]} == {"vegetative": 17, "dormancy": 35}

    today = today_utc()
    events = CalendarService(None, CalendarAggregationEngine(), repo).get_events(  # type: ignore[arg-type]
        CalendarEventsQuery(start_date=today, end_date=today + timedelta(days=40), tenant_key=TENANT)
    )
    stated = {e.metadata["interval_days"] for e in events if e.category == CalendarEventCategory.WATERING_FORECAST}
    assert stated == {17}


def test_a_phase_defined_for_one_species_is_told_from_a_shared_one(db: Any) -> None:
    _stand(db, "p1", "Zamioculcas zamiifolia", "active_growth")
    species = _species_key(db, "Zamioculcas zamiifolia")
    sequence = ArangoPhaseSequenceRepository(db).get_sequence_by_species(species)
    definition = ArangoPhaseSequenceRepository(db).get_definition_by_name("active_growth")
    assert sequence is not None and definition is not None
    before = [
        (col.PHASE_SEQUENCES, {"_key": sequence.key, "is_system": True, "species_key": sequence.species_key}),
        (col.PHASE_DEFINITIONS, {"_key": definition.key, "is_system": True}),
    ]
    db.collection(col.PHASE_SEQUENCES).update({"_key": sequence.key, "is_system": False, "species_key": species})
    db.collection(col.PHASE_DEFINITIONS).update({"_key": definition.key, "is_system": False})
    try:
        (row,) = ArangoCalendarSourceRepository(db).list_watering_forecast_rows(tenant_key=TENANT)
        own = {p["name"]: p["is_species_phase"] for p in row["growth_phases"]}
        assert own.pop("active_growth") is True
        assert set(own.values()) == {False}
    finally:
        for name, document in before:
            db.collection(name).update(document)


def test_a_species_without_a_sequence_keeps_its_growth_phases_in_the_calendar(db: Any) -> None:
    """The legacy path of the same statement: no binding, so the lifecycle's phases and the legacy phase key."""
    db.collection(col.SPECIES).insert({"_key": "sp_old", "scientific_name": "Vetus planta", "tenant_key": ""})
    db.collection(col.LIFECYCLE_CONFIGS).insert({"_key": "lc_old", "species_key": "sp_old", "cycle_type": "annual"})
    db.collection(col.GROWTH_PHASES).insert(
        {"_key": "gp_old", "name": "vegetative", "sequence_order": 1, "typical_duration_days": 33}
    )
    db.collection(col.HAS_LIFECYCLE).insert({"_from": "species/sp_old", "_to": "lifecycle_configs/lc_old"})
    db.collection(col.CONSISTS_OF).insert({"_from": "lifecycle_configs/lc_old", "_to": "growth_phases/gp_old"})
    db.collection(col.PLANT_INSTANCES).insert(
        {"_key": "p1", "tenant_key": TENANT, "species_key": "sp_old", "current_phase_key": "gp_old", "removed_on": None}
    )
    try:
        (row,) = ArangoCalendarSourceRepository(db).list_phase_timeline_rows(tenant_key=TENANT)
        assert row["current_phase"] == "vegetative"
        assert [(p["_key"], p["typical_duration_days"]) for p in row["growth_phases"]] == [("gp_old", 33)]
    finally:
        db.aql.execute("FOR e IN has_lifecycle FILTER e._from == 'species/sp_old' REMOVE e IN has_lifecycle")
        db.aql.execute("FOR e IN consists_of FILTER e._to == 'growth_phases/gp_old' REMOVE e IN consists_of")
        for name, key in ((col.SPECIES, "sp_old"), (col.LIFECYCLE_CONFIGS, "lc_old"), (col.GROWTH_PHASES, "gp_old")):
            db.collection(name).delete(key)


def test_the_phases_of_another_tenants_private_species_stay_out(db: Any) -> None:
    """A legacy row may name a species its tenant cannot read (#3274): neither walk may start from it."""
    _stand(db, "p1", "Eruca vesicaria", "vegetative")
    species = _species_key(db, "Eruca vesicaria")
    repo = ArangoCalendarSourceRepository(db)
    assert len(repo.list_phase_timeline_rows(tenant_key=TENANT)) == 1
    db.collection(col.SPECIES).update({"_key": species, "tenant_key": OTHER})
    try:
        assert repo.list_phase_timeline_rows(tenant_key=TENANT) == []
        (row,) = repo.list_watering_forecast_rows(tenant_key=TENANT)
        assert row["growth_phases"] == []
    finally:
        db.collection(col.SPECIES).update({"_key": species, "tenant_key": ""})


def test_a_plant_on_a_sequence_gets_its_flush_task(db: Any) -> None:
    """The salt check matched no sequence-driven plant: it looked the entry key up in ``growth_phases``."""
    for plant, phase in (("p_veg", "vegetative"), ("p_seed", "seedling")):
        _stand(db, plant, "Eruca vesicaria", phase)
        db.collection(col.FEEDING_EVENTS).insert_many(
            [
                {
                    "plant_key": plant,
                    "tenant_key": TENANT,
                    "timestamp": (datetime.now(UTC) - timedelta(days=day)).isoformat(),
                    "application_method": "drench",
                    "volume_applied_liters": 1.0,
                    "measured_ec_before": 1.0,
                    "runoff_ec": 1.5,
                }
                for day in range(3)
            ]
        )
    assert check_runoff_trends()["created"] == 1
    (task,) = db.collection(col.TASKS).all()
    assert (task["name"], task["entity_type"], task["entity_key"]) == (
        "flush:runoff_trend:p_veg",
        "plant_instance",
        "p_veg",
    )
    assert check_runoff_trends()["created"] == 0

    # Completed: the readings it answered bring back no task, whatever offset their timestamps are written with.
    db.collection(col.TASKS).update(
        {"_key": task["_key"], "status": "completed", "completed_at": datetime.now(UTC).isoformat()}
    )
    assert check_runoff_trends()["created"] == 0


def test_the_salt_check_reads_only_readings_of_the_window(db: Any) -> None:
    """Instants, not text: ``…Z`` and ``…+02:00`` of the same day sort differently as strings."""
    since = datetime(2026, 6, 10, 12, tzinfo=UTC)
    readings = {
        "before": "2026-06-10T13:59:00+02:00",
        "at": "2026-06-10T12:00:00Z",
        "after": "2026-06-10T10:01:00-02:00",
        "undated": None,
    }
    db.collection(col.FEEDING_EVENTS).insert_many(
        [
            {"_key": key, "plant_key": "p", "tenant_key": tenant, "timestamp": at, "runoff_ec": 1.5}
            for tenant in (TENANT, OTHER)
            for key, at in ((f"{name}-{tenant}", at) for name, at in readings.items())
        ]
    )
    events = ArangoFeedingRepository(db).get_recent_runoff_events("p", tenant_key=TENANT, since=since)
    assert [event.key for event in events] == [f"after-{TENANT}"]


def test_the_last_settled_task_is_the_tenants_newest_completed_or_skipped_one(db: Any) -> None:
    rows = {
        "older": (TENANT, "completed", "2026-06-10T13:00:00+02:00"),
        "newest": (TENANT, "skipped", "2026-06-10T12:00:00Z"),
        "open": (TENANT, "pending", None),
        "foreign": (OTHER, "completed", "2026-06-11T12:00:00Z"),
    }
    db.collection(col.TASKS).insert_many(
        [
            {"_key": key, "name": "flush:x", "tenant_key": tenant, "status": status, "completed_at": at}
            for key, (tenant, status, at) in rows.items()
        ]
    )
    found = ArangoTaskRepository(db).find_last_settled_task_by_name("flush:x", tenant_key=TENANT)
    assert found is not None and found.key == "newest"


def test_a_tanks_plan_names_the_phase_and_the_entry_of_its_sequence_driven_plants(db: Any) -> None:
    """Through the real services: the plants come from ``run_contains``, the entry from phase *and* week (#3450)."""
    _stand(db, "p1", "Eruca vesicaria", "vegetative", days=15)
    db.collection(col.NUTRIENT_PLANS).insert({"_key": "np", "tenant_key": TENANT, "name": "Plan"}, overwrite=True)
    for order, (start, end) in enumerate([(1, 2), (3, 6)], start=1):
        entry = NutrientPlanPhaseEntry(
            plan_key="np", phase_name="vegetative", sequence_order=order, week_start=start, week_end=end
        )
        document = entry.model_dump(mode="json", exclude_none=True) | {"_key": f"npe{order}"}
        db.collection(col.NUTRIENT_PLAN_PHASE_ENTRIES).insert(document, overwrite=True)
    run = PlantingRun(
        name="Run",
        run_type="monoculture",
        status="active",
        location_key="loc",
        tenant_key=TENANT,
        nutrient_plan_key="np",
    )
    db.collection(col.PLANTING_RUNS).insert(run.model_dump(mode="json", exclude_none=True) | {"_key": "run"})
    db.collection(col.RUN_CONTAINS).insert(
        {"_key": "p1", "_from": f"{col.PLANTING_RUNS}/run", "_to": f"{col.PLANT_INSTANCES}/p1", "detached_at": None},
        overwrite=True,
    )
    tank = Tank(name="Tank", tank_type="nutrient", volume_liters=50, location_key="loc", tenant_key=TENANT)
    db.collection(col.TANKS).insert(tank.model_dump(mode="json", exclude_none=True) | {"_key": "tank"})

    (plan,) = dependencies.get_tank_service().get_active_nutrient_plans("tank", tenant_key=TENANT)

    assert (plan["current_phase"], plan["plant_count"]) == ("vegetative", 1)
    assert plan["current_phase_entry"]["_key"] == "npe2"


def test_the_plant_card_names_the_phase(db: Any) -> None:
    entry = _stand(db, "p1", "Eruca vesicaria", "vegetative")
    assert ArangoPlantInstanceRepository(db).resolve_phase_name(entry) == "vegetative"
