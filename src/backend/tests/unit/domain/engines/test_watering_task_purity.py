"""F-30 acceptance-8 — which watering-plan task is a plain water application (REQ-037 §3.4)."""

from __future__ import annotations

from typing import Any

import pytest

from app.common.enums import ApplicationMethod, PhaseName, ScheduleMode
from app.domain.engines.dosage_calculation_engine import DosageCalculationEngine, DosageCalculationInput
from app.domain.engines.watering_task_purity import is_plain_watering, plan_task_channel
from app.domain.models.nutrient_plan import (
    DeliveryChannel,
    FertilizerDosage,
    NutrientPlanPhaseEntry,
    WateringSchedule,
)
from app.domain.models.site import TapWaterProfile
from app.domain.models.task import Task

TAP = "tap"
DOSE = [FertilizerDosage(fertilizer_key="base_a", ml_per_liter=2.0)]


def _channel(channel_id: str = TAP, **fields: Any) -> DeliveryChannel:
    return DeliveryChannel(**{"channel_id": channel_id, "application_method": ApplicationMethod.DRENCH, **fields})


def _entry(*channels: DeliveryChannel, order: int = 1, **fields: Any) -> NutrientPlanPhaseEntry:
    return NutrientPlanPhaseEntry(
        plan_key="plan",
        phase_name=PhaseName.VEGETATIVE,
        sequence_order=order,
        week_start=order,
        week_end=order,
        delivery_channels=list(channels),
        **fields,
    )


def _plain(channel_id: str | None, *entries: NutrientPlanPhaseEntry, schedule: WateringSchedule | None = None) -> bool:
    return is_plain_watering(channel_id, entries, schedule=schedule)


class TestChannel:
    def test_a_channel_without_any_fertilizer_is_plain_beside_a_feeding_one(self) -> None:
        entry = _entry(_channel(), _channel("feed", fertilizer_dosages=DOSE), reference_ec_ms=1.4, npk_ratio=(3, 1, 2))

        assert _plain(TAP, entry)
        assert not _plain("feed", entry)

    @pytest.mark.parametrize(
        "fields",
        [
            {"fertilizer_dosages": DOSE},
            {"target_ec_ms": 0.4},
            {"application_method": ApplicationMethod.TOP_DRESS},
            {"application_method": ApplicationMethod.FOLIAR},
        ],
        ids=["own dosage", "own EC target", "top dress", "foliar"],
    )
    def test_a_channel_that_feeds_in_one_phase_is_never_plain(self, fields: dict[str, Any]) -> None:
        assert _plain(TAP, _entry(_channel()), _entry(_channel(), order=2))
        assert not _plain(TAP, _entry(_channel()), _entry(_channel(**fields), order=2))

    @pytest.mark.parametrize("target", ["target_calcium_ppm", "target_magnesium_ppm"])
    @pytest.mark.parametrize("ec", ["reference_ec_ms", "target_ec_ms"])
    def test_a_channel_the_engine_gives_calmag_is_a_fertilizer_application(self, ec: str, target: str) -> None:
        """Operator decision 2026-12-26 (#3266)."""
        assert not _plain(TAP, _entry(_channel(), **{ec: 1.2, target: 120.0}))

    @pytest.mark.parametrize(
        "fields",
        [
            {"reference_ec_ms": 1.2},
            {"target_calcium_ppm": 120.0},
            {"reference_ec_ms": 0.0, "target_calcium_ppm": 120.0},
        ],
        ids=["EC target alone", "calcium target alone", "no EC in this phase"],
    )
    def test_without_both_targets_the_engine_adds_no_calmag(self, fields: dict[str, Any]) -> None:
        assert _plain(TAP, _entry(_channel(), **fields))

    def test_a_channel_the_plan_does_not_carry_is_not_plain(self) -> None:
        assert not _plain("removed", _entry(_channel()))
        assert not _plain(TAP)


@pytest.mark.parametrize(
    "fields",
    [
        {},
        {"reference_ec_ms": 1.2},
        {"target_calcium_ppm": 120.0},
        {"reference_ec_ms": 1.2, "target_calcium_ppm": 120.0},
        {"target_ec_ms": 1.2, "target_magnesium_ppm": 40.0},
        {"reference_ec_ms": 0.0, "target_ec_ms": 1.2, "target_calcium_ppm": 120.0},
    ],
)
def test_the_rule_agrees_with_what_the_dosing_engine_doses(fields: dict[str, Any]) -> None:
    """Against the calculation itself, with soft water that leaves every mineral target open."""
    entry = _entry(_channel(), **fields)
    soft = TapWaterProfile(ec_ms=0.1, ph=7.0, alkalinity_ppm=10, calcium_ppm=2, magnesium_ppm=1)

    result = DosageCalculationEngine().calculate(
        DosageCalculationInput(phase_entry=entry, channel_id=TAP, volume_liters=10, tap_water=soft)
    )

    assert _plain(TAP, entry) is (result.dosages == [])


class TestTheRunWithoutChannels:
    @pytest.mark.parametrize(
        "fields",
        [{"npk_ratio": (0, 0, 1)}, {"target_ec_ms": 0.6}, {"reference_ec_ms": 0.6}],
        ids=lambda f: next(iter(f)),
    )
    def test_one_feeding_phase_makes_it_a_fertilizer_application(self, fields: dict[str, Any]) -> None:
        assert _plain(None, _entry(), _entry(order=2, target_ec_ms=0.0))
        assert not _plain(None, _entry(), _entry(order=2, **fields))

    def test_a_channel_added_later_counts_for_a_task_from_before(self) -> None:
        assert not _plain(None, _entry(_channel("feed", fertilizer_dosages=DOSE)))

    def test_a_foliar_schedule_is_not_replaced_by_rain(self) -> None:
        schedule = WateringSchedule(
            schedule_mode=ScheduleMode.INTERVAL, interval_days=2, application_method=ApplicationMethod.FOLIAR
        )
        assert not _plain(None, _entry(), schedule=schedule)


@pytest.mark.parametrize(
    ("name", "run_key", "expected"),
    [
        ("watering:r1:2026-07-06", "r1", (True, None)),
        ("watering:r1:tap:2026-07-06", "r1", (True, "tap")),
        ("watering:r1:a:b:2026-07-06", "r1", (True, "a:b")),
        ("watering:r2:tap:2026-07-06", "r1", (False, None)),
        ("watering:r1:tap", "r1", (False, None)),
        ("watering:r1:tap2026-07-06", "r1", (False, None)),
        ("Tomate — watering", "r1", (False, None)),
        ("watering:r1:2026-07-06", None, (False, None)),
    ],
)
def test_the_channel_is_read_from_the_generated_name(
    name: str, run_key: str | None, expected: tuple[bool, str | None]
) -> None:
    assert plan_task_channel(Task(name=name, planting_run_key=run_key)) == expected
