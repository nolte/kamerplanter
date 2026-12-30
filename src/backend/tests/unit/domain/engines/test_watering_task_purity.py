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
#: Read off the model: a nutrient added there has to count as well.
PPM_FIELDS = [name for name in NutrientPlanPhaseEntry.model_fields if name.endswith("_ppm")]
TARGETS: list[dict[str, Any]] = [
    {"npk_ratio": (0, 0, 1)},
    {"target_ec_ms": 0.6},
    {"reference_ec_ms": 0.6},
    *({name: 5.0} for name in PPM_FIELDS),
]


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

    @pytest.mark.parametrize("fields", TARGETS, ids=lambda f: next(iter(f)))
    def test_a_nutrient_target_without_a_recipe_yet_is_a_fertilizer_application(self, fields: dict[str, Any]) -> None:
        switched_off = _channel("feed", fertilizer_dosages=DOSE, enabled=False)

        assert not _plain(TAP, _entry(_channel(), **fields))
        assert not _plain(TAP, _entry(_channel(), _channel("feed"), **fields))
        assert not _plain(TAP, _entry(_channel(), switched_off, **fields))
        # Another channel brings the nutrients: the one with clear water stays what it is.
        assert _plain(TAP, _entry(_channel(), _channel("feed", fertilizer_dosages=DOSE), **fields))

    def test_a_target_of_zero_asks_for_nothing(self) -> None:
        zeros = dict.fromkeys(["target_ec_ms", "reference_ec_ms", *PPM_FIELDS], 0.0)

        assert _plain(TAP, _entry(_channel(), **zeros))
        assert _plain(None, _entry(**zeros))

    def test_a_phase_without_the_channel_says_nothing_about_it(self) -> None:
        """The engine answers there with the feeding channel's recipe, and says so: it does not feed this channel."""
        other_phase = _entry(_channel("feed", fertilizer_dosages=DOSE), order=2, reference_ec_ms=1.2)

        result = DosageCalculationEngine().calculate(
            DosageCalculationInput(phase_entry=other_phase, channel_id=TAP, volume_liters=10)
        )

        assert (result.channel_id, len(result.dosages)) == ("feed", 1)
        assert _plain(TAP, _entry(_channel()), other_phase)

    def test_a_channel_the_plan_does_not_carry_is_not_plain(self) -> None:
        assert not _plain("removed", _entry(_channel()))
        assert not _plain(TAP)


FEED = _channel("feed", fertilizer_dosages=DOSE)


@pytest.mark.parametrize(
    ("channels", "fields", "plain", "doses"),
    [
        ([_channel()], {}, True, False),
        ([_channel(), FEED], {"reference_ec_ms": 1.2, "npk_ratio": (3, 1, 2)}, True, False),
        ([_channel(), FEED], {"target_calcium_ppm": 120.0}, True, False),
        ([_channel(fertilizer_dosages=DOSE)], {}, False, True),
        ([_channel(fertilizer_dosages=DOSE)], {"reference_ec_ms": 1.2}, False, True),
        ([_channel()], {"reference_ec_ms": 1.2, "target_calcium_ppm": 120.0}, False, True),
        ([_channel(), FEED], {"reference_ec_ms": 1.2, "target_calcium_ppm": 120.0}, False, True),
        ([_channel()], {"target_ec_ms": 1.2, "target_magnesium_ppm": 40.0}, False, True),
        # Stricter than the engine: the plan means to feed, only its recipe is missing.
        ([_channel()], {"reference_ec_ms": 1.2}, False, False),
        ([_channel()], {"npk_ratio": (3, 1, 2)}, False, False),
        ([_channel()], {"target_calcium_ppm": 120.0}, False, False),
        ([_channel()], {"reference_ec_ms": 0.0, "target_ec_ms": 1.2, "target_calcium_ppm": 120.0}, False, False),
    ],
)
def test_what_the_rule_calls_plain_the_dosing_engine_leaves_plain(
    channels: list[DeliveryChannel], fields: dict[str, Any], plain: bool, doses: bool
) -> None:
    """Against the calculation itself, with soft water that leaves every mineral target open.

    One direction only: the rule may call a channel feeding that the engine would not dose, never the reverse.
    """
    entry = _entry(*channels, **fields)
    soft = TapWaterProfile(ec_ms=0.1, ph=7.0, alkalinity_ppm=10, calcium_ppm=2, magnesium_ppm=1)

    result = DosageCalculationEngine().calculate(
        DosageCalculationInput(phase_entry=entry, channel_id=TAP, volume_liters=10, tap_water=soft)
    )

    assert (_plain(TAP, entry), bool(result.dosages)) == (plain, doses)
    assert not (plain and doses)


def test_every_nutrient_of_the_model_is_covered() -> None:
    """Falls over when the model names a nutrient amount differently, so that the rule would miss it."""
    nutrients = ("calcium", "magnesium", "sulfur", "iron", "boron", "manganese", "zinc", "copper", "molybdenum")

    assert {f"{name}_ppm" for name in nutrients} | {"target_calcium_ppm", "target_magnesium_ppm"} == set(PPM_FIELDS)


class TestTheRunWithoutChannels:
    @pytest.mark.parametrize(
        "fields",
        TARGETS,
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


@pytest.mark.parametrize("method", [ApplicationMethod.TOP_DRESS, ApplicationMethod.FOLIAR])
def test_an_entry_that_overrides_the_schedule_with_a_feeding_method_makes_the_run_task_a_feeding(
    method: ApplicationMethod,
) -> None:
    """#3450: the override of an entry is what the task of the run follows."""
    drench = WateringSchedule(schedule_mode=ScheduleMode.INTERVAL, interval_days=2)
    override = drench.model_copy(update={"application_method": method})

    assert _plain(None, _entry(watering_schedule_override=drench), schedule=drench)
    assert not _plain(None, _entry(watering_schedule_override=override), schedule=drench)
