"""#3465 — what the seed files say about watering, read the way the loaders and the care engine read it."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.common.enums import CareStyleType
from app.domain.engines.care_reminder_engine import CARE_STYLE_PRESETS, CareReminderEngine
from app.domain.models.species import SeasonalWateringAdjustment, WateringGuide
from app.migrations.yaml_loader import load_yaml

_SEED_DATA = Path(__file__).resolve().parents[3] / "app" / "migrations" / "seed_data"


def _guides() -> dict[str, WateringGuide]:
    return {
        name: WateringGuide(**fields["watering_guide"])
        for path in sorted(_SEED_DATA.glob("plant_info*.yaml"))
        for name, fields in (load_yaml(path.name).get("species_enrichment") or {}).items()
        if (fields or {}).get("watering_guide")
    }


GUIDES = _guides()


def _winter_factor(guide: WateringGuide, family: str = "Aizoaceae") -> float:
    return (
        CareReminderEngine()
        .auto_generate_profile(botanical_family=family, watering_guide=guide)
        .winter_watering_multiplier
    )


@pytest.mark.parametrize("name", sorted(GUIDES))
def test_a_profile_can_be_generated_from_every_seeded_guide(name: str) -> None:
    assert 1 <= _winter_factor(GUIDES[name]) <= 5


def test_a_guide_that_forbids_winter_watering_keeps_the_factor_of_the_family() -> None:
    """Lithops states 1 day with 0 ml. A factor of 1 would water it all winter as in summer."""
    cactus = CARE_STYLE_PRESETS[CareStyleType.CACTUS]["winter_watering_multiplier"]
    assert cactus > 1
    assert _winter_factor(GUIDES["Lithops spp."]) == cactus


@pytest.mark.parametrize(("winter_days", "factor"), [(0, 4.0), (6, 4.0), (7, 1.0), (14, 2.0), (90, 5.0)])
def test_the_winter_factor_of_a_guide_a_user_made(winter_days: int, factor: float) -> None:
    guide = WateringGuide(
        interval_days=7, seasonal_adjustments=[SeasonalWateringAdjustment(months=[12, 1], interval_days=winter_days)]
    )
    assert _winter_factor(guide) == factor


@pytest.mark.parametrize(
    ("name", "days", "factor"),
    [("Hosta spp.", 7, 5.0), ("Hemerocallis spp.", 5, 5.0), ("Asparagus officinalis", 7, 5.0)],
)
def test_a_perennial_in_a_succulent_family_has_the_values_of_its_fact_sheet(
    name: str, days: int, factor: float
) -> None:
    assert GUIDES[name].interval_days == days
    assert _winter_factor(GUIDES[name], "Asparagaceae") == factor


@pytest.mark.parametrize(
    ("filename", "name", "days"),
    [
        ("plant_info.yaml", "Petunia x hybrida", {"vegetative": 3, "flowering": 2}),
        ("plant_info.yaml", "Apium graveolens var. rapaceum", {"vegetative": 2}),
        ("plant_info.yaml", "Helianthus annuus", {"vegetative": 4, "flowering": 3}),
        ("plant_info.yaml", "Dahlia pinnata", {"sprouting": 10, "flowering": 3}),
        ("plant_info_outdoor_1.yaml", "Daucus carota", {"vegetative": 5, "ripening": 5}),
        # One value in the fact sheet, daily, and no range.
        ("plant_info_outdoor_1.yaml", "Cucumis sativus", {"vegetative": 1, "flowering": 1}),
        ("plant_info_outdoor_1.yaml", "Capsicum annuum", {"vegetative": 2, "flowering": 1}),
    ],
)
def test_the_longer_value_of_a_range_is_seeded(filename: str, name: str, days: dict[str, int]) -> None:
    phases = load_yaml(filename)["growth_phases"][name]
    stated = {p["name"]: p["requirement_profile"]["irrigation_frequency_days"] for p in phases}
    assert {phase: int(stated[phase]) for phase in days} == days
