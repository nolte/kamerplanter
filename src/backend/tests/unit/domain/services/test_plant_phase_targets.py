"""#3477 - the targets of a plant are read from the growth phase the lookup names, never by the plant's phase key.

The lookup itself is AQL and is measured on a real database in
``tests/integration/test_plant_phase_targets_reach.py``. Here: what :class:`PhaseService` asks and what it does with the
answer. The double keeps a profile under the entry's own key, the foreign growth phase the two key spaces may share.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from types import SimpleNamespace
from typing import Any

import pytest

from app.common.exceptions import NotFoundError
from app.domain.models.lifecycle import GrowthPhase
from app.domain.models.phase import NutrientProfile, PhaseHistory, RequirementProfile
from app.domain.models.plant_instance import PlantInstance
from app.domain.services.phase_service import PhaseService

TENANT = "t-own"
_ENTRY = "entry-veg"


class _Repo:
    """The phase repository: ``matched`` is the answer of the lookup, the profiles are stored by growth-phase key."""

    def __init__(self, matched: GrowthPhase | None, history: list[PhaseHistory] | None = None) -> None:
        self.matched = matched
        self.history = history or []
        self.asked: list[tuple[str, str | None, str]] = []
        self.requirements = {"gp-veg": 18.0, _ENTRY: 6.0}
        self.nutrients = {"gp-veg": 1.4, _ENTRY: 9.9}

    def get_phase_history(self, plant_key: str) -> list[PhaseHistory]:
        return self.history

    def get_growth_phase_for_targets(
        self, phase_key: str, *, species_key: str | None, tenant_key: str
    ) -> GrowthPhase | None:
        self.asked.append((phase_key, species_key, tenant_key))
        return self.matched

    def get_requirement_profile(self, phase_key: str) -> RequirementProfile | None:
        hours = self.requirements.get(phase_key)
        return None if hours is None else RequirementProfile(phase_key=phase_key, photoperiod_hours=hours)

    def get_nutrient_profile(self, phase_key: str) -> NutrientProfile | None:
        ec = self.nutrients.get(phase_key)
        return None if ec is None else NutrientProfile(phase_key=phase_key, target_ec_ms=ec)


def _service(repo: _Repo, *, tenant: str = TENANT, phase: str | None = _ENTRY) -> PhaseService:
    plant = PlantInstance(
        _key="p1",
        instance_id="P1",
        species_key="sp",
        planted_on=date(2026, 5, 1),
        tenant_key=tenant,
        current_phase_key=phase,
    )
    entries = {
        _ENTRY: SimpleNamespace(
            key=_ENTRY,
            phase_definition_key="def-veg",
            sequence_order=1,
            is_terminal=False,
            phase_sequence_key="seq",
            is_off_path=False,
        )
    }
    sequences: Any = SimpleNamespace(
        get_entry_by_key=entries.get, get_definition_by_key=lambda _key: SimpleNamespace(name="vegetative")
    )
    plants: Any = SimpleNamespace(get_or_raise=lambda _key: plant)
    return PhaseService(repo, plants, phase_seq_repo=sequences)  # type: ignore[arg-type]


def _growth_phase(key: str = "gp-veg") -> GrowthPhase:
    return GrowthPhase(_key=key, name="vegetative", lifecycle_key="lc", typical_duration_days=30, sequence_order=1)


def test_both_targets_come_from_the_matched_growth_phase() -> None:
    repo = _Repo(_growth_phase())

    targets = _service(repo).get_plant_phase_targets("p1", tenant_key=TENANT)

    assert repo.asked == [(_ENTRY, "sp", TENANT)]
    assert (targets.phase_name, targets.phase_key) == ("vegetative", _ENTRY)
    assert targets.requirement is not None and targets.requirement.photoperiod_hours == 18.0
    assert targets.nutrient is not None and targets.nutrient.target_ec_ms == 1.4


def test_without_a_match_a_profile_under_the_entry_key_is_not_shown() -> None:
    targets = _service(_Repo(None)).get_plant_phase_targets("p1", tenant_key=TENANT)

    assert (targets.growth_phase, targets.requirement, targets.nutrient) == (None, None, None)
    assert targets.phase_name == "vegetative"


def test_a_matched_phase_without_a_profile_has_no_value() -> None:
    targets = _service(_Repo(_growth_phase("gp-empty"))).get_plant_phase_targets("p1", tenant_key=TENANT)

    assert targets.growth_phase is not None
    assert (targets.requirement, targets.nutrient) == (None, None)


def test_the_phase_is_the_one_the_page_names() -> None:
    """The open history entry leads, as in ``get_current_phase``: name and targets belong to the same phase."""
    entry = PhaseHistory(
        _key="h1", plant_instance_key="p1", phase_key=_ENTRY, entered_at=datetime(2026, 5, 1, tzinfo=UTC)
    )
    repo = _Repo(_growth_phase(), [entry])

    _service(repo, phase="stale").get_plant_phase_targets("p1", tenant_key=TENANT)

    assert repo.asked == [(_ENTRY, "sp", TENANT)]


def test_a_plant_without_a_phase_asks_nothing() -> None:
    repo = _Repo(_growth_phase())

    targets = _service(repo, phase=None).get_plant_phase_targets("p1", tenant_key=TENANT)

    assert (targets.phase_key, targets.phase_name, targets.requirement) == (None, "", None)
    assert repo.asked == []


@pytest.mark.parametrize("caller", ["t-other", ""])
def test_a_foreign_plant_is_not_found(caller: str) -> None:
    repo = _Repo(_growth_phase())

    with pytest.raises(NotFoundError):
        _service(repo).get_plant_phase_targets("p1", tenant_key=caller)

    assert repo.asked == []
