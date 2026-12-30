"""The plan check adds the water each phase is written for (REQ-004-A 5.6, #3450)."""

from unittest.mock import MagicMock

import pytest

from app.domain.models.fertilizer import Fertilizer
from app.domain.models.nutrient_plan import NutrientPlan, NutrientPlanPhaseEntry
from app.domain.services.nutrient_plan_service import NutrientPlanService
from tests.conftest import wire_get_or_raise


@pytest.mark.parametrize(("water", "calculated", "issues"), [(0.4, 1.6, 0), (0.0, 1.2, 1)])
def test_validate_plan_uses_the_water_of_the_phase(water: float, calculated: float, issues: int) -> None:
    repo = wire_get_or_raise(MagicMock(), "NutrientPlan")
    repo.get_by_key.return_value = NutrientPlan(_key="p1", tenant_key="t1", name="Plan")
    repo.get_phase_entries.return_value = [
        NutrientPlanPhaseEntry(
            _key="e1",
            plan_key="p1",
            phase_name="vegetative",
            sequence_order=1,
            week_start=1,
            week_end=4,
            reference_base_ec=water,
            delivery_channels=[
                {
                    "channel_id": "c1",
                    "application_method": "drench",
                    "target_ec_ms": 1.6,
                    "fertilizer_dosages": [{"fertilizer_key": "f1", "ml_per_liter": 5.0}],
                }
            ],
        )
    ]
    fertilizers = MagicMock()
    fertilizers.get_by_key.return_value = Fertilizer(
        _key="f1", product_name="Base", brand="B", fertilizer_type="base", ec_contribution_per_ml=0.24
    )

    result = NutrientPlanService(repo, fertilizers, MagicMock(), MagicMock()).validate_plan("p1", tenant_key="t1")

    (channel,) = result["channel_validations"][0]["channel_results"]
    assert (channel["ec_budget"]["base_water"], channel["ec_budget"]["calculated"]) == (water, calculated)
    assert len(channel["issues"]) == issues
