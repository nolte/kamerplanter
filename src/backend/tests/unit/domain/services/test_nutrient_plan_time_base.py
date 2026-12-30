"""The time base survives every hop between storage and reader (#3427): update, clone, MCP."""

from __future__ import annotations

from unittest.mock import MagicMock

from app.common.enums import PlanTimeBase
from app.data_access.arango.nutrient_plan_repository import ArangoNutrientPlanRepository
from app.domain.models.nutrient_plan import NutrientPlan, NutrientPlanPhaseEntry, WateringSchedule
from app.domain.services.nutrient_plan_service import NutrientPlanService
from app.mcp_server.tools.nutrition import _entry_summary
from tests.conftest import wire_get_or_raise


def _entry(**fields) -> NutrientPlanPhaseEntry:
    stored = {"_key": "e1", "plan_key": "p1", "phase_name": "dormancy", "sequence_order": 3, "week_start": 1}
    return NutrientPlanPhaseEntry(**{**stored, "week_end": 8, **fields})


def test_a_stored_entry_without_the_field_counts_from_planting() -> None:
    assert _entry().time_base is PlanTimeBase.FROM_PLANTING


def test_an_update_writes_the_time_base() -> None:
    repo = wire_get_or_raise(MagicMock(), "NutrientPlan")
    repo.get_by_key.return_value = NutrientPlan(_key="p1", tenant_key="t1", name="Plan")
    repo.get_phase_entry_or_raise.return_value = _entry()
    repo.update_phase_entry.side_effect = lambda _key, entry: entry
    service = NutrientPlanService(repo, MagicMock(), MagicMock(), MagicMock())

    updated = service.update_phase_entry(
        "e1", {"time_base": PlanTimeBase.CALENDAR_YEAR}, plan_key="p1", tenant_key="t1"
    )

    assert updated.time_base is PlanTimeBase.CALENDAR_YEAR


def test_a_clone_keeps_every_field_of_its_entries_and_the_start_of_the_cycle() -> None:
    repo = ArangoNutrientPlanRepository.__new__(ArangoNutrientPlanRepository)
    schedule = WateringSchedule(schedule_mode="interval", interval_days=7, application_method="drench")
    source = NutrientPlan(
        _key="p1",
        tenant_key="",
        name="Monstera",
        cycle_restart_from_sequence=3,
        watering_schedule=schedule,
        water_mix_ratio_ro_percent=40,
    )
    entry = _entry(time_base="calendar_year", is_recurring=True, target_ec_ms=0.4, iron_ppm=1.5)
    created: list[NutrientPlanPhaseEntry] = []
    plans: list[NutrientPlan] = []
    repo.get_by_key = lambda _key: source
    repo.get_or_raise = lambda _key: source
    repo.create = lambda plan: plans.append(plan) or plan.model_copy(update={"key": "p2"})
    repo.get_phase_entries = lambda _key: [entry]
    repo.create_phase_entry = lambda new: created.append(new) or new
    repo.create_edge = lambda *_args, **_kwargs: {}

    repo.clone("p1", "Mine", "me", tenant_key="t1")

    own = {"key", "plan_key", "created_at", "updated_at"}
    assert [e.model_dump(exclude=own) for e in created] == [entry.model_dump(exclude=own)]
    assert (created[0].key, created[0].plan_key) == (None, "p2")
    assert (plans[0].cycle_restart_from_sequence, plans[0].tenant_key) == (3, "t1")
    # Without the schedule a run on the copy gets no watering tasks.
    assert (plans[0].watering_schedule, plans[0].water_mix_ratio_ro_percent) == (schedule, 40)
    assert plans[0].watering_schedule is not schedule


def test_the_assistant_is_told_what_the_weeks_count() -> None:
    assert _entry_summary(_entry(time_base="calendar_year"))["time_base"] == "calendar_year"
