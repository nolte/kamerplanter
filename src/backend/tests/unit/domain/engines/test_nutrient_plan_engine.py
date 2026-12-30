from datetime import date, timedelta

import pytest

from app.common.enums import PhaseName
from app.domain.engines.nutrient_plan_engine import (
    NutrientPlanValidator,
    PlanEntryMatch,
    PlanPosition,
    resolve_plan_entry,
    whole_weeks_since,
)
from app.domain.models.nutrient_plan import NutrientPlanPhaseEntry

TODAY = date(2026, 12, 28)


@pytest.fixture
def validator():
    return NutrientPlanValidator()


def _make_entry(**kwargs) -> NutrientPlanPhaseEntry:
    defaults = {
        "plan_key": "p1",
        "phase_name": PhaseName.VEGETATIVE,
        "sequence_order": 1,
        "week_start": 1,
        "week_end": 4,
    }
    defaults.update(kwargs)
    return NutrientPlanPhaseEntry(**defaults)


class TestValidateCompleteness:
    def test_all_phases_covered(self, validator):
        entries = [
            _make_entry(phase_name=PhaseName.GERMINATION, sequence_order=1, week_start=1, week_end=2),
            _make_entry(phase_name=PhaseName.SEEDLING, sequence_order=2, week_start=3, week_end=4),
            _make_entry(phase_name=PhaseName.VEGETATIVE, sequence_order=3, week_start=5, week_end=8),
            _make_entry(phase_name=PhaseName.FLOWERING, sequence_order=4, week_start=9, week_end=12),
            _make_entry(phase_name=PhaseName.FLUSHING, sequence_order=5, week_start=13, week_end=14),
            _make_entry(phase_name=PhaseName.DORMANCY, sequence_order=6, week_start=15, week_end=16),
            _make_entry(phase_name=PhaseName.RIPENING, sequence_order=7, week_start=17, week_end=18),
        ]
        result = validator.validate_completeness(entries)
        assert result["complete"] is True
        assert len(result["issues"]) == 0
        assert len(result["hints"]) == 0

    def test_missing_phases_are_hints_not_issues(self, validator):
        entries = [
            _make_entry(phase_name=PhaseName.VEGETATIVE, sequence_order=1, week_start=1, week_end=4),
            _make_entry(phase_name=PhaseName.FLOWERING, sequence_order=2, week_start=5, week_end=8),
        ]
        result = validator.validate_completeness(entries)
        assert result["complete"] is True
        assert len(result["issues"]) == 0
        assert any("germination" in h.lower() for h in result["hints"])
        assert len(result["hints"]) == 5  # 7 total phases - 2 used = 5 unused

    def test_week_gap(self, validator):
        entries = [
            _make_entry(phase_name=PhaseName.VEGETATIVE, sequence_order=1, week_start=1, week_end=4),
            _make_entry(phase_name=PhaseName.VEGETATIVE, sequence_order=2, week_start=7, week_end=10),
        ]
        result = validator.validate_completeness(entries)
        assert result["complete"] is False
        assert any("gap" in i.lower() for i in result["issues"])

    def test_empty_entries(self, validator):
        result = validator.validate_completeness([])
        assert result["complete"] is True  # no issues, just hints
        assert len(result["issues"]) == 0
        assert len(result["hints"]) == 7  # all 7 phases unused

    def test_split_phase_no_false_positive(self, validator):
        """Perennial plan: VEGETATIVE used twice with other phases filling the gap."""
        entries = [
            _make_entry(phase_name=PhaseName.GERMINATION, sequence_order=1, week_start=1, week_end=4),
            _make_entry(phase_name=PhaseName.SEEDLING, sequence_order=2, week_start=5, week_end=8),
            _make_entry(phase_name=PhaseName.VEGETATIVE, sequence_order=3, week_start=9, week_end=16),
            _make_entry(phase_name=PhaseName.FLOWERING, sequence_order=4, week_start=17, week_end=24),
            _make_entry(phase_name=PhaseName.RIPENING, sequence_order=5, week_start=25, week_end=28),
            _make_entry(phase_name=PhaseName.FLUSHING, sequence_order=6, week_start=29, week_end=30),
            _make_entry(phase_name=PhaseName.VEGETATIVE, sequence_order=7, week_start=31, week_end=40),
            _make_entry(phase_name=PhaseName.DORMANCY, sequence_order=8, week_start=41, week_end=52),
        ]
        result = validator.validate_completeness(entries)
        assert result["complete"] is True
        assert len(result["issues"]) == 0

    def test_cross_phase_gap(self, validator):
        """Gap between FLOWERING and FLUSHING should be detected."""
        entries = [
            _make_entry(phase_name=PhaseName.VEGETATIVE, sequence_order=1, week_start=1, week_end=4),
            _make_entry(phase_name=PhaseName.FLOWERING, sequence_order=2, week_start=5, week_end=8),
            _make_entry(phase_name=PhaseName.FLUSHING, sequence_order=3, week_start=11, week_end=12),
        ]
        result = validator.validate_completeness(entries)
        assert result["complete"] is False
        assert any("gap" in i.lower() for i in result["issues"])

    def test_cross_phase_overlap(self, validator):
        """Overlap between VEGETATIVE and FLOWERING should be detected."""
        entries = [
            _make_entry(phase_name=PhaseName.VEGETATIVE, sequence_order=1, week_start=1, week_end=6),
            _make_entry(phase_name=PhaseName.FLOWERING, sequence_order=2, week_start=5, week_end=10),
        ]
        result = validator.validate_completeness(entries)
        assert result["complete"] is False
        assert any("overlap" in i.lower() for i in result["issues"])

    def test_adjacent_weeks_are_contiguous(self, validator):
        """Both bounds are inclusive: W1-2 is followed by W3-6 (#3399)."""
        entries = [
            _make_entry(phase_name=PhaseName.SEEDLING, sequence_order=1, week_start=1, week_end=2),
            _make_entry(phase_name=PhaseName.VEGETATIVE, sequence_order=2, week_start=3, week_end=6),
            _make_entry(phase_name=PhaseName.FLOWERING, sequence_order=3, week_start=7, week_end=7),
        ]
        assert validator.validate_completeness(entries)["issues"] == []

    def test_a_shared_boundary_week_is_reported_with_the_way_out(self, validator):
        entries = [
            _make_entry(phase_name=PhaseName.SEEDLING, sequence_order=1, week_start=1, week_end=4),
            _make_entry(phase_name=PhaseName.VEGETATIVE, sequence_order=2, week_start=4, week_end=8),
        ]
        result = validator.validate_completeness(entries)
        assert result["complete"] is False
        assert result["issues"] == [
            "Shared boundary week W4: seedling (W1-4) and vegetative (W4-8); end the first entry in W3"
        ]

    def test_the_gap_names_the_weeks_no_entry_covers(self, validator):
        entries = [
            _make_entry(phase_name=PhaseName.SEEDLING, sequence_order=1, week_start=1, week_end=2),
            _make_entry(phase_name=PhaseName.VEGETATIVE, sequence_order=2, week_start=4, week_end=8),
        ]
        assert validator.validate_completeness(entries)["issues"] == ["Week gap: no entry covers W3-3"]


def _in_week(entries, phase: str, week: int, cycle_restart_from_sequence: int | None):
    """The entry for a plan week the caller names."""
    match = _explicit(entries, phase, week, cycle_restart_from_sequence)
    return match.entry if match else None


def _explicit(entries, phase: str, week: int, restart: int | None = None) -> PlanEntryMatch | None:
    return resolve_plan_entry(entries, PlanPosition(phase), restart, today=TODAY, plan_week=week)


LINEAR = [
    _make_entry(phase_name=PhaseName.SEEDLING, sequence_order=1, week_start=1, week_end=2),
    _make_entry(phase_name=PhaseName.VEGETATIVE, sequence_order=2, week_start=3, week_end=6),
    _make_entry(phase_name=PhaseName.FLOWERING, sequence_order=3, week_start=7, week_end=12),
]
#: The same plan as it may be stored from before #3399.
SHARED = [
    _make_entry(phase_name=PhaseName.SEEDLING, sequence_order=1, week_start=1, week_end=3),
    _make_entry(phase_name=PhaseName.VEGETATIVE, sequence_order=2, week_start=3, week_end=7),
    _make_entry(phase_name=PhaseName.FLOWERING, sequence_order=3, week_start=7, week_end=12),
]
#: The seeded houseplant layout: rest closes the calendar year and opens the next one.
CALENDAR = [
    _make_entry(phase_name=PhaseName.GERMINATION, sequence_order=1, week_start=1, week_end=4),
    _make_entry(phase_name=PhaseName.DORMANCY, sequence_order=2, week_start=1, week_end=8),
    _make_entry(phase_name=PhaseName.VEGETATIVE, sequence_order=3, week_start=9, week_end=43),
    _make_entry(phase_name=PhaseName.DORMANCY, sequence_order=4, week_start=44, week_end=52),
]


class TestExplicitWeek:
    """Tests for perennial cycle restart logic."""

    @pytest.fixture
    def perennial_entries(self):
        """Houseplant plan: rooting(1-8) → juvenile(9-16) → vegetative(17-40) → dormancy(41-52)
        cycle_restart_from_sequence=3 means entries 3+4 repeat.
        """
        return [
            _make_entry(phase_name=PhaseName.SEEDLING, sequence_order=1, week_start=1, week_end=8),
            _make_entry(phase_name=PhaseName.SEEDLING, sequence_order=2, week_start=9, week_end=16),
            _make_entry(phase_name=PhaseName.VEGETATIVE, sequence_order=3, week_start=17, week_end=40),
            _make_entry(phase_name=PhaseName.DORMANCY, sequence_order=4, week_start=41, week_end=52),
        ]

    def test_direct_match_first_cycle(self, perennial_entries):
        """Week 20 should match VEGETATIVE entry directly."""
        result = _in_week(perennial_entries, "vegetative", 20, cycle_restart_from_sequence=3)
        assert result is not None
        assert result.phase_name == PhaseName.VEGETATIVE

    def test_direct_match_dormancy(self, perennial_entries):
        """Week 45 should match DORMANCY entry directly."""
        result = _in_week(perennial_entries, "dormancy", 45, cycle_restart_from_sequence=3)
        assert result is not None
        assert result.phase_name == PhaseName.DORMANCY

    def test_cycle_restart_year_2_vegetative(self, perennial_entries):
        """Week 60 (year 2) should map into recurring VEGETATIVE entry.
        Recurring range: weeks 17-52 (36 weeks). Week 60 = 8 past end.
        offset = (60-52-1) % 36 = 7. effective_week = 17+7 = 24 → VEGETATIVE (17-40).
        """
        result = _in_week(perennial_entries, "vegetative", 60, cycle_restart_from_sequence=3)
        assert result is not None
        assert result.phase_name == PhaseName.VEGETATIVE

    def test_cycle_restart_year_2_dormancy(self, perennial_entries):
        """Week 88 (year 2 late) should map into recurring DORMANCY entry.
        offset = (88-52-1) % 36 = 35. effective_week = 17+35 = 52 → DORMANCY (41-52).
        """
        result = _in_week(perennial_entries, "dormancy", 88, cycle_restart_from_sequence=3)
        assert result is not None
        assert result.phase_name == PhaseName.DORMANCY

    def test_cycle_restart_year_3(self, perennial_entries):
        """Week 100 (year 3) should still resolve via cycle restart.
        offset = (100-52-1) % 36 = 47 % 36 = 11. effective_week = 17+11 = 28 → VEGETATIVE (17-40).
        """
        result = _in_week(perennial_entries, "vegetative", 100, cycle_restart_from_sequence=3)
        assert result is not None
        assert result.phase_name == PhaseName.VEGETATIVE

    def test_no_cycle_restart_does_not_repeat_the_plan(self, perennial_entries):
        """Without cycle_restart, week 60 is past the plan: the phase overran, and a phase it does not name has none."""
        assert _explicit(perennial_entries, "vegetative", 60).overrun_weeks == 20
        assert _explicit(perennial_entries, "flowering", 60) is None

    def test_linear_plan_not_affected(self):
        """Linear cannabis plan should work as before."""
        entries = [
            _make_entry(phase_name=PhaseName.GERMINATION, sequence_order=1, week_start=1, week_end=2),
            _make_entry(phase_name=PhaseName.VEGETATIVE, sequence_order=2, week_start=3, week_end=6),
            _make_entry(phase_name=PhaseName.FLOWERING, sequence_order=3, week_start=7, week_end=14),
        ]
        result = _in_week(entries, "vegetative", 5, cycle_restart_from_sequence=None)
        assert result is not None
        assert result.phase_name == PhaseName.VEGETATIVE

    def test_a_week_past_the_phase_keeps_the_phase_and_says_so(self):
        """The issue's reproduction: vegetative W3-6, flowering W7-12, week 8."""
        match = _explicit(LINEAR, "vegetative", 8)
        assert (match.entry.phase_name, match.matched_by) == (PhaseName.VEGETATIVE, "phase")
        assert (match.phase_overrun, match.overrun_weeks) == (True, 2)

    def test_a_week_past_the_plan_keeps_the_phase_and_says_so(self):
        match = _explicit(LINEAR, "flowering", 15)
        assert (match.entry.phase_name, match.overrun_weeks) == (PhaseName.FLOWERING, 3)

    def test_a_week_past_the_plan_has_no_entry_for_a_phase_the_plan_does_not_name(self):
        assert _explicit(LINEAR, "dormancy", 15) is None

    def test_a_week_before_the_phase_is_marked_as_another_phases_entry(self):
        match = _explicit(LINEAR, "flowering", 1)
        assert (match.entry.phase_name, match.matched_by) == (PhaseName.SEEDLING, "week")
        assert match.phase_overrun is False

    def test_fallback_to_week_range_ignoring_phase_name(self):
        """If phase name doesn't match, fall back to week range."""
        entries = [
            _make_entry(phase_name=PhaseName.VEGETATIVE, sequence_order=1, week_start=1, week_end=10),
        ]
        result = _in_week(entries, "flowering", 5, cycle_restart_from_sequence=None)
        assert result is not None
        assert result.phase_name == PhaseName.VEGETATIVE

    def test_cycle_restart_first_week_after_end(self, perennial_entries):
        """Week 53 = first week of second cycle.
        offset = (53-52-1) % 36 = 0. effective_week = 17+0 = 17 → VEGETATIVE (17-40).
        """
        result = _in_week(perennial_entries, "vegetative", 53, cycle_restart_from_sequence=3)
        assert result is not None
        assert result.phase_name == PhaseName.VEGETATIVE


class TestSharedBoundaryWeek:
    """A stored plan with shared weeks serves the entries of the adjacent one (#3399)."""

    @pytest.mark.parametrize("phase", ["seedling", "vegetative", "flowering", "not in the plan"])
    @pytest.mark.parametrize("week", range(1, 13))
    def test_a_week_selects_the_entry_of_the_adjacent_plan(self, phase: str, week: int) -> None:
        def answer(entries):
            m = _explicit(entries, phase, week)
            return m and (m.entry.phase_name, m.plan_week, m.matched_by)

        assert answer(SHARED) == answer(LINEAR)

    def test_the_last_planned_week_is_no_overrun_and_the_next_one_is(self) -> None:
        """Vegetative is stored as 3-7 with flowering from 7: weeks 3 to 7 are planned."""
        derived = [_derived(SHARED, "vegetative", weeks) for weeks in range(7)]
        assert {m.entry.phase_name for m in derived} == {PhaseName.VEGETATIVE}
        assert [(m.plan_week, m.overrun_weeks) for m in derived][3:] == [(6, 0), (7, 0), (8, 1), (9, 2)]
        assert [_explicit(SHARED, "vegetative", w).overrun_weeks for w in (6, 7, 8)] == [0, 0, 1]

    def test_a_single_week_entry_keeps_its_week(self) -> None:
        """W1-1 / W1-2 / W2-3 (the microgreens seed): shortening must not leave an entry without a week."""
        entries = [
            _make_entry(phase_name=PhaseName.GERMINATION, sequence_order=1, week_start=1, week_end=1),
            _make_entry(phase_name=PhaseName.SEEDLING, sequence_order=2, week_start=1, week_end=2),
            _make_entry(phase_name=PhaseName.FLUSHING, sequence_order=3, week_start=2, week_end=3),
        ]
        assert _explicit(entries, "germination", 1).entry.phase_name == PhaseName.GERMINATION
        assert _explicit(entries, "seedling", 1).entry.phase_name == PhaseName.SEEDLING
        assert _explicit(entries, "seedling", 2).overrun_weeks == 0
        assert _explicit(entries, "seedling", 3).overrun_weeks == 1


def _derived(entries, phase: str, weeks_ago: int, restart: int | None = None, days: int = 0) -> PlanEntryMatch:
    started = TODAY - timedelta(weeks=weeks_ago, days=days)
    match = resolve_plan_entry(entries, PlanPosition(phase, phase_started_on=started), restart, today=TODAY)
    assert match is not None
    return match


class TestDerivedWeek:
    """Without a week it is counted from the start of the phase (#3401)."""

    @pytest.mark.parametrize(("days", "week"), [(0, 3), (6, 3), (7, 4), (27, 6)])
    def test_counts_from_the_first_week_the_plan_gives_the_phase(self, days: int, week: int) -> None:
        match = _derived(LINEAR, "vegetative", 0, days=days)
        assert (match.entry.phase_name, match.plan_week) == (PhaseName.VEGETATIVE, week)
        assert match.phase_overrun is False

    def test_the_first_week_past_the_phase_is_an_overrun(self) -> None:
        match = _derived(LINEAR, "vegetative", 4)
        assert (match.entry.phase_name, match.plan_week, match.overrun_weeks) == (PhaseName.VEGETATIVE, 7, 1)

    def test_a_split_phase_walks_through_its_entries(self) -> None:
        entries = [
            _make_entry(phase_name=PhaseName.FLOWERING, sequence_order=1, week_start=1, week_end=2),
            _make_entry(phase_name=PhaseName.FLOWERING, sequence_order=2, week_start=3, week_end=5),
        ]
        assert [_derived(entries, "flowering", w).entry.sequence_order for w in range(6)] == [1, 1, 2, 2, 2, 2]
        assert [_derived(entries, "flowering", w).overrun_weeks for w in (4, 5)] == [0, 1]

    def test_a_gap_inside_a_phase_keeps_the_entry_without_an_overrun(self) -> None:
        entries = [
            _make_entry(phase_name=PhaseName.FLOWERING, sequence_order=1, week_start=1, week_end=2),
            _make_entry(phase_name=PhaseName.FLOWERING, sequence_order=2, week_start=4, week_end=5),
        ]
        match = _derived(entries, "flowering", 2)
        assert (match.entry.sequence_order, match.overrun_weeks) == (1, 0)
        assert _explicit(entries, "flowering", 3).overrun_weeks == 0

    def test_a_later_occurrence_of_the_phase_does_not_hide_the_overrun(self) -> None:
        entries = [
            _make_entry(phase_name=PhaseName.VEGETATIVE, sequence_order=1, week_start=1, week_end=4),
            _make_entry(phase_name=PhaseName.FLOWERING, sequence_order=2, week_start=5, week_end=8),
            _make_entry(phase_name=PhaseName.VEGETATIVE, sequence_order=3, week_start=9, week_end=12),
        ]
        match = _derived(entries, "vegetative", 9)
        assert (match.entry.sequence_order, match.overrun_weeks) == (1, 6)

    @pytest.mark.parametrize(
        ("weeks_ago", "sequence", "plan_week", "overrun"), [(0, 4, 44, 0), (8, 4, 52, 0), (9, 2, 1, 0), (17, 2, 9, 1)]
    )
    def test_a_rest_across_the_turn_of_the_cycle_is_one_phase(
        self, weeks_ago: int, sequence: int, plan_week: int, overrun: int
    ) -> None:
        match = _derived(CALENDAR, "dormancy", weeks_ago, restart=2)
        assert (match.entry.sequence_order, match.plan_week, match.overrun_weeks) == (sequence, plan_week, overrun)

    def test_a_future_phase_start_is_week_one(self) -> None:
        assert _derived(LINEAR, "vegetative", -2).plan_week == 3

    @pytest.mark.parametrize("position_phase", ["dormancy", ""])
    def test_a_phase_the_plan_does_not_name_counts_from_planting(self, position_phase: str) -> None:
        position = PlanPosition(position_phase, TODAY, growing_since=TODAY - timedelta(weeks=4))
        match = resolve_plan_entry(LINEAR, position, None, today=TODAY)
        assert (match.entry.phase_name, match.plan_week, match.matched_by) == (PhaseName.VEGETATIVE, 5, "week")

    def test_whole_weeks_since(self) -> None:
        assert [whole_weeks_since(TODAY - timedelta(days=d), TODAY) for d in (-9, 0, 6, 7, 28)] == [1, 1, 1, 2, 5]
        assert whole_weeks_since(None, TODAY) == 1


class TestAPhaseThePlanGivesTwice:
    """The strawberry plan: vegetative in spring (9-16) and, reduced, in autumn (31-40) (#3401)."""

    WEEKS = [
        (PhaseName.SEEDLING, 1, 8),
        (PhaseName.VEGETATIVE, 9, 16),
        (PhaseName.FLOWERING, 17, 30),
        (PhaseName.VEGETATIVE, 31, 40),
        (PhaseName.DORMANCY, 41, 52),
    ]

    def _match(self, entered: int, weeks_in_phase: int = 1, phase: str = "vegetative") -> PlanEntryMatch:
        entries = [
            _make_entry(phase_name=p, sequence_order=i, week_start=s, week_end=e)
            for i, (p, s, e) in enumerate(self.WEEKS, 1)
        ]
        started = TODAY - timedelta(weeks=weeks_in_phase - 1)
        position = PlanPosition(phase, started, growing_since=started - timedelta(weeks=entered - 1))
        match = resolve_plan_entry(entries, position, 2, today=TODAY)
        assert match is not None
        return match

    @pytest.mark.parametrize(
        ("entered", "week_start"),
        [
            (9, 9),
            (16, 9),
            (31, 31),
            (40, 31),
            (6, 9),  # early: the next occurrence the plan reaches
            (28, 31),
            (45, 9),  # none ahead: the first of the next cycle
            (53, 9),  # second year, by the plan's cycle (44 weeks from week 9)
            (75, 31),
        ],
    )
    def test_the_week_the_phase_began_selects_the_occurrence(self, entered: int, week_start: int) -> None:
        match = self._match(entered)
        assert (match.entry.week_start, match.plan_week, match.overrun_weeks) == (week_start, week_start, 0)

    def test_a_long_spring_does_not_move_on_to_the_autumn_entry(self) -> None:
        match = self._match(9, weeks_in_phase=12)
        assert (match.entry.week_start, match.plan_week, match.overrun_weeks) == (9, 20, 4)


def _houseplant() -> list[NutrientPlanPhaseEntry]:
    """The shape of the shipped houseplant plans: two entries from planting, then the calendar year."""
    return [
        _make_entry(phase_name="germination", sequence_order=1, week_start=1, week_end=4),
        _make_entry(phase_name="seedling", sequence_order=2, week_start=5, week_end=16),
        _make_entry(phase_name="dormancy", sequence_order=3, week_start=1, week_end=8, time_base="calendar_year"),
        _make_entry(phase_name="vegetative", sequence_order=4, week_start=9, week_end=43, time_base="calendar_year"),
        _make_entry(phase_name="dormancy", sequence_order=5, week_start=44, week_end=52, time_base="calendar_year"),
    ]


class TestTimeBase:
    """#3427: an entry counts either from planting or over the calendar year, never both."""

    JANUARY = date(2027, 1, 13)
    JULY = date(2027, 7, 14)

    def _match(self, phase: str, planted_days_ago: int, today: date, **kwargs) -> PlanEntryMatch | None:
        since = today - timedelta(days=planted_days_ago)
        position = PlanPosition(
            phase_name=phase, phase_started_on=since, growing_since=since, hemisphere=kwargs.pop("hemisphere", "north")
        )
        return resolve_plan_entry(_houseplant(), position, 3, today=today, **kwargs)

    def test_an_entry_without_the_marker_counts_from_planting(self) -> None:
        assert _make_entry().time_base == "from_planting"

    @pytest.mark.parametrize("weeks_since_planting", [20, 27, 60, 200])
    def test_an_established_plant_follows_the_calendar_not_its_age(self, weeks_since_planting: int) -> None:
        winter = self._match("winter_rest", weeks_since_planting * 7, self.JANUARY)
        summer = self._match("active_growth", weeks_since_planting * 7, self.JULY)
        assert winter is not None and summer is not None
        assert (winter.entry.sequence_order, winter.plan_week) == (3, 2)
        assert (summer.entry.sequence_order, summer.plan_week) == (4, 28)
        assert not winter.phase_overrun and not summer.phase_overrun

    @pytest.mark.parametrize("run_started_days_ago", [7, None])
    def test_established_plants_in_a_new_run_keep_following_the_calendar(self, run_started_days_ago) -> None:
        """A run counts from its own start; the phase of its plants says that they are older."""
        started = None if run_started_days_ago is None else self.JULY - timedelta(days=run_started_days_ago)
        began = self.JULY - timedelta(days=700)
        position = PlanPosition(phase_name="active_growth", phase_started_on=began, growing_since=started)

        match = resolve_plan_entry(_houseplant(), position, 3, today=self.JULY)

        assert match is not None
        assert (match.entry.sequence_order, match.plan_week) == (4, 28)

    def test_the_entry_from_planting_is_dated_by_the_same_count(self) -> None:
        """Ten weeks in the phase, run started a week ago: the seedling entry (5-16), not the germination one."""
        position = PlanPosition(
            phase_name="establishment",
            phase_started_on=self.JULY - timedelta(days=9 * 7),
            growing_since=self.JULY - timedelta(days=7),
        )

        match = resolve_plan_entry(_houseplant(), position, 3, today=self.JULY)

        assert match is not None
        assert (match.entry.sequence_order, match.plan_week) == (2, 10)

    def test_a_new_plant_takes_the_entries_from_planting_whatever_the_month(self) -> None:
        match = self._match("establishment", 14, self.JULY)
        assert match is not None
        assert (match.entry.sequence_order, match.plan_week) == (1, 3)

    def test_the_week_after_the_last_planted_one_is_the_calendars(self) -> None:
        last = self._match("establishment", 15 * 7 + 6, self.JULY)
        first = self._match("establishment", 16 * 7, self.JULY)
        assert last is not None and first is not None
        assert (last.entry.sequence_order, first.entry.sequence_order) == (2, 4)

    def test_a_phase_of_the_calendar_part_is_dated_by_the_calendar(self) -> None:
        """The plant stands in ``vegetative``; in January the plan rests, so nothing may be fed."""
        match = self._match("vegetative", 300, self.JANUARY)
        assert match is not None
        assert (match.entry.phase_name, match.matched_by) == ("dormancy", "week")
        summer = self._match("vegetative", 300, self.JULY)
        assert summer is not None
        assert (summer.entry.phase_name, summer.matched_by) == ("vegetative", "phase")

    def test_a_phase_only_the_planted_part_names_keeps_its_overrun(self) -> None:
        match = self._match("seedling", 20 * 7, self.JULY)
        assert match is not None
        assert (match.entry.sequence_order, match.phase_overrun) == (2, True)

    def test_a_phase_both_parts_name_is_placed_by_the_week_it_began(self) -> None:
        entries = [
            _make_entry(phase_name="vegetative", sequence_order=1, week_start=1, week_end=4),
            _make_entry(
                phase_name="vegetative", sequence_order=2, week_start=1, week_end=52, time_base="calendar_year"
            ),
        ]

        def order(began_weeks_after_planting: int) -> int:
            planted = self.JULY - timedelta(weeks=60)
            began = planted + timedelta(weeks=began_weeks_after_planting)
            match = resolve_plan_entry(entries, PlanPosition("vegetative", began, planted), None, today=self.JULY)
            assert match is not None
            return match.entry.sequence_order

        assert (order(0), order(4)) == (1, 2)

    def test_a_named_week_counts_from_planting(self) -> None:
        inside = self._match("winter_rest", 0, self.JULY, plan_week=6)
        after = self._match("winter_rest", 0, self.JULY, plan_week=17)
        assert inside is not None and after is not None
        assert (inside.entry.sequence_order, after.entry.sequence_order) == (2, 4)

    def test_the_southern_hemisphere_shifts_the_calendar_half_a_year(self) -> None:
        january = self._match("active_growth", 400, self.JANUARY, hemisphere="south")
        july = self._match("winter_rest", 400, self.JULY, hemisphere="south")
        assert january is not None and july is not None
        assert (january.entry.phase_name, january.plan_week) == ("vegetative", 28)
        assert (july.entry.phase_name, july.plan_week) == ("dormancy", 2)

    @pytest.mark.parametrize("day", [date(2026, 12, 31), date(2027, 1, 1), date(2027, 1, 3)])
    def test_iso_week_53_is_the_last_week_of_the_plan_year(self, day: date) -> None:
        match = self._match("winter_rest", 400, day)
        assert match is not None
        assert (match.entry.sequence_order, match.plan_week) == (5, 52)

    def test_an_entry_across_the_turn_of_the_year_covers_both_sides(self) -> None:
        entries = [
            _make_entry(
                phase_name="vegetative", sequence_order=1, week_start=9, week_end=43, time_base="calendar_year"
            ),
            _make_entry(phase_name="dormancy", sequence_order=2, week_start=44, week_end=60, time_base="calendar_year"),
        ]
        for day in (self.JANUARY, date(2027, 12, 1)):
            match = resolve_plan_entry(entries, PlanPosition("x"), None, today=day)
            assert match is not None
            assert match.entry.phase_name == "dormancy"


class TestValidatorReadsTheTwoCountsApart:
    def test_the_houseplant_shape_is_complete(self, validator) -> None:
        assert validator.validate_completeness(_houseplant())["issues"] == []

    def test_the_same_weeks_without_the_marker_still_overlap(self, validator) -> None:
        entries = [e.model_copy(update={"time_base": "from_planting"}) for e in _houseplant()]
        assert len(validator.validate_completeness(entries)["issues"]) == 3

    def test_a_gap_is_found_in_each_part_and_named_with_it(self, validator) -> None:
        entries = _houseplant()
        entries[1].week_start = 6
        entries[3].week_start = 11
        assert validator.validate_completeness(entries)["issues"] == [
            "Week gap: no entry covers W5-5",
            "Week gap: no entry covers W9-10 (calendar year)",
        ]

    def test_a_year_that_does_not_close_is_a_gap(self, validator) -> None:
        issues = validator.validate_completeness(_houseplant()[:4])["issues"]
        assert issues == ["Week gap: no entry covers W44-52 (calendar year)"]

    def test_an_entry_reaching_into_the_next_year_may_not_run_into_the_first(self, validator) -> None:
        entries = _houseplant()
        entries[4].week_end = 54
        (issue,) = validator.validate_completeness(entries)["issues"]
        assert issue.startswith("Overlapping weeks: dormancy (W44-54) and dormancy (W1-8)")

    def test_a_calendar_week_past_the_year_is_reported(self, validator) -> None:
        entries = _houseplant()
        entries[4].week_start, entries[4].week_end = 60, 61
        assert any("W60" in i and "52" in i for i in validator.validate_completeness(entries)["issues"])
