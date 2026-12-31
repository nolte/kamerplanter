"""F-54 — the statement behind the tank overview, measured on ArangoDB."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest
from arango import ArangoClient

from app.common.enums import MaintenanceType
from app.data_access.arango import collections as col
from app.data_access.arango.tank_repository import ArangoTankRepository
from app.domain.engines.tank_engine import TankEngine
from app.domain.services.tank_service import TankService
from tests.support.arango_integration import ARANGO_PASSWORD, ARANGO_URL, ARANGO_USERNAME, run_database_name

pytestmark = [
    pytest.mark.usefixtures("arango_db"),
    pytest.mark.allow_db_connection("F-54 measures the AQL of the tank overview"),
]

_DB_NAME = run_database_name("tank_overview_reads")
T = "ten_a"
OTHER = "ten_b"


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


def _tank(key: str, tenant: str = T, **fields: Any) -> dict[str, Any]:
    return {"_key": key, "tenant_key": tenant, "name": key, "tank_type": "nutrient", "volume_liters": 100, **fields}


def _state(tank: str, day: int, **levels: float) -> dict[str, Any]:
    return {"tank_key": tank, "recorded_at": f"2026-04-{day:02d}T09:00:00+00:00", **levels}


def _schedule(key: str, tank: str, kind: str, **fields: Any) -> dict[str, Any]:
    base = {"_key": key, "tank_key": tank, "maintenance_type": kind, "interval_days": 7, "reminder_days_before": 2}
    return base | {"is_active": True, "priority": "medium"} | fields


def _log(tank: str, kind: str, day: int) -> dict[str, Any]:
    return {"tank_key": tank, "maintenance_type": kind, "performed_at": f"2026-04-{day:02d}T09:00:00+00:00"}


def _seed(database: Any) -> None:
    def insert(name: str, *rows: dict[str, Any]) -> None:
        database.collection(name).insert_many(list(rows), raise_on_document_error=True)

    # ``old`` was stored before the threshold existed; ``strict`` has one of its own.
    insert(
        col.TANKS, _tank("old"), _tank("strict", low_threshold_percent=50), _tank("unmeasured"), _tank("foreign", OTHER)
    )
    insert(
        col.TANK_STATES,
        _state("old", 1, fill_level_percent=90, fill_level_liters=90),
        _state("old", 5, fill_level_percent=15),
        # The newest reading knows neither percent nor litres, the one before only litres.
        _state("old", 8, fill_level_liters=60),
        _state("old", 9, ph=6),
        _state("strict", 5, fill_level_percent=45),
        _state("unmeasured", 5, ph=6),
        _state("foreign", 5, fill_level_percent=1),
    )
    insert(
        col.MAINTENANCE_SCHEDULES,
        _schedule("change", "old", "water_change"),
        _schedule("off", "old", "cleaning", is_active=False),
        _schedule("never", "strict", "cleaning"),
        _schedule("theirs", "foreign", "cleaning"),
    )
    insert(
        col.MAINTENANCE_LOGS,
        _log("old", "water_change", 2),
        _log("old", "water_change", 6),
        _log("old", "cleaning", 7),
        _log("foreign", "cleaning", 7),
    )


def _at(day: int) -> datetime:
    return datetime(2026, 4, day, 9, tzinfo=UTC)


def test_percent_and_litres_come_from_the_latest_reading_that_carries_them(db) -> None:
    readings = {r.tank_key: r for r in ArangoTankRepository(db).list_readings(tenant_key=T)}

    assert set(readings) == {"old", "strict", "unmeasured"}
    old = readings["old"]
    assert (old.fill_level_percent, old.fill_percent_at) == (15, _at(5))
    assert (old.fill_level_liters, old.fill_liters_at) == (60, _at(8))
    unmeasured = readings["unmeasured"]
    assert (unmeasured.fill_level_percent, unmeasured.fill_percent_at) == (None, None)


def test_only_active_schedules_and_the_last_log_of_a_kind_count(db) -> None:
    readings = {r.tank_key: r for r in ArangoTankRepository(db).list_readings(tenant_key=T)}

    assert [s.key for s in readings["old"].schedules] == ["change"]
    assert readings["old"].last_performed[MaintenanceType.WATER_CHANGE] == _at(6)
    assert (readings["strict"].last_performed, readings["unmeasured"].schedules) == ({}, [])


@pytest.mark.parametrize("tenant", [T, OTHER])
def test_low_agrees_with_the_number_of_the_summary(db, tenant: str) -> None:
    repo = ArangoTankRepository(db)
    overview = TankService(repo, TankEngine()).get_overview(tenant_key=tenant)
    assert sum(tank.is_low for tank in overview.items) == repo.count_below_threshold(tenant) > 0


def test_no_garden_reads_nothing(db) -> None:
    with pytest.raises(ValueError, match="tenant"):
        ArangoTankRepository(db).list_readings(tenant_key="")
