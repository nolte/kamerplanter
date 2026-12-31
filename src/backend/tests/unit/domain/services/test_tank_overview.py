"""F-54 — the tanks of a garden with fill level and next maintenance step, for the dashboard widget (REQ-014 §3)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import MagicMock

from app.common.enums import MaintenanceStatus, MaintenanceType
from app.domain.engines.tank_engine import TankEngine
from app.domain.models.tank import MaintenanceSchedule, TankReading
from app.domain.services.tank_service import TankService

NOW = datetime.now(UTC)


def _reading(name: str, percent: float | None = 80, **fields: Any) -> TankReading:
    return TankReading(tank_key=name.lower(), tank_name=name, fill_level_percent=percent, **fields)


def _schedule(maintenance: MaintenanceType = MaintenanceType.CLEANING) -> MaintenanceSchedule:
    return MaintenanceSchedule(maintenance_type=maintenance, interval_days=10, reminder_days_before=2)


def _service(*readings: TankReading) -> TankService:
    repo = MagicMock()
    repo.list_readings.return_value = list(readings)
    return TankService(repo, TankEngine())


def _names(service: TankService, **settings: Any) -> list[str]:
    return [tank.tank_name for tank in service.get_overview(tenant_key="t", **settings).items]


def test_the_garden_is_named_to_the_read() -> None:
    service = _service()
    service.get_overview(tenant_key="ten_a")
    service._repo.list_readings.assert_called_once_with(tenant_key="ten_a")  # type: ignore[attr-defined]


def test_low_follows_the_threshold_of_the_tank() -> None:
    service = _service(
        _reading("At", 20), _reading("Below", 19.9), _reading("Own", 35, low_threshold_percent=40), _reading("No", None)
    )
    low = {tank.tank_name: tank.is_low for tank in service.get_overview(tenant_key="t").items}
    assert low == {"At": False, "Below": True, "Own": True, "No": False}


def test_a_tank_names_its_most_pressing_step() -> None:
    tank = _reading(
        "Tank",
        schedules=[_schedule(), _schedule(MaintenanceType.WATER_CHANGE)],
        last_performed={
            MaintenanceType.CLEANING: NOW - timedelta(days=9),
            MaintenanceType.WATER_CHANGE: NOW - timedelta(days=11),
        },
    )
    (shown,) = _service(tank).get_overview(tenant_key="t").items
    assert shown.next_step is not None
    assert shown.next_step["maintenance_type"] == "water_change"
    assert shown.next_step["status"] == MaintenanceStatus.OVERDUE


def test_without_a_schedule_there_is_no_step() -> None:
    (shown,) = _service(_reading("Tank")).get_overview(tenant_key="t").items
    assert shown.next_step is None


def test_only_conspicuous_keeps_low_overdue_and_never_performed() -> None:
    def cleaned(days_ago: int) -> dict[str, Any]:
        last = {MaintenanceType.CLEANING: NOW - timedelta(days=days_ago)}
        return {"schedules": [_schedule()], "last_performed": last}

    service = _service(
        _reading("Fine", **cleaned(1)),
        _reading("Soon", **cleaned(9)),
        _reading("Overdue", **cleaned(11)),
        _reading("Never", schedules=[_schedule()]),
        _reading("Low", 5),
        _reading("Unknown", None),
    )

    assert sorted(_names(service, only_conspicuous=True)) == ["Low", "Never", "Overdue"]
    overview = service.get_overview(tenant_key="t", only_conspicuous=True)
    assert (overview.total, overview.tanks_total) == (3, 6)


def test_what_needs_attention_is_not_cut_off() -> None:
    """More tanks than the widget shows: the ones to act on come first, the rest by name."""
    service = _service(_reading("a"), _reading("C"), _reading("B"), _reading("z", 5))
    overview = service.get_overview(tenant_key="t", limit=3)
    assert [tank.tank_name for tank in overview.items] == ["z", "a", "B"]
    assert overview.total == 4
