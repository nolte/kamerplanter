"""#3254 against a real server: a stored ``cultivar_key`` names a cultivar only when the row's tenant may read it.

Four reads join a cultivar document onto a tenant's row through ``DOCUMENT(<cultivars>, <row>.cultivar_key)``: the
dashboard plant grid, the plants and the sown slots of a bed, and the calendar's watering forecast. The row is the
tenant's. The key on it is not proof of read access: the create path verifies it since #948, a row written before that
may name another tenant's private cultivar. What no double decides is the AQL - that the predicate is the catalogue's
own (global, the tenant's own, granted through ``tenant_has_access``) and sits on the joined document.

Tenant ``A`` holds one row per case, all of one global species, so only the cultivar decides. Every "not named"
assertion is paired with tenant ``B`` reading its own row for the same cultivar through the same call, so an empty
answer cannot come from a reader that names nothing at all.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from arango import ArangoClient

from app.data_access.arango import collections as col
from app.data_access.arango.calendar_source_repository import ArangoCalendarSourceRepository
from app.data_access.arango.plant_instance_repository import ArangoPlantInstanceRepository
from app.data_access.arango.plant_state_repository import ArangoPlantStateRepository
from tests.support.arango_integration import ARANGO_PASSWORD, ARANGO_URL, ARANGO_USERNAME, run_database_name

pytestmark = pytest.mark.usefixtures("arango_db")

TEST_DATABASE = run_database_name("cultivar_join_tenant_scope")
A, B = "ten_a", "ten_b"
NOW = datetime(2026, 6, 10, 12, 0, tzinfo=UTC)

#: ``{case: owner of the cultivar}``; ``granted`` is ``B``'s and shared with ``A`` (#1092), ``foreign`` is not.
_OWNERS = {"own": A, "global": "", "granted": B, "foreign": B}
#: What ``A`` reads for each of its rows, and what ``B`` reads for its row naming the ``foreign`` cultivar.
_NAMES_FOR_A = {"own": "Sorte own", "global": "Sorte global", "granted": "Sorte granted", "foreign": None}
_OVERRIDES_FOR_A = {
    "own": {"vegetative": 1},
    "global": {"vegetative": 1},
    "granted": {"vegetative": 1},
    "foreign": None,
}

_DOCUMENTS = (
    col.SPECIES,
    col.CULTIVARS,
    col.PLANT_INSTANCES,
    col.TASKS,
    col.GROWTH_PHASES,
    col.PHASE_SEQUENCES,
    col.PHASE_SEQUENCE_ENTRIES,
    col.PHASE_DEFINITIONS,
    col.LOCATIONS,
    col.SITES,
    col.SLOTS,
    col.PLANTING_RUNS,
    col.PLANTING_RUN_ENTRIES,
    col.CARE_EVENTS,
    col.PEST_DETECTIONS,
    col.HARVEST_BATCHES,
    col.CARE_PROFILES,
    col.CARE_CONFIRMATIONS,
    col.PHASE_HISTORIES,
    col.NUTRIENT_PLAN_PHASE_ENTRIES,
)
_EDGES = (
    col.TENANT_HAS_ACCESS,
    col.RUN_CONTAINS,
    col.HAS_PHASE_SEQUENCE,
    col.RUN_PLANNED_AT,
    col.HAS_LIFECYCLE,
    col.CONSISTS_OF,
    col.FOLLOWS_PLAN,
)


@pytest.fixture(scope="module")
def db():
    client = ArangoClient(hosts=ARANGO_URL)
    try:
        system = client.db("_system", username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
        if system.has_database(TEST_DATABASE):
            system.delete_database(TEST_DATABASE)
        system.create_database(TEST_DATABASE)
        database = client.db(TEST_DATABASE, username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
        for name in _DOCUMENTS:
            database.create_collection(name)
        for name in _EDGES:
            database.create_collection(name, edge=True)
        _seed(database)
        yield database
        system.delete_database(TEST_DATABASE)
    finally:
        client.close()


def _seed(db) -> None:
    db.collection(col.SPECIES).insert(
        {"_key": "sp", "tenant_key": "", "scientific_name": "Solanum lycopersicum", "common_names": ["Tomato"]}
    )
    db.collection(col.CULTIVARS).insert_many(
        [
            {
                "_key": f"cv_{case}",
                "tenant_key": owner,
                "species_key": "sp",
                "name": f"Sorte {case}",
                "phase_watering_overrides": {"vegetative": 1},
            }
            for case, owner in _OWNERS.items()
        ]
    )
    db.collection(col.TENANT_HAS_ACCESS).insert({"_from": f"{col.TENANTS}/{A}", "_to": f"{col.CULTIVARS}/cv_granted"})

    # A's rows, one per case, and B's own row for its private cultivar - the positive control of every read.
    rows = [(f"a_{case}", A, f"cv_{case}") for case in _OWNERS] + [("b_foreign", B, "cv_foreign")]
    db.collection(col.PLANT_INSTANCES).insert_many(
        [
            {
                "_key": f"p_{key}",
                "tenant_key": tenant,
                "instance_id": f"I-{key}",
                "species_key": "sp",
                "cultivar_key": cultivar,
                "location_key": f"bed_{tenant}",
                "planted_on": "2026-04-01",
                "removed_on": None,
            }
            for key, tenant, cultivar in rows
        ]
    )
    db.collection(col.CARE_PROFILES).insert_many(
        [{"plant_key": f"p_{key}", "watering_interval_days": 3} for key, _tenant, _cultivar in rows]
    )

    # The same cases as sown slots: the cultivar key sits on the planting-run entry.
    db.collection(col.PLANTING_RUNS).insert_many(
        [{"_key": f"run_{tenant}", "tenant_key": tenant, "status": "planned"} for tenant in (A, B)]
    )
    for key, tenant, cultivar in rows:
        db.collection(col.SLOTS).insert(
            {"_key": f"s_{key}", "slot_id": f"SLOT_{key}", "location_key": f"sown_{tenant}", "sown_at": "2026-04-02"}
        )
        db.collection(col.PLANTING_RUN_ENTRIES).insert(
            {"_key": f"e_{key}", "tenant_key": tenant, "species_key": "sp", "cultivar_key": cultivar}
        )
        db.collection(col.RUN_PLANNED_AT).insert(
            {
                "_from": f"{col.PLANTING_RUNS}/run_{tenant}",
                "_to": f"{col.SLOTS}/s_{key}",
                "entry_key": f"e_{key}",
                "planned_species_key": "sp",
                "planned_from": "2026-04-01",
            }
        )


def _case(key: str) -> str:
    """``p_a_foreign`` / ``e_a_foreign`` -> ``foreign``."""
    return key.rsplit("_", 1)[-1]


class TestTheDashboardGrid:
    def test_a_names_only_the_cultivars_it_may_read(self, db) -> None:
        rows = ArangoPlantInstanceRepository(db).list_active_for_tenant(A, 50)

        assert {_case(row["_key"]): row["cultivar_name"] for row in rows} == _NAMES_FOR_A
        # The species is global: its name stays, only the unreadable cultivar goes unnamed.
        assert {row["species_scientific_name"] for row in rows} == {"Solanum lycopersicum"}

    def test_the_owner_still_names_its_private_cultivar(self, db) -> None:
        rows = ArangoPlantInstanceRepository(db).list_active_for_tenant(B, 50)

        assert [(row["_key"], row["cultivar_name"]) for row in rows] == [("p_b_foreign", "Sorte foreign")]


class TestTheBedPlants:
    def test_a_names_only_the_cultivars_it_may_read(self, db) -> None:
        sources = ArangoPlantStateRepository(db).list_bed_plants(f"bed_{A}", tenant_key=A, now=NOW, offset=0, limit=50)

        assert {_case(source.plant_key): source.cultivar_name for source in sources} == _NAMES_FOR_A
        assert {source.scientific_name for source in sources} == {"Solanum lycopersicum"}

    def test_the_owner_still_names_its_private_cultivar(self, db) -> None:
        sources = ArangoPlantStateRepository(db).list_bed_plants(f"bed_{B}", tenant_key=B, now=NOW, offset=0, limit=50)

        assert [(source.plant_key, source.cultivar_name) for source in sources] == [("p_b_foreign", "Sorte foreign")]


class TestTheSownSlots:
    def test_a_names_only_the_cultivars_it_may_read(self, db) -> None:
        sown = ArangoPlantStateRepository(db).list_sown_slots(f"sown_{A}", tenant_key=A)

        assert {_case(slot.entry_key): slot.cultivar_name for slot in sown} == _NAMES_FOR_A
        assert {slot.scientific_name for slot in sown} == {"Solanum lycopersicum"}

    def test_the_owner_still_names_its_private_cultivar(self, db) -> None:
        sown = ArangoPlantStateRepository(db).list_sown_slots(f"sown_{B}", tenant_key=B)

        assert [(slot.entry_key, slot.cultivar_name) for slot in sown] == [("e_b_foreign", "Sorte foreign")]


class TestTheWateringForecast:
    def test_a_gets_the_overrides_of_only_the_cultivars_it_may_read(self, db) -> None:
        rows = ArangoCalendarSourceRepository(db).list_watering_forecast_rows(tenant_key=A)

        assert {_case(row["plant_key"]): row["cultivar_phase_overrides"] for row in rows} == _OVERRIDES_FOR_A

    def test_the_owner_still_gets_the_overrides_of_its_private_cultivar(self, db) -> None:
        rows = ArangoCalendarSourceRepository(db).list_watering_forecast_rows(tenant_key=B)

        assert [(row["plant_key"], row["cultivar_phase_overrides"]) for row in rows] == [
            ("p_b_foreign", {"vegetative": 1})
        ]
