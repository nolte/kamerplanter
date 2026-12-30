"""#3274 against a real server: the calendar follows a stored species or plan only when the row's tenant may read it.

Both calendar plant queries walk ``has_lifecycle`` from the plant's stored ``species_key`` into the species' growth
phases; the watering forecast also follows the plant's ``follows_plan`` edge into the plan and its phase entries. The
plant is the tenant's. The keys on it are not proof of read access: a row written before the reference was verified
(#948, #950) may name another tenant's private species or plan, whose phase names would reach this tenant's calendar
titles and whose plan name and dosages would reach its event metadata.

The rule for the species is the catalogue's own (own, global, granted through ``tenant_has_access``); for the plan it
is the rule of ``NutrientPlanRepository.get_readable_or_raise`` (own or global). An unreadable reference must read
exactly like an absent one. Every "not followed" assertion is paired with tenant ``A`` reading its own plant on the
same private species and plan through the same call, so an empty answer cannot come from a reader that follows nothing.
"""

from __future__ import annotations

import pytest
from arango import ArangoClient

from app.data_access.arango import collections as col
from app.data_access.arango.calendar_source_repository import ArangoCalendarSourceRepository
from tests.support.arango_integration import ARANGO_PASSWORD, ARANGO_URL, ARANGO_USERNAME, run_database_name

pytestmark = pytest.mark.usefixtures("arango_db")

TEST_DATABASE = run_database_name("stored_species_plan_scope")
A, B, C = "ten_a", "ten_b", "ten_c"

#: ``{species: owner}``. ``private`` is A's and not shared; ``granted`` is C's and shared with B (#1092).
_SPECIES_OWNERS = {"private": A, "granted": C, "global": ""}

#: ``{plant: (tenant, species, plan or None)}``. ``b_foreign`` is the legacy row: B's plant naming A's private
#: species and following A's private plan. ``a_own`` is A's control on the same species and plan.
_PLANTS = {
    "a_own": (A, "private", "plan_private"),
    "b_foreign": (B, "private", "plan_private"),
    "b_granted": (B, "granted", None),
    "b_global": (B, "global", "plan_global"),
}

_DOCUMENTS = (
    col.SPECIES,
    col.PLANT_INSTANCES,
    col.PLANTING_RUNS,
    col.LIFECYCLE_CONFIGS,
    col.GROWTH_PHASES,
    col.PHASE_SEQUENCES,
    col.PHASE_SEQUENCE_ENTRIES,
    col.PHASE_DEFINITIONS,
    col.CARE_PROFILES,
    col.CARE_CONFIRMATIONS,
    col.PHASE_HISTORIES,
    col.CULTIVARS,
    col.NUTRIENT_PLANS,
    col.NUTRIENT_PLAN_PHASE_ENTRIES,
)
_EDGES = (
    col.TENANT_HAS_ACCESS,
    col.RUN_CONTAINS,
    col.HAS_PHASE_SEQUENCE,
    col.HAS_LIFECYCLE,
    col.CONSISTS_OF,
    col.FOLLOWS_PLAN,
)


def _phase_names(species: str) -> list[str]:
    return [f"Phase {species} {n}" for n in (1, 2)]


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
    for species, owner in _SPECIES_OWNERS.items():
        db.collection(col.SPECIES).insert({"_key": f"sp_{species}", "tenant_key": owner, "scientific_name": species})
        db.collection(col.LIFECYCLE_CONFIGS).insert({"_key": f"lc_{species}", "species_key": f"sp_{species}"})
        db.collection(col.HAS_LIFECYCLE).insert(
            {"_from": f"{col.SPECIES}/sp_{species}", "_to": f"{col.LIFECYCLE_CONFIGS}/lc_{species}"}
        )
        for order, name in enumerate(_phase_names(species), start=1):
            gp_key = f"gp_{species}_{order}"
            db.collection(col.GROWTH_PHASES).insert(
                {
                    "_key": gp_key,
                    "name": name,
                    "sequence_order": order,
                    "typical_duration_days": 11 * order,
                    "watering_interval_days": 7,
                }
            )
            db.collection(col.CONSISTS_OF).insert(
                {"_from": f"{col.LIFECYCLE_CONFIGS}/lc_{species}", "_to": f"{col.GROWTH_PHASES}/{gp_key}"}
            )
    db.collection(col.TENANT_HAS_ACCESS).insert({"_from": f"{col.TENANTS}/{B}", "_to": f"{col.SPECIES}/sp_granted"})

    for plan, owner in (("plan_private", A), ("plan_global", "")):
        db.collection(col.NUTRIENT_PLANS).insert(
            {"_key": plan, "tenant_key": owner, "name": f"Plan {plan}", "cycle_restart_from_sequence": 2}
        )
        db.collection(col.NUTRIENT_PLAN_PHASE_ENTRIES).insert(
            {"_key": f"pe_{plan}", "plan_key": plan, "phase_name": f"Entry {plan}", "sequence_order": 1}
        )

    for plant, (tenant, species, plan) in _PLANTS.items():
        db.collection(col.PLANT_INSTANCES).insert(
            {
                "_key": f"p_{plant}",
                "tenant_key": tenant,
                "instance_id": f"I-{plant}",
                "plant_name": plant,
                "species_key": f"sp_{species}",
                "planted_on": "2026-04-01",
                "removed_on": None,
            }
        )
        db.collection(col.CARE_PROFILES).insert({"plant_key": f"p_{plant}", "watering_interval_days": 3})
        if plan is not None:
            db.collection(col.FOLLOWS_PLAN).insert(
                {"_from": f"{col.PLANT_INSTANCES}/p_{plant}", "_to": f"{col.NUTRIENT_PLANS}/{plan}"}
            )


def _by_plant(rows: list[dict]) -> dict[str, dict]:
    return {row["plant_key"].removeprefix("p_"): row for row in rows}


def _names(row: dict) -> list[str]:
    return [gp["name"] for gp in row["growth_phases"]]


class TestThePhaseTimeline:
    def test_b_gets_no_phases_of_a_private_species_it_names(self, db) -> None:
        rows = _by_plant(ArangoCalendarSourceRepository(db).list_phase_timeline_rows(tenant_key=B))

        # The foreign row reads exactly like a plant without a lifecycle: dropped.
        assert "b_foreign" not in rows
        assert all(name not in _phase_names("private") for row in rows.values() for name in _names(row))

    def test_b_still_gets_the_phases_of_a_granted_and_a_global_species(self, db) -> None:
        rows = _by_plant(ArangoCalendarSourceRepository(db).list_phase_timeline_rows(tenant_key=B))

        assert {plant: _names(row) for plant, row in rows.items()} == {
            "b_granted": _phase_names("granted"),
            "b_global": _phase_names("global"),
        }

    def test_the_owner_still_gets_the_phases_of_its_private_species(self, db) -> None:
        rows = _by_plant(ArangoCalendarSourceRepository(db).list_phase_timeline_rows(tenant_key=A))

        assert {plant: _names(row) for plant, row in rows.items()} == {"a_own": _phase_names("private")}


class TestTheWateringForecastPhases:
    def test_b_gets_no_phases_of_a_private_species_it_names(self, db) -> None:
        rows = _by_plant(ArangoCalendarSourceRepository(db).list_watering_forecast_rows(tenant_key=B))

        assert rows["b_foreign"]["growth_phases"] == []

    def test_b_still_gets_the_phases_of_a_granted_and_a_global_species(self, db) -> None:
        rows = _by_plant(ArangoCalendarSourceRepository(db).list_watering_forecast_rows(tenant_key=B))

        assert _names(rows["b_granted"]) == _phase_names("granted")
        assert _names(rows["b_global"]) == _phase_names("global")

    def test_the_owner_still_gets_the_phases_of_its_private_species(self, db) -> None:
        rows = _by_plant(ArangoCalendarSourceRepository(db).list_watering_forecast_rows(tenant_key=A))

        assert _names(rows["a_own"]) == _phase_names("private")


class TestTheWateringForecastPlan:
    def test_b_gets_nothing_of_a_private_plan_its_plant_follows(self, db) -> None:
        row = _by_plant(ArangoCalendarSourceRepository(db).list_watering_forecast_rows(tenant_key=B))["b_foreign"]

        # Exactly the shape of a plant that follows no plan.
        assert (row["plan_name"], row["plan_cycle_restart"], row["plan_entries"]) == (None, None, [])

    def test_b_still_gets_a_global_plan(self, db) -> None:
        row = _by_plant(ArangoCalendarSourceRepository(db).list_watering_forecast_rows(tenant_key=B))["b_global"]

        assert row["plan_name"] == "Plan plan_global"
        assert [entry["phase_name"] for entry in row["plan_entries"]] == ["Entry plan_global"]

    def test_the_owner_still_gets_its_private_plan(self, db) -> None:
        row = _by_plant(ArangoCalendarSourceRepository(db).list_watering_forecast_rows(tenant_key=A))["a_own"]

        assert (row["plan_name"], row["plan_cycle_restart"]) == ("Plan plan_private", 2)
        assert [entry["phase_name"] for entry in row["plan_entries"]] == ["Entry plan_private"]
