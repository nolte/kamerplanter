"""F-35 acceptance-5: which change into ``bolting`` is marked as premature (REQ-003 E6).

Driven by sequence-entry keys of the seeded sequences through the real :class:`PhaseTransitionEngine`; the plant and
history stores are small in-memory ones that keep what is written. The API path over a real database is
``tests/integration/test_premature_bolting_reach.py``.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any

import pytest

from app.common.exceptions import PhaseTransitionError
from app.domain.engines.phase_transition_engine import PhaseTransitionEngine
from app.domain.models.lifecycle import GrowthPhase
from app.domain.models.phase import PhaseHistory, PhaseTransitionRule
from app.domain.models.plant_instance import PlantInstance
from tests.support.premature_bolting import SeededSequenceRepo, seeded_sequences

_START = datetime(2026, 5, 1, tzinfo=UTC)


class _Phases:
    """Phase histories and the legacy growth phases, with the rule the spinach seed used to carry."""

    def __init__(self) -> None:
        self.histories: dict[str, PhaseHistory] = {}
        self.growth_phases = {
            "gp-veg": GrowthPhase(_key="gp-veg", name="vegetative", sequence_order=3, typical_duration_days=30),
            "gp-bolt": GrowthPhase(_key="gp-bolt", name="bolting", sequence_order=6, typical_duration_days=21),
        }
        self.rules = [PhaseTransitionRule(from_phase_key="gp-veg", to_phase_key="gp-bolt")]

    def get_phase_by_key(self, key: str) -> GrowthPhase | None:
        return self.growth_phases.get(key)

    def get_transition_rules(self, key: str) -> list[PhaseTransitionRule]:
        return [rule for rule in self.rules if rule.from_phase_key == key]

    def get_lifecycle_by_species(self, species_key: str) -> None:
        return None

    def get_lifecycle_by_key(self, key: str) -> None:
        return None

    def get_phase_history(self, plant_key: str) -> list[PhaseHistory]:
        return list(self.histories.values())

    def update_phase_history(self, key: str, history: PhaseHistory, *, before: PhaseHistory) -> None:
        self.histories[key] = history

    def create_phase_history(self, history: PhaseHistory) -> None:
        key = f"h{len(self.histories)}"
        self.histories[key] = history.model_copy(update={"key": key})


class _Plants:
    def __init__(self, plant: PlantInstance) -> None:
        self.plant = plant

    def get_by_key(self, key: str) -> PlantInstance:
        return self.plant.model_copy()

    def write_phase(self, key: str, plant: PlantInstance) -> PlantInstance:
        self.plant = plant
        return plant


@pytest.fixture
def sequences() -> SeededSequenceRepo:
    seeded = seeded_sequences()
    # Two species on one sequence: one declares, the other does not.
    seeded.bound |= {
        "lettuce": "annual_harvest",
        "undeclared": "annual_harvest",
        "carrot": "biennial_first_year_harvest",
    }
    seeded.declared = {"lettuce": ["vegetative", "ripening"], "carrot": ["vegetative"]}
    return seeded


def _move(sequences: SeededSequenceRepo, species: str, start: str | None, target: str, **kwargs: Any) -> PhaseHistory:
    phases = _Phases()
    phases.histories["h0"] = PhaseHistory(
        _key="h0", plant_instance_key="p", phase_key=start or "", phase_name="start", entered_at=_START
    )
    plant = PlantInstance(
        _key="p",
        instance_id="P-1",
        species_key=species,
        planted_on=date(2026, 4, 1),
        current_phase_key=start,
        current_phase_started_at=_START,
    )
    engine = PhaseTransitionEngine(phases, _Plants(plant), phase_seq_repo=sequences)  # type: ignore[arg-type]
    moved = engine.execute_transition("p", target, **kwargs)
    assert moved.current_phase_key == target
    assert phases.histories["h0"].exited_at is not None
    return phases.histories["h1"]


@pytest.mark.parametrize(
    ("species", "sequence", "start", "premature"),
    [
        ("lettuce", "annual_harvest", "vegetative", True),
        ("lettuce", "annual_harvest", "ripening", True),
        ("lettuce", "annual_harvest", "seedling", False),
        ("lettuce", "annual_harvest", "senescence", False),
        ("undeclared", "annual_harvest", "vegetative", False),
        ("carrot", "biennial_first_year_harvest", "vegetative", True),
        # After the rest the plant blooms as planned.
        ("carrot", "biennial_first_year_harvest", "dormancy", False),
        ("carrot", "biennial_first_year_harvest", "flowering", False),
    ],
)
def test_only_a_named_phase_of_a_declaring_species_is_marked(
    sequences: SeededSequenceRepo, species: str, sequence: str, start: str, premature: bool
) -> None:
    entry = _move(sequences, species, sequences.entry(sequence, start).key, sequences.entry(sequence, "bolting").key)
    assert (entry.phase_name, entry.is_premature) == ("bolting", premature)


def test_a_change_to_another_phase_is_never_marked(sequences: SeededSequenceRepo) -> None:
    vegetative, ripening = (sequences.entry("annual_harvest", name).key for name in ("vegetative", "ripening"))
    assert not _move(sequences, "lettuce", vegetative, ripening).is_premature


def test_the_phase_counts_as_the_entry_of_the_bound_sequence_not_by_its_name(sequences: SeededSequenceRepo) -> None:
    """``vegetative`` of another sequence and of the legacy growth phases have the name but are not the phase."""
    bolting = sequences.entry("annual_harvest", "bolting").key
    for start in (sequences.entry("indoor_default", "vegetative").key, "gp-veg"):
        assert not _move(sequences, "lettuce", start, bolting).is_premature
    foreign = sequences.entry("biennial_vernalization", "bolting").key
    assert not _move(sequences, "lettuce", sequences.entry("annual_harvest", "vegetative").key, foreign).is_premature


def test_the_legacy_phase_is_still_accepted_and_not_marked(sequences: SeededSequenceRepo) -> None:
    entry = _move(sequences, "lettuce", "gp-veg", "gp-bolt")
    assert (entry.phase_name, entry.is_premature) == ("bolting", False)


def test_a_planned_bolting_on_the_linear_path_is_not_marked(sequences: SeededSequenceRepo) -> None:
    """REQ-003 D1: the bolting of the second year is an entry of the linear path."""
    bolting = sequences.entry("biennial_vernalization", "bolting")
    sequences.entries[bolting.key] = bolting.model_copy(update={"is_off_path": False})
    sequences.declared["biennial_vernalization"] = ["vegetative"]
    start = sequences.entry("biennial_vernalization", "vegetative").key
    assert not _move(sequences, "biennial_vernalization", start, bolting.key).is_premature


def test_a_plant_without_a_phase_may_change_and_is_not_marked(sequences: SeededSequenceRepo) -> None:
    assert not _move(sequences, "lettuce", None, sequences.entry("annual_harvest", "bolting").key).is_premature


def test_out_of_bolting_only_the_forced_correction_leads_back(sequences: SeededSequenceRepo) -> None:
    bolting, vegetative = (sequences.entry("annual_harvest", name).key for name in ("bolting", "vegetative"))
    with pytest.raises(PhaseTransitionError, match="Backward transition not allowed"):
        _move(sequences, "lettuce", bolting, vegetative)
    assert not _move(sequences, "lettuce", bolting, vegetative, force=True).is_premature
