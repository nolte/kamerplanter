"""F-30 — measured rain defers the watering reminder, end to end on ArangoDB (#3266, acceptance-1, -2, -7, -8, -9).

The real tasks (``compute_irrigation_demand`` → ``defer_watering_tasks``) over the real repositories: a measured rain
in ``weather_forecasts`` has to reach the stored task and its stored notification. The unit tier runs the same chain
over doubles; here the statements themselves decide — the due-window selection, the conditional write, the claim.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Any
from unittest.mock import MagicMock

import pytest
from arango import ArangoClient

from app.common import dependencies as deps
from app.common.datetimes import today_utc
from app.common.enums import TenantRole
from app.config.settings import settings
from app.data_access.arango import collections as col
from app.data_access.arango.care_event_repository import ArangoCareEventRepository
from app.data_access.arango.garden_object_repository import ArangoGardenObjectRepository
from app.data_access.arango.irrigation_demand_repository import ArangoIrrigationDemandRepository
from app.data_access.arango.irrigation_zone_repository import ArangoIrrigationZoneRepository
from app.data_access.arango.morning_claim_repository import ArangoMorningClaimRepository
from app.data_access.arango.site_repository import ArangoSiteRepository
from app.data_access.arango.task_repository import ArangoTaskRepository
from app.domain.models.irrigation_demand import IrrigationDemand
from app.domain.models.irrigation_zone import IrrigationZoneInput, ZoneRainSkippedInput
from app.domain.models.task import WateringDeferral
from app.domain.services.irrigation_zone_service import IrrigationZoneService
from app.tasks import celery_app
from app.tasks.irrigation_tasks import compute_irrigation_demand
from app.tasks.watering_deferral_tasks import defer_watering_tasks
from app.tasks.watering_tasks import generate_watering_tasks
from tests.support.arango_integration import ARANGO_PASSWORD, ARANGO_URL, ARANGO_USERNAME, run_database_name
from tests.support.ha_entity_grants import grant_service

pytestmark = pytest.mark.usefixtures("arango_db")

TEST_DATABASE = run_database_name("rain_deferral_chain")
T = "ten_a"
RAIN_TODAY = "sensor.rain_today"
RAIN_YESTERDAY = "sensor.rain_yesterday"
_BOUNDARY = {"kind": "rect", "origin": [0, 0], "width_m": 20, "length_m": 20, "rotation_deg": 0}

_TOUCHED = (
    col.TENANTS,
    col.SITES,
    col.LOCATIONS,
    col.PLANT_INSTANCES,
    col.PLANTING_RUNS,
    col.RUN_CONTAINS,
    col.TASKS,
    col.NOTIFICATIONS,
    col.WEATHER_FORECASTS,
    col.IRRIGATION_DEMANDS,
    col.HAS_IRRIGATION_DEMAND,
    col.DEMAND_FOR_RUN,
    col.CARE_EVENTS,
    col.SYSTEM_SETTINGS,
    col.WEATHER_SOURCE_CONFIGS,
    col.IRRIGATION_ZONES,
    col.CONTAINS,
    col.LOCATION_TYPES,
    col.USERS,
    col.NUTRIENT_PLANS,
    col.NUTRIENT_PLAN_PHASE_ENTRIES,
    col.RUN_FOLLOWS_PLAN,
    col.PHASE_DEFINITIONS,
    col.PHASE_SEQUENCE_ENTRIES,
)


@pytest.fixture(scope="module", autouse=True)
def _registered_tasks() -> None:
    """Every task module imported, as the worker does it, so a queued name resolves."""
    celery_app.loader.import_default_modules()


@pytest.fixture(scope="module")
def database():
    client = ArangoClient(hosts=ARANGO_URL)
    system = client.db("_system", username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
    if system.has_database(TEST_DATABASE):
        system.delete_database(TEST_DATABASE)
    system.create_database(TEST_DATABASE)
    db = client.db(TEST_DATABASE, username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
    col.ensure_collections(db)
    yield db
    system.delete_database(TEST_DATABASE)


def _iso(day: date) -> str:
    return f"{day.isoformat()}T00:00:00+00:00"


def _reminder(key: str, plant: str, due: date, **fields: Any) -> dict[str, Any]:
    return {
        "_key": key,
        "tenant_key": T,
        "name": f"{plant} — watering",
        "category": "care_reminder",
        "entity_type": "plant_instance",
        "entity_key": plant,
        "status": "pending",
        "due_date": _iso(due),
        **fields,
    }


@pytest.fixture
def db(database, monkeypatch: pytest.MonkeyPatch):
    for name in _TOUCHED:
        database.collection(name).truncate()
    today = today_utc()
    database.collection(col.TENANTS).insert(
        {"_key": T, "name": "A", "slug": "a", "tenant_type": "personal", "owner_user_key": "u1", "status": "active"}
    )
    database.collection(col.SITES).insert(
        {
            "_key": "s1",
            "tenant_key": T,
            "name": "Garten",
            "type": "outdoor",
            "gps_coordinates": [52.5, 13.4],
            "timezone": "UTC",
            "total_area_m2": 0.0,
            "plan": {"boundary": _BOUNDARY, "plan_revision": 1, "north_angle_deg": 0.0},
        }
    )
    database.collection(col.USERS).insert({"_key": "u1", "display_name": "Sabine"})
    database.collection(col.LOCATION_TYPES).insert({"_key": "bed", "name": "Bed", "is_bed": True})
    for key, texture in (("loam", "loam"), ("unknown", None)):
        database.collection(col.LOCATIONS).insert(
            {
                "_key": key,
                "tenant_key": T,
                "site_key": "s1",
                "name": key,
                "location_type_key": "bed",
                "area_m2": 2.0,
                **({"soil_profile": {"soil_texture": texture}} if texture else {}),
            }
        )
        database.collection(col.CONTAINS).insert({"_from": "sites/s1", "_to": f"locations/{key}"})
        database.collection(col.PLANTING_RUNS).insert(
            {
                "_key": f"run_{key}",
                "tenant_key": T,
                "name": key,
                "run_type": "monoculture",
                "status": "active",
                "site_key": "s1",
                "location_key": key,
            }
        )
        database.collection(col.PLANT_INSTANCES).insert(
            {
                "_key": f"p_{key}",
                "tenant_key": T,
                "instance_id": f"P-{key}",
                "species_key": "sp1",
                "planted_on": (today - timedelta(days=30)).isoformat(),
                "location_key": key,
            }
        )
        database.collection(col.RUN_CONTAINS).insert(
            {
                "_from": f"{col.PLANTING_RUNS}/run_{key}",
                "_to": f"{col.PLANT_INSTANCES}/p_{key}",
                "detached_at": None,
            }
        )
        database.collection(col.TASKS).insert(_reminder(f"t_{key}", f"p_{key}", today))
        database.collection(col.NOTIFICATIONS).insert(
            {
                "_key": f"n_{key}",
                "tenant_key": T,
                "user_key": "u1",
                "notification_type": "care.watering",
                "title": key,
                "body": "due",
                "group_key": f"care.watering:p_{key}",
                "status": "delivered",
                "data": {"plant_key": f"p_{key}", "task_key": f"t_{key}", "due_date": _iso(today)},
                "escalation_level": 1,
                "created_at": datetime.now(UTC).isoformat(),
            }
        )
    for offset in range(-1, 4):
        _weather(database, today + timedelta(days=offset), source="open-meteo", kind="forecast", rain=0.0)
    monkeypatch.setattr(deps, "get_db", lambda: database)
    monkeypatch.setattr(settings, "weather_enabled", True)
    monkeypatch.setattr(settings, "irrigation_demand_enabled", True)
    monkeypatch.setattr(celery_app, "send_task", lambda *_a, **_k: None)
    return database


def _weather(db: Any, day: date, *, source: str, kind: str, rain: float) -> None:
    now = datetime.now(UTC).isoformat()
    db.collection(col.WEATHER_FORECASTS).insert(
        {
            "tenant_key": T,
            "site_key": "s1",
            "forecast_date": day.isoformat(),
            "source": source,
            "data_kind": kind,
            "precipitation_mm": rain,
            "fetched_at": now,
            **({"precipitation_read_at": now} if kind == "observed" else {"temp_min_c": 14.0, "temp_max_c": 26.0}),
        }
    )


def _measured(db: Any, offset: int, rain: float) -> None:
    _weather(db, today_utc() + timedelta(days=offset), source="ha_weather", kind="observed", rain=rain)


def _run_chain() -> None:
    assert compute_irrigation_demand()["errors"] == 0
    assert defer_watering_tasks()["failed"] == 0


def _task(db: Any, key: str) -> dict[str, Any]:
    return db.collection(col.TASKS).get(key)


@pytest.mark.parametrize(
    ("location", "offset"),
    [("loam", 0), ("unknown", 0), ("unknown", -1)],
    ids=["store", "fallback, rain today", "fallback, rain yesterday"],
)
def test_measured_rain_moves_the_reminder_and_its_notification(db, location: str, offset: int) -> None:  # noqa: ANN001
    if offset:
        _measured(db, 0, 0.0)
    _measured(db, offset, 45.0)

    _run_chain()

    task, note = _task(db, f"t_{location}"), db.collection(col.NOTIFICATIONS).get(f"n_{location}")
    today = today_utc()
    assert date.fromisoformat(task["due_date"][:10]) > today
    assert task["watering_deferral"]["rain_mm"] == 45.0
    assert task["watering_deferral"]["rain_day"] == (today + timedelta(days=offset)).isoformat()
    assert task["watering_deferral"]["original_due_date"][:10] == today.isoformat()
    assert datetime.fromisoformat(note["data"]["due_date"]) == datetime.fromisoformat(task["due_date"])
    assert note["escalation_level"] == 1
    assert db.collection(col.TASKS).count() == 2


def test_the_morning_dispatch_no_longer_finds_the_reminders(db, monkeypatch) -> None:  # noqa: ANN001
    """#3266 as the user meets it: it rained, the balance shows no demand, and no reminder may go out today.

    Knows only what the application had before F-30 too: the demand task, whatever it queues, and the dispatch's read.
    """
    _measured(db, 0, 45.0)
    queued: list[str] = []
    monkeypatch.setattr(celery_app, "send_task", lambda name, **_k: queued.append(name))

    compute_irrigation_demand()
    for name in queued:
        celery_app.tasks[name]()

    today = today_utc()
    start = datetime(today.year, today.month, today.day, tzinfo=UTC)
    due = ArangoTaskRepository(db).list_open_care_reminders_due(
        tenant_key=T, due_from=start, due_until=start + timedelta(hours=23, minutes=59)
    )
    assert [demand["net_demand_mm_capped"] for demand in _demands_of(db, today)] == [0, 0]
    assert [task.key for task in due] == []


def _demands_of(db: Any, day: date) -> list[dict[str, Any]]:
    return [row for row in db.collection(col.IRRIGATION_DEMANDS).all() if row["demand_date"] == day.isoformat()]


@pytest.mark.parametrize(
    ("helpers", "note_day"),
    [({RAIN_TODAY: 45.0, RAIN_YESTERDAY: 0.0}, 0), ({RAIN_TODAY: 0.0, RAIN_YESTERDAY: 45.0}, -1)],
    ids=["rain today", "rain yesterday"],
)
def test_from_the_rain_gauge_to_the_dispatch(db, monkeypatch, helpers, note_day: int) -> None:  # noqa: ANN001
    """acceptance-1 and -9: the morning beat's first link reads Home Assistant; the last one sends nothing."""
    db.collection(col.WEATHER_SOURCE_CONFIGS).insert(
        {
            "site_key": "s1",
            "tenant_key": T,
            "enabled": True,
            "sources": [
                {
                    "source_name": "ha_weather",
                    "kind": "home_assistant",
                    "config": {
                        "mode": "sensor_mapping",
                        "sensor_mapping": {
                            "precipitation_entity": RAIN_TODAY,
                            "precipitation_yesterday_entity": RAIN_YESTERDAY,
                        },
                    },
                },
                {"source_name": "open-meteo", "kind": "public"},
            ],
        }
    )
    client, sender, fetch = MagicMock(), MagicMock(), MagicMock()
    client.get_state.side_effect = lambda entity, timeout=None: {"value": helpers[entity], "unit": "mm"}  # noqa: ARG005
    fetch.acquire_run_lock.return_value = "token"
    monkeypatch.setattr(deps, "get_ha_client", lambda: client)
    monkeypatch.setattr(deps, "get_ha_entity_grant_service", lambda: grant_service({T: set(helpers)}))
    monkeypatch.setattr(deps, "get_weather_fetch_service", lambda: fetch)
    monkeypatch.setattr(deps, "get_notification_service", lambda: sender)
    queued: list[tuple[str, dict[str, Any]]] = []
    monkeypatch.setattr(celery_app, "send_task", lambda name, kwargs=None, **_o: queued.append((name, kwargs or {})))

    celery_app.tasks["app.tasks.weather_tasks.read_measured_rain"](morning_chain=True)
    for name, kwargs in queued:  # grows while it is walked: every link queues the next
        celery_app.tasks[name](**kwargs)

    assert [name.rsplit(".", 1)[-1] for name, _kwargs in queued] == [
        "compute_irrigation_demand",
        "defer_watering_tasks",
        "dispatch_due_care",
        "send_daily_summary",
    ]
    today = today_utc()
    for key in ("t_loam", "t_unknown") if note_day == 0 else ("t_unknown",):
        task = _task(db, key)
        assert date.fromisoformat(task["due_date"][:10]) > today
        assert (task["watering_deferral"]["rain_mm"], task["watering_deferral"]["rain_day"]) == (
            45.0,
            (today + timedelta(days=note_day)).isoformat(),
        )
    if note_day == 0:
        sender.send_care_notifications.assert_not_called()
        sender.send_notification.assert_not_called()
    assert ArangoMorningClaimRepository(db).claim("dispatch_due_care", today) is False


def test_a_round_skipped_for_rain_and_the_deferred_reminder_stand_side_by_side(db) -> None:  # noqa: ANN001
    """acceptance-7 (GP-FR-117): the round stays in the log, the reminder stays deferred, in either order."""
    _measured(db, 0, 45.0)
    zones = IrrigationZoneService(
        ArangoIrrigationZoneRepository(db),
        ArangoSiteRepository(db),
        ArangoGardenObjectRepository(db),
        ArangoCareEventRepository(db),
    )
    zone = zones.create_zone("s1", tenant_key=T, role=TenantRole.GROWER, data=IrrigationZoneInput(name="Süd")).zone
    zones.replace_locations(zone.key or "", tenant_key=T, role=TenantRole.GROWER, location_keys=["loam"])

    def _skip() -> None:
        zones.log_rain_skipped(
            zone.key or "", tenant_key=T, user_key="u1", role=TenantRole.GROWER, data=ZoneRainSkippedInput()
        )

    _skip()
    _run_chain()
    deferred = _task(db, "t_loam")
    _skip()
    _run_chain()

    assert deferred["watering_deferral"] is not None
    assert _task(db, "t_loam") == deferred
    events = list(db.collection(col.CARE_EVENTS).all())
    assert [(event["category"], event["location_key"]) for event in events] == [("rainfall", "loam")] * 2
    assert all(event.get("voided_at") is None for event in events)


def test_without_measured_rain_nothing_moves(db) -> None:  # noqa: ANN001
    before = [_task(db, key) for key in ("t_loam", "t_unknown")]

    _run_chain()

    assert [_task(db, key) for key in ("t_loam", "t_unknown")] == before
    # Both runs were computed and show demand; an empty balance would leave the tasks alone as well.
    demands = {row["run_key"]: row["deferral_net_demand_mm"] for row in _demands_of(db, today_utc())}
    assert set(demands) == {"run_loam", "run_unknown"}
    assert all(net > 0 for net in demands.values())


def test_the_claim_knows_whether_its_send_ran_to_the_end(db) -> None:  # noqa: ANN001
    claims, today = ArangoMorningClaimRepository(db), today_utc()
    yesterday = today - timedelta(days=1)

    assert claims.is_finished("dispatch_due_care", today) is False
    assert claims.claim("dispatch_due_care", yesterday) is True
    claims.finish("dispatch_due_care", yesterday)
    assert claims.is_finished("dispatch_due_care", yesterday) is True

    assert claims.claim("dispatch_due_care", today) is True
    assert claims.is_finished("dispatch_due_care", today) is False
    claims.finish("dispatch_due_care", today)
    assert claims.is_finished("dispatch_due_care", today) is True
    assert claims.is_finished("daily_summary", today) is False


def test_taken_back_it_is_due_again_and_stays_so_today(db) -> None:  # noqa: ANN001
    _measured(db, 0, 45.0)
    _run_chain()

    deps.get_watering_deferral_service().restore("t_loam", tenant_key=T)
    _run_chain()

    task = _task(db, "t_loam")
    assert task["due_date"][:10] == today_utc().isoformat()
    assert (task["watering_deferral"], task["deferral_restored_on"]) == (None, today_utc().isoformat())


def test_a_due_date_the_user_sets_replaces_the_deferral_in_the_store(db) -> None:  # noqa: ANN001
    """The task update has to store the cleared deferral, not drop it: a left-over one would move the task again."""
    _measured(db, 0, 45.0)
    _run_chain()
    service, repo = deps.get_task_service(), ArangoTaskRepository(db)
    task = repo.get_task_or_raise("t_loam")
    chosen = datetime.fromisoformat(_iso(today_utc() + timedelta(days=5)))

    service.update_task("t_loam", task.model_copy(update={"due_date": chosen}), previous=task.model_copy(deep=True))
    _run_chain()

    stored = repo.get_task_or_raise("t_loam")
    assert (stored.watering_deferral, stored.deferral_restored_on, stored.due_date) == (None, today_utc(), chosen)


_DAILY = {"schedule_mode": "interval", "interval_days": 1, "preferred_time": "08:00"}
_BASE = [{"fertilizer_key": "base_a", "ml_per_liter": 2.0}]
_CALMAG = [{"fertilizer_key": "calmag", "ml_per_liter": 0.5}]


def _grows(db: Any, run_key: str) -> None:
    """The run and its plant ten days into the vegetative phase, as ``create-plants`` and a phase change leave them.

    The generator asks for the phase since #3450: a plan waters by the entry that applies to it.
    """
    phase = {
        "current_phase_key": "in_vegetative",
        "current_phase_started_at": (datetime.now(UTC) - timedelta(days=10)).isoformat(),
    }
    db.collection(col.PHASE_DEFINITIONS).insert({"_key": "vegetative", "name": "vegetative"})
    db.collection(col.PHASE_SEQUENCE_ENTRIES).insert(
        {"_key": "in_vegetative", "phase_sequence_key": "seq", "phase_definition_key": "vegetative"}
    )
    started = (datetime.now(UTC) - timedelta(days=30)).isoformat()
    db.collection(col.PLANTING_RUNS).update({"_key": run_key, "started_at": started, **phase})
    db.collection(col.PLANT_INSTANCES).update({"_key": run_key.replace("run_", "p_"), **phase})


def _plan(db: Any, *channels: dict[str, Any], tenant_key: str = T, run_key: str = "run_loam", **entry: Any) -> None:
    """A nutrient plan with one phase entry, followed by the run on loam, whose plant is in that phase."""
    _grows(db, run_key)
    plan_key = f"plan_{run_key}"
    db.collection(col.NUTRIENT_PLANS).insert(
        {"_key": plan_key, "tenant_key": tenant_key, "name": "Plan", "watering_schedule": _DAILY}
    )
    db.collection(col.NUTRIENT_PLAN_PHASE_ENTRIES).insert(
        {
            "plan_key": plan_key,
            "phase_name": "vegetative",
            "sequence_order": 1,
            "week_start": 1,
            "week_end": 4,
            "delivery_channels": [
                {"application_method": "drench", "enabled": True, "schedule": _DAILY, **channel} for channel in channels
            ],
            **entry,
        }
    )
    deps.get_planting_run_repo().assign_nutrient_plan(run_key, plan_key, "u1")


def _plan_days(db: Any) -> dict[str, tuple[str, str, bool]]:
    """Channel (or ``-``) → day, status and deferral of every task the generator created."""
    rows = [row for row in db.collection(col.TASKS).all() if row["category"] == "feeding"]
    return {
        (row["name"].split(":")[2] if row["name"].count(":") == 3 else "-"): (
            row["due_date"][:16],
            row["status"],
            row.get("watering_deferral") is not None,
        )
        for row in rows
    }


class TestWateringPlanTasks:
    """acceptance-8: the generator's own tasks, the run's own plan, the real chain."""

    @staticmethod
    def _at_eight(offset: int) -> str:
        return f"{(today_utc() + timedelta(days=offset)).isoformat()}T08:00"

    def test_of_a_mixed_plan_only_the_plain_water_task_moves(self, db) -> None:  # noqa: ANN001
        _plan(
            db,
            {"channel_id": "tap"},
            {"channel_id": "calmag", "fertilizer_dosages": _CALMAG},
            {"channel_id": "base", "fertilizer_dosages": _BASE},
            reference_ec_ms=1.2,
        )
        assert generate_watering_tasks()["created"] == 3
        _measured(db, 0, 45.0)

        _run_chain()

        tasks = _plan_days(db)
        due = (self._at_eight(0), "pending", False)
        assert (tasks["calmag"], tasks["base"]) == (due, due)
        day, status, deferred = tasks["tap"]
        assert (day > self._at_eight(0), day[-5:], status, deferred) == (True, "08:00", "pending", True)

    @pytest.mark.parametrize(
        ("targets", "moves"),
        [
            ({}, True),
            ({"reference_ec_ms": 1.2}, False),
            ({"iron_ppm": 2.0}, False),
            ({"reference_ec_ms": 1.2, "target_calcium_ppm": 120.0}, False),
        ],
        ids=["no target", "EC target, no recipe yet", "iron target, no recipe yet", "CalMag doses"],
    )
    def test_a_channel_whose_phase_has_a_nutrient_target_runs(self, db, targets, moves: bool) -> None:  # noqa: ANN001
        _plan(db, {"channel_id": "tap"}, **targets)
        generate_watering_tasks()
        _measured(db, 0, 45.0)

        _run_chain()

        assert _plan_days(db)["tap"][2] is moves

    @pytest.mark.parametrize(("npk", "moves"), [([0, 0, 0], True), ([3, 1, 2], False)], ids=["water", "feeds"])
    def test_the_one_task_of_a_run_without_channels(self, db, npk: list[int], moves: bool) -> None:  # noqa: ANN001
        _plan(db, npk_ratio=npk)
        generate_watering_tasks()
        _measured(db, 0, 45.0)

        _run_chain()

        assert _plan_days(db)["-"][2] is moves

    def test_without_measured_rain_or_without_a_demand_record_it_stays_due(self, db) -> None:  # noqa: ANN001
        _plan(db, {"channel_id": "tap"})
        generate_watering_tasks()
        due = {"tap": (self._at_eight(0), "pending", False)}

        assert defer_watering_tasks()["failed"] == 0  # no demand record yet
        assert _plan_days(db) == due
        _run_chain()
        assert _plan_days(db) == due

    def test_another_tenants_task_and_plan_are_not_touched(self, db) -> None:  # noqa: ANN001
        """A task naming a foreign run, and a run whose stored plan is another tenant's."""
        _plan(db, {"channel_id": "tap"}, tenant_key="")  # a global plan: tenant B may read it as well
        generate_watering_tasks()
        (own,) = [row for row in db.collection(col.TASKS).all() if row["category"] == "feeding"]
        foreign = {k: v for k, v in own.items() if k not in ("_id", "_rev")} | {
            "_key": "foreign",
            "tenant_key": "ten_b",
        }
        db.collection(col.TASKS).insert(foreign)
        db.collection(col.TENANTS).insert(
            {"_key": "ten_b", "name": "B", "slug": "b", "tenant_type": "personal", "owner_user_key": "u2"}
            | {"status": "active"}
        )
        # Tenant B has a balance without demand for the run key, so only the owner of the run keeps its task in place.
        ArangoIrrigationDemandRepository(db).upsert(_no_demand("ten_b"))
        _measured(db, 0, 45.0)

        _run_chain()

        assert _task(db, own["_key"])["watering_deferral"] is not None
        assert _task(db, "foreign").get("watering_deferral") is None
        assert _task(db, "foreign")["due_date"] == own["due_date"]

        deps.get_watering_deferral_service().restore(own["_key"], tenant_key=T)
        db.collection(col.TASKS).update({"_key": own["_key"], "deferral_restored_on": None})
        db.collection(col.NUTRIENT_PLANS).update({"_key": "plan_run_loam", "tenant_key": "ten_b"})
        assert defer_watering_tasks()["failed"] == 0
        assert _task(db, own["_key"])["due_date"] == own["due_date"]

    def test_deferred_it_stands_alone_and_taken_back_it_stays_due(self, db) -> None:  # noqa: ANN001
        _plan(db, {"channel_id": "tap"})
        generate_watering_tasks()
        (task,) = [row for row in db.collection(col.TASKS).all() if row["category"] == "feeding"]
        # Missed two days ago, so today's due day would create a second one; one more is open from yesterday.
        for key, offset in ((task["_key"], -2), ("yesterday", -1)):
            day = today_utc() + timedelta(days=offset)
            fields = {"name": f"watering:run_loam:tap:{day.isoformat()}", "due_date": f"{self._at_eight(offset)}:00Z"}
            row = {k: v for k, v in task.items() if k not in ("_id", "_rev")} | fields | {"_key": key}
            db.collection(col.TASKS).insert(row, overwrite=True)
        _measured(db, 0, 45.0)

        _run_chain()
        assert generate_watering_tasks()["created"] == 0
        _run_chain()

        assert _task(db, task["_key"])["due_date"][:16] > self._at_eight(0)
        assert (_task(db, "yesterday")["status"], _task(db, "yesterday")["completed_at"] is not None) == (
            "skipped",
            True,
        )

        deps.get_watering_deferral_service().restore(task["_key"], tenant_key=T)
        assert generate_watering_tasks()["created"] == 0
        _run_chain()
        restored = _task(db, task["_key"])
        assert (restored["due_date"][:16], restored["watering_deferral"]) == (self._at_eight(-2), None)
        assert restored["deferral_restored_on"] == today_utc().isoformat()


class TestTheStatements:
    def test_the_selection(self, db) -> None:  # noqa: ANN001
        today = today_utc()
        tasks = db.collection(col.TASKS)
        tasks.truncate()
        deferral = {"original_due_date": _iso(today)}
        rows = {
            "due": _reminder("due", "p1", today),
            "overdue": _reminder("overdue", "p2", today - timedelta(days=3)),
            "naive": _reminder("naive", "p3", today, due_date=f"{today.isoformat()}T00:00:00"),
            "deferred": _reminder("deferred", "p4", today + timedelta(days=2), watering_deferral=deferral),
            "later": _reminder("later", "p5", today + timedelta(days=2)),
            "started": _reminder("started", "p6", today, status="in_progress", watering_deferral=deferral),
            "done": _reminder("done", "p7", today, status="completed", watering_deferral=deferral),
            "foreign": _reminder("foreign", "p8", today, tenant_key="ten_b"),
            "feeding": _reminder("feeding", "p9", today, name="p9 — fertilizing"),
            "undated": _reminder("undated", "p10", today, due_date=None),
        }
        for row in rows.values():
            tasks.insert(row)
        repo = ArangoTaskRepository(db)
        end_of_today = datetime(today.year, today.month, today.day, 23, 59, 59, tzinfo=UTC)

        selected = repo.list_deferrable_watering_tasks(tenant_key=T, due_until=end_of_today)
        assert {t.key for t in selected} == {"due", "overdue", "naive", "deferred"}
        assert {t.key for t in repo.list_deferred_watering_tasks(tenant_key=T)} == {"deferred", "started"}

    @pytest.mark.parametrize(
        "change",
        [{"status": "completed"}, {"due_date": "2026-01-01T00:00:00Z"}, {"deferral_restored_on": "2026-01-01"}],
        ids=["completed", "re-dated", "restored"],
    )
    def test_the_write_loses_to_a_change_since_the_read(self, db, change: dict[str, Any]) -> None:  # noqa: ANN001
        repo = ArangoTaskRepository(db)
        read = repo.get_task_or_raise("t_loam")
        db.collection(col.TASKS).update({"_key": "t_loam", **change})

        assert _write(repo, read) is None
        assert _task(db, "t_loam").get("watering_deferral") is None

    def test_the_write_touches_only_its_own_fields(self, db) -> None:  # noqa: ANN001
        repo = ArangoTaskRepository(db)
        read = repo.get_task_or_raise("t_loam")
        db.collection(col.TASKS).update({"_key": "t_loam", "assigned_to_user_key": "u2"})

        written = _write(repo, read)

        assert written is not None and written.assigned_to_user_key == "u2"
        assert written.watering_deferral is not None

    @pytest.mark.parametrize(
        "change",
        [
            {"status": "completed"},
            {"status": "in_progress"},
            {"due_date": "2026-01-01T00:00:00Z", "watering_deferral": {"original_due_date": "2025-12-30T00:00:00Z"}},
        ],
        ids=["completed", "started", "rain-deferred"],
    )
    def test_a_new_interval_loses_to_a_change_since_the_read(self, db, change: dict[str, Any]) -> None:  # noqa: ANN001
        """#1061: the task as read before is not written over what the user or the rain did meanwhile."""
        repo = ArangoTaskRepository(db)
        read = repo.get_task_or_raise("t_loam")
        db.collection(col.TASKS).update({"_key": "t_loam", **change})
        before = _task(db, "t_loam")

        moved = repo.write_pending_due_date(
            read, tenant_key=T, due_date=read.due_date + timedelta(days=9), instruction="every 9 days"
        )

        assert moved is None
        assert _task(db, "t_loam") == before

    def test_a_new_interval_writes_the_date_and_the_instruction_only(self, db) -> None:  # noqa: ANN001
        repo = ArangoTaskRepository(db)
        read = repo.get_task_or_raise("t_loam")
        db.collection(col.TASKS).update({"_key": "t_loam", "assigned_to_user_key": "u2"})
        before = _task(db, "t_loam")
        due = read.due_date + timedelta(days=9)

        moved = repo.write_pending_due_date(read, tenant_key=T, due_date=due, instruction="every 9 days")

        assert moved is not None and (moved.due_date, moved.instruction) == (due, "every 9 days")
        after = _task(db, "t_loam")
        changed = {name for name in before | after if before.get(name) != after.get(name)}
        assert {"due_date", "instruction"} <= changed <= {"due_date", "instruction", "updated_at", "_rev"}

    @pytest.mark.parametrize(("stored", "written"), [("in_progress", True), ("completed", False)])
    def test_later_on_a_started_task_does_not_open_a_completed_one(self, db, stored: str, written: bool) -> None:  # noqa: ANN001
        repo = ArangoTaskRepository(db)
        db.collection(col.TASKS).update({"_key": "t_loam", "status": "in_progress"})
        read = repo.get_task_or_raise("t_loam")
        db.collection(col.TASKS).update({"_key": "t_loam", "status": stored})

        moved = repo.write_watering_deferral(
            read,
            tenant_key=T,
            due_date=read.due_date + timedelta(days=2),
            deferral=None,
            restored_on=None,
            status=read.status,
        )

        assert (moved is not None) is written
        assert _task(db, "t_loam")["status"] == stored

    def test_a_claim_is_given_once_per_day_and_kind(self, db) -> None:  # noqa: ANN001
        claims, today = ArangoMorningClaimRepository(db), today_utc()

        assert claims.claim("dispatch_due_care", today)
        assert not claims.claim("dispatch_due_care", today)
        assert claims.claim("daily_summary", today)
        assert claims.claim("dispatch_due_care", today + timedelta(days=1))
        assert not claims.claim("dispatch_due_care", today)
        claims.release("daily_summary", today)
        assert claims.claim("daily_summary", today)

    def test_two_overlapping_computations_store_one_record(self, db, monkeypatch) -> None:  # noqa: ANN001
        demand = IrrigationDemand(
            tenant_key=T,
            site_key="s1",
            run_key="run_loam",
            demand_date=today_utc(),
            et0_mm=4.0,
            et_method="hargreaves",
            weather_source="open-meteo",
            kc_used=1.0,
            etc_mm=4.0,
            net_demand_mm=4.0,
            net_demand_mm_capped=4.0,
            recommended_volume_liters=0.0,
        )
        repo = ArangoIrrigationDemandRepository(db)
        repo.upsert(demand)
        # The twin looked the record up before the first insert was there.
        find, answers = repo._find_existing, iter([None])
        monkeypatch.setattr(repo, "_find_existing", lambda d: _first_none(answers, find, d))

        repo.upsert(demand.model_copy(update={"net_demand_mm": 3.0}))

        (row,) = db.collection(col.IRRIGATION_DEMANDS).all()
        assert row["net_demand_mm"] == 3.0
        assert db.collection(col.DEMAND_FOR_RUN).count() == 1


def _no_demand(tenant_key: str) -> IrrigationDemand:
    return IrrigationDemand(
        tenant_key=tenant_key,
        site_key="s1",
        run_key="run_loam",
        demand_date=today_utc(),
        et0_mm=4.0,
        et_method="hargreaves",
        weather_source="open-meteo",
        kc_used=1.0,
        etc_mm=4.0,
        net_demand_mm=0.0,
        net_demand_mm_capped=0.0,
        recommended_volume_liters=0.0,
        deferral_net_demand_mm=0.0,
    )


def _first_none(answers: Any, find: Any, demand: IrrigationDemand) -> IrrigationDemand | None:
    """``None`` on the first call, the real lookup afterwards."""
    missing = object()
    return find(demand) if next(answers, missing) is missing else None


def _write(repo: ArangoTaskRepository, task: Any) -> Any:
    return repo.write_watering_deferral(
        task,
        tenant_key=T,
        due_date=task.due_date + timedelta(days=1),
        deferral=WateringDeferral(original_due_date=task.due_date),
        restored_on=None,
    )
