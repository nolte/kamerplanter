"""#3293 against a real server: a planting run's stored plan is followed only under the run's tenant.

A run is its tenant's; the ``nutrient_plan_key`` on it is not proof of read access. The write paths check it today
(``assign_nutrient_plan``, the clone path since #2107), but a run written before those checks may still name another
tenant's private plan. Three reads followed it unchecked:

* ``ArangoTankRepository.get_active_nutrient_plans`` (``GET /t/{slug}/tanks/{key}/active-nutrient-plans``) returned
  the foreign plan's name, phase entries and watering schedule, and resolved the dosages' fertilizers unfiltered.
* ``ArangoPlantingRunRepository.get_active_runs_with_schedule`` (the watering-task beat) built the run tenant's tasks
  from the foreign plan's schedule and channels.
* ``ArangoPlantingRunRepository.get_plant_keys_with_active_schedule`` (the care-reminder beat) let the foreign plan's
  schedule suppress the run tenant's reminders.

The rule for the plan is ``get_readable_or_raise``'s (own or global); for the fertilizer the catalogue's (own or
global). An unreadable plan reads like an absent one. Every "not followed" assertion is paired with a control that
reads its own (or a global) plan through the same call, so an empty answer cannot come from a reader that follows
nothing.
"""

from __future__ import annotations

import pytest
from arango import ArangoClient

from app.data_access.arango import collections as col
from app.data_access.arango.planting_run_repository import ArangoPlantingRunRepository
from app.data_access.arango.tank_repository import ArangoTankRepository
from tests.support.arango_integration import ARANGO_PASSWORD, ARANGO_URL, ARANGO_USERNAME, run_database_name

pytestmark = pytest.mark.usefixtures("arango_db")

TEST_DATABASE = run_database_name("run_stored_plan_tenant_scope")
A, B = "ten_a", "ten_b"
_SCHEDULE = {"mode": "interval", "interval_days": 2}

_DOCUMENTS = (
    col.TANKS,
    col.PLANTING_RUNS,
    col.NUTRIENT_PLANS,
    col.PLANT_INSTANCES,
    col.FERTILIZERS,
    col.NUTRIENT_PLAN_PHASE_ENTRIES,
    col.GROWTH_PHASES,
    col.PHASE_SEQUENCE_ENTRIES,
    col.PHASE_DEFINITIONS,
)


@pytest.fixture(scope="module")
def db():
    client = ArangoClient(hosts=ARANGO_URL)
    system = client.db("_system", username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
    if system.has_database(TEST_DATABASE):
        system.delete_database(TEST_DATABASE)
    system.create_database(TEST_DATABASE)
    database = client.db(TEST_DATABASE, username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
    for name in _DOCUMENTS:
        database.create_collection(name)
    database.create_collection(col.RUN_CONTAINS, edge=True)

    database.collection(col.NUTRIENT_PLANS).insert_many(
        [
            {"_key": "plan_a", "tenant_key": A, "name": "A own plan", "watering_schedule": _SCHEDULE},
            {"_key": "plan_b", "tenant_key": B, "name": "B secret plan", "watering_schedule": _SCHEDULE},
            {"_key": "plan_global", "tenant_key": "", "name": "Global plan", "watering_schedule": _SCHEDULE},
        ]
    )
    database.collection(col.FERTILIZERS).insert_many(
        [
            {"_key": "fert_a", "tenant_key": A, "product_name": "A own fertilizer"},
            {"_key": "fert_b", "tenant_key": B, "product_name": "B secret fertilizer"},
            {"_key": "fert_global", "tenant_key": "", "product_name": "Global fertilizer"},
        ]
    )
    # A's own plan doses one fertilizer of each owner (a dosage key written before #1713 was checked).
    dosages = [{"fertilizer_key": key} for key in ("fert_a", "fert_b", "fert_global")]
    database.collection(col.NUTRIENT_PLAN_PHASE_ENTRIES).insert(
        {
            "_key": "entry_a",
            "plan_key": "plan_a",
            "phase_name": "vegetative",
            "sequence_order": 1,
            "delivery_channels": [{"channel_id": "c1", "fertilizer_dosages": dosages}],
        }
    )
    database.collection(col.GROWTH_PHASES).insert({"_key": "gp_veg", "name": "vegetative"})
    database.collection(col.PLANT_INSTANCES).insert_many(
        [
            {"_key": f"plant_{run}", "tenant_key": tenant, "current_phase_key": "gp_veg"}
            for run, tenant in (("a_own", A), ("a_foreign", A), ("a_global", A), ("b_own", B))
        ]
    )
    database.collection(col.PLANTING_RUNS).insert_many(
        [
            # (run, tenant, plan); ``a_foreign`` is the legacy row: A's run naming B's private plan.
            {
                "_key": run,
                "tenant_key": tenant,
                "name": f"run {run}",
                "status": "active",
                "location_key": f"loc_{tenant}",
                "nutrient_plan_key": plan,
            }
            for run, tenant, plan in (
                ("a_own", A, "plan_a"),
                ("a_foreign", A, "plan_b"),
                ("a_global", A, "plan_global"),
                ("b_own", B, "plan_b"),
            )
        ]
    )
    database.collection(col.RUN_CONTAINS).insert_many(
        [
            {"_from": f"{col.PLANTING_RUNS}/{run}", "_to": f"{col.PLANT_INSTANCES}/plant_{run}", "detached_at": None}
            for run in ("a_own", "a_foreign", "a_global", "b_own")
        ]
    )
    database.collection(col.TANKS).insert({"_key": "tank_a", "tenant_key": A, "location_key": f"loc_{A}"})
    yield database
    system.delete_database(TEST_DATABASE)


class TestTankActivePlans:
    def test_a_foreign_stored_plan_is_not_followed(self, db) -> None:
        plans = ArangoTankRepository(db).get_active_nutrient_plans("tank_a", tenant_key=A)

        assert sorted(p["run_key"] for p in plans) == ["a_global", "a_own"]
        assert "B secret plan" not in str(plans)

    def test_the_plans_fertilizers_are_read_under_the_tanks_tenant(self, db) -> None:
        plans = ArangoTankRepository(db).get_active_nutrient_plans("tank_a", tenant_key=A)

        own = next(p for p in plans if p["run_key"] == "a_own")
        assert sorted(f["key"] for f in own["fertilizers"]) == ["fert_a", "fert_global"]
        assert "B secret fertilizer" not in str(plans)
        # Counted over ``run_contains``: a run entry names a species, never a plant (#3450).
        assert own["plant_count"] == 1

    def test_another_tenant_reads_nothing_through_the_tank(self, db) -> None:
        assert ArangoTankRepository(db).get_active_nutrient_plans("tank_a", tenant_key=B) == []


class TestScheduleReads:
    def test_the_watering_beat_follows_a_plan_only_under_the_runs_tenant(self, db) -> None:
        rows = ArangoPlantingRunRepository(db).get_active_runs_with_schedule()

        # ``b_own`` is B reading its own private plan: the gate is the run's tenant, not "no private plans".
        assert sorted((r["run_key"], r["plan_key"]) for r in rows) == [
            ("a_global", "plan_global"),
            ("a_own", "plan_a"),
            ("b_own", "plan_b"),
        ]

    def test_a_request_reads_only_the_runs_of_its_tenant(self, db) -> None:
        runs = ArangoPlantingRunRepository(db)
        everywhere = runs.get_active_runs_with_schedule()

        own = [row["run_key"] for row in runs.get_active_runs_with_schedule(tenant_key=A)]

        assert own == [row["run_key"] for row in everywhere if row["tenant_key"] == A]
        assert own
        assert runs.get_active_runs_with_schedule(tenant_key="somebody-else") == []

    def test_the_care_beat_follows_a_plan_only_under_the_runs_tenant(self, db) -> None:
        keys = ArangoPlantingRunRepository(db).get_plant_keys_with_active_schedule(
            ["a_own", "a_foreign", "a_global", "b_own"]
        )

        assert keys == {"plant_a_own", "plant_a_global", "plant_b_own"}

    def test_the_care_beat_asks_only_for_the_runs_watered_today(self, db) -> None:
        """#3450: a run whose plan has no entry for today keeps the care reminders of its plants."""
        repo = ArangoPlantingRunRepository(db)

        assert repo.get_plant_keys_with_active_schedule(["a_global"]) == {"plant_a_global"}
        assert repo.get_plant_keys_with_active_schedule([]) == set()
