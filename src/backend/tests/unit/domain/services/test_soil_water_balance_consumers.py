"""F-29 acceptance-7 — zone status and the ET watering volume follow the new demand (REQ-037 v1.6).

Two worked examples with a store of C = 48 mm (loam, 30 cm) on a 2 m² bed, each through the readers' own code:

* **with demand** — start 28.8 mm, ETc 4.4 mm → end 24.4 mm, depletion 23.6 mm ≥ 19.2 mm → 23.6 mm, 47.2 l;
* **without demand** — start 48 mm (after rain), ETc 4.0 mm → end 44 mm, depletion 4 mm < 19.2 mm → 0 mm, 0 l.

The zone reads ``net_demand_mm`` × ``area_m2`` per bed (``bed_demands`` → :func:`zone_demand`); the ET volume reads the
run's ``recommended_volume_liters`` (``WateringService._latest_irrigation_demand_ml``) and splits it over the plants.

These are the numbers. That a look-ahead record is never read as the day's demand — also one dated **today** —
is decided by the statements of ``get_latest_for_run`` and ``bed_demands``; they are pinned in
``tests/unit/data_access/arango/`` and run on ArangoDB, through ``IrrigationZoneService.zone_status`` and the
``by_demand`` round, in ``tests/integration/test_irrigation_demand_lookahead_reads.py``. The in-memory double here
mirrors that rule.
"""

from __future__ import annotations

from datetime import timedelta
from types import SimpleNamespace

import pytest

from app.common.datetimes import today_utc
from app.common.enums import IrrigationZoneType
from app.domain.calculators.irrigation_zone_demand_calculator import BedDemand, newest_demand_per_bed, zone_demand
from app.domain.engines.soil_water_balance_engine import StoreDay, step_store
from app.domain.engines.watering_engine import WateringEngine
from app.domain.engines.watering_volume_engine import WateringVolumeEngine
from app.domain.models.irrigation_demand import IrrigationDemand
from app.domain.services.watering_service import WateringService
from tests.support.soil_water_balance_doubles import InMemoryIrrigationDemandRepo

C = 48.0
AREA = 2.0


def _record(*, start: float, etc: float, day_offset: int = 0, lookahead: bool = False) -> IrrigationDemand:
    day = today_utc() + timedelta(days=day_offset)
    step = step_store(start, C, StoreDay(day=day, etc_mm=etc))
    return IrrigationDemand(
        tenant_key="t1",
        site_key="site1",
        run_key="run1",
        demand_date=day,
        et0_mm=etc,
        et_method="hargreaves",
        kc_used=1.0,
        etc_mm=etc,
        net_demand_mm=step.net_demand_mm,
        net_demand_mm_capped=step.net_demand_mm,
        recommended_volume_liters=round(step.net_demand_mm * AREA, 2),
        area_m2=AREA,
        balance_tier="soil_texture",
        capacity_mm=C,
        store_start_mm=step.store_start_mm,
        store_end_mm=step.store_end_mm,
        is_lookahead=lookahead,
    )


WITH_DEMAND = {"start": 28.8, "etc": 4.4}
WITHOUT_DEMAND = {"start": 48.0, "etc": 4.0}


class TestTheWorkedExamples:
    def test_with_demand(self) -> None:
        record = _record(**WITH_DEMAND)
        assert (record.store_end_mm, record.net_demand_mm, record.recommended_volume_liters) == (24.4, 23.6, 47.2)

    def test_without_demand(self) -> None:
        record = _record(**WITHOUT_DEMAND)
        assert (record.store_end_mm, record.net_demand_mm, record.recommended_volume_liters) == (44.0, 0.0, 0.0)


def _bed(record: IrrigationDemand) -> BedDemand:
    """The row ``ArangoIrrigationZoneRepository.bed_demands`` maps a record to."""
    return BedDemand(
        location_key="loc1",
        net_demand_mm=record.net_demand_mm,
        area_m2=record.area_m2,
        demand_date=record.demand_date,
    )


class TestZoneStatus:
    @pytest.mark.parametrize(
        ("example", "net", "gross"),
        [(WITH_DEMAND, 47.2, 52.44), (WITHOUT_DEMAND, 0.0, 0.0)],
        ids=["with-demand", "without-demand"],
    )
    def test_the_zone_litres_of_the_day(self, example, net, gross) -> None:  # noqa: ANN001
        beds = newest_demand_per_bed([_bed(_record(**example))])
        demand = zone_demand(IrrigationZoneType.DRIP, 0.9, beds)
        assert (demand.net_liters, demand.gross_liters, demand.bed_count) == (net, gross, 1)


class _RunRepo:
    def get_runs_for_plant(self, plant_key, *, include_detached):  # noqa: ANN001, ANN202, ARG002
        return [SimpleNamespace(key="run1")]

    def get_run_plants(self, run_key, include_detached=False):  # noqa: ANN001, ANN202, ARG002
        return [{"_key": "pl1"}, {"_key": "pl2"}]


def _volume_ml(demands: InMemoryIrrigationDemandRepo) -> float | None:
    service = WateringService(
        repo=SimpleNamespace(),
        engine=WateringEngine(),
        site_repo=SimpleNamespace(),
        run_repo=_RunRepo(),
        volume_engine=WateringVolumeEngine(),
        irrigation_demand_repo=demands,
    )
    return service._latest_irrigation_demand_ml(SimpleNamespace(key="p1"), "t1")  # noqa: SLF001


class TestEtWateringVolume:
    @pytest.mark.parametrize(
        ("example", "ml"),
        [(WITH_DEMAND, 23_600.0), (WITHOUT_DEMAND, 0.0)],
        ids=["with-demand", "without-demand"],
    )
    def test_the_runs_litres_split_over_its_two_plants(self, example, ml) -> None:  # noqa: ANN001
        assert _volume_ml(InMemoryIrrigationDemandRepo([_record(**example)])) == pytest.approx(ml)

    def test_a_look_ahead_day_dated_today_is_never_the_latest_demand(self) -> None:
        # Yesterday's following day carries today's date until today's computation runs.
        demands = InMemoryIrrigationDemandRepo(
            [_record(**WITHOUT_DEMAND, day_offset=-1), _record(start=10.0, etc=5.0, lookahead=True)]
        )
        assert _volume_ml(demands) == 0.0

    def test_a_look_ahead_day_dated_today_alone_gives_no_volume(self) -> None:
        assert _volume_ml(InMemoryIrrigationDemandRepo([_record(start=10.0, etc=5.0, lookahead=True)])) is None
