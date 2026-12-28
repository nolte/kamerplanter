"""A partial schedule update is judged by the model's rule, against the stored half.

The request schema cannot check a partial update: only one of the two numbers
arrives. The service therefore judges the merged schedule, and it reads the
rule from its owner, ``maintenance_schedule_violation`` (#3396), so that
creating and changing a schedule cannot come to answer differently.
"""

from __future__ import annotations

import pytest

from app.common.enums import MaintenanceType, TankType
from app.common.exceptions import ValidationError
from app.domain.models.tank import MaintenanceSchedule, Tank
from app.domain.services import tank_service
from app.domain.services.tank_service import TankService


class _Repo:
    def __init__(self) -> None:
        self.tank = Tank(_key="tank_a", tenant_key="t_a", name="A", tank_type=TankType.NUTRIENT, volume_liters=10)
        self.schedule = MaintenanceSchedule(
            _key="s_a",
            tank_key="tank_a",
            maintenance_type=MaintenanceType.CLEANING,
            interval_days=14,
            reminder_days_before=5,
        )
        self.written: list[MaintenanceSchedule] = []

    def get_or_raise(self, key: str) -> Tank:
        return self.tank

    def get_schedule_or_raise(self, key: str) -> MaintenanceSchedule:
        return self.schedule

    def update_schedule(self, key: str, schedule: MaintenanceSchedule) -> MaintenanceSchedule:
        self.written.append(schedule)
        return schedule


def _service() -> tuple[TankService, _Repo]:
    repo = _Repo()
    return TankService(repo, None), repo  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "change",
    [{"interval_days": 5}, {"interval_days": 3}, {"reminder_days_before": 14}],
    ids=["interval_equals_stored_lead", "interval_below_stored_lead", "lead_equals_stored_interval"],
)
def test_one_half_that_does_not_fit_the_stored_other_half_is_refused(change: dict) -> None:
    service, repo = _service()

    with pytest.raises(ValidationError, match="must be less than interval_days"):
        service.update_schedule("tank_a", "s_a", change, tenant_key="t_a")

    assert repo.written == []


def test_one_half_that_fits_the_stored_other_half_is_written() -> None:
    service, repo = _service()

    service.update_schedule("tank_a", "s_a", {"interval_days": 6}, tenant_key="t_a")

    assert [(s.interval_days, s.reminder_days_before) for s in repo.written] == [(6, 5)]


def test_the_verdict_is_the_models(monkeypatch: pytest.MonkeyPatch) -> None:
    """The service states no rule of its own: what the owner says is what is raised."""
    asked: list[tuple[int, int]] = []

    def owner(*, interval_days: int, reminder_days_before: int) -> str | None:
        asked.append((interval_days, reminder_days_before))
        return "the owner refuses"

    monkeypatch.setattr(tank_service, "maintenance_schedule_violation", owner)
    service, repo = _service()

    with pytest.raises(ValidationError, match="the owner refuses"):
        service.update_schedule("tank_a", "s_a", {"interval_days": 30}, tenant_key="t_a")

    assert asked == [(30, 5)]
    assert repo.written == []
