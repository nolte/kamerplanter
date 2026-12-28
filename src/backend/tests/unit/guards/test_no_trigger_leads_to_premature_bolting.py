"""F-35 acceptance-8: no automatic run moves a plant into premature bolting (REQ-003 E6).

Premature bolting is recorded by hand only. Two things could change that without anybody deciding it: a seed file that
carries a trigger, and an automatic advance that takes the off-path entry for a next phase. The guard covers the
premature bolting alone - a planned ``bolting`` on the linear path of a biennial sequence (REQ-003 D1/E2) may be
advanced into. An operator decision is what may turn this red.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
import yaml

import app.migrations
from app.domain.engines.cyclic_lifecycle_engine import CyclicLifecycleEngine
from app.domain.engines.transition_trigger_evaluator import TransitionTriggerEvaluator
from app.domain.models.phase import PhaseTransitionRule
from app.domain.models.plant_instance import PlantInstance
from app.domain.services.phase_service import PhaseService
from app.domain.services.plant_instance_service import PlantInstanceService
from app.tasks.phase_transitions import _check_page
from tests.support.premature_bolting import BOLTING_SEQUENCES, SeededSequenceRepo, seeded_sequences

_SEED_DATA = Path(app.migrations.__file__).parent / "seed_data"


def _rules_into_bolting(node: Any) -> list[dict[str, Any]]:
    """Every mapping at any depth that names ``bolting`` as the target of a transition."""
    if isinstance(node, list):
        return [hit for child in node for hit in _rules_into_bolting(child)]
    if not isinstance(node, dict):
        return []
    hits = [hit for child in node.values() for hit in _rules_into_bolting(child)]
    return [*hits, node] if node.get("to_phase") == "bolting" else hits


def test_the_reader_finds_a_rule() -> None:
    """Falsifies a reader that finds nothing: the shape the spinach seed carried until F-35."""
    rule = {"from_phase": "vegetative", "to_phase": "bolting", "trigger_type": "photoperiod_based"}
    assert _rules_into_bolting({"lifecycles": [{"phases": [{"name": "bolting"}], "transition_rules": [rule]}]}) == [
        rule
    ]


def test_no_seed_file_carries_a_transition_into_bolting() -> None:
    files = sorted(_SEED_DATA.rglob("*.yaml"))
    assert _SEED_DATA / "lifecycles_outdoor.yaml" in files
    found = {f.name: hits for f in files if (hits := _rules_into_bolting(yaml.safe_load(f.read_text("utf-8"))))}
    assert found == {}


def test_a_transition_rule_cannot_declare_a_premature_transition() -> None:
    assert "is_premature" not in PhaseTransitionRule.model_fields


@pytest.fixture
def sequences() -> SeededSequenceRepo:
    return seeded_sequences()


def _scan(sequences: SeededSequenceRepo, sequence: str) -> dict[str, str]:
    """Run the automatic scan over one plant per entry, long past every duration: ``{from phase: to phase}``."""
    names = {e.key: sequences.definitions[e.phase_definition_key].name for e in sequences.entries.values()}
    entries = sequences.get_entries_for_sequence(sequences.by_name(sequence).key or "")
    plants = [
        PlantInstance(
            _key=entry.key,
            instance_id=f"P-{entry.key}",
            species_key=sequence,
            planted_on=date(2020, 1, 1),
            current_phase_key=entry.key,
            current_phase_started_at=datetime.now(UTC) - timedelta(days=2000),
        )
        for entry in entries
    ]
    phase_repo = MagicMock()
    phase_repo.get_active_phase_histories.return_value = {}
    phase_repo.get_lifecycle_by_species.return_value = None
    service = PhaseService(phase_repo, MagicMock(), phase_seq_repo=sequences)  # type: ignore[arg-type]
    moved: dict[str, str] = {}

    def record(plant_key: str, target: str, **_: object) -> None:
        moved[names[plant_key]] = names[target]

    service.transition_phase = record  # type: ignore[method-assign, assignment]
    _, errors = _check_page(
        plants, service, phase_repo, MagicMock(), TransitionTriggerEvaluator(), CyclicLifecycleEngine()
    )
    assert errors == 0
    return moved


@pytest.mark.parametrize("sequence", BOLTING_SEQUENCES)
def test_the_automatic_scan_neither_enters_nor_leaves_it(sequences: SeededSequenceRepo, sequence: str) -> None:
    moved = _scan(sequences, sequence)
    assert "vegetative" in moved, "the scan moved nothing, so it proves nothing"
    assert "bolting" not in moved
    assert "bolting" not in moved.values()


def test_a_planned_bolting_is_not_covered(sequences: SeededSequenceRepo) -> None:
    bolting = sequences.entry("biennial_vernalization", "bolting")
    dormancy = sequences.entry("biennial_vernalization", "dormancy")
    for key, entry in list(sequences.entries.items()):
        if entry.phase_sequence_key == bolting.phase_sequence_key and entry.sequence_order > dormancy.sequence_order:
            sequences.entries[key] = entry.model_copy(update={"sequence_order": entry.sequence_order + 1})
    planned = {"is_off_path": False, "is_terminal": False, "sequence_order": dormancy.sequence_order + 1}
    sequences.entries[bolting.key] = bolting.model_copy(update=planned)
    moved = _scan(sequences, "biennial_vernalization")
    assert (moved["dormancy"], moved["bolting"]) == ("bolting", "flowering")


@pytest.mark.parametrize("sequence", BOLTING_SEQUENCES)
def test_it_is_not_the_last_phase_of_a_sequence(sequences: SeededSequenceRepo, sequence: str) -> None:
    service = PlantInstanceService.__new__(PlantInstanceService)
    service._phase_seq_repo = sequences  # type: ignore[assignment]
    service._phase_repo = None
    entries = sequences.get_entries_for_sequence(sequences.by_name(sequence).key or "")
    last = [e.key for e in entries if service._is_last_phase(sequence, e.key)]
    assert len(last) == 1
    assert last != [sequences.entry(sequence, "bolting").key]
