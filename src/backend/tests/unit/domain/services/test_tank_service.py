from datetime import timedelta
from typing import Any
from unittest.mock import MagicMock

import pytest

from app.common.datetimes import today_utc
from app.common.exceptions import NotFoundError
from app.domain.engines.nutrient_plan_engine import PlanPosition
from app.domain.services.tank_service import TankService
from tests.conftest import wire_get_or_raise


@pytest.fixture
def mock_repo():
    return wire_get_or_raise(MagicMock(), "Tank")


@pytest.fixture
def mock_engine():
    return MagicMock()


@pytest.fixture
def service(mock_repo, mock_engine):
    return TankService(mock_repo, mock_engine, run_position=lambda _run, _tenant: PlanPosition("vegetative"))


def _entry(order: int, weeks: tuple[int, int], fertilizer: str, **fields: Any) -> dict[str, Any]:
    """A phase entry as it is stored."""
    channel = {"channel_id": "main", "application_method": "drench"}
    return {
        "_key": f"e{order}",
        "plan_key": "plan1",
        "phase_name": "vegetative",
        "sequence_order": order,
        "week_start": weeks[0],
        "week_end": weeks[1],
        "delivery_channels": [channel | {"fertilizer_dosages": [{"fertilizer_key": fertilizer, "ml_per_liter": 1}]}],
        **fields,
    }


class TestTankFollowsThePlanRule:
    """#3450: phase, week and time base decide, as for the dosages of a run - not the phase name alone."""

    @staticmethod
    def _plans(
        repo: MagicMock, positions: dict[str, PlanPosition | None], entries: list[dict[str, Any]]
    ) -> list[tuple[str | None, str | None, list[str]]]:
        repo.get_by_key.return_value = MagicMock(key="t1", tenant_key="ten_a")
        keys = [e["delivery_channels"][0]["fertilizer_dosages"][0]["fertilizer_key"] for e in entries]
        repo.get_active_nutrient_plans.return_value = [
            {"run_key": run, "all_phase_entries": entries, "fertilizers": [{"key": key} for key in keys]}
            for run in positions
        ]
        service = TankService(repo, MagicMock(), run_position=lambda run, _tenant: positions[run])
        return [
            (
                row["current_phase"],
                (row["current_phase_entry"] or {}).get("_key"),
                [f["key"] for f in row["fertilizers"]],
            )
            for row in service.get_active_nutrient_plans("t1", tenant_key="ten_a")
        ]

    def test_the_week_selects_between_entries_of_one_phase(self, mock_repo: MagicMock) -> None:
        start = today_utc() - timedelta(weeks=4)
        entries = [_entry(1, (1, 2), "early"), _entry(2, (3, 6), "late")]

        plans = self._plans(mock_repo, {"run": PlanPosition("vegetative", start, start)}, entries)

        assert plans == [("vegetative", "e2", ["late"])]

    def test_an_established_plant_is_fed_by_the_calendar(self, mock_repo: MagicMock) -> None:
        start = today_utc() - timedelta(weeks=40)
        entries = [_entry(1, (1, 4), "cutting"), _entry(2, (1, 52), "season", time_base="calendar_year")]

        plans = self._plans(mock_repo, {"run": PlanPosition("active_growth", start, start)}, entries)

        assert plans == [("active_growth", "e2", ["season"])]

    def test_every_run_at_the_tank_keeps_its_own_entry(self, mock_repo: MagicMock) -> None:
        young, old = today_utc(), today_utc() - timedelta(weeks=4)
        entries = [_entry(1, (1, 2), "early"), _entry(2, (3, 6), "late")]
        positions = {"a": PlanPosition("vegetative", young, young), "b": PlanPosition("vegetative", old, old)}

        assert [entry for _, entry, _ in self._plans(mock_repo, positions, entries)] == ["e1", "e2"]

    def test_a_run_without_a_plant_in_a_phase_has_no_entry(self, mock_repo: MagicMock) -> None:
        assert self._plans(mock_repo, {"run": None}, [_entry(1, (1, 2), "early")]) == [(None, None, [])]

    def test_an_entry_that_cannot_be_read_costs_only_its_own_run_the_answer(self, mock_repo: MagicMock) -> None:
        """A stored entry the model refuses answered 500 for every run at the tank."""
        now = today_utc()
        mock_repo.get_by_key.return_value = MagicMock(key="t1", tenant_key="ten_a")
        broken = _entry(1, (1, 4), "f") | {"week_start": 9, "week_end": 2}
        mock_repo.get_active_nutrient_plans.return_value = [
            {"run_key": "broken", "all_phase_entries": [broken], "fertilizers": [{"key": "f"}]},
            {"run_key": "good", "all_phase_entries": [_entry(1, (1, 4), "f")], "fertilizers": [{"key": "f"}]},
        ]
        service = TankService(mock_repo, MagicMock(), run_position=lambda _r, _t: PlanPosition("vegetative", now, now))

        rows = service.get_active_nutrient_plans("t1", tenant_key="ten_a")

        assert [(r["current_phase"], r["current_phase_entry"] is not None) for r in rows] == [
            ("vegetative", False),
            ("vegetative", True),
        ]


class TestGetActiveNutrientPlans:
    def test_returns_plans(self, service, mock_repo):
        mock_repo.get_by_key.return_value = MagicMock(key="t1", tenant_key="ten_a")
        mock_repo.get_active_nutrient_plans.return_value = [
            {
                "run_key": "run1",
                "run_name": "Tomato Run",
                "run_status": "active",
                "plan_key": "plan1",
                "plan_name": "Plagron Terra",
                "plant_count": 4,
                "all_phase_entries": [_entry(1, (1, 4), "f1")],
                "fertilizers": [
                    {
                        "key": "f1",
                        "product_name": "Terra Grow",
                        "brand": "Plagron",
                        "fertilizer_type": "base",
                        "npk_ratio": [3, 1, 3],
                        "ec_contribution_per_ml": 0.08,
                        "mixing_priority": 10,
                    },
                ],
                "watering_schedule": {"mode": "interval", "interval_days": 2},
                "water_mix_ratio_ro_percent": 50,
            },
        ]

        result = service.get_active_nutrient_plans("t1", tenant_key="ten_a")

        assert len(result) == 1
        assert result[0]["run_key"] == "run1"
        assert result[0]["plan_name"] == "Plagron Terra"
        assert result[0]["current_phase"] == "vegetative"
        assert len(result[0]["fertilizers"]) == 1
        assert result[0]["fertilizers"][0]["product_name"] == "Terra Grow"
        mock_repo.get_active_nutrient_plans.assert_called_once_with("t1", tenant_key="ten_a")

    def test_empty_when_no_runs(self, service, mock_repo):
        mock_repo.get_by_key.return_value = MagicMock(key="t1", tenant_key="ten_a")
        mock_repo.get_active_nutrient_plans.return_value = []

        result = service.get_active_nutrient_plans("t1", tenant_key="ten_a")

        assert result == []

    def test_tank_not_found_raises(self, service, mock_repo):
        mock_repo.get_by_key.return_value = None

        with pytest.raises(NotFoundError):
            service.get_active_nutrient_plans("nonexistent", tenant_key="ten_a")

    def test_multiple_runs(self, service, mock_repo):
        mock_repo.get_by_key.return_value = MagicMock(key="t1", tenant_key="ten_a")
        mock_repo.get_active_nutrient_plans.return_value = [
            {
                "run_key": "run1",
                "run_name": "Tomato Run",
                "run_status": "active",
                "plan_key": "plan1",
                "plan_name": "Plagron Terra",
                "current_phase": "flowering",
                "plant_count": 4,
                "fertilizers": [],
            },
            {
                "run_key": "run2",
                "run_name": "Basil Run",
                "run_status": "active",
                "plan_key": "plan2",
                "plan_name": "Gardol Indoor",
                "current_phase": "vegetative",
                "plant_count": 6,
                "fertilizers": [],
            },
        ]

        result = service.get_active_nutrient_plans("t1", tenant_key="ten_a")

        assert len(result) == 2
        assert result[0]["run_name"] == "Tomato Run"
        assert result[1]["run_name"] == "Basil Run"

    def test_another_tenants_tank_is_not_found_and_not_read(self, service, mock_repo):
        """#3293: the service checks the tank's tenant itself and hands it to the read, never a router pre-check."""
        mock_repo.get_by_key.return_value = MagicMock(key="t1", tenant_key="ten_b")

        with pytest.raises(NotFoundError):
            service.get_active_nutrient_plans("t1", tenant_key="ten_a")

        mock_repo.get_active_nutrient_plans.assert_not_called()


class TestGetAllDueMaintenancesTenantScope:
    """AP-8 / SEC-B4 — the tenant_key must reach the repository.

    Previously ``get_all_due_maintenances`` accepted a ``tenant_key`` but called
    ``repo.get_all()`` without it, returning tanks across *all* tenants.
    """

    def test_forwards_tenant_key_to_repo(self, service, mock_repo):
        mock_repo.get_all.return_value = ([], 0)

        service.get_all_due_maintenances(tenant_key="tenant_a")

        _args, kwargs = mock_repo.get_all.call_args
        assert kwargs.get("tenant_key") == "tenant_a"
        assert kwargs.get("all_tenants") in (None, False)
