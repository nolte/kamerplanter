"""F-30 — where today's balance puts an open watering reminder (REQ-037 §3.4)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest

from app.common.enums import TaskCategory
from app.domain.engines.watering_deferral_engine import decide_deferral
from app.domain.models.irrigation_demand import IrrigationDemand, RainInput
from app.domain.models.task import Task, WateringDeferral

TODAY = date(2026, 7, 6)
DUE = datetime(2026, 7, 6, tzinfo=UTC)


def _day(offset: int) -> date:
    return TODAY + timedelta(days=offset)


def _at(offset: int) -> datetime:
    return DUE + timedelta(days=offset)


def _rain(offset: int, amount: float, *, credited: bool = True) -> RainInput:
    return RainInput(day=_day(offset), amount_mm=amount, origin="measured", credited=credited)


def _demand(
    net: float | None = 0.0,
    *,
    first: date | None = None,
    rain: list[RainInput] | None = None,
    tier: str = "soil_texture",
    day: date = TODAY,
    lookahead: bool = False,
) -> IrrigationDemand:
    return IrrigationDemand(
        tenant_key="t1",
        site_key="s1",
        run_key="r1",
        demand_date=day,
        et0_mm=4.0,
        et_method="hargreaves",
        weather_source="open-meteo",
        kc_used=1.0,
        etc_mm=4.0,
        net_demand_mm=0.0,
        net_demand_mm_capped=0.0,
        recommended_volume_liters=0.0,
        balance_tier=tier,  # type: ignore[arg-type]
        is_lookahead=lookahead,
        deferral_net_demand_mm=net,
        deferral_first_demand_date=first,
        deferral_rain_inputs=rain or [],
    )


def _task(due: datetime = DUE, **fields: Any) -> Task:
    return Task(
        key="t",
        name="Tomate — watering",
        category=TaskCategory.CARE_REMINDER,
        entity_key="p1",
        entity_type="plant_instance",
        tenant_key="t1",
        due_date=due,
        **fields,
    )


def _deferred(due: datetime, original: datetime = DUE, **note: Any) -> Task:
    return _task(due, watering_deferral=WateringDeferral(original_due_date=original, **note))


class TestNoDemand:
    def test_it_moves_to_the_first_day_with_demand(self) -> None:
        decision = decide_deferral(_task(), [_demand(first=_day(3))], today=TODAY)

        assert decision is not None
        assert decision.due_date == _at(3)
        assert decision.deferral.original_due_date == DUE

    def test_without_a_day_with_demand_it_moves_to_the_following_day(self) -> None:
        decision = decide_deferral(_task(), [_demand(first=None, tier="fallback")], today=TODAY)

        assert decision is not None and decision.due_date == _at(1)

    def test_an_overdue_reminder_is_deferred_too_and_keeps_its_own_due_date(self) -> None:
        decision = decide_deferral(_task(_at(-2)), [_demand()], today=TODAY)

        assert decision is not None
        assert (decision.due_date, decision.deferral.original_due_date) == (_at(1), _at(-2))

    @pytest.mark.parametrize(("new_first", "due"), [(3, _at(3)), (1, _at(1))])
    def test_a_later_run_moves_the_date_both_ways_and_keeps_the_original(self, new_first: int, due: datetime) -> None:
        decision = decide_deferral(_deferred(_at(2)), [_demand(first=_day(new_first))], today=TODAY)

        assert decision is not None
        assert (decision.due_date, decision.deferral.original_due_date) == (due, DUE)

    def test_never_earlier_than_the_original_due_date(self) -> None:
        task = _deferred(_at(3), original=_at(2))
        decision = decide_deferral(task, [_demand(first=_day(1))], today=TODAY)

        assert decision is not None and decision.due_date == _at(2)

    def test_the_same_answer_again_writes_nothing(self) -> None:
        task = _deferred(_at(1), rain_mm=12.0, rain_day=TODAY)

        assert decide_deferral(task, [_demand(rain=[_rain(0, 12.0)])], today=TODAY) is None


class TestDemand:
    def test_a_reminder_that_is_due_stays(self) -> None:
        assert decide_deferral(_task(), [_demand(3.0, first=TODAY)], today=TODAY) is None

    def test_a_deferred_one_is_pulled_forward_to_today_and_keeps_its_marker(self) -> None:
        decision = decide_deferral(_deferred(_at(3)), [_demand(3.0, first=TODAY)], today=TODAY)

        assert decision is not None
        assert decision.due_date.date() == TODAY
        assert decision.deferral.original_due_date == DUE  # the confirmation is still kept out of the learning

    def test_a_deferred_one_whose_day_has_come_stays(self) -> None:
        assert decide_deferral(_deferred(DUE, original=_at(-2)), [_demand(3.0)], today=TODAY) is None


class TestLeftAlone:
    @pytest.mark.parametrize(
        "demands",
        [
            [],
            [_demand(None)],  # a record written before F-30
            [_demand(day=_day(-1))],  # nothing was computed today
            [_demand(lookahead=True)],
        ],
    )
    def test_without_a_record_of_today_nothing_is_decided(self, demands: list[IrrigationDemand]) -> None:
        assert decide_deferral(_task(), demands, today=TODAY) is None

    def test_a_reminder_taken_back_today_is_not_deferred_again_today(self) -> None:
        task = _task(deferral_restored_on=TODAY)

        assert decide_deferral(task, [_demand()], today=TODAY) is None

    def test_a_reminder_taken_back_yesterday_is(self) -> None:
        task = _task(deferral_restored_on=_day(-1))

        assert decide_deferral(task, [_demand()], today=TODAY) is not None


class TestSeveralRuns:
    def test_demand_in_one_run_keeps_the_reminder(self) -> None:
        assert decide_deferral(_task(), [_demand(), _demand(2.0)], today=TODAY) is None

    def test_the_earliest_day_counts(self) -> None:
        decision = decide_deferral(_task(), [_demand(first=_day(3)), _demand(first=_day(2))], today=TODAY)

        assert decision is not None and decision.due_date == _at(2)


class TestNote:
    def test_the_rain_of_both_days_on_the_latest(self) -> None:
        decision = decide_deferral(_task(), [_demand(rain=[_rain(-1, 9.0), _rain(0, 3.0)])], today=TODAY)

        assert decision is not None
        assert (decision.deferral.rain_mm, decision.deferral.rain_day) == (12.0, TODAY)

    def test_a_dry_today_names_yesterday(self) -> None:
        decision = decide_deferral(_task(), [_demand(rain=[_rain(-1, 9.0), _rain(0, 0.0)])], today=TODAY)

        assert decision is not None and decision.deferral.rain_day == _day(-1)

    @pytest.mark.parametrize("rain", [[], [_rain(0, 12.0, credited=False)]])
    def test_without_credited_rain_the_soil_is_simply_moist(self, rain: list[RainInput]) -> None:
        decision = decide_deferral(_task(), [_demand(rain=rain)], today=TODAY)

        assert decision is not None
        assert (decision.deferral.rain_mm, decision.deferral.rain_day) == (None, None)

    def test_rain_still_in_the_store_keeps_the_note_after_its_two_days(self) -> None:
        task = _deferred(DUE, original=_at(-3), rain_mm=20.0, rain_day=_day(-3))
        decision = decide_deferral(task, [_demand(first=_day(1))], today=TODAY)

        assert decision is not None and decision.deferral.rain_mm == 20.0

    def test_the_fallback_stores_nothing_and_keeps_no_note(self) -> None:
        task = _deferred(DUE, original=_at(-3), rain_mm=20.0, rain_day=_day(-3))
        decision = decide_deferral(task, [_demand(tier="fallback")], today=TODAY)

        assert decision is not None and decision.deferral.rain_mm is None
