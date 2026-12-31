"""F-54 — the statement behind the tank overview, measured on ArangoDB."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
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
#: A garden whose tanks Home Assistant has reported on for a while.
LONG = "ten_long"
LONG_STATES = 3000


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
    insert(col.TANKS, *(_tank(key, LONG) for key in ("percent", "liters", "ph_only", "one_second")))
    begin = datetime(2026, 1, 1, tzinfo=UTC)
    for tank, metric in (("percent", "fill_level_percent"), ("liters", "fill_level_liters"), ("ph_only", "ph")):
        insert(
            col.TANK_STATES,
            *(
                {"tank_key": tank, "recorded_at": (begin + timedelta(minutes=5 * i)).isoformat(), metric: 7}
                for i in range(LONG_STATES)
            ),
        )
    # The two spellings the writers leave: the base repository's and Pydantic's. As text the older one is the last.
    insert(
        col.TANK_STATES,
        {"tank_key": "one_second", "recorded_at": "2026-04-05T09:00:00.500000+00:00", "fill_level_percent": 80},
        {"tank_key": "one_second", "recorded_at": "2026-04-05T09:00:00Z", "fill_level_percent": 10},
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


def test_two_readings_in_one_second_are_ordered_by_the_instant(db) -> None:
    repo = ArangoTankRepository(db)
    readings = {r.tank_key: r for r in repo.list_readings(tenant_key=LONG)}

    assert readings["one_second"].fill_level_percent == 80
    # Only ``percent`` (7 %) is low.
    assert repo.count_below_threshold(LONG) == 1


class _RecordingAql:
    """Hands every statement on and keeps it."""

    def __init__(self, db: Any) -> None:
        self._db = db
        self.aql = self
        self.statements: list[tuple[str, dict[str, Any]]] = []

    def __getattr__(self, name: str) -> Any:
        return getattr(self._db, name)

    def execute(self, query: str, bind_vars: dict[str, Any]) -> Any:
        self.statements.append((query, bind_vars))
        return self._db.aql.execute(query, bind_vars=bind_vars)


@pytest.mark.parametrize("read", ["list_readings", "count_below_threshold"])
def test_the_latest_level_is_found_without_reading_every_state(db, read: str) -> None:
    """The count runs with every dashboard summary, and a year of five-minute states is 105 000 rows per tank.

    ``ph_only`` never reported a level: the search must not walk its states to find that out.
    """
    recording = _RecordingAql(db)
    getattr(ArangoTankRepository(recording), read)(tenant_key=LONG)
    [(query, bind_vars)] = recording.statements

    nodes = [n for n in db.aql.explain(query, bind_vars=bind_vars)["nodes"] if n.get("collection") == col.TANK_STATES]
    assert {n["type"] for n in nodes} == {"IndexNode"}
    assert ["tank_key", "recorded_at"] in [index["fields"] for n in nodes for index in n["indexes"]]

    statistics = db.aql.execute(query, bind_vars=bind_vars, profile=True).statistics()
    assert statistics["scanned_index"] + statistics["scanned_full"] < 100
