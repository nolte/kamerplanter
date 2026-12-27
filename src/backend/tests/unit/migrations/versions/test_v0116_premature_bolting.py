"""v0116 (F-35): the frozen tables say what the seed files of the same version say.

The migration runs before the seeds and creates what is missing from its own literals, so a difference here would let
one boot write two answers. A later change of the seeds is a new migration: this file is then deleted, not the frozen
table changed. The steps themselves are measured on a real ArangoDB (``tests/integration``).
"""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from app.domain.engines.phase_sequence_resolver import VEGETABLE_SEQUENCES
from app.migrations.versions.v0116_premature_bolting import PrematureBoltingMigration
from app.migrations.yaml_loader import load_yaml

_SEEDS: dict[str, Any] = load_yaml("phase_sequences.yaml")


def test_the_species_carry_the_seeded_binding_and_declaration() -> None:
    declared = {n.lower(): tuple(p) for n, p in load_yaml("species.yaml")["premature_bolting_from_phases"].items()}
    assert {name: phases for name, (_, phases) in PrematureBoltingMigration.SPECIES.items()} == declared
    # ``biennial_vernalization`` of the onion is stated in the seed; the resolver names all thirteen.
    assert {name: seq for name, (seq, _) in PrematureBoltingMigration.SPECIES.items()} == dict(VEGETABLE_SEQUENCES)


def test_the_sequences_are_the_seeded_ones() -> None:
    seeded = {s["name"]: s for s in _SEEDS["phase_sequences"]}
    for name, (cycle_type, templates) in PrematureBoltingMigration.SEQUENCES.items():
        assert seeded[name]["cycle_type"] == cycle_type
        entries = sorted(seeded[name]["entries"], key=lambda e: e["sequence_order"])
        assert [e["sequence_order"] for e in entries] == list(range(len(templates)))
        assert [asdict(t) for t in templates] == [
            {
                "phase": e["phase_name"],
                "duration_days": e.get("override_duration_days"),
                "is_terminal": e.get("is_terminal", False),
                "allows_harvest": e.get("allows_harvest", False),
                "is_off_path": e.get("is_off_path", False),
            }
            for e in entries
        ]


def test_the_definitions_are_the_seeded_ones() -> None:
    seeded = {
        d["name"]: (d["typical_duration_days"], d["stress_tolerance"], d["watering_interval_days"])
        for d in _SEEDS["phase_definitions"]
    }
    used = {t.phase for _, templates in PrematureBoltingMigration.SEQUENCES.values() for t in templates}
    assert set(PrematureBoltingMigration.DEFINITIONS) == used
    assert {name: seeded[name] for name in used} == PrematureBoltingMigration.DEFINITIONS
