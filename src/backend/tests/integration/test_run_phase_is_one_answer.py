"""#3507: a run has one phase - the one its summary names is the one its dosages are selected for.

Against a real server, because the run's own phase and the plants counted both come out of the summary's AQL.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from arango import ArangoClient

from app.data_access.arango import collections as col
from app.data_access.arango.lifecycle_repository import ArangoLifecycleRepository
from app.data_access.arango.phase_sequence_repository import ArangoPhaseSequenceRepository
from app.data_access.arango.planting_run_repository import ArangoPlantingRunRepository
from app.domain.services.planting_run_service import PlantingRunService
from tests.support.arango_integration import ARANGO_PASSWORD, ARANGO_URL, ARANGO_USERNAME, run_database_name

pytestmark = pytest.mark.usefixtures("arango_db")

TEST_DATABASE = run_database_name("run_phase_is_one_answer")
TENANT = "t_a"

#: Per run: its own phase key, the phase keys of its plants, and the phase both readers must name.
RUNS: dict[str, tuple[str | None, list[str], str]] = {
    "tie_own": ("gp_vegetative", ["gp_flowering"] * 2 + ["gp_vegetative"] * 2, "vegetative"),
    "tie_own_sequence": ("entry_vegetative", ["gp_flowering", "entry_vegetative"], "vegetative"),
    "tie_other": ("gp_harvest", ["gp_vegetative", "gp_flowering"], "flowering"),
    "tie_unset": (None, ["gp_vegetative", "gp_flowering"], "flowering"),
    "no_tie": ("gp_flowering", ["gp_flowering"] + ["gp_vegetative"] * 2, "vegetative"),
}


@pytest.fixture(scope="module")
def db():
    client = ArangoClient(hosts=ARANGO_URL)
    system = client.db("_system", username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
    if system.has_database(TEST_DATABASE):
        system.delete_database(TEST_DATABASE)
    system.create_database(TEST_DATABASE)
    database = client.db(TEST_DATABASE, username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
    for name in (
        col.PLANT_INSTANCES,
        col.PLANTING_RUNS,
        col.GROWTH_PHASES,
        col.PHASE_HISTORIES,
        col.PHASE_SEQUENCE_ENTRIES,
        col.PHASE_DEFINITIONS,
    ):
        database.create_collection(name)
    for edge in (col.RUN_CONTAINS, col.PHASE_HISTORY_EDGE):
        database.create_collection(edge, edge=True)
    database.collection(col.GROWTH_PHASES).insert_many(
        [
            {
                "_key": f"gp_{name}",
                "name": name,
                "lifecycle_key": "lc",
                "typical_duration_days": 10,
                "sequence_order": n,
            }
            for n, name in enumerate(("vegetative", "flowering", "harvest"))
        ]
    )
    database.collection(col.PHASE_DEFINITIONS).insert({"_key": "def_vegetative", "name": "vegetative"})
    database.collection(col.PHASE_SEQUENCE_ENTRIES).insert(
        {
            "_key": "entry_vegetative",
            "phase_sequence_key": "seq",
            "phase_definition_key": "def_vegetative",
            "sequence_order": 1,
        }
    )
    for run_key, (own, phases, _expected) in RUNS.items():
        _insert_run(database, run_key, own, [(phase, TENANT) for phase in phases])
    yield database
    system.delete_database(TEST_DATABASE)


def _insert_run(database, run_key: str, own_phase: str | None, plants: list[tuple[str, str]]) -> None:
    database.collection(col.PLANTING_RUNS).insert(
        {
            "_key": run_key,
            "tenant_key": TENANT,
            "name": run_key,
            "run_type": "monoculture",
            "status": "active",
            "current_phase_key": own_phase,
        }
    )
    for number, (phase, tenant) in enumerate(plants):
        plant_key = f"{run_key}_{number}"
        database.collection(col.PLANT_INSTANCES).insert(
            {
                "_key": plant_key,
                "tenant_key": tenant,
                "instance_id": plant_key.upper(),
                "species_key": "basil",
                "planted_on": "2026-03-01",
                "current_phase_key": phase,
            }
        )
        database.collection(col.RUN_CONTAINS).insert(
            {
                "_from": f"{col.PLANTING_RUNS}/{run_key}",
                "_to": f"{col.PLANT_INSTANCES}/{plant_key}",
                "detached_at": None,
            }
        )


@pytest.fixture
def service(db) -> PlantingRunService:
    return PlantingRunService(
        ArangoPlantingRunRepository(db),
        MagicMock(),
        MagicMock(),
        phase_repo=ArangoLifecycleRepository(db),
        phase_seq_repo=ArangoPhaseSequenceRepository(db),
    )


def _dosage_phase(service: PlantingRunService, run_key: str) -> str | None:
    position = service.get_plan_position(service.get_run(run_key, tenant_key=TENANT), tenant_key=TENANT)
    return position.phase_name if position is not None else None


@pytest.mark.parametrize("run_key", list(RUNS))
def test_the_summary_names_the_phase_the_dosages_are_selected_for(service: PlantingRunService, run_key: str) -> None:
    expected = RUNS[run_key][2]

    single = service.get_phase_summary(run_key)
    listed = service.get_batch_phase_summaries(list(RUNS))[run_key]

    assert _dosage_phase(service, run_key) == expected
    assert single == listed
    assert single["dominant_phase"] == expected
    phases = RUNS[run_key][1]
    assert single["total_plant_count"] == len(phases)
    assert single["dominant_phase_count"] == sum(phase.endswith(expected) for phase in phases)


def test_a_plant_of_another_garden_counts_for_neither(db, service: PlantingRunService) -> None:
    """A legacy edge can lead to another tenant's plant; the dosages leave it out, so the summary does too."""
    _insert_run(db, "foreign", None, [("gp_vegetative", TENANT), ("gp_flowering", "t_b"), ("gp_flowering", "t_b")])

    summary = service.get_phase_summary("foreign")

    assert _dosage_phase(service, "foreign") == "vegetative"
    assert (summary["dominant_phase"], summary["total_plant_count"]) == ("vegetative", 1)


@pytest.mark.parametrize("gone", [{"removed_on": "2026-04-01"}, {"detached_at": "2026-04-01T00:00:00Z"}])
def test_a_plant_that_left_the_run_counts_for_neither(db, service: PlantingRunService, gone: dict[str, str]) -> None:
    field = next(iter(gone))
    run_key = f"left_{field}"
    _insert_run(db, run_key, None, [("gp_vegetative", TENANT), ("gp_flowering", TENANT), ("gp_flowering", TENANT)])
    for number in (1, 2):
        plant_id = f"{col.PLANT_INSTANCES}/{run_key}_{number}"
        if field == "removed_on":
            db.collection(col.PLANT_INSTANCES).update({"_id": plant_id, **gone})
        else:
            db.collection(col.RUN_CONTAINS).update_match({"_to": plant_id}, gone)

    summary = service.get_phase_summary(run_key)

    assert _dosage_phase(service, run_key) == "vegetative"
    assert (summary["dominant_phase"], summary["total_plant_count"]) == ("vegetative", 1)


def test_a_phase_key_that_leads_nowhere_counts_for_neither(db, service: PlantingRunService) -> None:
    _insert_run(db, "unknown", None, [("gp_vegetative", TENANT), ("gp_gone", TENANT), ("gp_gone", TENANT)])

    assert _dosage_phase(service, "unknown") == "vegetative"
    assert service.get_phase_summary("unknown")["dominant_phase"] == "vegetative"


def test_a_run_without_plants_names_the_same_phase_in_both(db, service: PlantingRunService) -> None:
    _insert_run(db, "empty", "gp_flowering", [])

    summary = service.get_phase_summary("empty")

    assert summary["total_plant_count"] == 0
    assert summary["dominant_phase"] == _dosage_phase(service, "empty")
