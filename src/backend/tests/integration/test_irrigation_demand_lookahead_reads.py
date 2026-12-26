"""F-29 review M1/M2 — look-ahead records are never "the day's demand", on ArangoDB (production schema).

Since REQ-037 v1.6 the task stores following days of the look-ahead as records of their own (``is_lookahead ==
true``) under their own date. Before the first computation of a day — or while a site is skipped — yesterday's
following day carries **today's** date, so a date bound alone does not keep it out. Measured here through the real
statements, not a double:

* ``ArangoIrrigationDemandRepository.get_latest_for_run`` (the ET watering volume): a look-ahead record dated today,
  alone or beside an actual record of the day before, is not read; a record written before F-29 (no flag) is;
* ``ArangoIrrigationZoneRepository.bed_demands`` through ``IrrigationZoneService.zone_status`` (the zone's litres of
  the day) and through the ``by_demand`` watering round (the window of the last days);
* ``delete_stale_lookahead`` removes the look-ahead records of the run outside the kept days, with their edges, and
  leaves actual records and the kept following days alone.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from arango import ArangoClient

from app.common.enums import TenantRole
from app.data_access.arango import collections as col
from app.data_access.arango.care_event_repository import ArangoCareEventRepository
from app.data_access.arango.garden_object_repository import ArangoGardenObjectRepository
from app.data_access.arango.irrigation_demand_repository import ArangoIrrigationDemandRepository
from app.data_access.arango.irrigation_zone_repository import ArangoIrrigationZoneRepository
from app.data_access.arango.site_repository import ArangoSiteRepository
from app.domain.models.irrigation_demand import IrrigationDemand
from app.domain.models.irrigation_zone import IrrigationZoneInput, ZoneWateringInput
from app.domain.services.irrigation_zone_service import IrrigationZoneService
from tests.support.arango_integration import ARANGO_PASSWORD, ARANGO_URL, ARANGO_USERNAME, run_database_name

pytestmark = pytest.mark.usefixtures("arango_db")

TEST_DATABASE = run_database_name("irrigation_demand_lookahead_reads")
A = "ten_a"
USER = "u_sabine"
_BOUNDARY = {"kind": "rect", "origin": [0, 0], "width_m": 20, "length_m": 20, "rotation_deg": 0}

_TOUCHED = (
    col.SITES,
    col.LOCATIONS,
    col.IRRIGATION_ZONES,
    col.IRRIGATION_DEMANDS,
    col.PLANTING_RUNS,
    col.CARE_EVENTS,
    col.WATERING_EVENTS,
    col.TASKS,
    col.LOCATION_TYPES,
    col.USERS,
    col.CONTAINS,
    col.HAS_IRRIGATION_ZONE,
    col.HAS_IRRIGATION_DEMAND,
    col.DEMAND_FOR_RUN,
    col.ZONE_COVERS,
    col.ZONE_SUPPLIED_BY,
    col.ZONE_ACTUATED_BY,
    col.CARE_EVENT_AT,
)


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


def _bed(key: str, x: float) -> dict[str, Any]:
    return {
        "_key": key,
        "site_key": "site_a",
        "name": key,
        "location_type_key": "bed",
        "area_m2": 1.0,
        "depth": 0,
        "path": key,
        "bed_status": "active",
        "geometry": {"kind": "rect", "origin": [x, 1], "width_m": 1, "length_m": 1, "rotation_deg": 0},
    }


@pytest.fixture
def db(database):
    for name in _TOUCHED:
        database.collection(name).truncate()
    database.collection(col.USERS).insert({"_key": USER, "display_name": "Sabine"})
    database.collection(col.LOCATION_TYPES).insert({"_key": "bed", "name": "Bed", "is_bed": True})
    database.collection(col.SITES).insert(
        {
            "_key": "site_a",
            "tenant_key": A,
            "name": "site_a",
            "type": "outdoor",
            "total_area_m2": 0.0,
            "timezone": "UTC",
            "plan": {"boundary": _BOUNDARY, "plan_revision": 3, "north_angle_deg": 0.0},
        }
    )
    for index, key in enumerate(("bed_1", "bed_2")):
        database.collection(col.LOCATIONS).insert(_bed(key, 1 + index * 4))
        database.collection(col.CONTAINS).insert({"_from": "sites/site_a", "_to": f"locations/{key}"})
    for run, bed in (("run_1", "bed_1"), ("run_2", "bed_2")):
        database.collection(col.PLANTING_RUNS).insert({"_key": run, "tenant_key": A, "name": run, "location_key": bed})
    return database


def _today() -> date:
    return datetime.now(UTC).date()


def _demand(run: str, day: date, mm: float, *, lookahead: bool) -> IrrigationDemand:
    return IrrigationDemand(
        tenant_key=A,
        site_key="site_a",
        run_key=run,
        demand_date=day,
        et0_mm=4.0,
        et_method="hargreaves",
        kc_used=1.0,
        etc_mm=4.0,
        net_demand_mm=mm,
        net_demand_mm_capped=mm,
        recommended_volume_liters=mm,
        area_m2=1.0,
        balance_tier="soil_texture",
        capacity_mm=48.0,
        store_start_mm=20.0,
        store_end_mm=48.0 - mm,
        is_lookahead=lookahead,
    )


def _store(db, *demands: IrrigationDemand) -> None:
    repo = ArangoIrrigationDemandRepository(db)
    for demand in demands:
        repo.upsert(demand)


def _store_pre_f29(db, run: str, day: date, mm: float) -> None:
    """A record as the task wrote it before F-29: no ``is_lookahead`` attribute at all."""
    document = _demand(run, day, mm, lookahead=False).model_dump(mode="json", by_alias=True, exclude_none=True)
    document.pop("_key", None)
    document.pop("is_lookahead")
    db.collection(col.IRRIGATION_DEMANDS).insert(document)


def _service(db) -> IrrigationZoneService:
    return IrrigationZoneService(
        ArangoIrrigationZoneRepository(db),
        ArangoSiteRepository(db),
        ArangoGardenObjectRepository(db),
        ArangoCareEventRepository(db),
    )


def _zone(db) -> str:
    service = _service(db)
    view = service.create_zone("site_a", tenant_key=A, role=TenantRole.GROWER, data=IrrigationZoneInput(name="Süd"))
    key = view.zone.key or ""
    service.replace_locations(key, tenant_key=A, role=TenantRole.GROWER, location_keys=["bed_1", "bed_2"])
    return key


class TestTheLatestDemandOfARun:
    def _latest(self, db) -> IrrigationDemand | None:
        return ArangoIrrigationDemandRepository(db).get_latest_for_run("run_1", A, on_or_before=_today())

    def test_a_look_ahead_record_dated_today_alone_is_no_demand(self, db) -> None:
        _store(db, _demand("run_1", _today(), 30.0, lookahead=True))

        assert self._latest(db) is None

    def test_beside_an_actual_record_of_yesterday_yesterdays_is_read(self, db) -> None:
        yesterday = _today() - timedelta(days=1)
        _store(db, _demand("run_1", yesterday, 3.0, lookahead=False), _demand("run_1", _today(), 30.0, lookahead=True))

        latest = self._latest(db)

        assert latest is not None and (latest.demand_date, latest.net_demand_mm) == (yesterday, 3.0)

    def test_a_record_written_before_f29_has_no_flag_and_is_read(self, db) -> None:
        _store_pre_f29(db, "run_1", _today(), 5.0)

        latest = self._latest(db)

        assert latest is not None and (latest.demand_date, latest.net_demand_mm) == (_today(), 5.0)


class TestTheSiteList:
    def test_today_and_the_following_days_of_the_own_site_only(self, db) -> None:
        """F-31: what ``GET /sites/{key}/water-balance`` reads - by run, then by day; nothing before today."""
        today = _today()
        _store(
            db,
            _demand("run_2", today, 1.0, lookahead=False),
            _demand("run_1", today + timedelta(days=1), 30.0, lookahead=True),
            _demand("run_1", today, 3.0, lookahead=False),
            _demand("run_1", today - timedelta(days=1), 2.0, lookahead=False),
        )
        repo = ArangoIrrigationDemandRepository(db)

        found = repo.list_for_site_from("site_a", tenant_key=A, from_day=today)

        assert [(d.run_key, d.demand_date, d.is_lookahead) for d in found] == [
            ("run_1", today, False),
            ("run_1", today + timedelta(days=1), True),
            ("run_2", today, False),
        ]
        assert repo.list_for_site_from("site_a", tenant_key="ten_b", from_day=today) == []
        assert repo.list_for_site_from("site_b", tenant_key=A, from_day=today) == []


class TestTheZoneReads:
    def test_a_look_ahead_record_dated_today_is_no_demand_of_the_day(self, db) -> None:
        zone = _zone(db)
        _store(db, _demand("run_1", _today(), 30.0, lookahead=True))

        status = _service(db).zone_status(zone, tenant_key=A, now=datetime.now(UTC))

        assert (status.demand_liters_today, status.demand_gross_liters_today) == (None, None)

    def test_the_actual_record_of_today_is_the_demand_of_the_day(self, db) -> None:
        zone = _zone(db)
        _store(db, _demand("run_1", _today(), 2.0, lookahead=False))
        _store_pre_f29(db, "run_2", _today(), 1.0)

        status = _service(db).zone_status(zone, tenant_key=A, now=datetime.now(UTC))

        assert status.demand_liters_today == 3.0

    def test_a_by_demand_round_divides_by_yesterdays_actual_demand_not_todays_look_ahead(self, db) -> None:
        zone = _zone(db)
        yesterday = _today() - timedelta(days=1)
        _store(
            db,
            _demand("run_1", yesterday, 3.0, lookahead=False),
            _demand("run_2", yesterday, 1.0, lookahead=False),
            _demand("run_2", _today(), 45.0, lookahead=True),  # yesterday's following day, not computed yet
        )

        result = _service(db).log_watering(
            zone,
            tenant_key=A,
            user_key=USER,
            role=TenantRole.GROWER,
            data=ZoneWateringInput(volume_liters=8, allocation="by_demand"),
        )

        assert {share.location_key: share.liters for share in result.shares} == {"bed_1": 6.0, "bed_2": 2.0}


class TestDeleteStaleLookahead:
    def test_a_passed_following_day_and_one_beyond_the_horizon_go_with_their_edges(self, db) -> None:
        today = _today()
        _store(
            db,
            _demand("run_1", today - timedelta(days=2), 3.0, lookahead=False),
            _demand("run_1", today - timedelta(days=1), 9.0, lookahead=True),  # passed, never computed as actual
            _demand("run_1", today, 4.0, lookahead=False),
            _demand("run_1", today + timedelta(days=1), 5.0, lookahead=True),
            _demand("run_1", today + timedelta(days=5), 6.0, lookahead=True),  # beyond a 3-day horizon
            _demand("run_2", today - timedelta(days=1), 7.0, lookahead=True),  # another run: not this call's
        )

        removed = ArangoIrrigationDemandRepository(db).delete_stale_lookahead(
            "site_a", "run_1", A, keep_from=today, keep_to=today + timedelta(days=3)
        )

        assert removed == 2
        left = {(d["run_key"], d["demand_date"]) for d in db.collection(col.IRRIGATION_DEMANDS).all()}
        assert left == {
            ("run_1", (today - timedelta(days=2)).isoformat()),
            ("run_1", today.isoformat()),
            ("run_1", (today + timedelta(days=1)).isoformat()),
            ("run_2", (today - timedelta(days=1)).isoformat()),
        }
        ids = {d["_id"] for d in db.collection(col.IRRIGATION_DEMANDS).all()}
        for edges in (col.HAS_IRRIGATION_DEMAND, col.DEMAND_FOR_RUN):
            assert {edge["_to"] for edge in db.collection(edges).all()} == ids
