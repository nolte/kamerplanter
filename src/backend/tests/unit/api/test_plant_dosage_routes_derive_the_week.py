"""The plant dosage routes derive the plan week when the caller names none (#3401).

``current_week`` was required, so every client had to compute it, and they
computed it differently. The handlers are called directly with doubled services.
"""

from __future__ import annotations

from datetime import date, timedelta
from unittest.mock import MagicMock

import pytest

from app.api.v1.plant_instances import tenant_router
from app.api.v1.plant_instances.tenant_router import get_active_channels, get_current_dosages

TODAY = date(2026, 12, 27)


@pytest.fixture(autouse=True)
def _fixed_today(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tenant_router, "today_utc", lambda: TODAY)


def _services(planted_on: date) -> tuple[MagicMock, MagicMock]:
    plant_service = MagicMock()
    plant_service.get_plant.return_value = MagicMock(planted_on=planted_on, current_phase_key="veg")
    plant_service.resolve_phase_name.return_value = "vegetative"
    plan_service = MagicMock()
    plan_service.get_plant_plan.return_value = MagicMock(key="plan-1")
    plan_service.get_active_channels_for_plan.return_value = []
    return plant_service, plan_service


def _ctx() -> MagicMock:
    return MagicMock(tenant_key="t1")


def test_current_dosages_count_whole_weeks_since_planting() -> None:
    plant_service, plan_service = _services(TODAY - timedelta(days=15))

    get_current_dosages("p1", current_week=None, ctx=_ctx(), plant_service=plant_service, plan_service=plan_service)

    plan_service.get_current_dosages.assert_called_once_with("p1", "vegetative", 3, tenant_key="t1")


def test_active_channels_count_whole_weeks_since_planting() -> None:
    plant_service, plan_service = _services(TODAY - timedelta(days=15))

    get_active_channels("p1", current_week=None, ctx=_ctx(), plant_service=plant_service, plan_service=plan_service)

    plan_service.get_active_channels_for_plan.assert_called_once_with("plan-1", "vegetative", 3, tenant_key="t1")


def test_a_week_the_caller_names_is_used_as_given() -> None:
    plant_service, plan_service = _services(TODAY - timedelta(days=15))

    get_current_dosages("p1", current_week=9, ctx=_ctx(), plant_service=plant_service, plan_service=plan_service)

    assert plan_service.get_current_dosages.call_args.args[2] == 9


def test_a_plant_that_is_not_planted_yet_is_in_week_one() -> None:
    plant_service, plan_service = _services(TODAY + timedelta(days=3))

    get_current_dosages("p1", current_week=None, ctx=_ctx(), plant_service=plant_service, plan_service=plan_service)

    assert plan_service.get_current_dosages.call_args.args[2] == 1
