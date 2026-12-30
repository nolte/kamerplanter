"""v0118 (#3465): the source derived for a stored watering interval, on profiles the engine really generates.

The AQL runs in ``tests/integration/test_v0118_watering_interval_source.py``.
"""

from __future__ import annotations

import pytest

from app.domain.engines.care_reminder_engine import CareReminderEngine
from app.domain.models.species import WateringGuide
from app.migrations.versions.v0118_watering_interval_source import migration


@pytest.mark.parametrize("guide", [None, WateringGuide(interval_days=17)], ids=["template", "species"])
@pytest.mark.parametrize("auto_generated", [True, False])
def test_an_interval_equal_to_the_generated_one_is_generated(guide: WateringGuide | None, auto_generated: bool) -> None:
    """Also on an edited profile: something else was edited."""
    generated = CareReminderEngine().auto_generate_profile(botanical_family="Cactaceae", watering_guide=guide)
    stored = generated.model_copy(update={"auto_generated": auto_generated, "watering_interval_source": None})

    source = migration.source_of(stored, generated, from_guide=guide is not None)

    assert source == generated.watering_interval_source == ("species" if guide else "template")


@pytest.mark.parametrize(("auto_generated", "source"), [(False, "user"), (True, None)])
def test_a_different_interval_is_the_users_only_on_an_edited_profile(auto_generated: bool, source: str | None) -> None:
    generated = CareReminderEngine().auto_generate_profile(botanical_family="Cactaceae")
    stored = generated.model_copy(update={"auto_generated": auto_generated, "watering_interval_days": 9})
    assert migration.source_of(stored, generated, from_guide=False) == source


@pytest.mark.parametrize("days", [7, 21])
def test_a_former_default_on_an_edited_profile_is_not_the_users(days: int) -> None:
    """A cactus got 7 days while its family was not mapped, and 21 before its species had a guide of 17."""
    generated = CareReminderEngine().auto_generate_profile(
        botanical_family="Cactaceae", watering_guide=WateringGuide(interval_days=17)
    )
    stored = generated.model_copy(update={"auto_generated": False, "watering_interval_days": days})
    assert migration.source_of(stored, generated, from_guide=True, former_defaults={7, 21}) is None
