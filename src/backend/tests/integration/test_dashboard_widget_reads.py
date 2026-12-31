"""F-24 (REQ-009 §1.8, REQ-022 §4) — the statements behind the dashboard widgets, measured on ArangoDB.

What the unit tier doubles: the selection of due tasks (care reminders, orphans, blocked and foreign tasks out before
the limit), the grouping of plants over both kinds of phase reference, and the unique index that admits one answer to
a care reminder when two arrive at the same time.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from threading import Barrier
from typing import Any

import pytest
from arango import ArangoClient

from app.common.datetimes import today_utc
from app.common.enums import ReminderType
from app.common.exceptions import CareReminderAnsweredError, WriteConflictError
from app.data_access.arango import collections as col
from app.data_access.arango.care_reminder_repository import ArangoCareReminderRepository
from app.data_access.arango.plant_instance_repository import ArangoPlantInstanceRepository
from app.data_access.arango.site_repository import ArangoSiteRepository
from app.data_access.arango.task_completion_repository import ArangoTaskCompletionRepository
from app.data_access.arango.task_repository import ArangoTaskRepository
from app.data_access.arango.watering_log_repository import ArangoWateringLogRepository
from app.domain.engines.care_reminder_engine import CareReminderEngine
from app.domain.services.care_reminder_service import CareReminderService
from tests.support.arango_integration import ARANGO_PASSWORD, ARANGO_URL, ARANGO_USERNAME, run_database_name

pytestmark = [
    pytest.mark.usefixtures("arango_db"),
    pytest.mark.allow_db_connection("F-24 measures the AQL of the dashboard widgets and the unique answer index"),
]

_DB_NAME = run_database_name("dashboard_widget_reads")
T = "ten_a"
OTHER = "ten_b"
TODAY = date(2026, 4, 29)


@pytest.fixture(scope="module")
def db():
    system = ArangoClient(hosts=ARANGO_URL).db("_system", username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
    if system.has_database(_DB_NAME):
        system.delete_database(_DB_NAME)
    system.create_database(_DB_NAME)
    database = ArangoClient(hosts=ARANGO_URL).db(_DB_NAME, username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
    col.ensure_collections(database)
    _seed(database)
    yield database
    system.delete_database(_DB_NAME)


def _plant(key: str, **fields: Any) -> dict[str, Any]:
    return {
        "_key": key,
        "tenant_key": T,
        "instance_id": f"no-{key}",
        "plant_name": key.title(),
        "species_key": "sp",
        "planted_on": "2024-01-01",
        "removed_on": None,
        **fields,
    }


def _task(key: str, due: str, entity: tuple[str, str] = ("plant_instance", "aloe"), **fields: Any) -> dict[str, Any]:
    return {
        "_key": key,
        "tenant_key": T,
        "name": key,
        "category": "maintenance",
        "status": "pending",
        "due_date": f"{due}T09:00:00+00:00",
        "entity_type": entity[0],
        "entity_key": entity[1],
        **fields,
    }


def _seed(database) -> None:
    def fill(name: str, *rows: dict[str, Any]) -> None:
        database.collection(name).insert_many(rows, overwrite=True)

    fill(
        col.SITES,
        {"_key": "s1", "tenant_key": T, "name": "A", "type": "indoor"},
        {"_key": "s2", "tenant_key": OTHER, "name": "B", "type": "indoor"},
    )
    fill(
        col.LOCATIONS,
        {"_key": "bed", "name": "Bed", "area_m2": 1.0, "site_key": "s1"},
        {"_key": "balcony", "name": "Balcony", "area_m2": 1.0, "site_key": "s1"},
        {"_key": "foreign", "name": "Foreign", "area_m2": 1.0, "site_key": "s2"},
    )
    fill(col.PHASE_DEFINITIONS, {"_key": "pd1", "name": "vegetative", "display_name": "Vegetative"})
    fill(col.PHASE_SEQUENCE_ENTRIES, {"_key": "pse1", "phase_definition_key": "pd1"})
    fill(col.GROWTH_PHASES, {"_key": "gp1", "name": "vegetative", "display_name": ""})
    fill(
        col.PLANT_INSTANCES,
        _plant("aloe", location_key="bed", current_phase_key="pse1"),
        _plant("basil", location_key="balcony", current_phase_key="gp1"),
        _plant("cress", location_key="foreign", plant_name=None),
        _plant("gone", location_key="bed", removed_on="2026-01-01"),
        _plant("theirs", tenant_key=OTHER, location_key="foreign"),
    )
    fill(
        col.TASKS,
        _task("overdue", "2026-04-20"),
        _task("today", "2026-04-29", ("plant_instance", "basil")),
        _task("at_bed", "2026-04-28", ("location", "bed"), status="in_progress"),
        _task("at_foreign", "2026-04-27", ("location", "foreign")),
        _task("unbound", "2026-04-26", ("tank", "x")),
        _task("care", "2026-04-20", category="care_reminder", reminder_type="watering"),
        _task("tomorrow", "2026-04-30"),
        _task("done", "2026-04-20", status="completed"),
        _task("orphan", "2026-04-20", ("plant_instance", "gone")),
        _task("other_tenant", "2026-04-20", ("plant_instance", "theirs"), tenant_key=OTHER),
        _task("waiting", "2026-04-20"),
        _task("released", "2026-04-21"),
    )
    fill(
        col.TASK_BLOCKS,
        {"_from": f"{col.TASKS}/today", "_to": f"{col.TASKS}/waiting"},
        {"_from": f"{col.TASKS}/done", "_to": f"{col.TASKS}/released"},
    )


def _due(db, **settings: Any) -> list[dict[str, Any]]:
    asked = {"include_overdue": True, "location_keys": None, "limit": 20} | settings
    return ArangoTaskRepository(db).list_due_for_dashboard(TODAY, tenant_key=T, **asked)


def test_due_tasks_are_the_open_unblocked_ones_that_are_no_care_reminder(db) -> None:
    assert [row["key"] for row in _due(db)] == ["overdue", "released", "unbound", "at_foreign", "at_bed", "today"]


def test_only_today_when_overdue_ones_are_not_wanted(db) -> None:
    assert [row["key"] for row in _due(db, include_overdue=False)] == ["today"]


def test_what_is_left_out_does_not_use_up_the_limit(db) -> None:
    assert [row["key"] for row in _due(db, limit=2)] == ["overdue", "released"]


def test_a_location_selects_its_own_tasks_and_those_of_its_plants(db) -> None:
    assert [row["key"] for row in _due(db, location_keys=["bed"])] == ["overdue", "released", "at_bed"]
    assert _due(db, location_keys=[]) == []


def test_names_are_joined_for_the_tenants_own_documents_only(db) -> None:
    rows = {row["key"]: row for row in _due(db)}

    assert (rows["overdue"]["plant_name"], rows["overdue"]["location_name"]) == ("Aloe", "Bed")
    assert (rows["overdue"]["due_date"], rows["at_bed"]["location_name"]) == ("2026-04-20", "Bed")
    assert (rows["at_foreign"]["location_key"], rows["at_foreign"]["location_name"]) == (None, None)
    assert (rows["unbound"]["plant_name"], rows["unbound"]["location_name"]) == (None, None)


@pytest.fixture
def plan_tasks(db):
    """Watering-plan tasks carry their run only (``watering_tasks.py``); each run stands somewhere else."""
    runs = {
        "spread": {"name": "Tomatoes", "tenant_key": T},
        "at_home": {"name": "Herbs", "tenant_key": T, "location_key": "bed"},
        "left": {"name": "Moved", "tenant_key": T},
        "foreign_run": {"name": "Secret", "tenant_key": OTHER, "location_key": "bed"},
    }
    edges = [("spread", "aloe", None), ("spread", "basil", None), ("spread", "gone", None), ("left", "aloe", "2026-04")]
    rows = {
        col.PLANTING_RUNS: [{"_key": key, **run} for key, run in runs.items()],
        col.RUN_CONTAINS: [
            {
                "_key": f"{run}-{plant}",
                "_from": f"{col.PLANTING_RUNS}/{run}",
                "_to": f"{col.PLANT_INSTANCES}/{plant}",
                "detached_at": detached,
            }
            for run, plant, detached in edges
        ],
        col.TASKS: [
            _task(f"plan_{run}", "2026-04-29", (None, None), planting_run_key=run, name=f"watering:{run}:{tail}")
            | {"category": "feeding"}
            for run, tail in (
                ("spread", "drip:2026-04-29"),
                ("at_home", "2026-04-29"),
                ("left", "2026-04-29"),
                ("foreign_run", "2026-04-29"),
            )
        ],
    }
    for name, documents in rows.items():
        db.collection(name).insert_many(documents)
    yield
    for name, documents in rows.items():
        for document in documents:
            db.collection(name).delete(document["_key"])


def _plan_rows(db, **settings: Any) -> dict[str, dict[str, Any]]:
    return {row["key"]: row for row in _due(db, include_overdue=False, **settings) if row["key"] != "today"}


@pytest.mark.parametrize(
    ("location", "expected"),
    [("bed", {"plan_spread", "plan_at_home"}), ("balcony", {"plan_spread"}), ("foreign", set())],
)
def test_a_plan_watering_is_due_at_every_location_of_its_run(db, plan_tasks, location: str, expected: set[str]) -> None:
    assert set(_plan_rows(db, location_keys=[location])) == expected


def test_a_plan_watering_names_its_run_and_where_it_stands(db, plan_tasks) -> None:
    rows = _plan_rows(db)

    assert {key: (r["planned_run"], r["location_key"], r["location_name"]) for key, r in rows.items()} == {
        "plan_spread": ("Tomatoes", None, "Balcony, Bed"),
        "plan_at_home": ("Herbs", "bed", "Bed"),
        "plan_left": ("Moved", None, None),
        "plan_foreign_run": (None, None, None),
    }
    assert {key: r["planned_channel"] for key, r in rows.items() if r["planned_channel"]} == {"plan_spread": "drip"}
    assert {r["is_planned_watering"] for r in rows.values()} == {True}
    assert not _due(db)[0]["is_planned_watering"]


def test_overdue_tasks_are_counted_per_living_plant(db) -> None:
    assert ArangoTaskRepository(db).list_plants_with_overdue_tasks(TODAY, tenant_key=T) == [
        {"plant_key": "aloe", "plant_name": "Aloe", "overdue_tasks": 2}
    ]


def test_both_kinds_of_phase_reference_count_into_one_phase(db) -> None:
    groups = ArangoPlantInstanceRepository(db).count_active_by_phase(tenant_key=T)

    assert groups == [
        {"key": "vegetative", "name": "Vegetative", "count": 2},
        {"key": None, "name": None, "count": 1},
    ]


def test_a_foreign_location_is_not_named(db) -> None:
    groups = ArangoPlantInstanceRepository(db).count_active_by_location(tenant_key=T)

    assert sorted(groups, key=lambda g: g["key"] or "") == [
        {"key": None, "name": None, "count": 1},
        {"key": "balcony", "name": "Balcony", "count": 1},
        {"key": "bed", "name": "Bed", "count": 1},
    ]


def _care_service(db) -> CareReminderService:
    return CareReminderService(
        ArangoCareReminderRepository(db),
        CareReminderEngine(),
        ArangoTaskRepository(db),
        plant_repo=ArangoPlantInstanceRepository(db),
        watering_log_repo=ArangoWateringLogRepository(db),
        site_repo=ArangoSiteRepository(db),
        completion=ArangoTaskCompletionRepository(db),
    )


def test_two_simultaneous_confirmations_of_one_reminder_write_one_watering(db) -> None:
    """Double tap: the unique index decides, and the loser leaves no watering log behind."""
    service = _care_service(db)
    service.get_or_create_profile("basil", may_create=True, tenant_key=T)
    start = Barrier(2)

    def confirm() -> str:
        start.wait()
        try:
            service.confirm_reminder(
                "basil", ReminderType.WATERING, tenant_key=T, user_key="u1", occurrence="watering:first"
            )
        except CareReminderAnsweredError, WriteConflictError:
            return "refused"
        return "written"

    with ThreadPoolExecutor(2) as pool:
        results = [f.result() for f in [pool.submit(confirm), pool.submit(confirm)]]

    assert sorted(results) == ["refused", "written"]
    logs = db.aql.execute(
        "FOR l IN @@c FILTER 'basil' IN l.plant_keys RETURN l._key", bind_vars={"@c": col.WATERING_LOGS}
    )
    assert len(list(logs)) == 1
    assert db.collection(col.CARE_CONFIRMATIONS).find({"plant_key": "basil"}).count() == 1


@pytest.mark.parametrize("status", ["pending", "in_progress"])
def test_postponing_moves_the_stored_task_and_clears_its_deferral(db, status: str) -> None:
    service = _care_service(db)
    today = today_utc()
    due = datetime(today.year, today.month, today.day, tzinfo=UTC) - timedelta(days=1)
    db.collection(col.TASKS).insert(
        _task(
            "care_basil",
            due.date().isoformat(),
            ("plant_instance", "basil"),
            category="care_reminder",
            reminder_type="fertilizing",
            status=status,
            watering_deferral={"original_due_date": due.isoformat(), "rain_mm": 9.0, "rain_day": today.isoformat()},
        ),
        overwrite=True,
    )

    service.snooze_reminder("basil", ReminderType.FERTILIZING, 3, tenant_key=T)

    stored = db.collection(col.TASKS).get("care_basil")
    assert stored["due_date"][:10] == (today + timedelta(days=3)).isoformat()
    assert (stored.get("watering_deferral"), stored["deferral_restored_on"]) == (None, today.isoformat())
