"""The seeded phase sequences in memory, for the tests of premature bolting (REQ-003 E6, F-35).

The sequences come from the real seed file through the real seeder, so every key is a sequence-entry key as in
production, never a key of the legacy growth phases.
"""

from __future__ import annotations

from unittest.mock import patch

from app.domain.models.phase_sequence import PhaseSequence
from app.migrations.seed_phase_sequences import run_seed_phase_sequences
from tests.unit.migrations.test_seed_phase_sequences_key_stability import _FakeRepo

BOLTING_SEQUENCES = ("annual_harvest", "biennial_vernalization", "biennial_first_year_harvest")


class SeededSequenceRepo(_FakeRepo):
    """The seeded catalogue, with species bound by name of the sequence."""

    def __init__(self) -> None:
        super().__init__()
        self.bound: dict[str, str] = {}
        self.declared: dict[str, list[str]] = {}

    def by_name(self, name: str) -> PhaseSequence:
        return next(s for s in self.sequences.values() if s.name == name)

    def get_sequence_by_species(self, species_key: str) -> PhaseSequence | None:
        return self.by_name(self.bound[species_key]) if species_key in self.bound else None

    def get_definition_by_key(self, key: str):  # type: ignore[no-untyped-def]
        return self.definitions.get(key)

    def get_sequence_by_key(self, key: str) -> PhaseSequence | None:
        return self.sequences.get(key)

    def get_entry_by_key(self, key: str):  # type: ignore[no-untyped-def]
        return self.entries.get(key)

    def entry(self, sequence: str, phase: str):  # type: ignore[no-untyped-def]
        entries = self.get_entries_for_sequence(self.by_name(sequence).key or "")
        return next(e for e in entries if self.definitions[e.phase_definition_key].name == phase)

    def get_premature_bolting_phases(self, species_key: str, *, tenant_key: str) -> list[str]:
        return self.declared.get(species_key, [])


def seeded_sequences() -> SeededSequenceRepo:
    """The sequences of the seed file, written by the real seeder; a species key is the name of its sequence."""
    seeded = SeededSequenceRepo()
    with patch("app.migrations.seed_phase_sequences.get_phase_sequence_repo", return_value=seeded):
        run_seed_phase_sequences()
    seeded.bound = {name: name for name in BOLTING_SEQUENCES}
    return seeded
