"""#3450: a nutrient plan does not water a plant whose phase and winter care silence the watering.

The rule is the one of the care reminders (``silenced_reminder_types``, REQ-022); here it is asked per plant of a run.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest

from app.domain.engines.watering_schedule_engine import RunRest
from app.domain.models.care_reminder import CareProfile
from app.domain.models.nutrient_plan import NutrientPlan, NutrientPlanPhaseEntry
from app.domain.services.planting_run_service import PlantingRunService
from app.domain.services.watering_confirmation_scope import watered_run_plants

NO_WATER = CareProfile(dormancy_care_mode=True, dormancy_watering="none")
LITTLE_WATER = CareProfile(dormancy_care_mode=True, dormancy_watering="minimal")

#: One plant of the run: its phase and its care profile.
type Plant = tuple[str, CareProfile | None]


def _service(*plants: Plant, phase_entry: str = "dormancy", **entry: Any) -> PlantingRunService:
    keys = [f"p{number}" for number in range(1, len(plants) + 1)]
    care, plans, runs = MagicMock(), MagicMock(), MagicMock()
    profiles = {key: profile for key, (_phase, profile) in zip(keys, plants, strict=True)}
    care.get_profiles_by_plant_keys.side_effect = lambda asked: {key: profiles[key] for key in asked if profiles[key]}
    daily = {"schedule_mode": "interval", "interval_days": 1}
    plans.get_readable_or_raise.return_value = NutrientPlan(name="Plan", tenant_key="t", watering_schedule=daily)
    plans.get_phase_entries.return_value = [
        NutrientPlanPhaseEntry(
            plan_key="plan", phase_name=phase_entry, sequence_order=1, week_start=1, week_end=4, **entry
        )
    ]
    runs.get_or_raise.return_value = SimpleNamespace(
        key="run", tenant_key="t", location_key=None, current_phase_key=None, started_at=None
    )
    service = PlantingRunService(
        runs, MagicMock(), MagicMock(), nutrient_plan_repo=plans, watering_repo=MagicMock(), care_repo=care
    )
    service._watering_repo.get_last_watering_date_for_run.return_value = None  # type: ignore[union-attr]
    rows: list[dict[str, Any]] = [
        {"_key": key, "instance_id": key.upper(), "current_phase": phase}
        for key, (phase, _profile) in zip(keys, plants, strict=True)
    ]
    service._owned_run_plant_rows = lambda *_: rows  # type: ignore[method-assign]
    return service


def _rest(service: PlantingRunService) -> RunRest:
    return service.get_plan_standing(service.get_run("run", tenant_key="t"), tenant_key="t")[1]


@pytest.mark.parametrize(
    ("phase", "profile", "dry"),
    [
        ("dormancy", NO_WATER, True),
        ("dormancy", LITTLE_WATER, False),
        ("dormancy", None, False),
        ("dry_storage", LITTLE_WATER, True),
        ("dry_storage", None, True),
        ("winter_rest", NO_WATER, True),
        ("winter_rest", LITTLE_WATER, False),
        ("winter_rest", None, False),
        ("rest_phase", NO_WATER, True),
        ("maintenance", NO_WATER, False),
        ("vegetative", NO_WATER, False),
    ],
)
def test_phase_and_winter_care_decide_like_for_the_care_reminder(
    phase: str, profile: CareProfile | None, dry: bool
) -> None:
    """The plan has an entry for the rest, and it does not count."""
    service = _service((phase, profile))

    assert _rest(service).stops_the_plan is dry
    assert service.get_watering_schedule("run", tenant_key="t")["has_schedule"] is not dry


def test_in_a_mixed_run_the_phase_of_most_plants_decides_and_each_plant_for_itself() -> None:
    bulbs_lead = _service(("dry_storage", None), ("dry_storage", None), ("vegetative", None))
    assert _rest(bulbs_lead) == RunRest({"p1": "P1", "p2": "P2"}, stops_the_plan=True)
    assert bulbs_lead.get_watering_schedule("run", tenant_key="t")["has_schedule"] is False

    one_drinks = _service(("dormancy", NO_WATER), ("dormancy", LITTLE_WATER), ("vegetative", None))
    assert _rest(one_drinks) == RunRest({"p1": "P1"}, unfed={"p2": "P2"})
    assert one_drinks.get_watering_schedule("run", tenant_key="t")["has_schedule"] is True


def test_the_dates_do_not_count_a_dry_plant_among_the_plants_to_water() -> None:
    service = _service(("vegetative", None), ("vegetative", None), ("dry_storage", None), phase_entry="vegetative")

    service.get_watering_schedule("run", tenant_key="t")

    asked = service._watering_repo.get_last_watering_date_for_run.call_args.kwargs  # type: ignore[union-attr]
    assert set(asked["leaving_out"]) == {"p3"}


@pytest.mark.parametrize(
    ("phases", "unfed", "nobody"),
    [
        (("vegetative", "winter_rest"), {"p2"}, False),
        (("vegetative", "maintenance", "repotting_recovery"), {"p2", "p3"}, False),
        (("winter_rest", "maintenance"), {"p1", "p2"}, True),
        (("dry_storage", "winter_rest"), {"p2"}, True),
        (("vegetative", "senescence"), set(), False),
    ],
)
def test_a_phase_that_silences_fertilizing_keeps_the_plant_from_the_feed(
    phases: tuple[str, ...], unfed: set[str], nobody: bool
) -> None:
    rest = _rest(_service(*((phase, None) for phase in phases)))

    assert set(rest.unfed) == unfed
    assert rest.nobody_to_feed is nobody


def test_a_removed_plant_and_one_without_a_phase_do_not_count() -> None:
    service = _service(("winter_rest", None), ("vegetative", None), ("", None))
    rows = service._owned_run_plant_rows("run", "t")
    rows[1]["removed_on"] = "2026-12-01"

    assert _rest(service) == RunRest(unfed={"p1": "P1"}, nobody_to_feed=True)


def test_the_plants_are_read_once_for_position_and_rest() -> None:
    service = _service(("vegetative", None), ("winter_rest", None))
    read = MagicMock(return_value=service._owned_run_plant_rows("run", "t"))
    service._owned_run_plant_rows = read  # type: ignore[method-assign]

    service.get_watering_schedule("run", tenant_key="t")

    assert read.call_count == 1


FED: dict[str, Any] = {"npk_ratio": (3.0, 1.0, 2.0)}


@pytest.mark.parametrize(("entry", "left_out"), [(FED, {"p3"}), ({}, set())], ids=["feeds", "plain water"])
def test_only_a_feeding_leaves_the_resting_plant_out(entry: dict[str, Any], left_out: set[str]) -> None:
    """Of the confirmation and of the "last watered" behind the dates alike."""
    plants: tuple[Plant, ...] = (("vegetative", None), ("vegetative", None), ("winter_rest", None))
    service = _service(*plants, phase_entry="vegetative", **entry)

    assert set(service.plants_left_out("run", None, tenant_key="t")) == left_out
    service.get_watering_schedule("run", tenant_key="t")
    asked = service._watering_repo.get_last_watering_date_for_run.call_args.kwargs  # type: ignore[union-attr]
    assert set(asked["leaving_out"]) == left_out


def test_a_run_nobody_may_feed_shows_no_dates_for_the_feeding() -> None:
    fed = _service(("winter_rest", None), phase_entry="dormancy", **FED)
    assert fed.get_watering_schedule("run", tenant_key="t")["has_schedule"] is False

    water = _service(("winter_rest", None), phase_entry="dormancy")
    assert water.get_watering_schedule("run", tenant_key="t")["has_schedule"] is True


def test_a_channel_of_another_phase_is_judged_by_its_own_entry() -> None:
    def channel(channel_id: str, **dosage: Any) -> dict[str, Any]:
        return {"channel_id": channel_id, "application_method": "drench", **dosage}

    dosage = {"fertilizer_dosages": [{"fertilizer_key": "f1", "ml_per_liter": 1.0}]}
    channels = [channel("feed", **dosage), channel("water")]
    plants: tuple[Plant, ...] = (("flowering", None), ("flowering", None), ("winter_rest", None))
    service = _service(*plants, phase_entry="vegetative", delivery_channels=channels)

    assert set(service.plants_left_out("run", "feed", tenant_key="t")) == {"p3"}
    assert set(service.plants_left_out("run", "water", tenant_key="t")) == set()


def test_without_a_readable_plan_only_the_dry_plants_are_left_out() -> None:
    service = _service(("dry_storage", None), ("winter_rest", None), ("vegetative", None))
    service._repo.get_run_nutrient_plan_key.return_value = None  # type: ignore[attr-defined]

    assert set(service.plants_left_out("run", None, tenant_key="t")) == {"p1"}


_GROWS = {"current_phase": "vegetative"}


@pytest.mark.parametrize(
    ("others", "reached"),
    [
        ([{"_key": "grows", **_GROWS}], ["grows"]),
        ([{"_key": "grows", **_GROWS}, {"_key": "new"}], ["grows", "new"]),
        ([{"_key": "gone", "removed_on": "2026-12-01", **_GROWS}], ["bulb", "gone"]),
        ([{"_key": "new", "current_phase": None}], ["bulb", "new"]),
    ],
    ids=["one grows", "one grows, one has no phase", "one is removed", "one has no phase"],
)
def test_a_confirmation_counts_for_all_when_every_plant_in_a_phase_rests_dry(
    others: list[dict[str, Any]], reached: list[str]
) -> None:
    rows = [{"_key": "bulb", "current_phase": "dry_storage"}, *others]

    kept = watered_run_plants(rows, lambda _run, _channel, *, tenant_key: {"bulb"}, "run", None, tenant_key="t")

    assert [row["_key"] for row in kept] == reached
