"""REQ-015-A §3.2/§4 (#3467) — the frost rule also holds for species with fixed sowing months.

The species are the real seed data, folded together the way the seed jobs do it: ``species.yaml`` first, then the
plant-info files, which only fill empty fields.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import pytest

from app.common.enums import FrostTolerance
from app.domain.engines.sowing_calendar_engine import (
    NOTE_SOWING_MONTHS_BEFORE_FROST_END,
    FrostConfig,
    SowingBar,
    SowingCalendarEngine,
    SowingCalendarEntry,
    SpeciesData,
)
from app.migrations.seed_plant_info_extended import YAML_FILES
from app.migrations.yaml_loader import load_yaml

YEAR = 2027

_FIELDS = tuple(name for name in SpeciesData.model_fields if name not in {"key", "scientific_name", "traits"})


def _seeded() -> dict[str, dict[str, Any]]:
    species: dict[str, dict[str, Any]] = {}
    for file in ("species.yaml", "plant_info.yaml", *YAML_FILES):
        data = load_yaml(file)
        rows = [(row["scientific_name"], row) for key in ("species", "new_species") for row in data.get(key) or []]
        rows += list((data.get("species_enrichment") or {}).items())
        for name, row in rows:
            stored = species.setdefault(name, {})
            for field in _FIELDS:
                if stored.get(field) in (None, "", []) and row.get(field) is not None:
                    stored[field] = row[field]
    return species


SEEDED = _seeded()

#: First planting day without any stored frost date: 16 May, or 15 May plus the offset of the species if later.
SENSITIVE_WITH_FIXED_MONTHS = {
    "Cucumis sativus": date(YEAR, 5, 16),
    "Cucurbita maxima": date(YEAR, 5, 16),
    "Cucurbita pepo": date(YEAR, 5, 16),
    "Dahlia x cultorum": date(YEAR, 5, 16),
    "Glycine max": date(YEAR, 5, 16),
    "Helianthus annuus": date(YEAR, 5, 16),
    "Ocimum basilicum": date(YEAR, 5, 16),
    "Phaseolus vulgaris": date(YEAR, 5, 22),
    "Satureja hortensis": date(YEAR, 5, 25),
    "Sorghum bicolor": date(YEAR, 5, 16),
    "Tagetes patula": date(YEAR, 5, 29),
    "Tigridia pavonia": date(YEAR, 5, 22),
    "Tropaeolum majus": date(YEAR, 5, 29),
    "Zea mays": date(YEAR, 5, 16),
}


def _species(name: str) -> SpeciesData:
    return SpeciesData(key="sp", scientific_name=name, **SEEDED[name])


def _made(**fields: Any) -> SpeciesData:
    fields.setdefault("frost_sensitivity", FrostTolerance.SENSITIVE)
    return SpeciesData(key="sp", scientific_name="Testus", **fields)


def _entry(species: SpeciesData, frost: FrostConfig | None = None) -> SowingCalendarEntry:
    (entry,) = SowingCalendarEngine().build_calendar([species], frost or FrostConfig(), YEAR)
    return entry


def _bars(entry: SowingCalendarEntry, phase: str) -> list[SowingBar]:
    return [bar for bar in entry.bars if bar.phase == phase]


def test_the_list_covers_every_seeded_sensitive_species_with_fixed_months() -> None:
    affected = {
        name
        for name, row in SEEDED.items()
        if row.get("frost_sensitivity") == "sensitive" and (row.get("direct_sow_months") or row.get("growing_periods"))
    }
    assert affected == set(SENSITIVE_WITH_FIXED_MONTHS)


@pytest.mark.parametrize(("name", "first_day"), SENSITIVE_WITH_FIXED_MONTHS.items())
def test_a_seeded_sensitive_species_waits_for_the_frost_safe_day(name: str, first_day: date) -> None:
    entry = _entry(_species(name))

    (planting,) = _bars(entry, "outdoor_planting")
    last_month = max(SEEDED[name]["direct_sow_months"])
    assert planting.start_date == first_day
    assert planting.end_date == date(YEAR, last_month + 1, 1) - timedelta(days=1)
    assert entry.notes == []
    terminal = _bars(entry, "harvest") + _bars(entry, "flowering")
    assert terminal and all(bar.start_date > planting.end_date for bar in terminal)


@pytest.mark.parametrize("name", ["Solanum lycopersicum", "Capsicum annuum"])
def test_a_seeded_sensitive_species_without_fixed_months_waits_too(name: str) -> None:
    assert not SEEDED[name].get("direct_sow_months")

    assert _bars(_entry(_species(name)), "outdoor_planting")[0].start_date == date(YEAR, 5, 16)
    late = FrostConfig(last_frost_date=date(2020, 5, 25))
    assert _bars(_entry(_species(name), late), "outdoor_planting")[0].start_date == date(YEAR, 5, 25)


def test_the_seed_files_agree_on_the_potato() -> None:
    enrichment = load_yaml("plant_info_outdoor_2.yaml")["species_enrichment"]["Solanum tuberosum"]

    assert enrichment["frost_sensitivity"] == SEEDED["Solanum tuberosum"]["frost_sensitivity"] == "moderate"


def test_a_late_last_frost_of_the_site_moves_the_start_by_the_offset() -> None:
    # Hardiness zone 5a: 25 May.
    entry = _entry(_species("Tropaeolum majus"), FrostConfig(last_frost_date=date(2020, 5, 25)))

    assert _bars(entry, "outdoor_planting")[0].start_date == date(YEAR, 6, 8)


def test_an_early_last_frost_does_not_lift_the_ice_saints() -> None:
    entry = _entry(_species("Zea mays"), FrostConfig(last_frost_date=date(2020, 4, 10)))

    assert _bars(entry, "outdoor_planting")[0].start_date == date(YEAR, 5, 16)


def test_potatoes_are_planted_from_april() -> None:
    # Tubers go into the ground before the Ice Saints (Steckbrief: "Pflanzung April"), and pre-sprouting them is no
    # indoor sowing that would hold the planting back.
    entry = _entry(_species("Solanum tuberosum"))

    (planting,) = _bars(entry, "outdoor_planting")
    assert (planting.start_date, planting.end_date) == (date(YEAR, 4, 1), date(YEAR, 5, 31))
    assert _bars(entry, "harvest")[0].start_date == date(YEAR, 6, 1)


@pytest.mark.parametrize("sensitivity", [None, FrostTolerance.MODERATE, FrostTolerance.HARDY])
def test_other_and_unknown_sensitivity_keeps_the_fixed_months(sensitivity: FrostTolerance | None) -> None:
    entry = _entry(_made(direct_sow_months=[4, 5], frost_sensitivity=sensitivity))

    assert _bars(entry, "outdoor_planting")[0].start_date == date(YEAR, 4, 1)


class TestMonthsThatEndBeforeTheFrostSafeDay:
    def test_no_planting_bar_no_growth_and_a_note(self) -> None:
        entry = _entry(_made(direct_sow_months=[3, 4], harvest_months=[8, 9]))

        assert [bar.phase for bar in entry.bars] == ["harvest"]
        assert entry.bars[0].start_date == date(YEAR, 8, 1)
        assert entry.notes == [NOTE_SOWING_MONTHS_BEFORE_FROST_END]

    def test_a_species_without_any_other_bar_is_still_listed(self) -> None:
        entry = _entry(_made(direct_sow_months=[4]))

        assert entry.bars == []
        assert entry.notes == [NOTE_SOWING_MONTHS_BEFORE_FROST_END]

    def test_a_later_window_that_stays_needs_no_note(self) -> None:
        entry = _entry(_made(direct_sow_months=[4, 7]))

        assert [bar.start_date for bar in _bars(entry, "outdoor_planting")] == [date(YEAR, 7, 1)]
        assert entry.notes == []


@pytest.mark.parametrize(("months", "start"), [([9, 10], (9, 1)), ([11, 12, 1, 2], (11, 1)), ([7, 8], (7, 1))], ids=str)
def test_summer_autumn_and_year_crossing_windows_are_not_moved(months: list[int], start: tuple[int, int]) -> None:
    # An offset that would reach into July: the rule is about spring, not about these windows.
    species = _made(direct_sow_months=months, sowing_outdoor_after_last_frost_days=90)

    assert _bars(_entry(species), "outdoor_planting")[0].start_date == date(YEAR, *start)


def test_protected_cultivation_is_not_held_back() -> None:
    frost = FrostConfig(protected_site=True)

    fixed = _entry(_made(direct_sow_months=[4, 5]), frost)
    computed = _entry(_made(sowing_outdoor_after_last_frost_days=0), frost)

    assert _bars(fixed, "outdoor_planting")[0].start_date == date(YEAR, 4, 1)
    assert _bars(computed, "outdoor_planting")[0].start_date == date(YEAR, 5, 15)


def test_the_southern_hemisphere_keeps_its_fixed_months() -> None:
    entry = _entry(_made(direct_sow_months=[4, 5]), FrostConfig(southern_hemisphere=True))

    assert _bars(entry, "outdoor_planting")[0].start_date == date(YEAR, 4, 1)


def test_both_default_dates_are_the_fifteenth_of_may() -> None:
    frost = FrostConfig()

    assert (frost.last_frost_date.month, frost.last_frost_date.day) == (5, 15)
    assert (frost.eisheilige_date.month, frost.eisheilige_date.day) == (5, 15)
