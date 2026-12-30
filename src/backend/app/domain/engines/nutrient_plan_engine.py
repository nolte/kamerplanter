"""The week rule of nutrient plans (REQ-004 v3.11 §"Aktuelle-Woche-Berechnung", #3399 / #3401 / #3427).

One module states which entry covers week *w* of phase *p*; the plan validator, the dosage routes of
plants and runs and the calendar read it from here:

* Plan weeks are 1-based, ``week_start`` and ``week_end`` are both inclusive, and the entries of a plan
  are adjacent (1-2 / 3-6).
* Stored plans may still share a boundary week (1-2 / 2-4). That week belongs to the entry that *begins*
  in it, so every phase starts in its own first week and no week has two entries. For a plant still in
  the earlier phase it is that phase's last planned week. The validator reports the shared week; reading
  such a plan needs no rewrite.
* The week is derived from the phase: whole weeks since the phase began, counted from the first week
  the plan gives that phase. Where the plan gives it twice, the week the plant entered it - counted from
  planting - selects the occurrence.
* A phase that outlasts its weeks keeps its last entry, and the match says by how many weeks.
* An entry marked ``calendar_year`` numbers the weeks of the calendar year instead, and is only ever compared
  with today's calendar week. A plan may hold both: the entries from planting come first, the calendar takes
  over after the last of them (:func:`_follows_the_calendar`).
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date
from typing import Literal, Protocol

from app.common.enums import PhaseName, PlanTimeBase
from app.domain.models.nutrient_plan import NutrientPlanPhaseEntry

ALL_PHASES = [p for p in PhaseName]

#: The calendar part of a plan is laid out over 52 weeks; ISO week 53 counts as the last of them.
CALENDAR_YEAR_WEEKS = 52


class PlanEntry(Protocol):
    """What the week rule reads of a phase entry (a model, or a raw calendar row)."""

    @property
    def phase_name(self) -> str: ...
    @property
    def sequence_order(self) -> int: ...
    @property
    def week_start(self) -> int: ...
    @property
    def week_end(self) -> int: ...
    @property
    def time_base(self) -> PlanTimeBase: ...


@dataclass(frozen=True)
class PlanPosition:
    """Where a plant, or the plants of a run, stand: the current phase and the dates to count from."""

    phase_name: str
    phase_started_on: date | None = None
    #: Planting date of a plant, start of a run: the count when the plan does not know the phase.
    growing_since: date | None = None
    #: Of the site. A plan's calendar year is written for the north; the south reads it half a year shifted.
    hemisphere: Literal["north", "south"] = "north"


@dataclass(frozen=True)
class PlanEntryMatch[E: PlanEntry]:
    """The entry that applies, and how it was found."""

    entry: E
    #: The week of the plan; it lies past the entry's ``week_end`` when the phase overran. For a
    #: ``calendar_year`` entry it is the week of the plan's calendar year.
    plan_week: int
    #: ``week``: the entry covers the week but belongs to another phase than the current one.
    matched_by: Literal["phase", "week"]
    #: Whole weeks the current phase has outlasted the plan; 0 while the plan covers it.
    overrun_weeks: int = 0

    @property
    def phase_overrun(self) -> bool:
        return self.overrun_weeks > 0


@dataclass(frozen=True)
class _Window[E: PlanEntry]:
    """An entry with the weeks it covers, both inclusive.

    ``shift`` is what a season's turn added to the weeks, so that a rest phase running from the end of a
    cycle into the next one (44-52, then 1-8) is one continuous count.
    """

    entry: E
    start: int
    end: int
    shift: int = 0


def whole_weeks_since(start: date | None, today: date) -> int:
    """The 1-based count of weeks since ``start``; week 1 without a start or before it."""
    return 1 if start is None else max(1, (today - start).days // 7 + 1)


def plan_calendar_week(today: date, hemisphere: Literal["north", "south"] = "north") -> int:
    """The week 1-52 of a plan's calendar year; in the south week 1 is the first week of July."""
    week = min(today.isocalendar().week, CALENDAR_YEAR_WEEKS)
    return week if hemisphere == "north" else (week - 1 + CALENDAR_YEAR_WEEKS // 2) % CALENDAR_YEAR_WEEKS + 1


def is_shared_boundary(earlier: PlanEntry, later: PlanEntry) -> bool:
    """Whether ``later`` begins in the last week of ``earlier`` (1-2 / 2-4)."""
    return earlier.week_start < later.week_start == earlier.week_end


def _windows[E: PlanEntry](entries: Sequence[E]) -> list[_Window[E]]:
    """The entries in sequence order with the weeks each covers; a shared week goes to the later one."""
    ordered = sorted(entries, key=lambda e: e.sequence_order)
    windows = []
    for index, entry in enumerate(ordered):
        following = ordered[index + 1] if index + 1 < len(ordered) else None
        shared = following is not None and is_shared_boundary(entry, following)
        windows.append(_Window(entry, entry.week_start, entry.week_end - 1 if shared else entry.week_end))
    return windows


def _recurring[E: PlanEntry](windows: list[_Window[E]], cycle_restart: int | None) -> list[_Window[E]]:
    """The part of a seasonal plan that repeats; empty for a linear plan."""
    if cycle_restart is None:
        return []
    return [w for w in windows if w.entry.sequence_order >= cycle_restart]


def _phase_stretches[E: PlanEntry](
    windows: list[_Window[E]], phase: str, cycle_restart: int | None
) -> list[list[_Window[E]]]:
    """The stretches of consecutive entries the plan gives ``phase``; empty when it names none.

    In a seasonal plan a phase that closes the cycle and opens the next one is a single stretch that
    begins at the end of the cycle: a rest phase stored as 1-8 and 44-52 starts in week 44.
    """
    runs: list[list[_Window[E]]] = []
    previous: str | None = None
    for window in windows:
        if window.entry.phase_name == phase:
            if previous == phase:
                runs[-1].append(window)
            else:
                runs.append([window])
        previous = window.entry.phase_name

    cycle = _recurring(windows, cycle_restart)
    if len(runs) > 1 and cycle and runs[0][0] is cycle[0] and runs[-1][-1] is cycle[-1]:
        length = cycle[-1].end - cycle[0].start + 1
        turned = [_Window(w.entry, w.start + length, w.end + length, shift=length) for w in runs[0]]
        return [*runs[1:-1], [*runs[-1], *turned]]
    return runs


def _stretch_begun_in[E: PlanEntry](stretches: list[list[_Window[E]]], week: int) -> list[_Window[E]]:
    """The occurrence of a phase that a plant entering it in plan week ``week`` is in.

    The one that covers the week, else the next one the plan reaches, else the first (the next cycle's).
    """
    for stretch in stretches:
        if any(w.entry.week_start <= week <= w.entry.week_end for w in stretch):
            return stretch
    ahead = [s for s in stretches if s[0].entry.week_start > week]
    return min(ahead, key=lambda s: s[0].entry.week_start) if ahead else stretches[0]


def _covering[E: PlanEntry](windows: list[_Window[E]], week: int) -> _Window[E] | None:
    return next((w for w in windows if w.start <= week <= w.end), None)


def _held[E: PlanEntry](windows: list[_Window[E]], week: int) -> _Window[E] | None:
    """The entry that ran last before ``week``."""
    ended = [w for w in windows if w.end < week]
    return max(ended, key=lambda w: w.end) if ended else None


def _overrun(entry_end: int, week: int) -> int:
    """Weeks past ``entry_end``, the *stored* last week of the phase's own entry.

    A shared boundary week belongs to the later entry when only the week selects, but for a plant that is
    still in the earlier phase it is the last planned week, not one too many.
    """
    return max(0, week - entry_end)


def _wrapped[E: PlanEntry](
    windows: list[_Window[E]], week: int, cycle_restart: int | None
) -> tuple[int, list[_Window[E]]]:
    """A week past the plan mapped into the recurring part, with the entries to search for it."""
    cycle = _recurring(windows, cycle_restart)
    if cycle and week > cycle[-1].end and _covering(windows, week) is None:
        cycle_length = cycle[-1].end - cycle[0].start + 1
        if cycle_length > 0:
            return cycle[0].start + (week - cycle[-1].end - 1) % cycle_length, cycle
    return week, windows


def _match_phase_week[E: PlanEntry](stretch: list[_Window[E]], weeks_in_phase: int) -> PlanEntryMatch[E]:
    """The entry for the n-th week of a phase, inside the phase's own weeks only."""
    week = stretch[0].start + weeks_in_phase - 1
    window = _covering(stretch, week) or _held(stretch, week) or stretch[0]
    return PlanEntryMatch(
        entry=window.entry,
        plan_week=week - window.shift,
        matched_by="phase",
        overrun_weeks=_overrun(max(w.entry.week_end + w.shift for w in stretch), week),
    )


def _match_plan_week[E: PlanEntry](
    windows: list[_Window[E]], phase: str, week: int, cycle_restart: int | None
) -> PlanEntryMatch[E] | None:
    """The entry for a week of the plan that the caller names or that was counted from planting."""
    week, pool = _wrapped(windows, week, cycle_restart)

    of_phase = [w for w in pool if w.entry.phase_name == phase]
    if window := _covering(of_phase, week):
        return PlanEntryMatch(entry=window.entry, plan_week=week, matched_by="phase")
    if window := _held(of_phase, week):
        following = pool[pool.index(window) + 1 :][:1]
        in_gap = bool(following) and following[0].entry.phase_name == phase
        return PlanEntryMatch(
            entry=window.entry,
            plan_week=week,
            matched_by="phase",
            # A gap between two entries of the phase is a hole in the plan, not a phase that ran too long.
            overrun_weeks=0 if in_gap else _overrun(window.entry.week_end, week),
        )
    # The phase is unknown to the plan, or the plan reaches it later: the week decides, and says so.
    if window := _covering(pool, week):
        return PlanEntryMatch(entry=window.entry, plan_week=week, matched_by="week")
    return None


def _match_calendar_week[E: PlanEntry](entries: Sequence[E], phase: str, week: int) -> PlanEntryMatch[E] | None:
    """The ``calendar_year`` entry for a calendar week. The date decides; a phase cannot outlast it."""
    windows = _windows(entries)
    # An entry may run across the turn of the year (44-60): its weeks past 52 are the first of the next one.
    window = _covering(windows, week) or _covering(windows, week + CALENDAR_YEAR_WEEKS)
    if window is None:
        return None
    return PlanEntryMatch(
        entry=window.entry, plan_week=week, matched_by="phase" if window.entry.phase_name == phase else "week"
    )


def _follows_the_calendar(
    planted: Sequence[PlanEntry],
    seasonal: Sequence[PlanEntry],
    position: PlanPosition,
    *,
    today: date,
    plan_week: int | None,
) -> bool:
    """Whether a plant on a plan with both counts has left the entries that count from planting.

    A phase only one part names decides by itself. Otherwise - the houseplant sequences name none of the
    phases of their plans - the weeks since planting do: past the last of the planted entries, the calendar
    applies. For a phase both parts name it is the week the phase began that counts, as for any phase a
    plan gives twice.
    """
    last_week = max(e.week_end for e in planted)
    if plan_week is not None:
        return plan_week > last_week
    in_planted = any(e.phase_name == position.phase_name for e in planted)
    in_seasonal = any(e.phase_name == position.phase_name for e in seasonal)
    if in_planted != in_seasonal:
        return in_seasonal
    reference = position.phase_started_on or today if in_planted else today
    return whole_weeks_since(position.growing_since, reference) > last_week


def resolve_plan_entry[E: PlanEntry](
    entries: Sequence[E],
    position: PlanPosition,
    cycle_restart_from_sequence: int | None,
    *,
    today: date,
    plan_week: int | None = None,
) -> PlanEntryMatch[E] | None:
    """The phase entry that applies today, or in ``plan_week`` when the caller names one.

    Without ``plan_week`` the week is counted from the start of the current phase and stays inside that
    phase's entries. Only when the plan does not name the phase, or its start is unknown, the weeks since
    planting select the entry. ``None`` when no entry covers the week.

    ``calendar_year`` entries are compared with the calendar week of ``today`` only; ``plan_week`` counts
    from planting and past the last such entry leaves the choice to the calendar.
    """
    seasonal = [e for e in entries if e.time_base == PlanTimeBase.CALENDAR_YEAR]
    if seasonal:
        # A run counts from its own start, which its plants may be older than: a phase that began earlier
        # says so. Without this, established houseplants in a new run were fed as cuttings.
        known = [d for d in (position.growing_since, position.phase_started_on) if d is not None]
        position = replace(position, growing_since=min(known, default=None))
        planted = [e for e in entries if e.time_base != PlanTimeBase.CALENDAR_YEAR]
        if not planted or _follows_the_calendar(planted, seasonal, position, today=today, plan_week=plan_week):
            week = plan_calendar_week(today, position.hemisphere)
            return _match_calendar_week(seasonal, position.phase_name, week)
        entries = planted
    windows = _windows(entries)
    if plan_week is None:
        stretches = _phase_stretches(windows, position.phase_name, cycle_restart_from_sequence)
        if stretches and position.phase_started_on is not None:
            # A plan may give a phase twice (strawberry: vegetative in spring and autumn). The week the phase
            # began in selects, not today's: a phase that runs long must not move on to its next occurrence.
            entered = whole_weeks_since(position.growing_since, position.phase_started_on)
            entered, _ = _wrapped(windows, entered, cycle_restart_from_sequence)
            stretch = _stretch_begun_in(stretches, entered)
            return _match_phase_week(stretch, whole_weeks_since(position.phase_started_on, today))
        plan_week = whole_weeks_since(position.growing_since, today)
    return _match_plan_week(windows, position.phase_name, plan_week, cycle_restart_from_sequence)


def _weeks(entry: PlanEntry) -> str:
    return f"{entry.phase_name} (W{entry.week_start}-{entry.week_end})"


def _adjacency_issues(entries: Sequence[PlanEntry]) -> list[str]:
    """Gaps, shared boundary weeks and overlaps of entries that number their weeks on one count."""
    # Both bounds are inclusive: the next entry starts in the week after the previous one ends.
    issues: list[str] = []
    by_week = sorted(entries, key=lambda e: (e.week_start, e.week_end, e.sequence_order))
    for prev, curr in zip(by_week, by_week[1:], strict=False):
        if curr.week_start > prev.week_end + 1:
            issues.append(f"Week gap: no entry covers W{prev.week_end + 1}-{curr.week_start - 1}")
        elif is_shared_boundary(prev, curr):
            issues.append(
                f"Shared boundary week W{curr.week_start}: {_weeks(prev)} and {_weeks(curr)}; "
                f"end the first entry in W{curr.week_start - 1}"
            )
        elif curr.week_start <= prev.week_end:
            issues.append(f"Overlapping weeks: {_weeks(prev)} and {_weeks(curr)}")
    return issues


def _calendar_issues(entries: Sequence[PlanEntry]) -> list[str]:
    """The findings of the ``calendar_year`` part, which must also close the year: 52 is followed by 1."""
    if not entries:
        return []
    issues = [
        f"Calendar week out of range: {_weeks(e)}; a year has {CALENDAR_YEAR_WEEKS} weeks"
        for e in entries
        if e.week_start > CALENDAR_YEAR_WEEKS
    ]
    issues += _adjacency_issues(entries)
    first = min(entries, key=lambda e: e.week_start)
    last = max(entries, key=lambda e: e.week_end)
    uncovered = first.week_start + CALENDAR_YEAR_WEEKS - last.week_end - 1
    if uncovered > 0:
        start, end = last.week_end + 1, last.week_end + uncovered
        if start > CALENDAR_YEAR_WEEKS:
            start, end = start - CALENDAR_YEAR_WEEKS, end - CALENDAR_YEAR_WEEKS
        elif end > CALENDAR_YEAR_WEEKS:
            end -= CALENDAR_YEAR_WEEKS
        issues.append(f"Week gap: no entry covers W{start}-{end}")
    elif uncovered < 0:
        issues.append(f"Overlapping weeks: {_weeks(last)} and {_weeks(first)} of the next year")
    return [f"{issue} (calendar year)" for issue in issues]


class NutrientPlanValidator:
    """Validates nutrient plan completeness."""

    def validate_completeness(self, entries: list[NutrientPlanPhaseEntry]) -> dict:
        """Check if weeks are contiguous and report unused phases as hints.

        Not all plans use every PhaseName (e.g. houseplant plans skip
        FLOWERING/HARVEST, cannabis plans skip DORMANCY).  Missing phases
        are reported as informational ``hints``, not blocking ``issues``.
        """
        covered_phases = {e.phase_name for e in entries}
        hints = [f"Phase not used: {phase.value}" for phase in ALL_PHASES if phase not in covered_phases]

        # Two counts, two checks: week 9 from planting and calendar week 9 are different weeks (#3427).
        issues = _adjacency_issues([e for e in entries if e.time_base != PlanTimeBase.CALENDAR_YEAR])
        issues += _calendar_issues([e for e in entries if e.time_base == PlanTimeBase.CALENDAR_YEAR])

        return {"complete": not issues, "issues": issues, "hints": hints}
